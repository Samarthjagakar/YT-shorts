"""Create a verified landscape anthology and YouTube chapters from a review CSV."""
from __future__ import annotations

import csv
import json
import math
import subprocess
from datetime import datetime
from pathlib import Path

from .metadata import IST, editorial_fields, photo_credit_text, write_metadata
from .runtime import FPS, atomic_mp4, ffmpeg_path, probe_media
from .thumbnails import generate_thumbnail, resolve_video_path


def _time(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def _fftext(text: str) -> str:
    return "".join("\\"+char if char in "\\=;#" else char for char in text)


def compile_from_csv(sheet: Path, output_root: Path | None = None) -> Path:
    root = output_root or sheet.parent
    credits, sources = {}, {}
    sheet_root = sheet.parent.resolve()
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"video_file", "topic"} <= set(reader.fieldnames or []):
            raise ValueError("Compilation CSV requires video_file and topic columns")
        entries = []
        for row in reader:
            path = resolve_video_path(sheet_root, Path(row["video_file"]))
            entries.append((path," ".join((row["topic"] or "").split())))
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
    chapters, media_chapters, sections, inputs = [], [";FFMETADATA1"], [], []
    elapsed = 0
    for i, ((path, title), duration) in enumerate(zip(entries,durations,strict=True)):
        title = title or path.stem
        chapters.append(f"{_time(math.floor(elapsed+1e-7))} {title}")
        media_chapters.extend(("[CHAPTER]","TIMEBASE=1/1000", f"START={round(elapsed*1000)}",
                               f"END={round((elapsed+duration)*1000)}",f"title={_fftext(title)}"))
        inputs.extend(("-threads","2","-i",str(path)))
        sections.append(f"[{i}:v]fps={FPS},scale=1920:1080:force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:0x0B0F19,"
                        f"setsar=1,trim=duration={duration:.8f},setpts=PTS-STARTPTS[v{i}]")
        sections.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,"
                        f"atrim=duration={duration:.8f},asetpts=PTS-STARTPTS[a{i}]")
        elapsed += duration
    marker.write_text("\n".join(media_chapters)+"\n",encoding="utf-8")
    parts = "".join(f"[v{i}][a{i}]" for i in range(len(entries)))
    graph = ";".join([*sections, f"{parts}concat=n={len(entries)}:v=1:a=1[v][a]"])
    with atomic_mp4(video) as stage:
        subprocess.run([ffmpeg_path(),"-y","-v","error",*inputs,"-f","ffmetadata","-i",str(marker),
                        "-filter_complex_threads","2","-filter_complex",graph,"-map","[v]","-map","[a]",
                        "-map_chapters",str(len(entries)),"-c:v","libx264","-preset","veryfast","-threads","6",
                        "-profile:v","high","-level:v","4.2","-pix_fmt","yuv420p","-crf","18","-r",str(FPS),
                        "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart",str(stage)],check=True)
        media = probe_media(stage)
        tracks = {track["codec_type"]:track for track in media["streams"]}
        v,a = tracks.get("video",{}),tracks.get("audio",{})
        if ((v.get("width"),v.get("height"),v.get("avg_frame_rate"),v.get("codec_name"),a.get("codec_name"))
                != (1920,1080,"60/1","h264","aac") or abs(float(v["duration"])-elapsed) > .05):
            raise RuntimeError("Compilation failed landscape video verification")
    marker.unlink()
    (folder/"chapters.txt").write_text("\n".join(chapters)+"\n",encoding="utf-8")
    title = f"{len(entries)} Stories Behind the Numbers"
    tags = ["MetricFlow","business analysis","data visualization","tech business"]
    description = "\n".join(chapters)
    if sources:
        description += "\n\nSources\n" + "\n".join(sources)
    description += photo_credit_text(list(credits.values()))
    thumbnail = generate_thumbnail(video,"long",title,art=(str(len(entries)),"Stories Behind The Numbers","METRICFLOW COMPILATION","#F59E0B"))
    write_metadata({"title":title,"topic":title,"mode":"long", **editorial_fields(title,title),"chapters":chapters,
                    "description":description,"tags":tags,"video_file":video.name,
                    "photo_credits":list(credits.values()),"source_urls":list(sources),
                    "thumbnail_path":thumbnail.name,"verification":{"width":1920,"height":1080,"fps":FPS,
                    "video_seconds":float(v["duration"]),"chapters":len(chapters)}},folder/"metadata.json")
    return video
