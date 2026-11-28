"""Create a verified landscape anthology and YouTube chapters from a review CSV."""
from __future__ import annotations

import csv
import json
import math
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from .launch_pack import get_story
from .metadata import IST, editorial_fields, photo_credit_text, write_metadata
from .runtime import FPS, atomic_mp4, ffmpeg_path, ffprobe_path, probe_media
from .thumbnails import generate_thumbnail, resolve_video_path
from .typography import paint_text


def _time(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def _fftext(text: str) -> str:
    return "".join("\\"+char if char in "\\=;#" else char for char in text)


def _chapter_card(path: Path, title: str, index: int, count: int) -> None:
    image = Image.new("RGB", (1920, 1080), "#0B0F19")
    draw = ImageDraw.Draw(image)
    for x in range(0, 1920, 80):
        draw.line((x, 0, x, 1080), fill="#172132")
    for y in range(0, 1080, 80):
        draw.line((0, y, 1920, y), fill="#172132")
    draw.rounded_rectangle((144, 142, 1776, 938), 32, fill="#101929", outline="#466179", width=3)
    paint_text(draw, (230, 232, 1690, 314), f"METRICFLOW   /   {index:02d} OF {count:02d}",
               46, "#F59E0B", lines=1)
    paint_text(draw, (242, 345, 1678, 698), title, 104, "#F4F7FF", lines=2)
    draw.rounded_rectangle((440, 807, 1480, 820), 6, fill="#253550")
    draw.rounded_rectangle((440, 807, 440 + round(1040*index/count), 820), 6, fill="#10B981")
    image.save(path)


def compile_from_csv(sheet: Path, output_root: Path | None = None, *, count: int | None = None) -> Path:
    root = output_root or sheet.parent
    credits, sources = {}, {}
    brands = {}
    sheet_root = sheet.parent.resolve()
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"video_file", "topic"} <= set(reader.fieldnames or []):
            raise ValueError("Compilation CSV requires video_file and topic columns")
        rows = list(reader)
        if count is not None:
            rows = sorted((row for row in rows if row.get("mode") == "shorts"
                           and row.get("day", "").isdigit() and 1 <= int(row["day"]) <= 7),
                          key=lambda row: int(row["day"]))[:count]
            if len({row["day"] for row in rows}) != count:
                raise ValueError(f"Compilation needs {count} distinct Week 1 Shorts")
        entries = []
        for row in rows:
            path = resolve_video_path(sheet_root, Path(row["video_file"]))
            entries.append((path, " ".join((row.get("title") or row["topic"] or "").split())))
            if story := get_story(row["topic"]):
                brands.setdefault(story.brands[0], None)
            if row.get("metadata_file"):
                companion = (sheet_root / row["metadata_file"]).resolve()
                if companion.is_relative_to(sheet_root) and companion.name == "metadata.json" and companion.is_file():
                    item = json.loads(companion.read_text(encoding="utf-8"))
                    credits.update({photo["url"]: photo for photo in item.get("photo_credits", [])})
                    sources.update(dict.fromkeys(item.get("source_urls", [])))
    if len(entries) < 3 or len({path for path,_ in entries}) != len(entries):
        raise ValueError("Provide at least three distinct videos for YouTube chapters")
    durations = []
    for path, _ in entries:
        if not path.is_file():
            raise ValueError(f"Missing source video: {path.name}")
        streams = {track["codec_type"]:track for track in probe_media(path)["streams"]}
        duration = float(streams.get("video", {}).get("duration", 0))
        if duration < 10 or "audio" not in streams:
            raise ValueError(f"{path.name} needs audio and at least ten seconds of video")
        durations.append(round(duration*FPS)/FPS)
    folder = root / (datetime.now(IST).strftime("%Y%m%d_%H%M%S_%f")+"_metricflow-compilation")
    folder.mkdir(parents=True, exist_ok=False)
    video = folder / "metricflow-compilation_long.mp4"
    marker = folder / "chapters.ffmeta"
    with TemporaryDirectory(dir=folder) as temp:
        return _encode(folder, video, marker, entries, durations, credits, sources, Path(temp), count, tuple(brands))


def _encode(folder, video, marker, entries, durations, credits, sources, temp, count, brands):
    chapters, media_chapters, sections, inputs = [], [";FFMETADATA1"], [], []
    elapsed = 0
    card_seconds = 2
    for i, ((path, title), duration) in enumerate(zip(entries,durations,strict=True)):
        title = title or path.stem
        chapters.append(f"{_time(math.floor(elapsed+1e-7))} {title}")
        media_chapters.extend(("[CHAPTER]","TIMEBASE=1/1000", f"START={round(elapsed*1000)}",
                               f"END={round((elapsed+duration+card_seconds)*1000)}",f"title={_fftext(title)}"))
        card = temp / f"chapter_{i+1:02d}.png"
        _chapter_card(card, title, i+1, len(entries))
        inputs.extend(("-threads","2","-i",str(path),"-loop","1","-framerate",str(FPS),
                       "-t",str(card_seconds),"-i",str(card)))
        sections.append(f"[{2*i}:v]fps={FPS},scale=1920:1080:force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:0x0B0F19,"
                        f"format=yuv420p,setsar=1,trim=duration={duration:.8f},setpts=PTS-STARTPTS[v{i}]")
        sections.append(f"[{2*i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,"
                        f"atrim=duration={duration:.8f},asetpts=PTS-STARTPTS[a{i}]")
        sections.append(f"[{2*i+1}:v]format=yuv420p,setsar=1,setpts=PTS-STARTPTS[card{i}]")
        sections.append(f"anullsrc=r=48000:cl=stereo:d={card_seconds}[silence{i}]")
        elapsed += duration + card_seconds
    marker.write_text("\n".join(media_chapters)+"\n",encoding="utf-8")
    parts = "".join(f"[card{i}][silence{i}][v{i}][a{i}]" for i in range(len(entries)))
    graph = ";".join([*sections, f"{parts}concat=n={2*len(entries)}:v=1:a=1[v][a]"])
    with atomic_mp4(video) as stage:
        subprocess.run([ffmpeg_path(),"-y","-v","error",*inputs,"-f","ffmetadata","-i",str(marker),
                        "-filter_complex_threads","2","-filter_complex",graph,"-map","[v]","-map","[a]",
                        "-map_chapters",str(2*len(entries)),"-c:v","libx264","-preset","veryfast","-threads","6",
                        "-profile:v","high","-level:v","4.2","-pix_fmt","yuv420p","-crf","18","-r",str(FPS),
                        "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",str(stage)],check=True)
        media = probe_media(stage)
        chapter_probe = subprocess.check_output([ffprobe_path(), "-v", "error", "-show_chapters",
                                                 "-of", "json", str(stage)], text=True, encoding="utf-8")
        embedded = json.loads(chapter_probe)["chapters"]
        tracks = {track["codec_type"]:track for track in media["streams"]}
        v,a = tracks.get("video",{}),tracks.get("audio",{})
        if ((v.get("width"),v.get("height"),v.get("avg_frame_rate"),v.get("codec_name"),a.get("codec_name"))
                != (1920,1080,"60/1","h264","aac") or abs(float(v["duration"])-elapsed) > .05
                or abs(float(a["duration"])-elapsed) > .05):
            raise RuntimeError("Compilation failed landscape video verification")
        if len(embedded) != len(chapters) or float(embedded[0]["start_time"]) != 0:
            raise RuntimeError("Compilation failed chapter verification")
    marker.unlink()
    (folder/"chapters.txt").write_text("\n".join(chapters)+"\n",encoding="utf-8")
    title = ("5 Shocking Business Secrets Visualized in 3 Minutes" if count == 5
             else f"{len(entries)} Stories Behind the Numbers")
    tags = ["MetricFlow","business analysis","data visualization","tech business"]
    description = "\n".join(chapters)
    if sources:
        description += "\n\nSources\n" + "\n".join(sources)
    description += photo_credit_text(list(credits.values()))
    thumbnail = generate_thumbnail(video, "long", title, brands=brands,
                                   art=(str(len(entries)), "Business Secrets Visualized", "METRICFLOW COMPILATION", "#F59E0B"))
    write_metadata({"title":title,"topic":title,"mode":"long", **editorial_fields(title,title),"chapters":chapters,
                    "description":description,"tags":tags,"video_file":video.name,
                    "photo_credits":list(credits.values()),"source_urls":list(sources),
                    "thumbnail_path":thumbnail.name,"verification":{"width":1920,"height":1080,"fps":FPS,
                    "video_seconds":float(v["duration"]),"chapters":len(chapters)}},folder/"metadata.json")
    return video
