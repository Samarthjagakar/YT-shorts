"""Matched local opening variants for the Week 1 uploads."""
from __future__ import annotations

import json
import csv
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .runtime import FPS, atomic_mp4, ffmpeg_path, probe_media
from .scriptwriter import VideoScript
from .story_edits import editorial_lead
from .thumbnails import resolve_video_path
from .visuals import plan_render, render_scene
from .voiceover import WordTiming

OPENING_FRAMES = 72
OPENING_SECONDS = OPENING_FRAMES / FPS
OPENING_FIELDS = ("opening_a_frame", "opening_b_frame", "opening_b_file", "opening_test_seconds")


def _audio_digest(video: Path) -> bytes:
    return subprocess.check_output([ffmpeg_path(), "-v", "error", "-i", str(video), "-map", "0:a:0",
                                    "-c:a", "copy", "-f", "hash", "-hash", "sha256", "-"])


def _export_opening(video: Path, opener: Path, destination: Path, seconds: float) -> None:
    graph = ("[1:v]ass=captions.ass[opening];"
             f"[0:v][opening]overlay=eof_action=pass:repeatlast=0:enable='lt(t,{seconds:.8f})'[edit]")
    with atomic_mp4(destination) as stage:
        subprocess.run([ffmpeg_path(), "-y", "-v", "error", "-threads", "2", "-i", str(video),
                        "-threads", "2", "-i", str(opener), "-filter_complex_threads", "1",
                        "-filter_complex", graph, "-map", "[edit]", "-map", "0:a:0",
                        "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.2", "-r", str(FPS),
                        "-c:a", "copy", "-movflags", "+faststart", str(stage.resolve())],
                       cwd=destination.parent, check=True)
        original, changed = probe_media(video)["streams"], probe_media(stage)["streams"]
        v, a = changed
        if (v["width"], v["height"], v["avg_frame_rate"], v["codec_name"], v["pix_fmt"],
                a["codec_name"], a["sample_rate"]) != (1080, 1920, "60/1", "h264", "yuv420p", "aac", "48000"):
            raise RuntimeError(f"Opening export failed its format check for {destination.name}")
        for before, after in zip(original, changed, strict=True):
            if any(before[key] != after[key] for key in ("start_time", "duration", "nb_frames")):
                raise RuntimeError(f"Opening export changed {before['codec_type']} timing")
        if _audio_digest(video) != _audio_digest(stage):
            raise RuntimeError(f"Opening export changed the reference audio for {destination.name}")


def create_opening_review(video: Path, root: Path) -> dict[str, str | float]:
    """Change the graphic in the first 1.20 seconds and keep the same audio and captions."""
    video = video.resolve()
    folder = video.parent
    script = VideoScript.from_dict(json.loads((folder/"script.json").read_text(encoding="utf-8")))
    words = [WordTiming(**word) for word in json.loads(
        (folder/"word_timestamps.json").read_text(encoding="utf-8"))["words"]]
    brands, shots, _ = plan_render(script, words=words)
    first = shots[0]
    if not first.look.lead:
        raise ValueError(f"No alternate opening is planned for {script.topic}")
    alternate = folder/"opening_b.mp4"
    with TemporaryDirectory(prefix="opener-",dir=folder) as temporary:
        opener = Path(temporary)/"intro.mp4"
        render_scene(script.scenes[0],opener,brands=brands,beat=first.beat,
                     look=replace(first.look,kind="launch_alt",hits=()),frame_limit=OPENING_FRAMES)
        _export_opening(video, opener, alternate, OPENING_SECONDS)
    frames = [folder/"opening_a.png",folder/"opening_b.png"]
    for source, destination in zip((video,alternate),frames,strict=True):
        subprocess.run([ffmpeg_path(),"-y","-v","error","-i",str(source),"-frames:v","1",str(destination)],check=True)
    output = root.resolve()
    return {
        "opening_b_file": alternate.relative_to(output).as_posix(),
        "opening_a_frame": frames[0].relative_to(output).as_posix(),
        "opening_b_frame": frames[1].relative_to(output).as_posix(),
        "opening_test_seconds": OPENING_SECONDS,
    }


def review_from_csv(sheet: Path) -> int:
    from .metadata import write_metadata, write_upload_sheet

    root = sheet.resolve().parent
    count = 0
    with sheet.open(encoding="utf-8-sig",newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if row.get("mode") != "shorts" or not editorial_lead(row.get("topic","")):
            continue
        video = resolve_video_path(root,Path(row["video_file"]))
        companion = video.with_name("metadata.json")
        if not video.is_relative_to(root) or not companion.is_file():
            raise ValueError(f"Missing rendered review folder for {row['topic']}")
        item = json.loads(companion.read_text(encoding="utf-8"))
        item.update(create_opening_review(video,root))
        write_metadata(item,companion)
        count += 1
        print(f"Verified A/B opening for {row['topic']}",flush=True)
    if sheet.name == "upload_sheet.csv":
        write_upload_sheet(root)
    return count


def _photo_opening(video: Path, root: Path, item: dict) -> None:
    from datetime import datetime

    from .assembler import measure_loudness
    from .metadata import IST, photo_credit_text, week_one_slot, write_metadata
    from .runtime import scene_frames

    folder = video.parent
    script = VideoScript.from_dict(json.loads((folder / "script.json").read_text(encoding="utf-8")))
    timing = json.loads((folder / "word_timestamps.json").read_text(encoding="utf-8"))
    words = [WordTiming(**word) for word in timing["words"]]
    brands, shots, photo_plan = plan_render(script, words=words)
    first = shots[0]
    if first.look.kind != "kinetic_hook":
        raise RuntimeError(f"No attributed full-bleed photo cached for {script.topic}")
    old_plan = json.loads((folder / "visual_plan.json").read_text(encoding="utf-8"))
    old_plan["scenes"][0] = first.look.kind
    old_plan["scene_photos"][0] = photo_plan["scene_photos"][0]
    photo = next(credit for credit in photo_plan["photo_credits"]
                 if credit.get("hook_file") == old_plan["scene_photos"][0][0])
    credits = item["photo_credits"]
    new_credits = list({credit["url"]: credit for credit in (*credits, photo)}.values())
    old_plan["photo_credits"] = new_credits
    frames = scene_frames(script.scenes[0].duration_seconds)
    out = root / f"{datetime.now(IST):%Y%m%d_%H%M%S_%f}_photo-opening_{item['day']:02d}"
    out.mkdir(parents=True)
    for name in ("script.json", "word_timestamps.json", "captions.ass", "thumbnail.png"):
        shutil.copyfile(folder / name, out / name)
    updated = out / video.name
    with TemporaryDirectory(prefix="opener-", dir=out) as temporary:
        opener = Path(temporary) / "intro.mp4"
        render_scene(script.scenes[0], opener, brands=brands, beat=first.beat, look=first.look)
        _export_opening(video, opener, updated, frames / FPS)
    lufs, peak = measure_loudness(updated)
    if abs(lufs + 14) > .5 or peak > -1.5:
        raise RuntimeError(f"Opening export audio outside target for {video.name}")
    item = {key: value for key, value in item.items() if key not in OPENING_FIELDS}
    if new_credits != credits:
        original_credits = photo_credit_text(credits)
        if original_credits not in item["description"]:
            raise RuntimeError(f"Expected original photo credits in {script.topic}")
        item["description"] = item["description"].replace(original_credits, photo_credit_text(new_credits), 1)
    (out / "visual_plan.json").write_text(json.dumps(old_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    item.update(video_file=updated.relative_to(root).as_posix(),
                thumbnail_path=(out / "thumbnail.png").relative_to(root).as_posix(),
                metadata_file=(out / "metadata.json").relative_to(root).as_posix(),
                scheduled_at_ist=week_one_slot(item["day"]).isoformat(),
                photo_credits=new_credits, photo_opening={"frames": frames, "headline": first.look.hook_text},
                verification=dict(item["verification"], integrated_lufs=lufs, true_peak_dbtp=peak))
    write_metadata(item, out / "metadata.json")
    print(f"[Video {item['day']}] Verified {frames} opening frames, {lufs:.2f} LUFS: {updated}", flush=True)


def upgrade_week_one_openings(sheet: Path, *, mock: bool = False) -> int:
    """Upgrade the selected Week 1 drafts using their original audio and edit timeline."""
    from .launch_pack import STORIES
    from .media_fetcher import fetch_photos
    from .metadata import write_upload_sheet

    root = sheet.resolve().parent
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        rows = {row["topic"]: row for row in csv.DictReader(stream) if row["mode"] == "shorts"}
    jobs = []
    for day, story in enumerate(STORIES[1:2] if mock else STORIES[1:], 2):
        row = rows.get(story.topic)
        if row is None or row["day"] != str(day):
            raise ValueError(f"Missing Week 1 video {day} in {sheet}")
        video = resolve_video_path(root, Path(row["video_file"]))
        item = json.loads((root / row["metadata_file"]).read_text(encoding="utf-8"))
        if not mock and item.get("photo_opening"):
            continue
        jobs.append((video, story, item))
    if mock:
        root = root / "verification" / "week-one-photo"
    elif jobs:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda job: fetch_photos(job[1].topic, network=True), jobs))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda job: _photo_opening(job[0], root, job[2]), jobs))
    if not mock:
        write_upload_sheet(root)
    return len(jobs)
