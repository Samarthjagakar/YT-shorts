"""Render MetricFlow cover art from a completed video or a draft script."""
from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin

from .consumer_pack import LOUIS_VUITTON_TOPIC, STORIES as CONSUMER_STORIES, consumer_topic
from .documentary import ROLEX_TOPIC
from .launch_pack import get_story
from .logos import logo_path
from .media_fetcher import scene_photo_path
from .runtime import ffmpeg_path
from .scriptwriter import VideoScript
from .typography import bold_font, paint_text

SIZES = {"shorts": (1080, 1920), "long": (1280, 720)}
BACKGROUND = "#0B0F19"
EMERALD, GOLD = "#10B981", "#F59E0B"
THUMBNAIL = "thumbnail.png"
THUMBNAIL_COLUMN = "thumbnail_path"
LAUNCH_COPY = {
    "Apple": ("$714", "The iPhone Money Gap", "RETAIL MINUS ESTIMATED BUILD", GOLD),
    "Nvidia": ("$263K", "The Phone You Skipped", "HYPOTHETICAL $1,000 · JAN 2016–JAN 2026", EMERALD),
    "Amazon": ("$796K", "While You Were Watching", "35-SECOND SALES ESTIMATE", GOLD),
    "Starbucks": ("$46", "Where Coffee Money Goes", "STORE OPS PER $100 OF REVENUE", EMERALD),
    "Costco": ("$1.50", "The Hot Dog Hook", "U.S. FOOD COURT COMBO", GOLD),
    "Ferrari": ("51×", "The Profit Per Car", "ESTIMATED OPERATING PROFIT PER VEHICLE", GOLD),
    "OpenAI": ("2 MO.", "ChatGPT's Sprint To Scale", "ESTIMATED TIME TO 100M MONTHLY USERS", EMERALD),
}


@lru_cache(maxsize=128)
def _heavy_font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("C:/Windows/Fonts/ariblk.ttf", "Arial Black.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return bold_font(size)


def _compact_money(value: float) -> str:
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1000, "K")):
        if value >= size:
            return f"${value / size:.3g}{suffix}"
    return f"${value:,.2f}".rstrip("0").rstrip(".")


def _copy(topic: str, script: VideoScript | None) -> tuple[str, str, str, str]:
    story = get_story(topic)
    if story:
        return LAUNCH_COPY[story.brands[0]]
    if script:
        for scene in script.scenes:
            chart = scene.chart_data
            note = chart.get("source_note") or "ILLUSTRATIVE DATA"
            if scene.visual_type == "live_counter":
                return _compact_money(chart["rate"]), "Watch The Money Clock", f"PER SECOND · {note}", GOLD
            if scene.visual_type == "wealth_race":
                last = math.floor((len(chart["years"]) - 1) * chart.get("reveal_until", 1))
                return _compact_money(chart["series"][0][last]), "The Investment That Changed", note, EMERALD
            if scene.visual_type == "cost_breakdown":
                return _compact_money(sum(chart["values"])), "Where The Money Goes", note, GOLD
            if scene.visual_type in {"scale_shock", "bar_race", "bar_chart_race"}:
                high, low = max(chart["values"]), min(chart["values"])
                if low and high / low >= 1.1:
                    return f"{high / low:.3g}×", "How Big's The Gap?", f"{chart['title']} · {note}", EMERALD
        return str(len(script.scenes)), "Follow The Money Trail", "SCENES IN THIS BREAKDOWN", EMERALD
    return "▶", "Follow The Money Trail", topic, GOLD


def _logos(video: Path, topic: str, brands: tuple[str, ...]) -> list[tuple[str, Image.Image]]:
    story = get_story(topic)
    if brands or story:
        names = {re.sub(r"[^a-z0-9]", "", name.casefold()): name for name in (brands or story.brands)}
    else:
        try:
            plan = json.loads(video.with_name("visual_plan.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            plan = {}
        names = {slug: slug for slug in plan.get("logos", {})}
    marks = []
    for slug, name in names.items():
        if path := logo_path(slug):
            with Image.open(path) as source:
                marks.append((name, source.convert("RGBA")))
            if len(marks) == 3:
                break
    return marks


def _background(size: tuple[int, int], accent: str) -> Image.Image:
    w, h = size
    small = (max(1, w // 9), max(1, h // 9))
    sw, sh = small
    image = Image.new("RGB", small, BACKGROUND)
    tint = tuple(bytes.fromhex(accent[1:]))
    pixels = image.load()
    for y in range(sh):
        for x in range(sw):
            glow = math.exp(-((x / sw - .36) ** 2 / .10 + (y / sh - .39) ** 2 / .17))
            cool = math.exp(-((x / sw - .82) ** 2 / .16 + (y / sh - .76) ** 2 / .11))
            pixels[x, y] = tuple(round(base + factor * cool + color * .17 * glow)
                                 for base, factor, color in zip((11, 15, 25), (5, 12, 23), tint, strict=True))
    image = image.resize(size, Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(image)
    spacing = 72 if h > w else 54
    for x in range(0, w, spacing):
        draw.line((x, 0, x, h), fill="#233043")
    for y in range(0, h, spacing):
        draw.line((0, y, w, y), fill="#233043")
        for x in range(0, w, spacing):
            draw.ellipse((x-2, y-2, x+2, y+2), fill="#40516A")
    return image


def _medallion(image: Image.Image, x: int, y: int, radius: int, logo: Image.Image, accent: str) -> None:
    draw = ImageDraw.Draw(image)
    for spread, color in ((18, "#233245"), (10, "#354B59"), (3, accent)):
        r = radius + spread
        draw.ellipse((x-r, y-r, x+r, y+r), fill=color)
    logo.thumbnail((round(radius * 1.5), round(radius * 1.5)), Image.Resampling.LANCZOS)
    white = sum(1 for r, g, b, a in logo.resize((16, 16)).getdata() if a > 155 and min(r, g, b) > 220)
    visible = sum(1 for *_, a in logo.resize((16, 16)).getdata() if a > 155)
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill="#25334A" if white * 2 > visible else "#F3F6FA")
    image.paste(logo, (x-logo.width//2, y-logo.height//2), logo)


def generate_thumbnail(video: Path, mode: str, topic: str, script: VideoScript | None = None, *,
                       art: tuple[str, str, str, str] | None = None, brands: tuple[str, ...] = ()) -> Path:
    if mode not in SIZES:
        raise ValueError(f"Unknown video mode: {mode!r}")
    if script is None and video.with_name("script.json").is_file():
        script = VideoScript.from_dict(json.loads(video.with_name("script.json").read_text(encoding="utf-8")))
    if (art is None and mode == "shorts" and script
            and (script.is_retention_short or script.scenes[0].visual_type == "consumer_price")):
        return _frame_zero_thumbnail(video)
    if art is None and mode == "long" and script and script.chapters:
        return _documentary_thumbnail(video, script)
    stat, headline, qualifier, accent = art or _copy(topic, script)
    w, h = SIZES[mode]
    portrait = h > w
    image = _background((w, h), accent)
    draw = ImageDraw.Draw(image)
    left, right = (95, 894) if portrait else (73, 1207)
    text_right = right if portrait else 780
    paint_text(draw, (left, round(h*.08), text_right, round(h*.119)), "METRICFLOW", 49 if portrait else 34, "#CBD9E9")
    draw.rounded_rectangle((left, round(h*.128), left+98, round(h*.134)), radius=4, fill=accent)
    marks = _logos(video, topic, brands)
    if portrait:
        radius, step = (105, 260) if len(marks) <= 2 else (87, 236)
        middle = (left+right)//2
        for i, (_, logo) in enumerate(marks):
            center = middle + round((i - (len(marks)-1)/2) * step)
            _medallion(image, center, round(h*.249), radius, logo, accent)
    else:
        for i, (_, logo) in enumerate(marks):
            center = 971 if len(marks) <= 2 or i == 2 else 875 + 205*i
            height = 350 + round((i - (len(marks)-1)/2)*183) if len(marks) <= 2 else (260 if i < 2 else 461)
            _medallion(image, center, height, 95 if len(marks) <= 2 else 76, logo, accent)
    badge_top, badge_bottom = (670, 1010) if portrait else (154, 369)
    draw.rounded_rectangle((left+6, badge_top+12, text_right+6, badge_bottom+12), radius=42, fill="#070A10")
    draw.rounded_rectangle((left, badge_top, text_right, badge_bottom), radius=42, fill="#101B28", outline=accent, width=5)
    paint_text(draw, (left+28, badge_top+24, text_right-28, badge_bottom-23),
               stat, 265 if portrait else 183, accent, lines=1, center=True, font_at=_heavy_font)
    paint_text(draw, (left, badge_bottom+22, text_right, badge_bottom+(78 if portrait else 62)),
               qualifier.upper(), 34 if portrait else 25, "#C9D7E6", center=True)
    bottom = 1420 if portrait else 637
    paint_text(draw, (left, badge_bottom+102, text_right, bottom), headline.upper(),
               138 if portrait else 94, "#F5F8FC", center=portrait, font_at=_heavy_font)
    return _save_thumbnail(video, image, headline, stat, qualifier, ", ".join(name for name, _ in marks))


def _documentary_thumbnail(video: Path, script: VideoScript) -> Path:
    size = SIZES["long"]
    accent = "#FFD672"
    rolex = script.topic.casefold().startswith(ROLEX_TOPIC.casefold())
    subject = (CONSUMER_STORIES[LOUIS_VUITTON_TOPIC].title
               if consumer_topic(script.topic) == LOUIS_VUITTON_TOPIC else script.topic)
    headline = "THE ROLEX PARADOX" if rolex else subject.upper()
    qualifier = "SELLING FEWER WATCHES" if rolex else ""
    image = _background(size, accent)
    plan_path = video.with_name("visual_plan.json")
    if plan_path.is_file():
        credits = json.loads(plan_path.read_text(encoding="utf-8")).get("photo_credits", [])
        photo = next((scene_photo_path(item["file"]) for item in sorted(
            credits, key=lambda item: (item["scene_index"] != 1, item["scene_index"]))
                      if scene_photo_path(item["file"]).is_file()), None)
        if photo:
            with Image.open(photo) as source:
                image.paste(ImageOps.fit(source.convert("RGB"), (744, size[1]), Image.Resampling.LANCZOS), (536, 0))
            fade = Image.new("RGBA", (240, size[1]))
            draw = ImageDraw.Draw(fade)
            for x in range(fade.width):
                draw.line((x, 0, x, size[1]), fill=(8, 14, 24, round(255 * (1 - x / (fade.width - 1)) ** 1.5)))
            image.paste(fade, (536, 0), fade.getchannel("A"))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((72, 157, 191, 169), radius=5, fill=accent)
    paint_text(draw, (72, 197, 682, 517), headline, 128, "#F6F8FF", lines=2, font_at=_heavy_font)
    if qualifier:
        paint_text(draw, (76, 547, 648, 598), qualifier, 37, accent, lines=1)
    return _save_thumbnail(video, image, headline, "", qualifier, "")


def _save_thumbnail(video: Path, image: Image.Image, headline: str, stat: str, qualifier: str, logos: str) -> Path:
    path = video.with_name(THUMBNAIL)
    temp = path.with_name(f".{uuid4().hex}.thumbnail.png")
    info = PngImagePlugin.PngInfo()
    for key, value in (("Headline", headline), ("Stat", stat), ("Context", qualifier),
                       ("Logos", logos)):
        info.add_itxt(key, value)
    try:
        image.save(temp, format="PNG", pnginfo=info)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def _frame_zero_thumbnail(video: Path) -> Path:
    path = video.with_name(THUMBNAIL)
    temp = path.with_name(f".{uuid4().hex}.thumbnail.png")
    try:
        subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-i", str(video),
                        "-frames:v", "1", "-threads", "1", "-update", "1", str(temp)], check=True)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def resolve_video_path(root: Path, entry: Path) -> Path:
    """Resolve a run-local export or its copy in the adjacent final-video folder."""
    root = root.resolve()
    video = (root / entry).resolve()
    archive = root.with_name("output final") if root.name == "output" else None
    if video.suffix.lower() != ".mp4" or not (
        video.is_relative_to(root) or archive is not None and video.parent == archive
    ):
        raise ValueError("video_file must point inside the CSV directory or the adjacent output final directory")
    if not video.is_file() and archive is not None and video.is_relative_to(root):
        archived = (archive / video.name).resolve()
        if archived.parent == archive and archived.is_file():
            return archived
    return video


def generate_from_csv(sheet: Path) -> int:
    """Backfill the sheet in place without touching any of its MP4 files."""
    root = sheet.resolve().parent
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = list(reader.fieldnames or [])
        if not {"video_file", "mode", "topic"} <= set(fields):
            raise ValueError("CSV must include video_file, mode, and topic")
        rows = list(reader)
    if THUMBNAIL_COLUMN not in fields:
        fields.append(THUMBNAIL_COLUMN)
    failures, count = [], 0
    for number, row in enumerate(rows, 2):
        try:
            entry = Path(row.get("video_file") or "")
            video = resolve_video_path(root, entry)
            if not video.is_file():
                raise ValueError(f"MP4 not found: {entry}")
            run_video = (root / entry).resolve()
            if row.get("metadata_file"):
                run_video = (root / row["metadata_file"]).resolve().with_name(video.name)
            if not run_video.is_relative_to(root) or not run_video.parent.is_dir():
                raise ValueError("The video's run directory must exist inside the CSV directory")
            thumbnail = generate_thumbnail(run_video, row.get("mode") or "", row.get("topic") or "")
            row["video_file"] = Path(os.path.relpath(video, root)).as_posix()
            row[THUMBNAIL_COLUMN] = thumbnail.relative_to(root).as_posix()
            count += 1
        except (OSError, ValueError, TypeError) as exc:
            failures.append(f"line {number}: {exc}")
    if rows and count:
        stage = sheet.with_name(f".{sheet.name}.{uuid4().hex}.tmp")
        try:
            with stage.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            stage.replace(sheet)
        finally:
            stage.unlink(missing_ok=True)
    if failures:
        raise ValueError(f"Generated {count} thumbnails. " + " | ".join(failures))
    return count
