"""Matched local opening variants for the Week 1 uploads."""
from __future__ import annotations

import json
import csv
import subprocess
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


def _audio_digest(video: Path) -> bytes:
    return subprocess.check_output([ffmpeg_path(), "-v", "error", "-i", str(video), "-map", "0:a:0",
                                    "-c:a", "copy", "-f", "hash", "-hash", "sha256", "-"])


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
        with atomic_mp4(alternate) as stage:
            graph = ("[1:v]ass=captions.ass[opening];"
                     f"[0:v][opening]overlay=eof_action=pass:repeatlast=0:enable='lt(t,{OPENING_SECONDS:.3f})'[edit]")
            subprocess.run([ffmpeg_path(),"-y","-v","error","-threads","2","-i",str(video),"-i",str(opener),
                            "-filter_complex_threads","1","-filter_complex",graph,"-map","[edit]","-map","0:a:0",
                            "-c:v","libx264","-threads","3","-preset","veryfast","-crf","18","-pix_fmt","yuv420p",
                            "-profile:v","high","-level:v","4.2","-r",str(FPS),"-c:a","copy","-movflags","+faststart",
                            str(stage.resolve())],cwd=folder,check=True)
            original, changed = probe_media(video)["streams"][0], probe_media(stage)["streams"][0]
            for key in ("width","height","avg_frame_rate","nb_frames","codec_name"):
                if original[key] != changed[key]:
                    raise RuntimeError(f"Opening variants differ in {key}")
            if _audio_digest(video) != _audio_digest(stage):
                raise RuntimeError("The alternate opening changed the reference audio")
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
