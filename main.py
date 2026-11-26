"""CLI entry point for the local faceless video engine."""
from __future__ import annotations

import argparse
import re
import subprocess
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

from src.assembler import BED_LOUDNESS, assemble, measure_loudness
from src.launch_pack import START as LAUNCH_START, STORIES, get_story
from src.metadata import (IST, make_metadata, next_upload_date, read_completed, topic_key,
                          write_metadata, write_upload_sheet)
from src.runtime import FPS, probe_media, scene_frames
from src.scriptwriter import VideoScript, generate_script, mock_requested, save_script
from src.visuals import LONG_SIZE, SHORTS_SIZE, render_script
from src.voiceover import VOICE, VOICES, WordTiming, synthesize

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
        if not (cuts[word.scene_index] / FPS - .001 <= word.start <= word.end
                <= cuts[word.scene_index + 1] / FPS + .001 and word.start >= previous):
            raise RuntimeError(f"Invalid caption timeline at scene {word.scene_index + 1}")
        previous = word.start
    return {"width": size[0], "height": size[1], "fps": FPS, "frames": sum(frame_counts),
            "video_codec": "h264", "audio_codec": "aac", "video_seconds": video_time,
            "audio_seconds": audio_time, "start_delta_seconds": start_delta, "word_boundaries": len(words)}


def _verify_master(path: Path, script: VideoScript, words: list[WordTiming], mode: str) -> dict:
    verification = _verify(path, script, words, mode)
    lufs, peak = measure_loudness(path)
    ambient_lufs, _ = measure_loudness(path.with_name("ambient_bed.wav"), BED_LOUDNESS)
    if abs(lufs + 14) > .5 or peak > -1.5 or abs(ambient_lufs + 28) > .5:
        raise RuntimeError(f"Export loudness out of range: {lufs} LUFS, {peak} dBTP, bed {ambient_lufs} LUFS")
    return dict(verification, integrated_lufs=lufs, true_peak_dbtp=peak, ambient_lufs=ambient_lufs)


def build(topic: str, mode: str, mock: bool, root: Path, day: int, start: date, voice: str = VOICE,
          *, keep_intermediates: bool = False) -> dict:
    stamp = datetime.now(IST).strftime("%Y%m%d_%H%M%S_%f")
    directory = root / f"{stamp}_{_slug(topic)}_{day:02d}"
    directory.mkdir(parents=True, exist_ok=False)
    print(f"[Day {day}] Writing to {directory}", flush=True)
    script = generate_script(topic, mock=mock)
    offline = script.source in {"mock", "fallback"}
    if script.fallback_reason:
        outcome = "Offline draft" if offline else "Using reviewed narration"
        print(f"[Day {day}] {outcome}: {script.fallback_reason}", flush=True)
    narration, timestamps = directory / "narration.mp3", directory / "word_timestamps.json"
    print(f"[Day {day}] Synthesizing narration and word timestamps ({script.source})", flush=True)
    story = get_story(topic)
    speech = synthesize(script, narration, timestamps, mock=offline, voice=voice,
                        minimum_seconds=story.minimum_seconds if story else 0)
    script = speech.fit_script(script)
    words = speech.words
    save_script(script, directory / "script.json")
    print(f"[Day {day}] Rendering {len(script.scenes)} audio-timed scenes at 60 FPS ({speech.voice})", flush=True)
    clips = render_script(script, directory, mode, fetch_logos=not offline)
    final = directory / f"{_slug(topic)}_{mode}.mp4"
    verification = {}

    def verify(candidate: Path) -> None:
        verification.update(_verify_master(candidate, script, words, mode))

    print(f"[Day {day}] Compositing captions and normalizing audio", flush=True)
    assemble(script, clips, narration, words, final, mode, verify_output=verify,
             keep_intermediates=keep_intermediates)
    item = make_metadata(script, final, root, mode, day, start, speech.voice, verification)
    write_metadata(item, directory / "metadata.json")
    print(f"[Day {day}] Verified: {final} ({verification['video_seconds']:.2f}s)", flush=True)
    return item


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render local data-driven YouTube videos")
    parser.add_argument("--mode", choices=("shorts", "long"), default="shorts")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--topic")
    inputs.add_argument("--topics-file", type=Path, help="One topic per line")
    parser.add_argument("--batch", type=int, help="Limit the number of topics (defaults to Week 1 without a topic)")
    parser.add_argument("--mock", action="store_true", help="Use deterministic offline script and audio")
    parser.add_argument("--force", action="store_true", help="Render a fresh version of an already verified topic")
    parser.add_argument("--keep-intermediates", action="store_true", help="Keep scene clips and assembly inputs")
    parser.add_argument("--voice", choices=VOICES, default=VOICE)
    args = parser.parse_args()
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
            lines = (args.topics_file or WEEK_ONE).read_text(encoding="utf-8-sig").splitlines()
        except OSError as exc:
            parser.error(str(exc))
        topics: dict[str, str] = {}
        for line in lines:
            if line.strip() and not line.lstrip().startswith("#"):
                topics.setdefault(topic_key(line), line.strip())
        args.topics = list(topics.values())[:args.batch]
        if not args.topics or (args.batch is not None and args.batch > len(topics)):
            parser.error("the topics file does not contain enough unique topics")
    return args


def main() -> None:
    args = parse_args()
    root = Path("output")
    root.mkdir(exist_ok=True)
    mock = mock_requested(args.mock)
    completed = [row for row in read_completed(root) if row["mode"] == args.mode
                 and (row["status"] == "offline_draft") == mock]
    by_topic = {topic_key(row["topic"]): row for row in completed}
    candidates = [(index, by_topic[topic_key(topic)]) for index, topic in enumerate(args.topics, 1)
                  if topic_key(topic) in by_topic]
    start = next_upload_date()
    if candidates:
        index, prior = candidates[0]
        start = datetime.fromisoformat(prior["scheduled_at_ist"]).date() - timedelta(days=index - 1)
    failures = []
    write_upload_sheet(root)
    for day, topic in enumerate(args.topics, 1):
        prior = by_topic.get(topic_key(topic))
        if prior and not args.force:
            print(f"[Day {day}] Skipping verified render: {topic}", flush=True)
            continue
        try:
            topic_start = start
            if story := get_story(topic):
                day = STORIES.index(story) + 1
                topic_start = LAUNCH_START
            elif prior:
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
