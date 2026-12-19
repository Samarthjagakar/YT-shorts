"""CLI entry point for the local faceless video engine."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from src.assembler import BED_LOUDNESS, STORY_BED_LOUDNESS, assemble, measure_loudness
from src.auditor import audit_csv, format_report
from src.compilation import compile_from_csv
from src.consumer_pack import MAX_SECONDS, MIN_SECONDS, consumer_position
from src.launch_pack import START as LAUNCH_START, STORIES, get_story
from src.metadata import (UPLOAD_TIME, make_metadata, next_upload_date, queued_days, read_completed, read_topics,
                          topic_key, upload_receipt_path, write_metadata, write_upload_sheet)
from src.opening_review import review_from_csv, upgrade_week_one_openings
from src.runtime import FPS, probe_media, scene_frames
from src.scriptwriter import (DOCUMENTARY_MAX_SCENES, DOCUMENTARY_MIN_SCENES, DOCUMENTARY_MIN_SECONDS,
                              SHORT_WORD, VideoScript, generate_script,
                              mock_requested, save_script)
from src.thumbnails import generate_from_csv, generate_thumbnail
from src.trend_miner import write_trending_topics
from src.visuals import ILLUSTRATION_MODEL, LONG_SIZE, SHORTS_SIZE, render_script
from src.voiceover import MICRO_VOICE, STORY_VOICE, VOICE, VOICES, WordTiming, synthesize
from src.week_two import get_week_two

WEEK_ONE = Path(__file__).resolve().with_name("topics_week1.txt")


def _slug(text: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "video")


def _verify(path: Path, script: VideoScript, words: list[WordTiming], mode: str) -> dict:
    info = probe_media(path)
    streams = {stream["codec_type"]: stream for stream in info["streams"]}
    video, audio = streams.get("video", {}), streams.get("audio", {})
    size = SHORTS_SIZE if mode == "shorts" else LONG_SIZE
    frame_counts = [scene_frames(scene.duration_seconds) for scene in script.scenes]
    duration = sum(frame_counts) / FPS
    start_delta = abs(float(video.get("start_time", 0)) - float(audio.get("start_time", 0)))
    video_time, audio_time = float(video.get("duration", 0)), float(audio.get("duration", 0))
    if script.is_retention_short and not (20 <= video_time <= 23 and 20 <= audio_time <= 23):
        raise RuntimeError(f"Short is outside 20–23 seconds ({video_time:.2f}s video, {audio_time:.2f}s audio)")
    if script.scenes[0].visual_type == "consumer_price" and not (
            MIN_SECONDS < video_time < MAX_SECONDS and MIN_SECONDS < audio_time < MAX_SECONDS):
        raise RuntimeError(f"Consumer Short is outside 20–24 seconds ({video_time:.2f}s video, {audio_time:.2f}s audio)")
    if script.chapters:
        chapters = info.get("chapters", [])
        expected = script.chapter_frames
        if (not DOCUMENTARY_MIN_SCENES <= len(frame_counts) <= DOCUMENTARY_MAX_SCENES
                or video_time < DOCUMENTARY_MIN_SECONDS or any(not 6 * FPS <= count <= 8 * FPS for count in frame_counts)
                or len(chapters) != len(expected) or any(
                chapter.get("tags", {}).get("title") != title
                or abs(float(chapter["start_time"]) - start / FPS) > 1 / FPS
                or abs(float(chapter["end_time"]) - end / FPS) > 1 / FPS
                for chapter, (title, start, end) in zip(chapters, expected))):
            raise RuntimeError("Documentary must run at least eight minutes and match the audio-timed chapter cuts")
    if (video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p"
            or video.get("profile") != "High" or video.get("level") != 42
            or video.get("codec_tag_string") != "avc1"
            or (video.get("width"), video.get("height")) != size
            or Fraction(video.get("avg_frame_rate", "0/1")) != FPS
            or int(video.get("nb_frames", 0)) != sum(frame_counts)
            or audio.get("codec_name") != "aac" or audio.get("profile") != "LC"
            or audio.get("sample_rate") != "48000" or audio.get("codec_tag_string") != "mp4a"
            or not words or start_delta > 1 / FPS
            or max(abs(video_time - duration), abs(audio_time - duration)) > 1 / FPS):
        raise RuntimeError("ffprobe export verification failed (streams, frame count or A/V duration)")
    cuts = [0]
    for count in frame_counts:
        cuts.append(cuts[-1] + count)
    previous = -1.0
    for word in words:
        word_end_limit = duration if script.chapters else cuts[word.scene_index + 1] / FPS
        if not (cuts[word.scene_index] / FPS - .001 <= word.start <= word.end
                <= word_end_limit + .001 and word.start >= previous
                and word.start <= cuts[word.scene_index + 1] / FPS + .001):
            raise RuntimeError(f"Invalid caption timeline at scene {word.scene_index + 1}")
        previous = word.start
    verification = {"width": size[0], "height": size[1], "fps": FPS, "frames": sum(frame_counts),
            "video_codec": "h264", "audio_codec": "aac", "video_seconds": video_time,
            "audio_seconds": audio_time, "start_delta_seconds": start_delta, "word_boundaries": len(words),
            "scene_count": len(frame_counts)}
    if script.is_retention_short:
        verification["narration_words"] = sum(len(SHORT_WORD.findall(scene.narration)) for scene in script.scenes)
        verification["price_short"] = script.is_price_short
    return verification


def _verify_master(path: Path, script: VideoScript, words: list[WordTiming], mode: str) -> dict:
    verification = _verify(path, script, words, mode)
    lufs, peak = measure_loudness(path)
    bed_target, bed_filter = (-24, STORY_BED_LOUDNESS) if script.storyboard else (-28, BED_LOUDNESS)
    ambient_lufs, _ = measure_loudness(path.with_name("ambient_bed.wav"), bed_filter)
    if abs(lufs + 14) > .5 or peak > -1.5 or abs(ambient_lufs - bed_target) > .5:
        raise RuntimeError(f"Export loudness out of range: {lufs} LUFS, {peak} dBTP, bed {ambient_lufs} LUFS")
    return dict(verification, integrated_lufs=lufs, true_peak_dbtp=peak, ambient_lufs=ambient_lufs)


def build(topic: str, mode: str, mock: bool, root: Path, day: int, start: date, voice: str | None = None,
          *, keep_intermediates: bool = False, trailer: bool = False) -> dict:
    root = root.resolve()
    script = generate_script(topic, mock=mock, mode=mode, trailer=trailer)
    offline = script.source in {"mock", "fallback"}
    key = topic_key(topic)
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    home = root / f"{_slug(key)}-{digest}"
    if not home.is_dir():
        existing = [row for row in read_completed(root)
                    if topic_key(row["topic"]) == key]
        if existing:
            latest = max(reversed(existing), key=lambda row: (
                len(Path(row["metadata_file"]).parts) > 2, bool(row.get("youtube_video_id"))))
            home = root / Path(latest["metadata_file"]).parts[0]
    if home.resolve().parent != root.resolve():
        raise ValueError("The topic folder must be directly inside the output folder")
    home.mkdir(parents=True, exist_ok=True)
    print(f"[Day {day}] Rendering in {home}", flush=True)
    # Inherit the topic folder's Windows permissions so promoted exports stay readable.
    workspace = home / f".render-{uuid4().hex}"
    workspace.mkdir()
    try:
        staged = workspace / "export"
        staged.mkdir()
        item = _render(topic, script, mode, mock, root, staged, day, start, voice,
                       keep_intermediates=keep_intermediates, trailer=trailer)
        lock = home / ".publish-lock"
        lock.open("x").close()
        try:
            directory = home / mode / ("preview" if offline else "render")
            receipt = upload_receipt_path(root, topic, mode)
            pinned = json.loads(receipt.read_text(encoding="utf-8")).get("metadata_file") if receipt.is_file() else None
            # Retain the exact file associated with an upload or a resumable receipt.
            while ((directory / "metadata.json").relative_to(root).as_posix() == pinned
                   or (directory / "youtube-upload-receipt.json").is_file() or _has_upload(directory)):
                directory /= "render"
            if directory.resolve() != home.resolve() / directory.relative_to(home):
                raise ValueError("The render folder must be inside its topic folder")
            directory.parent.mkdir(parents=True, exist_ok=True)
            for field in ("video_file", "metadata_file", "thumbnail_path"):
                if item[field]:
                    item[field] = (directory / Path(item[field]).name).relative_to(root).as_posix()
            write_metadata(item, staged / "metadata.json")
            backup = home / f".previous-{workspace.name}"
            if backup.resolve().parent != home.resolve():
                raise ValueError("The backup folder must be inside its topic folder")
            if directory.exists():
                directory.rename(backup)
            try:
                staged.rename(directory)
            except OSError:
                if backup.exists():
                    backup.rename(directory)
                raise
            if backup.exists():
                shutil.rmtree(backup)
        finally:
            lock.unlink()
    finally:
        if workspace.resolve().parent != home.resolve():
            raise ValueError("The render workspace must be inside its topic folder")
        shutil.rmtree(workspace)
    print(f"[Day {day}] Verified: {root / item['video_file']} ({item['verification']['video_seconds']:.2f}s)", flush=True)
    return item


def _has_upload(directory: Path) -> bool:
    metadata = directory / "metadata.json"
    return metadata.is_file() and bool(json.loads(metadata.read_text(encoding="utf-8")).get("youtube_video_id"))


def _render(topic: str, script: VideoScript, mode: str, mock: bool, root: Path, directory: Path,
            day: int, start: date, voice: str | None, *, keep_intermediates: bool, trailer: bool) -> dict:
    offline = script.source in {"mock", "fallback"}
    if script.fallback_reason:
        outcome = "Offline draft" if offline else "Using reviewed narration"
        print(f"[Day {day}] {outcome}: {script.fallback_reason}", flush=True)
    narration, timestamps = directory / "narration.mp3", directory / "word_timestamps.json"
    print(f"[Day {day}] Synthesizing narration and word timestamps ({script.source})", flush=True)
    story = get_story(topic) or get_week_two(topic)
    default_voice = MICRO_VOICE if script.is_micro_story else STORY_VOICE if script.storyboard else VOICE
    speech = synthesize(script, narration, timestamps, mock=offline,
                        voice=voice or default_voice,
                        minimum_seconds=story.minimum_seconds if story else 0)
    script = speech.fit_script(script)
    words = speech.words
    save_script(script, directory / "script.json")
    print(f"[Day {day}] Rendering {len(script.scenes)} audio-timed scenes at 60 FPS ({speech.voice})", flush=True)
    fetch_artwork = not mock_requested(mock) if script.storyboard else not offline
    clips = render_script(script, directory, mode, fetch_logos=fetch_artwork, words=words)
    final = directory / f"{_slug(topic)}_{mode}.mp4"
    verification = {}

    def verify(candidate: Path) -> None:
        verification.update(_verify_master(candidate, script, words, mode))

    print(f"[Day {day}] Compositing captions and normalizing audio", flush=True)
    assemble(script, clips, narration, words, final, mode, verify_output=verify,
             keep_intermediates=keep_intermediates)
    generate_thumbnail(final, mode, topic, script)
    plan = json.loads((directory / "visual_plan.json").read_text(encoding="utf-8"))
    if script.storyboard:
        records = plan["storyboard"]
        verification.update(illustration_shots=len(records), short_hook_seconds=records[0]["frames"] / FPS,
                            flux_illustrations=sum(record["provider"] == ILLUSTRATION_MODEL for record in records),
                            sourced_photo_shots=sum(record["provider"] == "Wikimedia Commons" for record in records),
                            illustration_model=ILLUSTRATION_MODEL)
    stock_credits = [record for record in plan.get("storyboard", []) if record["provider"] == "Pexels"]
    if script.is_micro_story:
        verification.update(micro_story=True, visual_shots=len(records), stock_video_shots=len(stock_credits),
                            visual_shot_seconds=[record["frames"] / FPS for record in records])
    item = make_metadata(script, final, root, mode, day, start, speech.voice, verification, plan["photo_credits"],
                         stock_credits=stock_credits)
    if script.chapters:
        item["chapters"] = (directory / "chapters.txt").read_text(encoding="utf-8").splitlines()
    if trailer:
        item["trailer"] = True
        item["scheduled_at_ist"] = datetime.combine(start + timedelta(days=day - 1), UPLOAD_TIME).isoformat()
    return item


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render local data-driven YouTube videos")
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument("--mode", choices=("shorts", "long"), default="shorts")
    formats.add_argument("--format", choices=("short", "long"), help="Alias for --mode")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--topic")
    inputs.add_argument("--topics-file", type=Path, help="One topic per line")
    inputs.add_argument("--discover-topics", type=int, metavar="N", help="Rank N consumer topics from the last 30 days")
    inputs.add_argument("--audit-csv", type=Path, metavar="CSV", help="Audit a YouTube Studio Table data CSV")
    inputs.add_argument("--generate-thumbnails-from-csv", type=Path, metavar="CSV",
                        help="Generate thumbnails and update the CSV without rendering videos")
    inputs.add_argument("--compile-from-csv", type=Path, metavar="CSV",
                        help="Compile chaptered landscape video from finished exports (use --mode long)")
    inputs.add_argument("--opening-review-from-csv", type=Path, metavar="CSV",
                        help="Build local A/B opening previews for finished Week 1 Shorts")
    inputs.add_argument("--upgrade-week-one-openings", type=Path, metavar="CSV",
                        help="Apply Phase 13 photo openers and the revised slots to Week 1 videos 2–7")
    parser.add_argument("--batch", type=int, help="Limit the number of topics (defaults to Week 1 without a topic)")
    parser.add_argument("--start-day", type=int, help="First numbered upload slot in the launch calendar")
    parser.add_argument("--count", type=int, help="Number of Week 1 Shorts to compile")
    parser.add_argument("--mock", action="store_true", help="Use deterministic offline script and audio")
    parser.add_argument("--force", action="store_true", help="Render a fresh version of an already verified topic")
    parser.add_argument("--keep-intermediates", action="store_true", help="Keep scene clips and assembly inputs")
    parser.add_argument("--voice", choices=VOICES)
    args = parser.parse_args()
    if args.format:
        args.mode = "shorts" if args.format == "short" else "long"
    if args.discover_topics is not None or args.audit_csv:
        if args.discover_topics is not None and args.discover_topics < 1:
            parser.error("--discover-topics requires a positive count")
        if any((args.batch is not None, args.start_day is not None, args.count is not None, args.mock,
                args.force, args.keep_intermediates, args.voice, args.format, args.mode != "shorts")):
            parser.error("Topic discovery and CSV auditing run separately from video renders")
        return args
    if args.upgrade_week_one_openings:
        if args.mode != "shorts" or any((args.batch, args.start_day, args.count, args.force, args.keep_intermediates)):
            parser.error("--upgrade-week-one-openings runs independently on finished Shorts")
        return args
    if args.count is not None and (not args.compile_from_csv or not 3 <= args.count <= 7):
        parser.error("--count requires --compile-from-csv and a value from 3 to 7")
    if args.start_day is not None and (args.start_day < 1 or args.opening_review_from_csv
                                       or args.compile_from_csv or args.generate_thumbnails_from_csv):
        parser.error("--start-day must be positive and is only used for renders")
    if args.opening_review_from_csv:
        if args.mode != "shorts" or args.batch is not None or args.mock or args.force or args.keep_intermediates:
            parser.error("--opening-review-from-csv runs independently on finished Shorts")
        return args
    if args.compile_from_csv:
        if args.mode != "long" or args.batch is not None or args.mock or args.force or args.keep_intermediates:
            parser.error("--compile-from-csv requires --mode long and runs independently of video renders")
        return args
    if args.generate_thumbnails_from_csv:
        if args.batch is not None or args.force or args.mock or args.keep_intermediates:
            parser.error("--generate-thumbnails-from-csv runs separately from video renders")
        return args
    if args.batch is not None and args.batch < 1:
        parser.error("--batch must be at least 1")
    if args.topic is not None and (not args.topic.strip() or args.batch not in {None, 1}):
        parser.error("--topic requires one non-empty topic; use --topics-file for multiple topics")
    if args.topic is None and args.topics_file is None and args.batch is None:
        parser.error("provide --topic, --topics-file, or --batch")
    if args.topic:
        args.topics = [args.topic.strip()]
    else:
        try:
            topics = read_topics(args.topics_file or WEEK_ONE)
        except OSError as exc:
            parser.error(str(exc))
        args.topics = topics[:args.batch]
        if not args.topics or (args.batch is not None and args.batch > len(topics)):
            parser.error("the topics file does not contain enough unique topics")
    return args


def main() -> None:
    args = parse_args()
    if args.discover_topics is not None:
        path = Path("topics_trending.txt")
        try:
            trends, warnings = write_trending_topics(args.discover_topics, path)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"Topic discovery failed: {exc}") from None
        for i, trend in enumerate(trends, 1):
            print(f"{i}. {trend.topic} ({trend.source}, {trend.published:%Y-%m-%d})")
            print(f"   {trend.url}")
        for warning in warnings:
            print(warning)
        print(f"Saved {len(trends)} topics to {path}")
        return
    if args.audit_csv:
        try:
            print(format_report(audit_csv(args.audit_csv)))
        except (OSError, ValueError, csv.Error) as exc:
            raise SystemExit(f"CSV audit failed: {exc}") from None
        return
    if args.upgrade_week_one_openings:
        try:
            count = upgrade_week_one_openings(args.upgrade_week_one_openings, mock=args.mock)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            raise SystemExit(f"Week 1 opening upgrade failed: {exc}") from None
        print(f"Verified {count} Week 1 photo opening exports")
        return
    if args.opening_review_from_csv:
        try:
            count = review_from_csv(args.opening_review_from_csv)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            raise SystemExit(f"Opening review failed: {exc}") from None
        print(f"Prepared {count} local A/B opening pairs")
        return
    if args.compile_from_csv:
        try:
            video = compile_from_csv(args.compile_from_csv, count=args.count)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            raise SystemExit(f"Compilation failed: {exc}") from None
        print(f"Verified chaptered landscape export: {video}")
        return
    if args.generate_thumbnails_from_csv:
        try:
            count = generate_from_csv(args.generate_thumbnails_from_csv)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"Thumbnail generation failed: {exc}") from None
        print(f"Generated {count} thumbnails and updated {args.generate_thumbnails_from_csv}")
        return
    root = Path("output")
    root.mkdir(exist_ok=True)
    mock = mock_requested(args.mock)
    completed = [row for row in read_completed(root) if row["mode"] == args.mode
                 and (row["status"] == "offline_draft") == mock
                 and (args.mode != "shorts" or row["verification"].get("micro_story"))
                 and (args.mode != "long" or row.get("chapters")
                      and row["verification"].get("video_seconds", 0) >= DOCUMENTARY_MIN_SECONDS
                      and DOCUMENTARY_MIN_SCENES <= row["verification"].get("scene_count", 0) <= DOCUMENTARY_MAX_SCENES)]
    by_topic = {topic_key(row["topic"]): row for row in completed}
    candidates = [(index, by_topic[topic_key(topic)]) for index, topic in enumerate(args.topics, 1)
                  if topic_key(topic) in by_topic]
    start = next_upload_date()
    if candidates:
        index, prior = candidates[0]
        start = datetime.fromisoformat(prior["scheduled_at_ist"]).date() - timedelta(days=index - 1)
    failures = []
    queue = queued_days()
    write_upload_sheet(root)
    for day, topic in enumerate(args.topics, args.start_day or 1):
        consumer_day = consumer_position(topic) if args.mode == "shorts" else None
        if consumer_day is not None:
            day = consumer_day
        prior = by_topic.get(topic_key(topic))
        if prior and not args.force:
            print(f"[Day {day}] Skipping verified render: {topic}", flush=True)
            continue
        try:
            topic_start = start
            if args.start_day is not None:
                topic_start = LAUNCH_START
            elif story := get_story(topic):
                day = STORIES.index(story) + 1
                topic_start = LAUNCH_START
            elif topic_key(topic) in queue:
                day = queue[topic_key(topic)]
                topic_start = LAUNCH_START
            elif prior and consumer_day is None:
                day = prior["day"]
                topic_start = datetime.fromisoformat(prior["scheduled_at_ist"]).date() - timedelta(days=day - 1)
            item = build(topic, args.mode, mock, root, day, topic_start, args.voice,
                         keep_intermediates=args.keep_intermediates)
            write_upload_sheet(root)
            if item["script_source"] == "fallback":
                failures.append(topic)
        except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
            print(f"[Day {day}] Render failed: {exc}", flush=True)
            failures.append(topic)
    if failures:
        raise SystemExit("Live or verified output incomplete for: " + "; ".join(failures))


if __name__ == "__main__":
    main()
