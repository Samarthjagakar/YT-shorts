"""Branded motion graphics streamed as full-resolution RGB to local FFmpeg."""
from __future__ import annotations

import json
import base64
import hashlib
import io
import math
import os
import re
import subprocess
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Iterator
from urllib.parse import urlsplit

import numpy as np
import requests
from matplotlib.colors import to_rgb
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from .consumer_pack import OUTRO_SECONDS, STORIES as CONSUMER_STORIES, TOPIC_QUERIES, consumer_topic
from .documentary import ROLEX_PHOTO_SEARCHES
from .logos import logo_path, preload_logos
from .launch_pack import get_story
from .launch_visuals import Canvas, opening as launch_opening, payoff as launch_payoff
from .media_fetcher import audit_scene_photos, fetch_photos, fetch_scene_photos
from .reviewed_shorts import REVIEWED_SHORTS
from .week_two import get_week_two, photo_hook_text
from .runtime import FPS, atomic_mp4, ffmpeg_path, probe_media, scene_frames
from .scriptwriter import (COSTCO_TOPIC, DOCUMENTARY_VISUALS, EXPLAINER_VISUALS, ILLUSTRATION_STYLE, MICRO_STYLE, PRODUCT_PHOTO_STYLE, SHORT_CUTS,
                           SHORT_FOLLOW_BEAT, SHORT_FOLLOW_OFFSET, SHORT_VISUAL, Scene, ShortCut,
                           VideoScript, cloudflare_credentials, consumer_script)
from .story_edits import BUILD_COST, GAP, IPHONE_BEATS, RETAIL_PRICE, REVEALS, reveal_frame
from .typography import fit_text_to_box, paint_text
from .week1 import get_battle
from .voiceover import WordTiming, numeric_word, story_reveal_frames

SHORTS_SIZE = (1080, 1920)
LONG_SIZE = (1920, 1080)
ILLUSTRATION_MODEL = "@cf/black-forest-labs/flux-1-schnell"
ILLUSTRATION_CROP = (1080, 1060)
ILLUSTRATION_CACHE = Path(__file__).resolve().parents[1] / "assets" / "illustrations"
LOCAL_STORYBOARDS = Path(__file__).resolve().parents[1] / "assets" / "storyboards"
WHITE, MUTED, PANEL = "#F4F7FF", "#AFBBD1", "#10192A"
GOLD = "#FFD565"


@dataclass(frozen=True)
class Brand:
    name: str
    color: str
    asset: str


BRANDS = {name.lower().replace(" ", "").replace("+", ""): Brand(name, color, asset)
          for name, color, asset in (
              ("Nvidia", "#76B900", "nvidia"), ("Apple", "#A2AAAD", "apple"),
              ("OpenAI", "#10A37F", "openai"), ("Anthropic", "#D97757", "anthropic"),
              ("Netflix", "#E50914", "netflix"), ("Disney+", "#0063E5", "disney-plus"),
              ("Tesla", "#E82127", "tesla"), ("BYD", "#D91520", "byd"),
              ("Microsoft", "#00A4EF", "microsoft"), ("Google", "#4285F4", "google"),
              ("Amazon", "#FF9900", "amazon"), ("Walmart", "#0071CE", "walmart"),
              ("SpaceX", "#005288", "spacex"), ("Falcon 9", "#005288", "spacex"),
              ("NASA", "#0B3D91", "nasa"), ("SLS", "#0B3D91", "nasa"),
              ("Starbucks", "#30C890", "starbucks"), ("Costco", "#FF5269", "costco"),
              ("Ferrari", "#FF424D", "ferrari"), ("Toyota", "#9BB5FF", "toyota"),
              ("TikTok", "#55F6E6", "tiktok"), ("Instagram", "#FF709A", "instagram"),
              ("McDonalds", "#FFC72C", "mcdonalds"), ("Visa", "#356FFF", "visa"),
              ("Spotify", "#1ED760", "spotify"),
          )}
ALIASES = {"thewaltdisneycompany": "disney", "disneyplus": "disney", "googlecloud": "google",
           "nasasls": "sls", "amazondotcom": "amazon", "amazoncom": "amazon"}


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def clean_entity(label: str) -> str:
    name = re.sub(r"\b(?:corporation|corp|incorporated|inc|limited|ltd|plc|holdings)\b\.?", "",
                  label, flags=re.IGNORECASE)
    name = " ".join(name.strip(" ,.-").split())
    key = _key(name)
    brand = BRANDS.get(ALIASES.get(key, key))
    if brand:
        return brand.name
    if 0 < len(name) <= 14:
        return name
    words = re.findall(r"[^\W_]+", name)
    return "".join(word[0] for word in words[:14]).upper() or "Entity"


def _brand(label: str, side: int) -> Brand:
    name = clean_entity(label)
    key = _key(name)
    if key in BRANDS:
        return BRANDS[key]
    original = re.sub(r"\b(?:corp(?:oration)?|inc|ltd|plc|limited)\b\.?", "", label, flags=re.I)
    return Brand(name, ("#72D9BC", "#849CFF")[side], _key(original)[:63] or key)


@lru_cache(maxsize=64)
def _rgb(value: str) -> tuple[int, int, int]:
    return tuple(round(channel * 255) for channel in to_rgb(value))


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], weight: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * weight) for x, y in zip(a, b, strict=True))


def _ease(progress: float) -> float:
    return 1 - (1 - min(max(progress, 0), 1)) ** 3


@dataclass(frozen=True)
class Stage:
    width: int
    height: int
    clock: float = 0

    @property
    def left(self) -> int:
        return round(self.width * (.069 + .003 * math.sin(self.clock * .72)))

    @property
    def right(self) -> int:
        edge = .840 if self.height > self.width else .935
        return round(self.width * (edge + .003 * math.sin(self.clock * .78 + 1)))

    @property
    def center(self) -> int:
        return (self.left + self.right) // 2

    def y(self, factor: float) -> int:
        return round(self.height * factor * (1 + .006 * math.sin(self.clock * .73)))

    def s(self, pixels: float) -> int:
        return max(1, round(pixels * min(1, self.height / 1600) * (1 + .009 * math.sin(self.clock * .73))))


@lru_cache(maxsize=24)
def _spotlight(size: tuple[int, int], lead: str, paired: str) -> Image.Image:
    width, height = size
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    xx /= width
    yy /= height
    blue = np.exp(-((xx - .48) ** 2 / .22 + (yy - .26) ** 2 / .07) * 2.2)
    accent = np.exp(-((xx - .16) ** 2 / .18 + (yy - .42) ** 2 / .17) * 2)
    other = np.exp(-((xx - .85) ** 2 / .18 + (yy - .43) ** 2 / .12) * 2)
    field = (np.array([7, 11, 21]) + blue[..., None] * [14, 25, 45]
             + accent[..., None] * np.array(_rgb(lead)) * .105
             + other[..., None] * np.array(_rgb(paired)) * .07)
    return Image.fromarray(np.clip(field, 0, 255).astype(np.uint8))


def _background(stage: Stage, brands: tuple[Brand, Brand], clock: float) -> Image.Image:
    size = (270, 480) if stage.height > stage.width else (480, 270)
    w, h = size
    image = _spotlight(size, brands[0].color, brands[1].color).copy()
    grid = ImageDraw.Draw(image)
    van_x = w * (.46 + .025 * math.sin(clock * .44))
    for row in range(17):
        depth = ((row + clock * .52) % 17) / 17
        y = h * (.25 + .74 * depth ** 1.62)
        span = (.20 + depth * .86) * w
        dot = .35 + 1.05 * depth
        shade = round(32 + 20 * depth)
        for column in range(-10, 11):
            x = van_x + (column / 10) * span + math.sin(clock * .46) * depth * 4
            grid.ellipse((x-dot, y-dot, x+dot, y+dot), fill=(shade-7, shade, shade+18))
    for i in range(22):
        x = w * ((i * .618 + .013 * math.sin(clock * .53 + i)) % 1)
        y = h * ((i * .431 - clock * (.010 + (i % 4) * .002)) % 1)
        v = 32 + i % 5 * 5
        grid.ellipse((x-1, y-1, x+1, y+1), fill=(v, v+9, v+19))
    return image.resize((stage.width, stage.height), Image.Resampling.BILINEAR)


@lru_cache(maxsize=32)
def _logo_original(asset: str) -> tuple[Image.Image, bool] | None:
    path = logo_path(asset)
    if path is None:
        return None
    try:
        with Image.open(path) as image:
            mark = image.convert("RGBA")
        swatch = np.asarray(mark.resize((32, 32)))
        visible = swatch[swatch[:, :, 3] > 160, :3]
        mostly_light = bool(len(visible) and np.mean(np.min(visible, axis=1) > 225) > .8)
        return mark, mostly_light
    except OSError:
        return None


@lru_cache(maxsize=128)
def _icon(asset: str, diameter: int) -> tuple[Image.Image, bool] | None:
    original = _logo_original(asset)
    if original is None:
        return None
    mark, light = original
    return ImageOps.contain(mark, (diameter, diameter), Image.Resampling.LANCZOS), light


def _badge(image: Image.Image, draw: ImageDraw.ImageDraw, brand: Brand, x: int, y: int, radius: int) -> None:
    color = _rgb(brand.color)
    for gap, weight in ((9, .15), (5, .28), (0, .90)):
        r = radius + gap
        draw.ellipse((x-r, y-r, x+r, y+r), fill=_mix(_rgb(PANEL), color, .15),
                     outline=_mix(_rgb(PANEL), color, weight), width=max(1, radius // 26))
    resolved = _icon(brand.asset, round(radius * 1.55))
    if resolved is not None:
        icon, light = resolved
        r = radius - max(2, radius // 13)
        draw.ellipse((x-r, y-r, x+r, y+r), fill="#283751" if light else "#F2F5F9")
        image.paste(icon, (x - icon.width // 2, y - icon.height // 2), icon)
        return
    inset = round(radius * .73)
    draw.arc((x-radius+5, y-radius+5, x+radius-5, y+radius-5), 203, 327, fill=color, width=2)
    paint_text(draw, (x-inset, y-inset, x+inset, y+inset), brand.name,
               round(radius * .58), WHITE, lines=1, center=True)


def _header(draw, stage: Stage, title: str, accent: str, category: str) -> None:
    x, right = stage.left, stage.right
    draw.rounded_rectangle((x, stage.y(.052), x + stage.s(43), stage.y(.057)), radius=3, fill=accent)
    paint_text(draw, (x + stage.s(60), stage.y(.037), right, stage.y(.073)),
               category, stage.s(28), MUTED, lines=1)
    paint_text(draw, (x, stage.y(.083), right, stage.y(.206)), title, stage.s(100), WHITE)


def _format_value(value: float, unit: str, precision: int = 1) -> str:
    unit = unit.strip()
    match = re.fullmatch(r"(\$?)([KMBT])", unit)
    if match:
        prefix, magnitude = match.groups()
        ladder = "KMBT"
        index = ladder.index(magnitude)
        while abs(value) >= 1000 and index < len(ladder) - 1:
            value /= 1000
            index += 1
        return f"{prefix}{value:,.{precision}f}{ladder[index]}"
    if unit.startswith("$"):
        return "$" + f"{value:,.0f}{unit[1:]}"
    return f"{value:,.{precision}f} {unit}".strip()


def _sparkline(draw, box, history: list[float], color, progress: float) -> None:
    x0, y0, x1, y1 = box
    low, high = min(history), max(history)
    values = [*history[:-1], history[-2] + (history[-1] - history[-2]) * progress]
    points = [(round(x0 + i * (x1 - x0) / (len(values)-1)),
               round(y1 - (y1-y0) * ((val-low)/(high-low) if high > low else .5)))
              for i, val in enumerate(values)]
    draw.polygon([(x0, y1+3), *points, (x1, y1+3)], fill=_mix(_rgb(PANEL), color, .14))
    draw.line(points, fill=color, width=3, joint="curve")
    x, y = points[-1]
    draw.ellipse((x-4, y-4, x+4, y+4), fill=WHITE)


def _bar_scene(image, draw, stage: Stage, scene: Scene, progress: float, history) -> None:
    chart = scene.chart_data
    brands = tuple(_brand(label, i) for i, label in enumerate(chart["labels"]))
    unit, values = chart["unit"], chart["values"]
    left, right = stage.left, stage.right
    category = "HEAD-TO-HEAD  •  REPORTED FIGURES" if chart.get("source_note") else "HEAD-TO-HEAD"
    _header(draw, stage, chart["title"], brands[0].color, category)
    roll = _ease(progress / .69)
    precision = 1
    # Preserve the visible ranking when compact formatting would create an apparent tie.
    while values[0] != values[1] and precision < 4 and (
            _format_value(values[0], unit, precision) == _format_value(values[1], unit, precision)):
        precision += 1
    prior = [history.get((_key(brand.name), unit), []) for brand in brands]
    starts = [points[-1] if points else 0 for points in prior]
    final_order = sorted(range(len(brands)), key=lambda i: -values[i])
    initial_order = sorted(range(len(brands)), key=lambda i: -starts[i]) if all(prior) else final_order
    scale = max(*values, *starts)
    for index, (brand, value) in enumerate(zip(brands, values, strict=True)):
        color = _rgb(brand.color)
        rank = initial_order.index(index) + (final_order.index(index) - initial_order.index(index)) * roll
        y = stage.y(.226 + rank * .181 + .017 * (1 - _ease(progress * 4 - index * .16)))
        height, p = stage.y(.159), stage.s(30)
        boost = .36 + .28 * math.exp(-((progress - .67) / .10) ** 2)
        draw.rounded_rectangle((left, y, right, y + height), radius=stage.s(30), fill=PANEL,
                               outline=_mix(_rgb(PANEL), color, boost), width=stage.s(3))
        paint_text(draw, (left+p, y + stage.y(.012), right - p, y + stage.y(.064)),
                   brand.name.upper(), stage.s(68), WHITE, lines=1)
        side = left + round((right - left) * .66)
        beat = math.exp(-((progress - .62) / .12) ** 2)
        shown = starts[index] + (value-starts[index]) * roll
        paint_text(draw, (left + p, y + stage.y(.065), side - p, y + stage.y(.126)),
                   _format_value(shown, unit, precision), stage.s(104 + 8*beat), WHITE, lines=1)
        past = prior[index]
        if past and past[-1]:
            delta = (value / past[-1] - 1) * 100
            draw.rounded_rectangle((side, y + stage.y(.068), right - p, y + stage.y(.097)),
                                   radius=stage.s(18), fill=_mix(_rgb(PANEL), color, .28),
                                   outline=color, width=2)
            paint_text(draw, (side+8, y + stage.y(.068), right-p-8, y + stage.y(.097)),
                       f"{delta*roll:+,.0f}%", stage.s(43), WHITE, lines=1, center=True)
            paint_text(draw, (side, y + stage.y(.098), right-p, y + stage.y(.115)),
                       "VS PRIOR SNAPSHOT", stage.s(21), MUTED, lines=1, center=True)
            _sparkline(draw, (side+8, y+stage.y(.117), right-p-8, y+stage.y(.132)),
                       [*past[-5:], value], color, roll)
        bar_top, end = y + stage.y(.137), right-p-stage.s(29)
        draw.rounded_rectangle((left+p, bar_top, end, bar_top+stage.s(18)),
                               radius=stage.s(7), fill="#263248")
        current = left+p + round((end-left-p) * shown/scale)
        if current > left+p:
            draw.rounded_rectangle((left+p, bar_top, current, bar_top+stage.s(18)),
                                   radius=stage.s(7), fill=color)
        _badge(image, draw, brand, max(left+p+stage.s(27), current), bar_top+stage.s(9), stage.s(25))
    if chart.get("source_note"):
        paint_text(draw, (left, stage.y(.596), right, stage.y(.643)),
                   chart["source_note"], stage.s(28), MUTED)


def _title_scene(image, draw, stage: Stage, scene: Scene, progress: float, brands, opening: bool) -> None:
    left, right = stage.left, stage.right
    chart = scene.chart_data
    _header(draw, stage, chart["title"], brands[0].color,
            "DATA BATTLE  •  COMPARISON SERIES" if opening else "DATA BATTLE  •  THE BREAKDOWN")
    spread = round((right-left) * (.34 - .10 * _ease(progress / .55)))
    y = stage.y(.371 - .015 * (1 - _ease(progress * 5)))
    beat = 1 + .075 * math.exp(-((progress - .44) / .12) ** 2)
    radius = stage.s((118 if opening else 91) * (.86 + .14 * _ease(progress * 4)) * beat)
    for offset, color in ((0, "#344961"), (7, "#21344C"), (14, "#162C42")):
        yy = y + stage.s(offset) if offset else y
        draw.line((left + stage.s(20), yy, right - stage.s(20), yy), fill=color, width=stage.s(2))
    for index, brand in enumerate(brands):
        _badge(image, draw, brand, stage.center + (-spread if index == 0 else spread), y, radius)
    middle = stage.s(55)
    x = stage.center
    draw.ellipse((x-middle, y-middle, x+middle, y+middle), fill=PANEL, outline="#334661", width=3)
    for index, color in enumerate((brands[0].color, brands[1].color)):
        offset = stage.s(8 + 5*index)
        radius_edge = middle + offset
        angle = (stage.clock * (120 if index == 0 else -105)) % 360
        draw.arc((x-radius_edge, y-radius_edge, x+radius_edge, y+radius_edge),
                 angle, angle+105, fill=color, width=stage.s(3))
    paint_text(draw, (x-middle+9, y-middle+9, x+middle-9, y+middle-9),
               "VS", stage.s(64), WHITE, lines=1, center=True)
    paint_text(draw, (left, stage.y(.52), right, stage.y(.617)), chart["subtitle"],
               stage.s(83), WHITE, center=True)
    draw.line((left, stage.y(.627), left+round((right-left)*_ease(progress)), stage.y(.627)),
              fill=brands[0].color, width=stage.s(3))


def _kpi_scene(image, draw, stage: Stage, scene: Scene, progress: float) -> None:
    data = scene.chart_data
    _header(draw, stage, data["metric"], "#76B900", "HEAD-TO-HEAD  •  KEY METRIC")
    gap = stage.s(20)
    width = (stage.right - stage.left - gap) // 2
    for i, side in enumerate(("left", "right")):
        brand = _brand(data[f"{side}_label"], i)
        x = stage.left + i * (width + gap)
        y = stage.y(.26 + .027 * (1 - _ease(progress * 3 - i * .17)))
        draw.rounded_rectangle((x, y, x+width, y+stage.y(.269)), radius=stage.s(31),
                               fill=PANEL, outline=brand.color, width=stage.s(3))
        _badge(image, draw, brand, x+width//2, y+stage.y(.053), stage.s(42))
        paint_text(draw, (x+12, y+stage.y(.096), x+width-12, y+stage.y(.154)),
                   brand.name.upper(), stage.s(70), WHITE, center=True)
        paint_text(draw, (x+12, y+stage.y(.165), x+width-12, y+stage.y(.232)),
                   data[f"{side}_value"], stage.s(103), WHITE, center=True)
    footer = data.get("footer") or data.get("source_note")
    if footer:
        paint_text(draw, (stage.left, stage.y(.589), stage.right, stage.y(.643)),
                   footer, stage.s(32), MUTED, center=True)


@dataclass(frozen=True)
class VisualBeat:
    kind: str
    snapshots: tuple[Scene, ...]
    snapshot_count: int


def _cohort(scene: Scene) -> tuple[str, frozenset[str], str]:
    data = scene.chart_data
    # Dates may change across scenes; labels and measurement units must stay comparable.
    metric = re.sub(r"\b(?:\d{4}|year|end|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
                    r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
                    r"dec(?:ember)?)\b", " ", data["title"], flags=re.I)
    return (data["unit"].strip(), frozenset(_key(clean_entity(label)) for label in data["labels"]),
            _key(metric))


def _kpi_snapshot(scene: Scene) -> Scene | None:
    data = scene.chart_data
    matches = [re.fullmatch(r"\s*(\$?)([\d,.]+)\s*([KMBT]?)\s*", data[f"{side}_value"], re.I)
               for side in ("left", "right")]
    if not all(matches):
        return None
    left, right = matches
    if left[1] != right[1]:
        return None
    try:
        scale = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
        suffix = left[3].upper()
        values = [float(m[2].replace(",", "")) * scale[m[3].upper()] / scale[suffix] for m in matches]
    except ValueError:
        return None
    if not max(values) or not all(math.isfinite(value) for value in values):
        return None
    chart = {"title": data["metric"], "values": values, "unit": left[1] + suffix,
             "labels": [data["left_label"], data["right_label"]],
             "source_note": data.get("source_note") or data.get("footer")}
    return Scene(scene.narration, "bar_chart_race", chart, scene.sfx, scene.duration_seconds)


def visual_beats(script: VideoScript) -> list[VisualBeat]:
    """Use the available factual snapshots and avoid adjacent repeats."""
    total = sum(scene.visual_type in {"bar_chart_race", "kpi_split"} for scene in script.scenes)
    observed, beats = [], []
    for i, scene in enumerate(script.scenes):
        if scene.visual_type in EXPLAINER_VISUALS:
            beats.append(VisualBeat(scene.visual_type, (), total))
            continue
        if scene.visual_type == "bar_chart_race":
            observed.append(scene)
        elif scene.visual_type == "kpi_split" and (point := _kpi_snapshot(scene)) is not None:
            observed.append(point)
        latest = observed[-1] if observed else None
        series = tuple(point for point in observed if _cohort(point) == _cohort(latest)) if latest else ()
        if i == 0:
            kind = "face-off"
        elif i == len(script.scenes) - 1 and (latest or scene.visual_type == "kpi_split"):
            kind = "finale"
        elif scene.visual_type == "bar_chart_race":
            kind = "growth" if len(series) >= 2 and len(observed) % 2 == 0 else "race"
        else:
            kind = "spotlight"
        if beats and kind == beats[-1].kind:
            alternatives = (["growth"] if len(series) >= 2 else []) + (["race"] if latest else [])
            kind = next(choice for choice in [*alternatives, "spotlight", "face-off"] if choice != kind)
        beats.append(VisualBeat(kind, series, total))
    return beats


def _pair(scene: Scene) -> tuple[Brand, Brand]:
    labels = scene.chart_data["labels"]
    return _brand(labels[0], 0), _brand(labels[1], 1)


def _value(scene: Scene, brand: Brand) -> float:
    data = scene.chart_data
    return next(value for label, value in zip(data["labels"], data["values"], strict=True)
                if _key(clean_entity(label)) == _key(brand.name))


def _source(draw, stage: Stage, scene: Scene) -> None:
    if note := scene.chart_data.get("source_note"):
        paint_text(draw, (stage.left, stage.y(.610), stage.right, stage.y(.645)),
                   note, stage.s(27), MUTED)


def _growth_scene(image, draw, stage: Stage, series: tuple[Scene, ...], progress: float) -> None:
    latest = series[-1]
    brands = _pair(latest)
    _header(draw, stage, "THE GROWTH CURVE", brands[0].color, "TIMELINE  •  SELECTED SNAPSHOTS")
    left, right = stage.left, stage.right
    x0, x1 = left + stage.s(35), right - stage.s(80)
    top, bottom = stage.y(.256), stage.y(.511)
    draw.rounded_rectangle((left, stage.y(.215), right, stage.y(.551)),
                           radius=stage.s(35), fill=PANEL, outline="#36475D", width=2)
    for i in range(5):
        y = top + (bottom-top)*i//4
        draw.line((x0, y, x1, y), fill="#2A3B53", width=2)
    ceiling = max(value for s in series for value in s.chart_data["values"])
    reveal = max(.006, _ease(progress / .86))
    ticker = min(len(series)-1, int(reveal * (len(series)-1)))
    blend = ImageDraw.Draw(image, "RGBA")
    heads = []
    for brand in reversed(brands):
        points = [(i/(len(series)-1), _value(point, brand)) for i, point in enumerate(series)]
        shown = [p for p in points if p[0] <= reveal]
        if reveal < 1:
            before, after = points[ticker], points[ticker+1]
            fraction = (reveal-before[0])/(after[0]-before[0])
            shown.append((reveal, before[1]+(after[1]-before[1])*fraction))
        coords = [(round(x0+(x1-x0)*rx), round(bottom-(bottom-top)*value/ceiling)) for rx,value in shown]
        xx, yy = coords[-1]
        color = _rgb(brand.color)
        blend.polygon([*coords, (xx,bottom), (x0,bottom)], fill=(*color, 49))
        blend.line(coords, fill=(*color, 44), width=stage.s(17), joint="curve")
        blend.line(coords, fill=(*color, 255), width=stage.s(5), joint="curve")
        heads.append((brand, xx, yy))
    heads.sort(key=lambda head: head[2])
    radius = stage.s(28)
    clearance = 2 * radius + stage.s(12)
    low, high = top + stage.s(13), bottom - stage.s(20)
    upper = min(high-clearance, max(low, heads[0][2]-stage.s(43)))
    lower = min(high, max(upper+clearance, heads[1][2]+stage.s(43)))
    for (brand, x, y), badge_y in zip(heads, (upper, lower), strict=True):
        draw.ellipse((x-9,y-9,x+9,y+9), fill=WHITE, outline=brand.color, width=3)
        badge_x = min(right-radius-10, x+stage.s(38))
        draw.line((x,y,badge_x,badge_y), fill=brand.color, width=stage.s(2))
        _badge(image, draw, brand, badge_x, badge_y, radius)
    for index, brand in enumerate(brands):
        x = left+stage.s(20)+index*stage.s(252)
        draw.ellipse((x,stage.y(.563),x+stage.s(15),stage.y(.563)+stage.s(15)), fill=brand.color)
        paint_text(draw, (x+stage.s(24),stage.y(.555),x+stage.s(244),stage.y(.583)),
                   brand.name.upper(), stage.s(30), WHITE, lines=1)
    dates = [re.search(r"\b(?:19|20)\d{2}\b", point.chart_data["title"]) for point in series]
    if reveal >= 1:
        ticker_label = latest.chart_data["title"]
    elif all(dates):
        start_year, end_year = int(dates[ticker][0]), int(dates[ticker+1][0])
        phase = reveal*(len(series)-1)-ticker
        ticker_label = str(start_year + int((end_year-start_year)*phase))
    else:
        ticker_label = series[round(reveal*(len(series)-1))].chart_data["title"]
    paint_text(draw, (left,stage.y(.579),right,stage.y(.607)), ticker_label,
               stage.s(47), WHITE, lines=1, center=True)
    _source(draw, stage, latest)


def _spotlight_scene(image, draw, stage: Stage, scene: Scene, beat: VisualBeat,
                     progress: float, brands: tuple[Brand, Brand]) -> None:
    data = scene.chart_data
    title = data.get("title", data.get("metric", "THE NUMBERS"))
    roll = _ease(progress / .52)
    spotlight, change = None, None
    if beat.snapshots:
        current = beat.snapshots[-1]
        pair = _pair(current)
        spotlight = max(pair, key=lambda brand: _value(current, brand))
        value = _value(current, spotlight)
        hero = _format_value(value*roll, current.chart_data["unit"])
        subtitle = spotlight.name.upper() + "  /  " + current.chart_data["title"]
        if len(beat.snapshots) >= 2:
            before = _value(beat.snapshots[-2], spotlight)
            change = (value/before-1)*100 if before else None
    elif scene.visual_type == "kpi_split":
        _kpi_scene(image, draw, stage, scene, progress)
        return
    else:
        hero = f"{beat.snapshot_count} SNAPSHOTS" if beat.snapshot_count else "TWO RIVALS"
        subtitle = data.get("subtitle", "THE STORY")
    accent = (spotlight or brands[0]).color
    _header(draw, stage, title, accent, "STORY BEAT  •  SPOTLIGHT")
    x, y = stage.center, stage.y(.387)
    for i in range(4):
        radius = stage.s(103 + i*37 + 7*math.sin(progress*math.tau+i*.85))
        draw.ellipse((x-radius,y-radius,x+radius,y+radius), outline=_mix(_rgb(PANEL), _rgb(accent), .42-i*.07),
                     width=stage.s(3))
    _badge(image, draw, spotlight or brands[0], x, stage.y(.266), stage.s(49))
    paint_text(draw, (stage.left,stage.y(.324),stage.right,stage.y(.455)), hero,
               stage.s(151 + 11 * math.sin(math.pi*roll)), WHITE, center=True)
    if change is not None and abs(change) >= .05:
        arrow_x, arrow_y = x-stage.s(121), stage.y(.486)
        sign = -1 if change >= 0 else 1
        size = stage.s(18)
        rise = stage.s(13) * (1-roll)
        arrow_y += round(rise)
        draw.polygon([(arrow_x,arrow_y+sign*size), (arrow_x-size,arrow_y-sign*size//3),
                      (arrow_x-5,arrow_y-sign*size//3), (arrow_x-5,arrow_y-sign*size),
                      (arrow_x+5,arrow_y-sign*size),(arrow_x+5,arrow_y-sign*size//3),
                      (arrow_x+size,arrow_y-sign*size//3)], fill=accent)
        paint_text(draw, (x-stage.s(94),stage.y(.465),x+stage.s(161),stage.y(.509)),
                   f"{change*roll:+,.0f}%", stage.s(53), WHITE, lines=1)
        paint_text(draw, (stage.left,stage.y(.509),stage.right,stage.y(.537)),
                   "VS PRIOR SNAPSHOT", stage.s(25), MUTED, lines=1, center=True)
    paint_text(draw, (stage.left,stage.y(.546),stage.right,stage.y(.618)),
               subtitle, stage.s(60), WHITE, center=True)


def _crown(draw, x: int, y: int, size: int) -> None:
    p = [(x-size, y-size//2), (x-size//2, y), (x,y-size),
         (x+size//2,y), (x+size,y-size//2), (x+size*3//4,y+size//2),
         (x-size*3//4,y+size//2)]
    draw.polygon(p, fill=GOLD, outline="#FFF0A7")
    draw.line((x-size*3//4,y+size*3//4,x+size*3//4,y+size*3//4), fill=GOLD, width=4)


def _finale_scene(image, draw, stage: Stage, scene: Scene, beat: VisualBeat, progress: float) -> None:
    if not beat.snapshots:
        _kpi_scene(image, draw, stage, scene, progress)
        return
    current = beat.snapshots[-1]
    chart = current.chart_data
    brands = _pair(current)
    values = [_value(current, brand) for brand in brands]
    lower = chart["unit"].strip() == "$/kg"
    tied = values[0] == values[1]
    winner = (min if lower else max)(range(2), key=values.__getitem__)
    heading = "EVEN MATCH" if tied else "LOWER ESTIMATED COST" if lower else "SNAPSHOT LEADER"
    _header(draw, stage, chart["title"], GOLD, "THE FINALE  •  " + heading)
    x0, x1 = stage.left, stage.right
    gap, y0, y1 = stage.s(19), stage.y(.264), stage.y(.584)
    width = (x1-x0-gap)//2
    roll = _ease(progress / .50)
    for i, brand in enumerate(brands):
        x = x0+i*(width+gap)
        leading = not tied and winner==i
        accent = GOLD if leading else brand.color
        if leading:
            for pad in (9,5):
                draw.rounded_rectangle((x+pad,y0-pad,x+width-pad,y1+pad),
                                       radius=stage.s(34), outline=_mix(_rgb(PANEL),_rgb(GOLD),.24), width=3)
        draw.rounded_rectangle((x,y0,x+width,y1), radius=stage.s(34), fill=PANEL, outline=accent, width=4)
        center = x+width//2
        if leading:
            _crown(draw, center, stage.y(.249)-round(12*(1-roll)), stage.s(27))
        _badge(image, draw, brand, center, stage.y(.342), stage.s(61+(8 if leading else 0)*roll))
        paint_text(draw, (x+10,stage.y(.389),x+width-10,stage.y(.435)), brand.name.upper(),
                   stage.s(66), WHITE, center=True)
        paint_text(draw, (x+8,stage.y(.434),x+width-8,stage.y(.507)),
                   _format_value(values[i]*roll, chart["unit"]), stage.s(99), WHITE, lines=1, center=True)
        other = values[1-i]
        if leading and other:
            lead = (other-values[i])/other if lower else values[i]/other-1
            marker = f"{lead*100:.0f}% LESS" if lower else f"+{lead*100:.0f}% LEAD"
            paint_text(draw, (x+10,stage.y(.526),x+width-10,stage.y(.567)),
                       marker, stage.s(46), GOLD, lines=1, center=True)
    if not tied and progress > .24:
        t = (progress-.24)/.76
        for i in range(24):
            xx = stage.center + (x1-x0)*.46*math.sin(i*5.1)*(.35+.63*t)
            yy = stage.y(.25 + (.16 + i%5*.013)*t - .09*math.sin(i*2.3)*math.sin(t*math.pi))
            if yy < y0-stage.s(5) or xx < x0+stage.s(4) or xx > x1-stage.s(4):
                draw.line((xx,yy,xx+stage.s(5),yy+stage.s(8)), fill=GOLD if i%3 else WHITE, width=2)
    _source(draw, stage, current)


def _glow_card(draw, box, accent, stage):
    for inset, strength in ((0, .16), (4, .25), (8, .63)):
        x0, y0, x1, y1 = box
        draw.rounded_rectangle((x0+inset, y0+inset, x1-inset, y1-inset), radius=stage.s(38),
                               fill=PANEL, outline=_mix(_rgb(PANEL), _rgb(accent), strength),
                               width=stage.s(2))


def _explainer_value(value, unit):
    if unit in {"$", "€"}:
        precision = 2 if value % 1 and value < 100 else 0
        return f"{unit}{value:,.{precision}f}"
    return _format_value(value, unit, 2 if unit == "$B" else 0)


def _explainer_scene(image, draw, stage, scene, progress, brands, editorial=False):
    data, kind = scene.chart_data, scene.visual_type
    x0, x1, cx = stage.left, stage.right, stage.center
    y = stage.y
    scale = stage.s
    eased = _ease(progress)
    lead = brands[0]
    colors = [lead.color, brands[1].color if len(brands) > 1 else "#77B8FF", "#FF82B0", "#F8C266"]
    if kind == "wealth_race":
        colors[1] = "#79B8FF"
    category = {
        "live_counter": "THE MONEY CLOCK", "cost_breakdown": "THE RECEIPT",
        "wealth_race": "HISTORICAL PORTFOLIO SIMULATION", "scale_shock": "COMPARE THE SCALE",
        "bar_race": "THE NUMBERS", "finale": "THE TAKEAWAY",
    }[kind]
    if editorial:
        _pill(draw, stage, {"live_counter": "MONEY CLOCK", "cost_breakdown": "THE RECEIPT",
                           "wealth_race": "PORTFOLIO", "scale_shock": "THE SCALE",
                           "bar_race": "THE COMPARISON", "finale": "THE TAKEAWAY"}[kind], lead.color)
    else:
        _header(draw, stage, data["title"], lead.color, category)
    _glow_card(draw, (x0, y(.222), x1, y(.594)), lead.color, stage)

    def text(box, value, size=72, fill=WHITE, lines=1, center=False):
        paint_text(draw, box, str(value), scale(size), fill, lines=lines, center=center)

    if kind == "live_counter":
        center_y = y(.39)
        for i in range(5):
            radius = scale(125 + 35*i + 9*math.sin(stage.clock*3.6-i))
            draw.arc((cx-radius, center_y-radius, cx+radius, center_y+radius),
                     0, 360, fill=_mix(_rgb(PANEL), _rgb(lead.color), .22 + .10*(i % 2)), width=scale(3))
        _badge(image, draw, lead, cx, y(.31), scale(58))
        text((x0+scale(30), y(.365), x1-scale(30), y(.449)),
             f"${data['rate'] * stage.clock:,.0f}", 145, WHITE, center=True)
        text((x0, y(.466), x1, y(.505)), f"{stage.clock:05.2f} s  SINCE PLAY", 45, lead.color, center=True)
        text((x0, y(.526), x1, y(.562)), f"${data['rate']:,.0f} PER SECOND · ESTIMATE", 32, MUTED, center=True)
    elif kind == "cost_breakdown":
        labels, values, unit = data["labels"], data["values"], data["unit"]
        left, right = x0+scale(34), x1-scale(34)
        _badge(image, draw, lead, right-scale(47), y(.282), scale(44))
        text((left, y(.246), right-scale(104), y(.303)), _explainer_value(sum(values), unit), 110)
        width = right-left
        draw.rounded_rectangle((left, y(.330), right, y(.360)), radius=scale(10), fill="#26334E")
        offset = 0
        for i, value in enumerate(values):
            share = width * value / sum(values)
            end = min(offset+share, width*eased)
            if end > offset:
                draw.rectangle((left+offset, y(.330), left+end, y(.360)), fill=colors[i])
            offset += share
        for i, (label, value) in enumerate(zip(labels, values, strict=True)):
            row = .387 + .043*i
            slide = scale(18*(1-_ease(min(1, progress*2.5-i*.14))))
            draw.rounded_rectangle((left+slide, y(row), left+slide+scale(12), y(row+.030)),
                                   radius=scale(4), fill=colors[i])
            text((left+slide+scale(23), y(row), right-scale(155), y(row+.036)), label, 60)
            text((right-scale(148), y(row), right, y(row+.036)), _explainer_value(value, unit), 60, colors[i])
    elif kind == "wealth_race":
        left, right = x0+scale(60), x1-scale(75)
        top, bottom = y(.346), y(.532)
        position = min(1, eased * data.get("reveal_until", 1)) * (len(data["years"])-1)
        index = min(int(position), len(data["years"])-2)
        unit_time = position-index
        maximum = max(map(max, data["series"]))
        step = (right-left)/(len(data["years"])-1)
        for i in range(5):
            line_y = top + (bottom-top)*i/4
            draw.line((left,line_y,right,line_y), fill="#2C3D56", width=scale(2))
        for i, series in enumerate(data["series"]):
            amount = series[index] + (series[index+1]-series[index])*unit_time
            pts = [(left+step*j, bottom-(bottom-top)*series[j]/maximum) for j in range(index+1)]
            tip = (left+step*position, bottom-(bottom-top)*amount/maximum)
            pts.append(tip)
            for wide, strength in ((18, .15), (10, .38), (4, 1)):
                draw.line(pts, fill=_mix(_rgb(PANEL), _rgb(colors[i]), strength), width=scale(wide), joint="curve")
            if i == 0:
                _badge(image, draw, lead, round(tip[0]), round(tip[1]), scale(26))
            else:
                a, b = tip
                r = scale(9)
                draw.ellipse((a-r,b-r,a+r,b+r), fill=colors[i], outline=WHITE, width=scale(2))
            center = cx + (-1 if i == 0 else 1) * (right-left)//4
            text((center-scale(164), y(.246), center+scale(164), y(.273)), data["labels"][i], 35, colors[i], center=True)
            text((center-scale(164), y(.278), center+scale(164), y(.328)),
                 _explainer_value(amount, "$"), 78, WHITE, center=True)
        visible_pins = [(label, pin) for label, pin in zip(data["pins"], data["pin_indices"], strict=True)
                        if pin <= position]
        for label, pin in visible_pins:
            mx = left + step*pin
            my = bottom-(bottom-top)*data["series"][0][pin]/maximum
            draw.line((mx, my, mx, y(.548)), fill="#6D6278", width=scale(2))
            draw.ellipse((mx-5, my-5, mx+5, my+5), fill=GOLD)
        text((left, y(.546), right, y(.579)),
             visible_pins[-1][0] if visible_pins else str(data["years"][0]), 37, GOLD)
        text((right-scale(80), y(.546), right, y(.579)), str(data["years"][int(position)]), 36, MUTED)
    elif kind == "scale_shock":
        values = data["values"]
        width = (x1-x0) / len(values)
        center_y = y(.386)
        maximum = max(values)
        radius_max = min(scale(139), round(width*.38), (y(.492)-y(.295))//2)
        for i, (label, amount) in enumerate(zip(data["labels"], values, strict=True)):
            center = round(x0+width*(i+.5))
            color = colors[i]
            if len(brands) > 1 and i < len(brands):
                _badge(image, draw, brands[i], center, y(.268), scale(36))
            radius = max(1, round(radius_max*math.sqrt(amount/maximum*eased)))
            for ring, fill in ((radius_max, "#304158"), (radius, _mix(_rgb(PANEL), _rgb(color), .34))):
                draw.ellipse((center-ring, center_y-ring, center+ring, center_y+ring), fill=fill,
                             outline="#3A4E66", width=scale(2))
            draw.arc((center-radius_max, center_y-radius_max, center+radius_max, center_y+radius_max),
                     -90, -90+360*amount/maximum*eased, fill=color, width=scale(6))
            text((center-width*.44, y(.484), center+width*.44, y(.529)),
                 _explainer_value(amount, data["unit"]), 72, WHITE, center=True)
            text((center-width*.46, y(.533), center+width*.46, y(.574)), label, 50, color, lines=2, center=True)
        if len(brands) == 1:
            _badge(image, draw, lead, cx, y(.274), scale(39))
    elif kind == "bar_race":
        left, right = x0+scale(34), x1-scale(34)
        maximum = max(data["values"])
        for i, (label, amount) in enumerate(zip(data["labels"], data["values"], strict=True)):
            row = .282 + .14*i
            text((left, y(row), right, y(row+.047)), label, 61)
            draw.rounded_rectangle((left, y(row+.055), right, y(row+.087)), radius=scale(9), fill="#283955")
            end = left + max(scale(3), (right-left)*amount*eased/maximum)
            draw.rounded_rectangle((left, y(row+.055), end, y(row+.087)), radius=scale(9), fill=colors[i])
            text((left, y(row+.091), right, y(row+.123)), _explainer_value(amount, data["unit"]), 55, colors[i])
    else:
        for i, brand in enumerate(brands):
            x = cx + round((i-(len(brands)-1)/2)*scale(160))
            _badge(image, draw, brand, x, y(.353), scale(66+5*math.sin(stage.clock*3)))
        text((x0+scale(23), y(.444), x1-scale(23), y(.548)), data["subtitle"], 83, lead.color, lines=2, center=True)
    _source(draw, stage, scene)


MOODS = {"growth": "#10B981", "shock": "#EF4444", "scale": "#F59E0B"}
STORY_MOODS = {"Apple": "shock", "Nvidia": "growth", "Amazon": "scale", "Starbucks": "growth",
               "Costco": "shock", "Ferrari": "scale", "OpenAI": "growth"}


@dataclass(frozen=True)
class Editorial:
    kind: str
    accent: str
    source: str
    photos: tuple[Image.Image, ...] = ()
    hits: tuple[int, ...] = ()
    photo_labels: tuple[str, ...] = ()
    lead: str | None = None
    total_frames: int = 0
    hook_text: str = ""
    motion: str = "zoom-in"
    photo_path: Path | None = None
    chapter: str = ""
    price_beat: int = 0
    loop_opening: Scene | None = None


PHOTO_MOTIONS = ("zoom-in", "zoom-out", "pan-left", "pan-right")


def _ken_burns(photo: Image.Image, size: tuple[int, int], progress: float, motion: str,
               *, strength: float = .13) -> Image.Image:
    w, h = photo.size
    phase = progress * progress * (3 - 2 * progress)
    if motion == "zoom-in":
        scale, center = 1 + strength * phase, .5
    elif motion == "zoom-out":
        scale, center = 1 + strength * (1 - phase), .5
    else:
        scale, center = 1 + strength * 1.23, 1 - phase if motion == "pan-left" else phase
    crop_w, crop_h = w / scale, h / scale
    x, y = (w - crop_w) * center, (h - crop_h) / 2
    if scale == 1 and photo.size == size:
        return photo.copy()
    return photo.resize(size, Image.Resampling.BILINEAR, box=(x, y, min(w, x + crop_w), min(h, y + crop_h)))


@lru_cache(maxsize=5)
def _framed_photo(path: Path, size: tuple[int, int], gain: float = 1) -> Image.Image:
    with Image.open(path) as source:
        photo = ImageOps.fit(source.convert("RGB"), size, Image.Resampling.LANCZOS)
    return ImageEnhance.Brightness(photo).enhance(gain) if gain != 1 else photo


@lru_cache(maxsize=3)
def _documentary_backdrop(path: Path, size: tuple[int, int]) -> Image.Image:
    thumb = _framed_photo(path, (size[0] // 12, size[1] // 12)).filter(ImageFilter.GaussianBlur(5))
    return Image.blend(thumb.resize(size, Image.Resampling.BILINEAR), Image.new("RGB", size, "#101622"), .74)


@lru_cache(maxsize=4)
def _evidence_shadow(size: tuple[int, int], angle: int) -> Image.Image:
    card = Image.new("L", size, 190).rotate(angle, Image.Resampling.BICUBIC, expand=True)
    shadow = Image.new("L", (card.width + 70, card.height + 70))
    shadow.paste(card, (35, 35))
    return shadow.filter(ImageFilter.GaussianBlur(21))


@dataclass(frozen=True)
class DocumentaryLayers:
    background: Image.Image
    foreground: Image.Image
    bar: Image.Image | None
    bar_origin: tuple[int, int]
    strength: float


def _highlight(size: tuple[int, int], accent: str, glow: bool) -> Image.Image:
    w, h = size
    image = Image.new("RGBA", size)
    if glow:
        draw = ImageDraw.Draw(image)
        for inset, opacity in ((0, 30), (5, 64), (9, 110), (12, 255)):
            draw.rounded_rectangle((inset, inset, w - 1 - inset, h - 1 - inset),
                                   radius=16 - inset, fill=(*_rgb(accent), opacity))
    else:
        image.paste(accent, (0, 0, w, h))
    return image


def _documentary_layers(stage: Stage, scene: Scene, look: Editorial) -> DocumentaryLayers:
    w, h = stage.width, stage.height
    left, right = stage.left, stage.right
    title = scene.chart_data["title"]
    path = look.photo_path
    foreground = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(foreground)
    bar, origin, strength = None, (0, 0), 0
    if look.kind == "documentary_photo" and path:
        image = _framed_photo(path, (w, h))
        strength = .13
        draw.rectangle((0, 0, w, round(h * .38)), fill=(6, 13, 22, 157))
        draw.rectangle((0, round(h * .75), w, h), fill=(5, 11, 19, 195))
        paint_text(draw, (left, round(h * .14), right, round(h * .31)), title, 106, WHITE, lines=2)
        photo_caption = (left, round(h * .77), right, round(h * .82))
    elif look.kind == "evidence_card" and path:
        image = _documentary_backdrop(path, (w, h)).copy()
        portrait = h > w
        width, height = (round(w * .70), round(h * .30)) if portrait else (round(w * .53), round(h * .54))
        border, angle = 10, -3
        frame = _framed_photo(path, (width, height))
        paper = Image.new("RGBA", (width + 2 * border, height + 2 * border), "#EAE6D9")
        paper.paste(frame, (border, border))
        card = paper.rotate(angle, Image.Resampling.BICUBIC, expand=True)
        x = left + (right - left - card.width) // 2 if portrait else left + 13
        y = round(h * (.13 if portrait else .17))
        shadow = _evidence_shadow(paper.size, angle)
        image.paste((2, 5, 10), (x - 35 + 15, y - 35 + 20), shadow)
        image.paste(card, (x, y), card.getchannel("A"))
        strength = .05
        label_left = left if portrait else x + card.width + 39
        top, bottom = (.49, .63) if portrait else (.29, .60)
        paint_text(draw, (label_left, round(h * top), right, round(h * bottom)), title, 96, WHITE, lines=2)
        line_y = round(h * (.65 if portrait else .63))
        bar = _highlight((round((right - label_left) * .83), 33), look.accent, True)
        origin = label_left, line_y - 12
        photo_caption = (left, round(h * (.69 if portrait else .78)), right, round(h * (.738 if portrait else .84)))
    else:
        image = _spotlight((w, h), "#284E4B", "#233950")
        y = round(h * .40)
        bar = _highlight((right - left, 6), look.accent, False)
        origin = left, y
        paint_text(draw, (left, round(h * .44), right, round(h * .65)), title, 124, WHITE, lines=2)
        photo_caption = (left, round(h * .71), right, round(h * .76))
    paint_text(draw, (left, round(h * .055), right, round(h * .10)), look.chapter.upper(), 38, look.accent, lines=1)
    paint_text(draw, photo_caption, look.source, 34, "#E0E9F1", lines=2)
    return DocumentaryLayers(image, foreground, bar, origin, strength)


def _bar_frame(bar: Image.Image, progress: float) -> Image.Image:
    width = round(bar.width * _ease(progress * 4))
    if width == bar.width:
        return bar
    frame = Image.new("RGBA", bar.size)
    if width:
        frame.paste(bar.crop((0, 0, width, bar.height)))
    return frame


def _documentary_frame(stage: Stage, scene: Scene, look: Editorial, progress: float) -> Image.Image:
    layers = _documentary_layers(stage, scene, look)
    size = layers.background.size
    image = (_ken_burns(layers.background, size, progress, look.motion, strength=layers.strength)
             if layers.strength else layers.background.copy())
    image.paste(layers.foreground, (0, 0), layers.foreground.getchannel("A"))
    if layers.bar:
        glow = _bar_frame(layers.bar, progress)
        image.paste(glow, layers.bar_origin, glow.getchannel("A"))
    return image


# Each entry is a narrative beat and one or two independently framed shots.
# Match credited subjects so a partial cache cannot put the wrong logo on a photo.
PHOTO_BEATS = {
    "Apple": {1: (("natural titanium", "Apple"),)},
    "Nvidia": {1: (("iphone 7", "Apple"),), 5: (("nvidia headquarters", "Nvidia"),)},
    "Amazon": {1: (("fulfillment center", "Amazon"),)},
    "Starbucks": {1: (("coffee in a starbucks mug", "Starbucks"),)},
    "Costco": {1: (("hot-dog combo", "Costco"),)},
    "Ferrari": {1: (("ferrari 296 gtb img", "Ferrari"), ("toyota corolla", "Toyota"))},
    "OpenAI": {1: (("pioneer building", "OpenAI"),)},
}
PHOTO_TEMPLATES = {"photo_callout", "photo_handoff"}
LAUNCH_PHOTO_HOOKS = {
    "Nvidia": ("nvidia sign", "$1,000 BECAME WHAT?"),
    "Amazon": ("amazon bhx2", "WATCH AMAZON SELL"),
    "Starbucks": ("coffee cup display", "WHERE $100 GOES"),
    "Costco": ("costco pizza and hot dog", "$1.50 SINCE WHEN?"),
    "Ferrari": ("ferrari 296 gtb 1x7a", "ONE FERRARI EQUALS?"),
    "OpenAI": ("1515 third street", "100 MILLION USERS?!"),
}
HOOK_CROP_X = {"costco pizza and hot dog": .86, "ferrari 296 gtb 1x7a": .18}


def _pill(draw, stage, label, accent):
    x0, x1 = stage.left, min(stage.right, stage.left+stage.s(352))
    y0, y1 = stage.y(.105), stage.y(.158)
    draw.rounded_rectangle((x0,y0,x1,y1), radius=stage.s(28), fill="#101827", outline=accent, width=stage.s(3))
    paint_text(draw, (x0+12,y0+6,x1-12,y1-6), label, stage.s(46), "#F8FAFC", lines=1, center=True)


def _spring(progress):
    return 1 - math.exp(-6*progress) * math.cos(10*progress)


@lru_cache(maxsize=4)
def _paper(size):
    rng = np.random.default_rng(779)
    noise = rng.integers(0, 256, (size[1]//4, size[0]//4), dtype=np.uint8)
    return Image.fromarray(noise).resize(size, Image.Resampling.NEAREST).convert("RGB")


@lru_cache(maxsize=12)
def _launch_plate(size, palette):
    return Image.blend(_background(Stage(*size),palette,0), _paper(size), .032)


def _photo_plate(path):
    with Image.open(path) as source:
        plate = source.convert("RGB")
    w, h = plate.size
    yy, xx = np.ogrid[-1:1:complex(h), -1:1:complex(w)]
    weights = np.clip(1 - .32*(xx*xx+yy*yy) - .18*np.maximum(yy, 0), .29, 1)
    return Image.fromarray((np.asarray(plate) * weights[..., None]).astype(np.uint8))


def _photo_window(photo, size, progress):
    w, h = photo.size
    zoom = 1 + .085*progress
    clip_h = min(h*.83, w*size[1]/size[0])/zoom
    clip_w = clip_h*size[0]/size[1]
    cx = w*(.5 + .020*(progress-.5))
    cy = h*(.455 + .035*progress)
    box = (max(0, cx-clip_w/2), max(0, cy-clip_h/2),
           min(w, cx+clip_w/2), min(h, cy+clip_h/2))
    return photo.resize(size, Image.Resampling.BILINEAR, box=box)


def _iphone_scene(image, draw, stage, progress, look):
    """Give each beat its own layout, with one readable result at a time."""
    left, right, accent = stage.left, stage.right, look.accent
    y, s = stage.y, stage.s

    def text(message, top, bottom, size, color=WHITE, *, center=False, lines=1):
        paint_text(draw, (left, y(top), right, y(bottom)), message, s(size), color,
                   center=center, lines=lines)

    def rule(top, right_edge=right, color="#405064"):
        draw.line((left,y(top),right_edge,y(top)),fill=color,width=s(3))

    def money(amount):
        return f"${amount:,.0f}"

    kind = look.kind
    if kind in {"iphone_hook", "iphone_loop"}:
        text("iPhone 16 Pro Max", .12, .19, 72)
        rule(.219, left+s(98), accent)
        text(money(GAP), .255, .443, 255, accent)
        text("Estimated retail-to-build gap", .462, .520, 60)
        text("Where does the gap go?", .543, .606, 62, MUTED)
    elif kind == "iphone_product":
        if look.photos:
            top, bottom = y(.075), y(.475)
            frame = _photo_window(look.photos[0], (right-left,bottom-top), progress)
            image.paste(frame, (left,top))
        else:
            text("iPhone 16 Pro Max", .19, .39, 110, lines=2)
        text(money(RETAIL_PRICE), .487, .578, 125, accent)
        text("U.S. launch price · 2024", .586, .627, 47, MUTED)
    elif kind == "iphone_build":
        text("Estimated build cost", .126, .203, 76)
        text(money(BUILD_COST), .232, .391, 208, accent)
        for i, label in enumerate(("Parts", "Packaging", "Assembly")):
            top = .42 + i*.065
            rule(top)
            text(label, top+.008, top+.053, 60)
    elif kind == "iphone_equation":
        text("The retail-to-build gap", .101, .166, 72)
        for i, (label, amount) in enumerate((("U.S. retail price", money(RETAIL_PRICE)),
                                              ("Estimated build", "−"+money(BUILD_COST)))):
            top = .19+i*.10
            paint_text(draw, (left,y(top+.016),stage.center-s(18),y(top+.072)), label, s(54), MUTED)
            paint_text(draw, (stage.center,y(top),right,y(top+.082)), amount, s(101), WHITE, lines=1, center=True)
        realized = round(stage.clock*FPS) >= look.hits[0]
        rule(.402, color=accent if realized else "#405064")
        if realized:
            text("= "+money(GAP), .413, .545, 168, accent, center=True)
            text("Before other costs", .553, .609, 68, center=True)
    elif kind == "iphone_costs":
        text("Other costs still apply", .123, .205, 86, lines=2)
        for i, label in enumerate(("Research & development", "Marketing", "Other expenses")):
            top = .264+i*.105
            rule(top,left+round((right-left)*_ease(progress*2-i*.19)),accent)
            text(label,top+.016,top+.09,66)
    elif kind == "iphone_margin":
        text(money(GAP), .128, .277, 195, accent)
        text("Estimated gap", .291, .351, 70)
        rule(.394)
        text("Other costs still come out of this gap.", .435, .574, 77, lines=2)
    else:
        text("Apple does not disclose", .17, .232, 62, MUTED)
        text("Profit per iPhone", .25, .448, 120, lines=2)
        rule(.493, left+s(100), accent)
        text("Build cost alone cannot tell us.", .527, .605, 66, lines=2)
    text("Apple launch price · TD Cowen teardown estimate", .036, .061, 27, MUTED)


def _editorial_scene(image, draw, stage, scene, progress, brands, look):
    data = scene.chart_data
    x0, x1 = stage.left, stage.right
    accent = look.accent
    spring = _spring(min(1, progress*4))
    shift = stage.s(90)*(1-spring)
    top, bottom = stage.y(.224)+round(shift), stage.y(.523)+round(shift)
    _pill(draw, stage, {"photo_callout": "IN FOCUS", "photo_handoff": "THE CONTRAST",
                       "map_spotlight": "U.S. PRICING", "stamp_reveal": "THE FINE PRINT",
                       "pictogram_scale": "THE SCALE"}[look.kind], accent)
    _glow_card(draw, (x0,top,x1,bottom), accent, stage)
    lead = brands[0]
    if look.photos:
        left, width, height = x0+9, x1-x0-18, bottom-top-18
        second = len(look.photos) == 2 and progress >= .5
        shot = int(second)
        phase = (progress*2-shot) if len(look.photos) == 2 else progress
        frame = _photo_window(look.photos[shot], (width,height), phase)
        image.paste(frame, (left,top+9))
        if look.photo_labels:
            lead = _brand(look.photo_labels[shot],shot)
    elif look.kind == "pictogram_scale":
        values = data.get("values", [1,1])
        max_value = max(values)
        for j, (name,value) in enumerate(zip(data.get("labels", ["First","Second"]), values, strict=True)):
            y = top + stage.s(42) + j*(bottom-top-stage.s(55))//len(values)
            paint_text(draw,(x0+22,y,x0+stage.s(206),y+stage.s(56)),name,stage.s(41),"#EEF2F9")
            paint_text(draw,(x0+stage.s(212),y,x0+stage.s(365),y+stage.s(56)),
                       _explainer_value(value,data.get("unit","")),stage.s(35),accent,lines=1)
            fields = x1-x0-stage.s(400)
            step = fields/10
            for i in range(10):
                xi = x0+stage.s(377)+round(i*step)
                yi = y+stage.s(26)
                r = min(round(step*.37), stage.s(15))
                draw.rounded_rectangle((xi-r,yi-r,xi+r,yi+r),radius=max(2,r//2),
                                       fill=accent if i < math.ceil(10*value/max_value*_ease(progress*2)) else "#283447")
    if look.kind == "map_spotlight":
        # Simplified contiguous U.S. silhouette used only on U.S.-price beats.
        outline = ((0,12),(10,8),(18,11),(31,11),(35,7),(53,10),(61,15),(71,13),(79,17),(91,9),(96,11),
                   (91,24),(85,29),(80,36),(76,39),(75,51),(69,44),(58,43),(53,48),(47,54),(41,43),
                   (32,39),(28,44),(20,39),(15,34),(9,36),(5,28))
        middle = stage.center
        scale = (x1-x0)*.006
        cy = (top+bottom)//2
        points = [(middle+round((x-48)*scale), cy+round((y-28)*scale)) for x,y in outline]
        draw.polygon(points, fill="#113147", outline=accent, width=stage.s(4))
        for i in range(3):
            radius = stage.s(8+((progress*115+i*19)%57))
            draw.ellipse((middle-radius,cy-radius,middle+radius,cy+radius),outline=accent,width=stage.s(3))
        draw.ellipse((middle-7,cy-7,middle+7,cy+7),fill="#FFF8E8")
    if look.kind == "stamp_reveal":
        cx, cy = stage.center, (top+bottom)//2+round(shift*1.7)
        wid, hei = stage.s(254)*spring, stage.s(59)*spring
        if wid > 18 and hei > 12:
            for side,label,color in ((-1,"MYTH","#EF4444"),(1,"REALITY",accent)):
                x = cx+round(side*(wid*.57+9))
                box = (x-round(wid/2),cy-round(hei/2),x+round(wid/2),cy+round(hei/2))
                draw.rounded_rectangle(box,radius=stage.s(7),fill="#111825",outline=color,width=stage.s(4))
                paint_text(draw,(box[0]+4,box[1]+3,box[2]-4,box[3]-3),label,stage.s(50),color,lines=1,center=True)
            draw.line((cx-round(wid*.88),cy+hei//4,cx-round(wid*.27),cy-hei//4),fill="#EF4444",width=stage.s(5))
    title = data.get("title", data.get("metric", "THE TAKEAWAY"))
    if look.kind == "photo_handoff":
        title = lead.name
    y0, y1 = stage.y(.546), stage.y(.612)
    end = x0+round((x1-x0)*_ease(progress*2.5))
    if end > x0+2:
        draw.rounded_rectangle((x0,y0,end,y1),radius=stage.s(21),fill="#182539",outline=accent,width=stage.s(3))
    paint_text(draw,(x0+stage.s(90),y0+4,x1-14,y1-4),title.upper(),stage.s(57),"#F6F7FA",lines=1)
    _badge(image, draw, lead, x0+stage.s(46), (y0+y1)//2, stage.s(31))


def _camera(image, amount):
    if amount <= 0:
        return image
    w,h = image.size
    x,y = w*amount/2,h*amount/2
    return image.resize((w,h), Image.Resampling.BILINEAR, box=(x,y,w-x,h-y))


@lru_cache(maxsize=12)
def _hook_photo(path: Path, center_x: float = .5) -> Image.Image:
    with Image.open(path) as photo:
        return ImageOps.fit(photo.convert("RGB"), SHORTS_SIZE, Image.Resampling.LANCZOS,
                            centering=(center_x, .5))


def _kinetic_hook(stage: Stage, look: Editorial, brand: Brand, seconds: float) -> Image.Image:
    phase = min(1, max(0, seconds) / 1.5)
    zoom = 1 + .14 * (1 - (1 - phase) ** 2)
    w, h = stage.width, stage.height
    dx, dy = w * (1 - 1/zoom) / 2, h * (1 - 1/zoom) / 2
    image = look.photos[0].resize((w, h), Image.Resampling.BILINEAR, box=(dx, dy, w-dx, h-dy))
    draw = ImageDraw.Draw(image, "RGBA")
    burst = min(1, seconds / .4)
    end = stage.left + round((stage.right-stage.left) * (.16 + .84 * _ease(burst)))
    points = [(stage.left, stage.y(.62)), (stage.left+(end-stage.left)//3, stage.y(.585)),
              (stage.left+(end-stage.left)*2//3, stage.y(.598)), (end, stage.y(.51))]
    alpha = round(225 * (1 - min(1, max(0, seconds-.4)/.32)))
    if alpha:
        draw.line(points, fill=(*_rgb(look.accent), alpha//3), width=24, joint="curve")
        draw.line(points, fill=(255, 255, 255, alpha), width=5, joint="curve")
        x, y = points[-1]
        draw.ellipse((x-9,y-9,x+9,y+9), fill=(*_rgb(look.accent), alpha))
    settle = _ease(seconds / .35)
    shift = round(46 * (1-settle))
    x, y = stage.left+83, stage.y(.102)
    for r, opacity in ((86, 45), (77, 70), (69, 155)):
        draw.ellipse((x-r,y-r,x+r,y+r), fill=(*_rgb(look.accent), opacity))
    _badge(image, ImageDraw.Draw(image), brand, x, y, 59)
    y0, y1 = stage.y(.188) + shift, stage.y(.326) + shift
    draw.rounded_rectangle((stage.left,y0,stage.right,y1), 30, fill=(10,16,27,218),
                           outline=(*_rgb(look.accent), 255), width=4)
    paint_text(draw, (stage.left+26,y0+10,stage.right-26,y1-10), look.hook_text,
               110, WHITE, lines=2)
    return image


def _glass(image: Image.Image, box: tuple[int, int, int, int], radius: int,
           tint: tuple[int, int, int, int], outline: tuple[int, int, int, int]) -> None:
    pane = image.crop(box).filter(ImageFilter.GaussianBlur(14))
    ImageDraw.Draw(pane, "RGBA").rectangle((0, 0, *pane.size), fill=tint)
    mask = Image.new("L", pane.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pane.width - 1, pane.height - 1), radius, fill=255)
    image.paste(pane, box[:2], mask)
    ImageDraw.Draw(image, "RGBA").rounded_rectangle(box, radius, outline=outline, width=2)


def _subscribe_badge(image: Image.Image, stage: Stage, elapsed: float, label: str = "Subscribe") -> None:
    opacity = _ease((elapsed + 1 / FPS) / .28)
    left, right = stage.left + 36, stage.right - 36
    top = stage.y(.546) + round(28 * (1 - opacity))
    bottom = top + 108
    box = (left, top, right, bottom)
    layer = image.crop(box)
    _glass(layer, (0, 0, layer.width, layer.height), 48, (35, 57, 73, 166), (178, 232, 227, 182))
    draw = ImageDraw.Draw(layer)
    draw.polygon(((39, 37), (39, 71), (67, 54)), fill="#9CEEDB")
    paint_text(draw, (92, 15, layer.width - 240, 93), "@MetricFlowHQ", 49, WHITE, lines=1)
    draw.rounded_rectangle((layer.width - 229, 14, layer.width - 16, 94), 35, fill="#9CEEDB")
    paint_text(draw, (layer.width - 220, 17, layer.width - 25, 90), label, 47, "#10242F", lines=1, center=True)
    image.paste(Image.blend(image.crop(box), layer, opacity), box[:2])


def _consumer_frame(stage: Stage, scene: Scene, look: Editorial, progress: float, overall: float) -> Image.Image:
    photo = look.photos[0] if look.photos else None
    opening = look.kind == "consumer_opening"
    accent = look.accent
    data = scene.chart_data
    left, right = stage.left, stage.right
    w, h = stage.width, stage.height
    y = stage.y
    settle = _ease(progress * 4)
    if opening and look.photo_path:
        image = _ken_burns(_framed_photo(look.photo_path, (w, h), 1.15), (w, h), progress, look.motion)
    elif opening and photo:
        image = _photo_window(photo, (w, h), _ease(progress * 1.8))
    else:
        image = _consumer_background((w, h)).copy()
    draw = ImageDraw.Draw(image, "RGBA")
    draw.rounded_rectangle((left, y(.044), right, y(.102)), 30, fill=(12, 23, 37, 224),
                           outline=(194, 230, 240, 95), width=2)
    paint_text(draw, (left + 25, y(.046), right - 25, y(.099)), data["brand"], 62, WHITE, lines=1)

    if opening:
        box = (left, y(.348), right, y(.624))
        _glass(image, box, 44, (9, 20, 32, 186), (232, 248, 252, 130))
        paint_text(draw, (left + 28, y(.357), right - 28, y(.505)), data["stat"], 202, accent, lines=1, center=True)
        paint_text(draw, (left + 28, y(.507), right - 28, y(.605)), data["label"], 76, WHITE, lines=2, center=True)
    else:
        photo_bottom = y(.415)
        if look.photo_path or photo:
            box = (left, y(.127), right, photo_bottom)
            size = (right - left, photo_bottom - box[1])
            if look.photo_path:
                # Fit at a fixed size to cache one crop even while the stage drifts.
                framing = (round(w * .77), round(h * .285))
                crop = _ken_burns(_framed_photo(look.photo_path, framing, 1.07), size, progress, look.motion)
            else:
                crop = _photo_window(photo, size, _ease(progress))
            image.paste(crop, box[:2])
            box = (left, photo_bottom - 45, right, y(.626))
            _glass(image, box, 34, (18, 39, 52, 180), (188, 235, 237, 113))
            top, bottom = y(.416), y(.53)
            label_top, label_bottom = y(.528), y(.608)
        else:
            box = (left, y(.169), right, y(.638))
            _glass(image, box, 44, (21, 41, 55, 152), (188, 235, 237, 104))
            shift = round(24 * (1 - settle))
            top, bottom = y(.25) + shift, y(.42) + shift
            label_top, label_bottom = y(.424), y(.523)
            if match := re.fullmatch(r"(\d+(?:\.\d+)?)%", data["stat"]):
                track_left, track_right = left + 65, right - 65
                percent = min(100, float(match[1]))
                draw.rounded_rectangle((track_left, y(.557), track_right, y(.574)), 12, fill="#294553")
                edge = track_left + round((track_right - track_left) * percent * settle / 100)
                if edge > track_left:
                    draw.rounded_rectangle((track_left, y(.557), edge, y(.574)), 12, fill=accent)
        paint_text(draw, (left + 26, top, right - 26, bottom), data["stat"], 137, accent, lines=1, center=True)
        paint_text(draw, (left + 25, label_top, right - 25, label_bottom),
                   data["label"], 68, WHITE, lines=2, center=True)

    track = y(.024)
    draw.line((left, track, right, track), fill=(240, 251, 255, 102), width=4)
    if overall > 0:
        draw.line((left, track, left + round((right - left) * overall), track), fill=accent, width=4)
    if look.kind == "consumer_close":
        intervals = scene_frames(scene.duration_seconds) - 1
        remaining = (intervals - round(progress * intervals)) / FPS
        if remaining < OUTRO_SECONDS:
            label = "Full story" if scene.narration.startswith("Watch the full story") else "Subscribe"
            _subscribe_badge(image, stage, OUTRO_SECONDS - remaining, label)
    return image


@lru_cache(maxsize=2)
def _consumer_background(size: tuple[int, int]) -> Image.Image:
    return _spotlight(size, "#267264", "#265880")


def _illustration_prompt(action: str) -> str:
    if MICRO_STYLE in action:
        return (f"{action.rstrip('.')}. Vertical 9:16 composition, full-bleed picture. Keep faces, hands and "
                "the main action centered between 20 and 60 percent of frame height. Keep the lower third "
                "clear of the action. No logos, letters, watermarks or borders.")
    if PRODUCT_PHOTO_STYLE in action:
        framing = (
            "Frame the watch as the largest sharp object, centered horizontally between "
            "20 and 60 percent of frame height, with the entire dial visible after a center crop. Dark navy "
            "surfaces extend to every edge. Leave the top badge area and lower caption area clear. "
            if "wristwatch" in action else
            "Frame the featured product as the largest sharp object, centered horizontally between "
            "20 and 60 percent of frame height, with its key details visible after a center crop. "
            "Picture extends to every edge. Leave the top headline area and lower caption area clear. "
        )
        return (f"{action.rstrip('.')}. Objects-only studio photograph. No portraits, faces, torsos, drawn outlines, "
                f"or comic treatment. {framing}"
                "No extra words, watermarks, frames or borders.")
    direction = action.rstrip(".") if ILLUSTRATION_STYLE in action else f"{action.rstrip('.')}. {ILLUSTRATION_STYLE}"
    return (f"{direction}. Film still with stable character design, angular layered shapes, "
            "deep midnight navy and teal with brass and rust accents. Keep faces, hands and the hero prop "
            "within the central 65 percent of the width and between 20 and 60 percent of the frame height. "
            "Leave the top badge area and the lower third clear of important details. Native 9:16 vertical composition, "
            "with picture details extending to every edge. Dramatic industrial or retail environment. "
            "No logos, letters, numerals, typography, watermarks or borders.")


def _flux_image(prompt: str, account: str, token: str) -> Image.Image:
    response = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{ILLUSTRATION_MODEL}",
                             headers={"Authorization": f"Bearer {token}"},
                             json={"prompt": prompt}, timeout=(10, 45))
    response.raise_for_status()
    encoded = response.json()["result"]["image"]
    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as source:
        if min(source.size) < 256 or max(source.size) > 4096:
            raise ValueError("Unexpected FLUX image dimensions")
        return source.convert("RGB")


def _procedural_illustration(action: str, index: int) -> Image.Image:
    """Draw a consistent recurring character and vary the pose, set and hero prop."""
    width, height = ILLUSTRATION_CROP
    colors = (("#153D49", "#4F302D"), ("#1E4661", "#18453F"), ("#1D4C47", "#604733"),
              ("#35304C", "#294755"), ("#36314E", "#652F3A"), ("#643C40", "#285057"),
              ("#2F4A39", "#72532C"), ("#153D49", "#4F302D"))
    left, right = colors[index]
    image = _spotlight((width, height), left, right).copy()
    draw = ImageDraw.Draw(image)
    brass, rim, dark, skin = "#DAA453", "#79D6D0", "#0A1826", "#D28D65"
    x = (490, 660, 392, 590, 330, 690, 398, 490)[index]
    draw.polygon(((x-130, 0), (x+125, 0), (width, 866), (70, 866)), fill="#1C3944")
    if index in (2, 3):
        for step in range(5):
            offset = step * 205
            draw.line((offset, 52, offset + 290, 845), fill="#415E62", width=18)
            draw.line((offset + 20, 52, offset + 310, 845), fill="#13262E", width=7)
    else:
        for column in range(42, width, 160):
            draw.rectangle((column, 150, column + 68, 666), fill="#182733", outline="#2C4952", width=4)
            for row in range(250, 635, 92):
                draw.line((column + 8, row, column + 61, row), fill="#41636B", width=4)
    draw.ellipse((x - 243, 125, x + 243, 611), fill="#1B4C53", outline="#559391", width=5)
    draw.polygon(((x-159, 492), (x-225, 572), (x-275, 850), (x+270, 850), (x+193, 568),
                  (x+140, 497)), fill="#173644", outline=rim, width=7)
    draw.polygon(((x-116, 490), (x-62, 600), (x+12, 695), (x+96, 492), (x+15, 551)), fill="#243142")
    draw.polygon(((x-68, 445), (x+64, 432), (x+77, 526), (x+5, 574), (x-58, 523)), fill="#915B48")
    draw.ellipse((x-101, 258, x+100, 490), fill=skin, outline="#FFCF92", width=5)
    draw.polygon(((x-94, 397), (x-114, 308), (x-74, 238), (x+13, 215),
                  (x+96, 244), (x+111, 316), (x+30, 290), (x-52, 311), (x-73, 386)), fill=dark)
    draw.polygon(((x+28, 311), (x+68, 332), (x+98, 396), (x+76, 451), (x+32, 478)), fill="#AF6951")
    draw.line((x-40, 352, x-12, 347), fill=dark, width=7)
    draw.line((x+46, 354, x+72, 360), fill=dark, width=7)
    draw.line((x+18, 427, x+55, 432), fill="#753E34", width=5)
    grip = x + (160 if index % 2 else -150)
    hand_height = (580, 415, 695, 602, 650, 655, 710, 580)[index]
    draw.line((x + 160 if index % 2 else x - 160, 590, grip, hand_height + 75), fill="#2B575F", width=78)
    draw.line((grip - 40, hand_height + 60, grip + 38, hand_height + 62), fill="#A45242", width=37)
    draw.rounded_rectangle((grip-39, hand_height-29, grip+47, hand_height+54), 26, fill=skin, outline=brass, width=4)
    draw.polygon(((0, 805), (width, 765), (width, height), (0, height)), fill=dark)
    draw.line((0, 804, width, 765), fill="#57958E", width=6)
    action = action.casefold()
    if index == 1:
        draw.polygon(((78, 444), (414, 415), (480, 748), (97, 799)), fill="#234457", outline=rim, width=9)
        for slot in range(3):
            base = 118 + slot * 98
            draw.ellipse((base, 699-slot*11, base+74, 732-slot*11), fill="#122838", outline="#5E838B", width=4)
        draw.line((119, 495, 183, 753), fill="#72A9B4", width=10)
    elif index == 2:
        draw.polygon(((57, 665), (822, 497), (1037, 669), (146, 887)), fill="#567979", outline=rim, width=6)
        draw.polygon(((57, 665), (146, 887), (148, 927), (57, 714)), fill="#274651")
        for gear in range(5):
            cx, cy = 183 + gear * 151, 748 - gear * 39
            draw.ellipse((cx-41, cy-28, cx+41, cy+27), fill="#6C543C", outline="#EDC276", width=7)
            draw.ellipse((cx-18, cy-11, cx+18, cy+10), fill="#294654")
    elif index == 4:
        draw.polygon(((497, 500), (910, 617), (876, 845), (471, 703)), fill="#58384B", outline="#E5A483", width=9)
        for slot in range(3):
            cx, cy = 540 + slot * 112, 602 + slot * 28
            draw.rounded_rectangle((cx, cy, cx+63, cy+93), 22, fill="#271D32", outline="#915967", width=4)
    elif index == 5:
        draw.polygon(((7, 417), (100, 372), (207, 472), (244, 664), (369, 744), (325, 840), (56, 726)),
                     fill="#974F48", outline="#E9A784", width=8)
        draw.rounded_rectangle((314, 731, 477, 808), 29, fill="#CE8B62", outline=brass, width=5)
    if "watch" in action or "gear" in action:
        size = 93 if "macro" in action else 61
        if "macro" in action:
            grip, hand_height, size = 540, 493, 206
            draw.ellipse((126, 98, 954, 926), fill="#233346", outline="#A98660", width=15)
            for cx, cy, radius in ((294, 250, 102), (806, 698, 114), (243, 765, 88), (822, 271, 65)):
                points = [(cx + math.cos(math.tau * tooth / 32) * (radius + 11 * (tooth % 2)),
                           cy + math.sin(math.tau * tooth / 32) * (radius + 11 * (tooth % 2))) for tooth in range(32)]
                draw.polygon(points, fill="#735649", outline="#E1B37E", width=4)
                draw.ellipse((cx-radius*.56, cy-radius*.56, cx+radius*.56, cy+radius*.56),
                             fill="#212E3F", outline="#DBA873", width=5)
        draw.rounded_rectangle((grip-size//2, hand_height-size*2, grip+size//2, hand_height+size*2),
                               25, fill="#A86836", outline=brass, width=6)
        draw.ellipse((grip-size, hand_height-size, grip+size, hand_height+size),
                     fill="#0B2630", outline="#FFE1A1", width=max(8, size//8))
        for tick in range(12):
            angle = math.tau * tick / 12
            draw.line(tuple((grip + math.sin(angle)*radius, hand_height + math.cos(angle)*radius)
                            for radius in (size*.70, size*.83)), fill=brass, width=4)
        draw.line((grip-size*.30, hand_height-size*.42, grip, hand_height, grip+size*.28, hand_height-size*.42),
                  fill="#FFF0B8", width=max(5, size//14))
    else:
        draw.polygon(((grip-58, hand_height-38), (grip+52, hand_height-55), (grip+74, hand_height+24),
                      (grip-47, hand_height+42)), fill="#AD794B", outline="#EDBF77", width=5)
    for stack, amount in enumerate((9, 17, 23) if index == 6 else (3, 6, 10) if "coin" in action else (1, 2, 3)):
        coin_x = 168 + stack * 106 if index % 2 else 665 + stack * 108
        for layer in range(amount):
            top = 806 - layer * 12
            draw.ellipse((coin_x, top, coin_x+74, top+20), fill="#A96E31", outline=brass, width=3)
    return image


def _black_matte_box(image: Image.Image) -> tuple[int, int, int, int] | None:
    luma = np.asarray(image.convert("L"))
    # Accept a little encoder noise, but require the entire edge to be nearly black.
    rows = np.flatnonzero(luma.max(axis=1) > 14)
    cols = np.flatnonzero(luma.max(axis=0) > 14)
    width, height = image.size
    if not len(rows) or not len(cols):
        return None
    left, right = int(cols[0]), int(cols[-1]) + 1
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    if (left == 0 and right == width and top == 0 and bottom == height
            or right - left < width * .60 or bottom - top < height * .60):
        return None
    return left, top, right, bottom


def _story_artwork(script: VideoScript, *, network: bool,
                   indices: list[int] | None = None) -> tuple[list[Image.Image], list[dict]]:
    account, token = cloudflare_credentials()
    reason = None if network and account and token else "Cloudflare credentials missing" if network else "offline render"
    images, records = [], []
    for i in range(len(script.storyboard)) if indices is None else indices:
        shot = script.storyboard[i]
        prompt = _illustration_prompt(shot.illustration_prompt)
        cache_key = hashlib.sha256(f"{ILLUSTRATION_MODEL}:{prompt}".encode()).hexdigest()
        cache = ILLUSTRATION_CACHE / f"{cache_key}.jpg"
        image = None
        provider = "procedural"
        cached = False
        failure = None
        if network and cache.is_file():
            try:
                with Image.open(cache) as existing:
                    image = existing.convert("RGB")
                provider = ILLUSTRATION_MODEL
                cached = True
            except OSError:
                pass
        if image is None and reason is None:
            try:
                image = _flux_image(prompt, account, token)
                provider = ILLUSTRATION_MODEL
                ILLUSTRATION_CACHE.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=ILLUSTRATION_CACHE, delete=False, suffix=".jpg") as stage:
                    staging = Path(stage.name)
                    try:
                        image.save(stage, format="JPEG", quality=95)
                    except BaseException:
                        stage.close()
                        staging.unlink(missing_ok=True)
                        raise
                try:
                    staging.replace(cache)
                finally:
                    staging.unlink(missing_ok=True)
            except (requests.RequestException, OSError, ValueError, TypeError, KeyError) as exc:
                status = exc.response.status_code if isinstance(exc, requests.HTTPError) and exc.response is not None else None
                failure = f"Cloudflare HTTP {status}" if status is not None else type(exc).__name__
                if status in {401, 403, 429} or not script.is_micro_story:
                    reason = failure
        if image is None:
            image = _procedural_illustration(shot.illustration_prompt, i % 8)
            if script.is_micro_story:
                image = ImageEnhance.Color(ImageEnhance.Brightness(image).enhance(1.24)).enhance(1.24)
        if script.is_micro_story:
            if box := _black_matte_box(image):
                image = image.crop(box)
        images.append(ImageOps.fit(image, SHORTS_SIZE, Image.Resampling.LANCZOS))
        records.append({"illustration_prompt": prompt, "provider": provider, "cached": cached,
                        "fallback_reason": (reason or failure) if provider == "procedural" else None})
    return images, records


def _pexels_clip(query: str, key: str, path: Path, seconds: float, used: set[int]) -> dict | None:
    response = requests.get("https://api.pexels.com/v1/videos/search", headers={"Authorization": key},
                            params={"query": query, "orientation": "portrait", "per_page": 10},
                            timeout=(5, 12))
    response.raise_for_status()
    for clip in response.json()["videos"]:
        if clip["id"] in used or clip["duration"] < seconds:
            continue
        candidates = [file for file in clip["video_files"]
                      if file.get("file_type") == "video/mp4" and (file.get("width") or 0) >= 1080
                      and (file.get("height") or 0) >= 1920 and file["height"] > file["width"]]
        for file in sorted(candidates, key=lambda item: item["width"] * item["height"]):
            url = urlsplit(file["link"])
            if url.scheme != "https" or url.hostname not in {"videos.pexels.com", "www.pexels.com", "player.vimeo.com"}:
                continue
            try:
                with requests.get(file["link"], stream=True, timeout=(5, 15)) as media:
                    media.raise_for_status()
                    total = 0
                    with path.open("wb") as output:
                        for block in media.iter_content(256 * 1024):
                            total += len(block)
                            if total > 96 * 1024 * 1024:
                                raise ValueError("Stock clip exceeds the download limit")
                            output.write(block)
                video = next(stream for stream in probe_media(path)["streams"] if stream["codec_type"] == "video")
                if (video["width"] < 1080 or video["height"] < 1920 or video["width"] >= video["height"]
                        or float(video.get("duration") or clip["duration"]) < seconds):
                    continue
            except (OSError, ValueError, RuntimeError, StopIteration, subprocess.SubprocessError,
                    requests.RequestException):
                continue
            used.add(clip["id"])
            return {"provider": "Pexels", "video_query": query, "id": clip["id"], "url": clip["url"],
                    "artist": clip.get("user", {}).get("name", ""), "width": video["width"], "height": video["height"]}
    return None


def _micro_stock_frames(path: Path, count: int) -> Iterator[Image.Image]:
    width, height = SHORTS_SIZE
    filters = (f"fps={FPS},scale={width}:{height}:force_original_aspect_ratio=increase,"
               f"crop={width}:{height},setsar=1")
    command = [ffmpeg_path(), "-v", "error", "-threads", "2", "-filter_threads", "2", "-i", str(path),
               "-vf", filters, "-frames:v", str(count), "-an", "-threads", "1",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as decoder:
        assert decoder.stdout is not None
        try:
            matte = None
            for index in range(count):
                data = decoder.stdout.read(width * height * 3)
                if len(data) != width * height * 3:
                    raise ValueError("Stock clip ended before the cut")
                image = Image.frombytes("RGB", SHORTS_SIZE, data)
                if index == 0:
                    matte = _black_matte_box(image)
                yield ImageOps.fit(image.crop(matte), SHORTS_SIZE, Image.Resampling.BILINEAR) if matte else image
            if decoder.wait():
                raise ValueError("Stock clip could not be decoded")
        finally:
            if decoder.poll() is None:
                decoder.kill()


def _render_micro_story(script: VideoScript, directory: Path, network: bool,
                        words: list[WordTiming] | None) -> list[Path]:
    cuts = script.storyboard_frames
    beat_cuts = np.cumsum([0, *(scene_frames(scene.duration_seconds) for scene in script.scenes)])
    reveals = story_reveal_frames(script, words)
    stage = Stage(*SHORTS_SIZE)
    shade = Image.new("RGB", SHORTS_SIZE, (12, 16, 24))
    vignette = _short_vignette(1100, 1740)
    used, stocks, records = set(), {}, {}
    key = os.getenv("PEXELS_API_KEY", "").strip() if network else ""

    with TemporaryDirectory(prefix="broll-", dir=directory) as temporary:
        for index, shot in enumerate(script.storyboard[1:-1], 1):
            if not key or not shot.video_query:
                continue
            path = Path(temporary) / f"stock-{index}.mp4"
            try:
                record = _pexels_clip(shot.video_query, key, path, shot.duration_seconds, used)
            except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
                response = getattr(exc, "response", None)
                if response is not None and response.status_code in {401, 403, 429}:
                    key = ""
                continue
            if record:
                stocks[index], records[index] = path, record
        indices = [index for index in range(len(script.storyboard)) if index not in stocks]
        art, art_records = _story_artwork(script, network=network, indices=indices)
        images = dict(zip(indices, art, strict=True))
        records.update(zip(indices, art_records, strict=True))
        opening_plate = Image.composite(shade, images[0], vignette)
        clips = []

        def frames(index: int, start: int, end: int, beat: int) -> Iterator[bytes]:
            count = end - start
            stock = _micro_stock_frames(stocks[index], count) if index in stocks else None
            try:
                for elapsed in range(count):
                    absolute = start + elapsed
                    source = next(stock) if stock is not None else images[index]
                    motion = "zoom-out" if index % 2 else "zoom-in"
                    progress = elapsed / (count - 1)
                    art = _ken_burns(source, SHORTS_SIZE, progress, motion, strength=.18 if index % 3 == 0 else .10)
                    image = Image.composite(shade, art, vignette)
                    active = next(((onset, slot) for onset, slot in reversed(reveals[beat])
                                   if 0 <= absolute - onset < FPS), None)
                    if active:
                        onset, slot = active
                        callout = script.scenes[beat].chart_data["callouts"][slot]
                        pulse = _ease((absolute - onset + 1) / 8)
                        y = 270 + round(42 * (1 - pulse))
                        draw = ImageDraw.Draw(image, "RGBA")
                        draw.rounded_rectangle((stage.center - 320, y - 85, stage.center + 320, y + 85),
                                               radius=37, fill=(9, 20, 32, 235), outline="#54F5EE", width=3)
                        paint_text(draw, (stage.center - 292, y - 72, stage.center + 292, y + 70),
                                   callout["amount"], 92, "#FFE35B", lines=1, center=True)
                    if absolute >= cuts[-1] - 15:
                        image = Image.blend(image, opening_plate, _ease((absolute - cuts[-1] + 15) / 14))
                    yield image.tobytes()
                if stock is not None:
                    next(stock, None)
            finally:
                if stock is not None:
                    stock.close()

        for index, (start, end) in enumerate(zip(cuts, cuts[1:])):
            beat = bisect_right(beat_cuts, start) - 1
            scene = script.scenes[beat]
            path = directory / f"shot_{index:02d}.mp4"
            try:
                clip = render_scene(scene, path, source_frames=frames(index, start, end, beat))
            except (ValueError, BrokenPipeError):
                if index not in stocks:
                    raise
                stocks.pop(index)
                fallback, provenance = _story_artwork(script, network=network, indices=[index])
                images[index], records[index] = fallback[0], dict(provenance[0], stock_error="decode failed")
                clip = render_scene(scene, path, source_frames=frames(index, start, end, beat))
            clips.append(clip)
    (directory / "visual_plan.json").write_text(json.dumps({
        "logos": {}, "photo_credits": [], "pattern_interrupt_frames": cuts[:-1],
        "callout_reveal_frames": [[frame, script.scenes[beat].chart_data["callouts"][slot]["amount"]]
                                  for beat, events in enumerate(reveals) for frame, slot in events],
        "storyboard": [dict(records[index], start_frame=start, frames=end - start)
                       for index, (start, end) in enumerate(zip(cuts, cuts[1:]))],
    }, indent=2), encoding="utf-8")
    return clips


def _storyboard_asset_key(topic: str) -> str | None:
    topic = topic.casefold()
    if topic == COSTCO_TOPIC.casefold():
        return "costco-hot-dog"
    if "rolex" in topic and "fewer watches" in topic:
        return "rolex"
    if "starbucks" in topic and "latte" in topic and re.search(r"\$7\b", topic):
        return "starbucks"
    if "ferrari" in topic and "celebrities" in topic:
        return "ferrari-f80"
    return None


def _local_story_art(name: str, shot_count: int) -> tuple[list[Image.Image], list[dict]] | None:
    paths = [LOCAL_STORYBOARDS / name / f"shot-{index + 1:02d}.jpg" for index in range(shot_count)]
    if not all(path.is_file() for path in paths):
        return None
    images, records = [], []
    for path in paths:
        with Image.open(path) as image:
            images.append(ImageOps.fit(image.convert("RGB"), SHORTS_SIZE, Image.Resampling.LANCZOS))
        records.append({"provider": "local-editorial",
                        "asset": f"assets/storyboards/{name}/{path.name}", "fallback_reason": None})
    return images, records


def _short_vignette(fade_start: int = 1200, fade_end: int = 1919) -> Image.Image:
    width, height = SHORTS_SIZE
    progress = np.clip((np.arange(height) - fade_start) / (fade_end - fade_start), 0, 1)
    alpha = progress * progress * (3 - 2 * progress) * .75
    return Image.fromarray(np.uint8(np.rint(alpha * 255)).reshape(-1, 1)).resize((width, height))


def _price_breakdown_overlay(draw: ImageDraw.ImageDraw, stage: Stage, frame: int, headline_end: int,
                             breakdown: list[tuple[int, dict, float]]) -> None:
    left, right = stage.left, stage.right
    if frame < headline_end:
        draw.rounded_rectangle((left, 173, right, 377), radius=26, fill=(15, 27, 22, 230))
        paint_text(draw, (left+20, 195, right-20, 276), "$7 LATTE", 96, "#FAF2DF", lines=1, center=True)
        paint_text(draw, (left+20, 281, right-20, 349), "LESS THAN $1 LEFT", 68, "#ABE6B7", lines=1, center=True)
        return
    current = next((callout for onset, callout, _ in reversed(breakdown) if frame >= onset), None)
    if current is None:
        return
    draw.rounded_rectangle((left, 169, right, 393), radius=30, fill=(12, 32, 25, 243))
    payoff = current is breakdown[-1][1]
    accent = "#B8F0C7" if payoff else "#FFDA9D"
    paint_text(draw, (left+28, 186, right-28, 257), current["amount"], 100, accent, lines=1)
    paint_text(draw, (left+28, 265, right-28, 324), current["label"].upper(), 63, "#FAF2DF", lines=1)
    x = left + 29
    track_width = right - left - 58
    draw.rounded_rectangle((x, 343, x+track_width, 374), radius=8, fill="#41564C")
    for (start, _, fraction), color in zip(breakdown, ("#CA9568", "#DABB80", "#A9AB76", "#B8F0C7"), strict=True):
        width = round(track_width * fraction)
        visible = round(width * _ease((frame - start + 1) / 12)) if frame >= start else 0
        if visible:
            draw.rectangle((x, 344, x+visible-1, 373), fill=color)
        x += width


def _story_comparison_overlay(draw: ImageDraw.ImageDraw, stage: Stage, frame: int,
                              headline_end: int, heading: tuple[str, str],
                              comparison: list[tuple[int, dict]]) -> None:
    left, right = stage.left, stage.right
    if frame < headline_end:
        draw.rounded_rectangle((left, 173, right, 377), radius=26, fill=(15, 25, 25, 231))
        paint_text(draw, (left+20, 195, right-20, 276), heading[0], 95, "#FAF2DF", lines=1, center=True)
        paint_text(draw, (left+20, 281, right-20, 349), heading[1], 70, "#FFDA9D", lines=1, center=True)
        return
    disclosed = [callout for onset, callout in comparison if frame >= onset]
    if not disclosed:
        return
    if len(disclosed) == 1:
        left, right = stage.center - 208, stage.center + 208
    draw.rounded_rectangle((left, 174, right, 378), radius=28, fill=(15, 25, 25, 240))
    width = (right - left) // len(disclosed)
    for index, callout in enumerate(disclosed):
        start = left + index * width
        if index:
            draw.line((start, 218, start, 332), fill="#65746E", width=2)
        paint_text(draw, (start+20, 196, start+width-20, 286), callout["amount"],
                   100, "#FFDA9D" if index == 0 else "#B8F0C7", lines=1, center=True)
        paint_text(draw, (start+20, 289, start+width-20, 349), callout["label"].upper(),
                   61, "#F9F3E5", lines=1, center=True)


def _story_frame(script: VideoScript, beat: int, absolute: int, images: list[Image.Image],
                 cuts: list[int], reveals: list[tuple[int, int]], vignette: Image.Image,
                 shadow: Image.Image, particles: list[tuple], opening: Image.Image | None,
                 breakdown: list[tuple[int, dict, float]] | None = None,
                 comparison: tuple[tuple[str, str], list[tuple[int, dict]]] | None = None) -> Image.Image:
    index = bisect_right(cuts, absolute) - 1
    elapsed = absolute - cuts[index]
    phase = elapsed / (cuts[index + 1] - cuts[index])
    # An eased camera reversal inside each shot preserves the 2.5-second interrupt cadence.
    sweep = (1 - math.cos(math.tau * phase)) / 2
    motion = PHOTO_MOTIONS[index % len(PHOTO_MOTIONS)]
    if index == 0:
        art = _ken_burns(images[0], SHORTS_SIZE, min(1, elapsed / (FPS * .28)), "zoom-in", strength=.15)
    elif breakdown is not None or comparison is not None:
        art = _ken_burns(images[index], SHORTS_SIZE, phase, motion, strength=.065)
    else:
        art = _ken_burns(images[index], SHORTS_SIZE, sweep, motion, strength=.13)
    if breakdown is None and comparison is None and index > 1 and elapsed < 6:
        blend = _ease((elapsed + 1) / 6)
        outgoing = _ken_burns(images[index - 1], SHORTS_SIZE, .88, "pan-right", strength=.15)
        art = Image.blend(outgoing, art, blend)

    stage = Stage(*SHORTS_SIZE)
    image = Image.composite(shadow, art, vignette)
    draw = ImageDraw.Draw(image, "RGBA")
    seconds = absolute / FPS
    for x, y, radius, speed, drift in particles:
        y = 110 + (y - seconds * speed) % 850
        x += 32 * math.sin(seconds * .83 + drift)
        alpha = round(43 + 25 * math.sin(seconds * 1.7 + drift))
        bounds = (x-radius, y-radius*.58, x+radius, y+radius*.58)
        draw.ellipse(bounds, fill=(255, 220, 133, alpha//2), outline=(255, 222, 146, alpha), width=1)
    scene = script.scenes[beat]
    chart = scene.chart_data
    active = next(((onset, slot) for onset, slot in reversed(reveals) if onset <= absolute), None)
    headline_end = scene_frames(script.scenes[0].duration_seconds)
    if breakdown is not None:
        _price_breakdown_overlay(draw, stage, absolute, headline_end, breakdown)
    elif comparison is not None and (beat < 4 or not active):
        heading, entries = comparison
        _story_comparison_overlay(draw, stage, absolute, headline_end, heading, entries)
    elif active:
        onset, slot = active
        callout = chart["callouts"][slot]
        enter = _ease((absolute - onset + 1) / 8)
        y = 260 + round(12 * (1 - enter))
        gold = _mix((162, 124, 73), (255, 223, 159), enter)
        label = callout["label"].upper()
        amount_style = fit_text_to_box(callout["amount"], 750, 92, 120, 1)
        label_style = fit_text_to_box(label, 750, 57, 64, 1)
        half_width = (max(amount_style.width, label_style.width) + 76) // 2
        left, right = stage.center - half_width, stage.center + half_width
        draw.rounded_rectangle((left, y - 90, right, y + 90), radius=35, fill=(12, 15, 24, 231),
                               outline=(255, 223, 159, 160), width=2)
        paint_text(draw, (left, y - 78, right, y + 14), callout["amount"], amount_style.size,
                   gold, lines=1, center=True)
        paint_text(draw, (left, y + 15, right, y + 72), label, label_style.size,
                   "#F9F3E5", lines=1, center=True)
    if opening is not None and absolute >= cuts[-1] - 28:
        image = Image.blend(image, opening, _ease((absolute - (cuts[-1] - 28)) / 27))
    return image


def _render_storyboard(script: VideoScript, directory: Path, network: bool,
                       words: list[WordTiming] | None) -> list[Path]:
    asset_key = _storyboard_asset_key(script.topic)
    local_art = _local_story_art(asset_key, len(script.storyboard)) if asset_key else None
    if local_art is not None and not network:
        images, records = local_art
    else:
        images, records = _story_artwork(script, network=network)
        if local_art is not None:
            local_images, local_records = local_art
            for index, record in enumerate(records):
                if record["provider"] == "procedural":
                    images[index] = local_images[index]
                    records[index] = dict(local_records[index], fallback_reason=record["fallback_reason"])
    photo_credits = []
    if script.uses_comparison_edit and asset_key in {"rolex", "ferrari-f80", "costco-hot-dog"}:
        photos = LOCAL_STORYBOARDS.parent / "photos"
        if asset_key == "rolex":
            hero = photos / "how-rolex-makes-billions-selling-fewer-watches-every-year" / "122224235_hook.jpg"
            credit = {"title": "Rolex Datejust 16013.jpg", "artist": "anna2005", "license": "CC0",
                      "url": "https://commons.wikimedia.org/wiki/File:Rolex_Datejust_16013.jpg",
                      "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
        elif asset_key == "ferrari-f80":
            hero = photos / "ferrari-f80" / "mugello.jpg"
            credit = {"title": "FerrariF80.jpg", "artist": "Pauls.127", "license": "CC0",
                      "url": "https://commons.wikimedia.org/wiki/File:FerrariF80.jpg",
                      "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
        else:
            hero = photos / "costco-hot-dog" / "hamamatsu.jpg"
            credit = {"title": "Costco combo in Hamamatsu, Japan", "artist": "Saimmx", "license": "CC0",
                      "url": "https://commons.wikimedia.org/wiki/File:20251023_171645_Hamamatsu_Costco_Hot_Dog_and_drink.jpg",
                      "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
        if hero.is_file():
            with Image.open(hero) as source:
                opener = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), SHORTS_SIZE,
                                      Image.Resampling.LANCZOS)
            for index in (0, len(images) - 1):
                images[index] = opener
                records[index] = {"provider": "Wikimedia Commons", "asset": credit["url"], "fallback_reason": None}
            photo_credits.append(credit)
    if asset_key == "ferrari-f80" and not script.uses_comparison_edit:
        # Keep the hands in the envelope shot clear of the caption pill.
        width, height = SHORTS_SIZE
        scale = 1.30
        inset = (width - width / scale) / 2
        images[5] = images[5].resize(SHORTS_SIZE, Image.Resampling.LANCZOS,
                                     box=(inset, 0, width - inset, height / scale))
    cuts = script.storyboard_frames
    reveals = story_reveal_frames(script, words)
    breakdown = None
    if script.uses_latte_edit:
        events = [(frame, script.scenes[beat].chart_data["callouts"][slot])
                  for beat, changes in enumerate(reveals) if beat
                  for frame, slot in changes]
        total = sum(float(callout["amount"][1:].replace(",", "")) for _, callout in events)
        breakdown = [(frame, callout, float(callout["amount"][1:].replace(",", "")) / total)
                     for frame, callout in events]
    comparison = None
    if script.uses_comparison_edit:
        headings = {
            "rolex": ("FEWER WATCHES", "$13B IN ESTIMATED SALES"),
            "ferrari-f80": ("$3.9M FERRARI", "SOLD OUT BEFORE REVEAL"),
            "costco-hot-dog": ("NEW DRINK OPTION", "STILL $1.50"),
        }
        reviewed = REVIEWED_SHORTS.get(script.topic.casefold())
        if heading := (reviewed.heading if reviewed else headings.get(asset_key)):
            entries = [(frame, script.scenes[beat].chart_data["callouts"][slot])
                       for beat in (1, 2) for frame, slot in reveals[beat]]
            comparison = (heading, entries)
    images[0] = ImageEnhance.Contrast(ImageEnhance.Brightness(images[0]).enhance(1.22)).enhance(1.10)
    if PRODUCT_PHOTO_STYLE in script.storyboard[0].illustration_prompt:
        # Lift the studio blacks enough to retain the backdrop at the frame edges.
        studio_floor = [12 + round(level * 243 / 255) for level in range(256)]
        images = [image.point(studio_floor * 3) for image in images]
    if breakdown is not None or comparison is not None:
        width, height = SHORTS_SIZE
        shift = 144
        blend_height = 180
        mask = Image.new("L", (width, height - shift), 255)
        feather = Image.linear_gradient("L").rotate(180).resize((width, blend_height))
        mask.paste(feather, (0, height - shift - blend_height))
        raised = []
        for image in images:
            # Reframe the subject above the rail and feather into the original backdrop.
            plate = image.filter(ImageFilter.GaussianBlur(25))
            plate.paste(image.crop((0, shift, width, height)), (0, 0), mask)
            raised.append(plate)
        images = raised
    vignette = _short_vignette(1050, 1550)
    # Keep a dark floor so encoding preserves detail in nearly black source art.
    shadow = Image.new("RGB", SHORTS_SIZE, (12, 14, 21))
    rng = np.random.default_rng(2411)
    particles = [(rng.uniform(80, 1010), rng.uniform(0, 850), rng.choice([2, 3, 5]),
                  rng.uniform(22, 64), rng.uniform(0, math.tau)) for _ in range(10)]
    if breakdown is not None or comparison is not None:
        particles = []
    opening = _story_frame(script, 0, 0, images, cuts, [], vignette, shadow, particles, None, breakdown, comparison)
    clips, start = [], 0
    for beat, scene in enumerate(script.scenes):
        count = scene_frames(scene.duration_seconds)
        frames = (_story_frame(script, beat, start + frame, images, cuts, reveals[beat],
                               vignette, shadow, particles, opening, breakdown, comparison).tobytes()
                  for frame in range(count))
        clips.append(render_scene(scene, directory / f"scene_{beat:02d}.mp4", source_frames=frames))
        start += count
    (directory / "visual_plan.json").write_text(json.dumps({
        "logos": {}, "photo_credits": photo_credits, "pattern_interrupt_frames": cuts[:-1],
        "camera_reversal_frames": [(a + b) // 2 for a, b in zip(cuts, cuts[1:])],
        "callout_reveal_frames": [[frame, script.scenes[index].chart_data["callouts"][slot]["amount"]]
                                  for index, events in enumerate(reveals) for frame, slot in events],
        "storyboard": [dict(record, start_frame=begin, frames=end-begin)
                       for record, begin, end in zip(records, cuts[:-1], cuts[1:], strict=True)],
    }, indent=2), encoding="utf-8")
    return clips


def _price_card(stage: Stage, scene: Scene, cut: ShortCut, alternate: bool, elapsed: float) -> Image.Image:
    chart = scene.chart_data
    accent = "#FFD565" if alternate else "#9CEEDB"
    backdrop = ("#604225", "#233D52") if alternate else ("#1D5754", "#244169")
    image = _spotlight((stage.width, stage.height), *backdrop).copy()
    draw = ImageDraw.Draw(image)
    left, right, y = stage.left, stage.right, stage.y
    draw.rounded_rectangle((left, y(.083), right, y(.489)), 48, fill="#0B1725", outline=accent, width=3)
    draw.rounded_rectangle((left + 32, y(.11), left + 122, y(.117)), 6, fill=accent)
    inset_left, inset_right = left + 32, right - 32
    headline = (inset_left, y(.134), inset_right, y(.237))
    if cut.callout is None:
        paint_text(draw, (inset_left, y(.17), inset_right, y(.401)), chart["title"], 112, "#F7FAFF", center=True)
    else:
        callout = chart["callouts"][cut.callout]
        paint_text(draw, headline, chart["title"], 74, "#F7FAFF", center=True)
        phase = min(1, elapsed / .30)
        scale = 1 + .15 * math.sin(math.pi * phase) * (1 - phase) if cut.pop else 1
        paint_text(draw, (inset_left, y(.24), inset_right, y(.388)),
                   callout["amount"], round(192 * scale), accent, lines=1, center=True)
        paint_text(draw, (inset_left, y(.394), inset_right, y(.475)),
                   callout["label"], 70, "#F7FAFF", center=True)
    paint_text(draw, (left, y(.647), right, y(.734)), chart["source_note"], 64, "#D6E3EB", center=True)
    return image


def _price_frame(stage: Stage, scene: Scene, look: Editorial, frame: int) -> Image.Image:
    cuts = SHORT_CUTS[look.price_beat]
    cut_index = bisect_right([scene_frames(cut.seconds) for cut in cuts], frame) - 1
    cut = cuts[cut_index]
    elapsed = (frame - scene_frames(cut.seconds)) / FPS
    if cut.reprise:
        assert look.loop_opening is not None
        opening = _price_card(stage, look.loop_opening, SHORT_CUTS[0][0], False, 0)
        if elapsed >= .22:
            return opening
        payoff = _price_card(stage, scene, cuts[cut_index - 1], False, 1)
        return Image.blend(payoff, opening, _ease(elapsed / .22))

    image = _price_card(stage, scene, cut, (look.price_beat + cut_index) % 2 == 1, elapsed)
    follow = frame - scene_frames(SHORT_FOLLOW_OFFSET)
    if look.price_beat == SHORT_FOLLOW_BEAT and 0 <= follow < FPS:
        draw = ImageDraw.Draw(image)
        left, right = stage.center - 360, stage.center + 360
        top, bottom = stage.y(.594), stage.y(.648)
        draw.rounded_rectangle((left, top, right, bottom), 44, fill="#1B3540", outline="#9CEEDB", width=2)
        paint_text(draw, (left + 24, top, right - 24, bottom), "Follow @MetricFlowHQ",
                   62, "#F7FAFF", lines=1, center=True)
    return image


def render_frame(scene: Scene, size: tuple[int, int], progress: float, clock: float = 0,
                 brands: tuple[Brand, Brand] | None = None,
                 history: dict[tuple[str, str], list[float]] | None = None,
                 opening: bool = False, *, beat: VisualBeat | None = None,
                 overall: float = 0, look: Editorial | None = None) -> Image.Image:
    stage = Stage(*size, clock)
    if look and scene.visual_type == SHORT_VISUAL:
        return _price_frame(Stage(*size), scene, look, round(progress * (scene_frames(scene.duration_seconds) - 1)))
    if look and scene.visual_type == "consumer_price":
        return _consumer_frame(stage, scene, look, progress, overall)
    if scene.visual_type in DOCUMENTARY_VISUALS:
        return _documentary_frame(Stage(*size), scene, look or Editorial(
            "documentary_graphic", "#EACE84", scene.chart_data["source_note"]), progress)
    explainer = scene.visual_type in EXPLAINER_VISUALS
    if explainer:
        subjects = tuple(_brand(label, i % 2) for i, label in enumerate(scene.chart_data["brands"]))
        brands = (subjects[0], subjects[-1])
    if brands is None:
        chart = scene.chart_data
        labels = chart.get("labels") or [chart.get("left_label", "Side A"), chart.get("right_label", "Side B")]
        brands = (_brand(labels[0], 0), _brand(labels[1], 1))
    if look and look.kind == "kinetic_hook" and size == SHORTS_SIZE:
        return _kinetic_hook(stage, look, brands[0], clock)
    palette = brands if look is None else (Brand(brands[0].name,look.accent,brands[0].asset),brands[1])
    image = _launch_plate(size, palette).copy() if look and look.lead else _background(stage, palette, clock)
    if look and not look.lead:
        image = Image.blend(image, _paper(size), .032)
    draw = ImageDraw.Draw(image)
    if look and look.lead and look.kind in {"launch_hook", "launch_alt", "launch_reveal"}:
        canvas = Canvas(draw,stage,look.accent)
        if look.kind == "launch_reveal":
            launch_payoff(canvas,look.lead,clock,look.hits[0])
        else:
            launch_opening(canvas,look.lead,clock,look.total_frames,"b" if look.kind == "launch_alt" else "a")
        return image
    if look and look.kind in IPHONE_BEATS:
        _iphone_scene(image, draw, stage, progress, look)
        return image
    if look and look.kind in PHOTO_TEMPLATES | {"map_spotlight","stamp_reveal","pictogram_scale"}:
        _editorial_scene(image, draw, stage, scene, progress, brands, look)
    elif explainer:
        if look:
            subjects = (Brand(subjects[0].name,look.accent,subjects[0].asset),*subjects[1:])
        _explainer_scene(image, draw, stage, scene, progress, subjects, editorial=look is not None)
    elif beat and beat.kind == "race":
        _bar_scene(image, draw, stage, beat.snapshots[-1], progress, history or {})
    elif beat and beat.kind == "growth":
        _growth_scene(image, draw, stage, beat.snapshots, progress)
    elif beat and beat.kind == "spotlight":
        _spotlight_scene(image, draw, stage, scene, beat, progress, brands)
    elif beat and beat.kind == "finale":
        _finale_scene(image, draw, stage, scene, beat, progress)
    elif not beat and scene.visual_type == "bar_chart_race":
        _bar_scene(image, draw, stage, scene, progress, history or {})
    elif not beat and scene.visual_type == "kpi_split":
        _kpi_scene(image, draw, stage, scene, progress)
    else:
        if scene.visual_type != "hook_title":
            data = scene.chart_data
            names = " vs ".join(brand.name.upper() for brand in brands)
            scene = Scene(scene.narration, "hook_title",
                          {"title": names, "subtitle": data.get("title", data.get("metric", "HEAD TO HEAD"))},
                          scene.sfx, scene.duration_seconds)
        _title_scene(image, draw, stage, scene, progress, brands, opening)
    if look and not look.lead:
        x0,x1 = stage.left,stage.right
        y0,y1 = stage.y(.038),stage.y(.080)
        draw.rounded_rectangle((x0,y0,x1,y1),radius=stage.s(15),fill="#101827",outline="#32435B")
        pulse = stage.s(6+3*(.5+.5*math.sin(clock*8)))
        x, y = x0+stage.s(24), (y0+y1)//2
        draw.ellipse((x-pulse,y-pulse,x+pulse,y+pulse),fill=look.accent)
        paint_text(draw, (x0+stage.s(49),y0+5,x1-10,y1-5),
                   f"SOURCE: {look.source}",stage.s(28),"#D5E0EF",lines=1)
    y = stage.y(.016 if not look else .025)
    draw.line((stage.left,y,stage.right,y), fill="#223249", width=stage.s(4))
    if overall > 0:
        end = stage.left + round((stage.right-stage.left) * min(1, overall))
        draw.line((stage.left,y,end,y), fill=brands[0].color, width=stage.s(4))
    return image


def _frames(scene: Scene, size: tuple[int, int], start_frame: int,
            brands: tuple[Brand, Brand] | None, history: dict[tuple[str, str], list[float]],
            beat: VisualBeat | None, total_frames: int, look: Editorial | None = None,
            previous: Image.Image | None = None, frame_limit: int | None = None) -> Iterator[bytes]:
    count = scene_frames(scene.duration_seconds)
    for frame in range(count if frame_limit is None else min(count, frame_limit)):
        absolute = start_frame+frame
        image = render_frame(scene, size, frame/max(count-1,1), absolute/FPS, brands, history,
                             start_frame == 0, beat=beat, overall=absolute/max(1,total_frames-1), look=look)
        if look and look.hits:
            index = bisect_right(look.hits,absolute)-1
            if index >= 0:
                elapsed = (absolute-look.hits[index])/FPS
                if elapsed < .18:
                    phase = elapsed/.18
                    image = _camera(image, (.012+.032*math.sin(math.pi*phase))*(1-phase))
        if previous is not None and frame < round(.25*FPS):
            phase = frame/round(.25*FPS)
            image = Image.blend(_camera(previous,.045*phase), _camera(image,.038*(1-phase)), _ease(phase))
        yield image.tobytes()


def _render_documentary_scene(scene: Scene, path: Path, size: tuple[int, int], look: Editorial,
                              frame_limit: int | None) -> Path:
    layers = _documentary_layers(Stage(*size), scene, look)
    w, h = size
    frames = scene_frames(scene.duration_seconds)
    count = min(frame_limit, frames) if frame_limit is not None else frames
    if layers.strength:
        progress = f"on/{max(1, frames - 1)}"
        eased = f"({progress})*({progress})*(3-2*({progress}))"
        center = ".5"
        if look.motion == "zoom-in":
            zoom = f"1+{layers.strength}*({eased})"
        elif look.motion == "zoom-out":
            zoom = f"1+{layers.strength}*(1-({eased}))"
        else:
            zoom = str(1 + layers.strength * 1.23)
            center = f"1-({eased})" if look.motion == "pan-left" else eased
        animate = (f"scale={2*w}:{2*h}:flags=bicubic,zoompan=z='{zoom}':x='(iw-iw/zoom)*({center})':"
                   f"y='(ih-ih/zoom)/2':d={count}:s={w}x{h}:fps={FPS}")
    else:
        animate = f"tpad=stop_mode=clone:stop={count - 1}"
    with TemporaryDirectory(prefix="plate-", dir=path.parent) as temp:
        base, text = Path(temp) / "photo.png", Path(temp) / "type.png"
        layers.background.save(base, compress_level=1)
        layers.foreground.save(text, compress_level=1)
        inputs = ["-framerate", str(FPS), "-i", str(base), "-framerate", str(FPS), "-i", str(text)]
        graph = f"[0:v]{animate}[plate];[plate][1:v]overlay"
        raw_bar = None
        if layers.bar:
            bar = layers.bar
            inputs.extend(["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{bar.width}x{bar.height}",
                           "-framerate", str(FPS), "-i", "-"])
            x, y = layers.bar_origin
            graph += f"[type];[type][2:v]overlay=x={x}:y={y}"
            raw_bar = b"".join(_bar_frame(bar, i / max(1, frames - 1)).tobytes() for i in range(count))
        command = [ffmpeg_path(), "-y", "-loglevel", "error", "-filter_complex_threads", "2", *inputs,
                   "-filter_complex", graph, "-frames:v", str(count), "-an", "-c:v", "libx264",
                   "-preset", "ultrafast", "-threads", "3", "-crf", "18", "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart"]
        with atomic_mp4(path) as staging:
            subprocess.run([*command, str(staging)], input=raw_bar, check=True)
    return path


def render_scene(scene: Scene, path: Path, mode: str = "shorts", *, start_frame: int = 0,
                 brands: tuple[Brand, Brand] | None = None,
                 history: dict[tuple[str, str], list[float]] | None = None,
                 beat: VisualBeat | None = None, total_frames: int | None = None,
                 look: Editorial | None = None, previous: Image.Image | None = None,
                 frame_limit: int | None = None, source_frames: Iterator[bytes] | None = None) -> Path:
    size = SHORTS_SIZE if mode == "shorts" else LONG_SIZE
    path.parent.mkdir(parents=True, exist_ok=True)
    if scene.visual_type in DOCUMENTARY_VISUALS and look:
        return _render_documentary_scene(scene, path, size, look, frame_limit)
    command = [ffmpeg_path(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{size[0]}x{size[1]}", "-framerate", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "ultrafast", "-threads", "3", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    with atomic_mp4(path) as staging:
        with subprocess.Popen([*command, str(staging)], stdin=subprocess.PIPE) as process:
            try:
                assert process.stdin is not None
                total = total_frames or scene_frames(scene.duration_seconds)
                frames = source_frames if source_frames is not None else _frames(
                    scene, size, start_frame, brands, history or {}, beat, total, look, previous, frame_limit)
                for frame in frames:
                    process.stdin.write(frame)
                process.stdin.close()
            except BaseException:
                if process.poll() is None:
                    process.kill()
                raise
            if process.wait():
                raise RuntimeError(f"FFmpeg visual encoder failed for {path.name}")
    return path


@dataclass(frozen=True)
class SceneShot:
    start_frame: int
    beat: VisualBeat
    look: Editorial
    history: dict[tuple[str, str], list[float]]


def _plan_documentary(script: VideoScript, network: bool) -> tuple[tuple[Brand, Brand], list[SceneShot], dict]:
    queries = {index: scene.image_query for index, scene in enumerate(script.scenes)
               if scene.visual_type != "documentary_graphic"}
    photos = fetch_scene_photos(queries, network=network,
                                fallbacks={index: ROLEX_PHOTO_SEARCHES.get(query, "") for index, query in queries.items()})
    credits = [credit for _, credit in photos.values()]
    audit_scene_photos(credits)
    missing = [index for index in queries if index not in photos]
    if network and len(credits) < min(40, len(queries)):
        detail = ", ".join(f"{index + 1}: {queries[index]}" for index in missing)
        raise RuntimeError(f"Found only {len(credits)} distinct documentary photos. Missing beats: {detail}")
    chapters = {chapter.scene_index: chapter.title for chapter in script.chapters}
    shots, assignments, motions, cursor, photo_index = [], [], [], 0, 0
    chapter = ""
    for index, scene in enumerate(script.scenes):
        chapter = chapters.get(index, chapter)
        path, credit = photos.get(index, (None, None))
        motion = PHOTO_MOTIONS[photo_index % len(PHOTO_MOTIONS)] if path else None
        kind = scene.visual_type if path else "documentary_graphic"
        source = scene.chart_data["source_note"]
        if credit:
            source = f"Photo: {credit['title'].rsplit('.', 1)[0].replace('_', ' ')}"
            if credit["artist"]:
                source += f" · {credit['artist']}"
            photo_index += 1
        look = Editorial(kind, "#F3D279", source, motion=motion or "zoom-in", photo_path=path, chapter=chapter)
        shots.append(SceneShot(cursor, VisualBeat(kind, (), 0), look, {}))
        assignments.append([path.name] if path else [])
        motions.append(motion)
        cursor += scene_frames(scene.duration_seconds)
    brand = _brand("Documentary", 0)
    return (brand, brand), shots, {"logos": {}, "scenes": [shot.look.kind for shot in shots],
                                   "scene_photos": assignments, "photo_motion": motions,
                                   "missing_photo_scenes": missing, "photo_credits": credits}


def _plan_consumer(script: VideoScript, network: bool) -> tuple[tuple[Brand, Brand], list[SceneShot], dict]:
    topic = consumer_topic(script.topic)
    story = CONSUMER_STORIES[topic]
    brand = _brand(story.brand, 0)
    queries = {index: scene.image_query for index, scene in enumerate(script.scenes[:-1]) if scene.image_query}
    if not queries:
        queries = {index: scene.image_query for index, scene in enumerate(consumer_script(script.topic).scenes[:-1])
                   if index < len(script.scenes) - 1}
    options = TOPIC_QUERIES[topic]
    fallbacks = {index: ROLEX_PHOTO_SEARCHES.get(query, options[index % len(options)])
                 for index, query in queries.items()}
    photos = fetch_scene_photos(queries, network=network, fallbacks=fallbacks)
    credits = [credit for _, credit in photos.values()]
    audit_scene_photos(credits)
    if network and (0 not in photos or len(photos) < 6):
        raise RuntimeError(f"Need a cover and at least six distinct licensed photos, found {len(photos)} for {script.topic}")
    if scene_frames(script.scenes[-1].duration_seconds) < scene_frames(OUTRO_SECONDS):
        raise RuntimeError(f"The closing scene is too short for the subscribe cue in {script.topic}")
    cursor, shots, scene_photos, motions, photo_index = 0, [], [], [], 0
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    for index, scene in enumerate(script.scenes):
        kind = "consumer_opening" if index == 0 else "consumer_close" if index == len(script.scenes) - 1 else "consumer_body"
        path, _ = photos.get(index, (None, None))
        motion = PHOTO_MOTIONS[photo_index % len(PHOTO_MOTIONS)] if path else None
        photo_index += int(path is not None)
        look = Editorial(kind, "#9CEEDB", story.source, lead=story.brand, total_frames=total,
                         motion=motion or "zoom-in", photo_path=path)
        shots.append(SceneShot(cursor, VisualBeat(kind, (), 0), look, {}))
        scene_photos.append([path.name] if path else [])
        motions.append(motion)
        cursor += scene_frames(scene.duration_seconds)
    plan = {"logos": {}, "scenes": [shot.look.kind for shot in shots], "mood": "consumer",
            "number_punch_frames": [], "scene_photos": scene_photos, "photo_motion": motions, "source": story.source,
            "subscribe_badge": {"handle": "@MetricFlowHQ", "start_frame": total - scene_frames(OUTRO_SECONDS),
                                "frames": scene_frames(OUTRO_SECONDS)},
            "photo_credits": credits}
    return (brand, brand), shots, plan


def plan_render(script: VideoScript, *, fetch_logos: bool = False,
                words: list[WordTiming] | None = None, mode: str = "shorts") -> tuple[tuple[Brand, Brand], list[SceneShot], dict]:
    if script.chapters:
        return _plan_documentary(script, fetch_logos)
    if mode == "shorts" and script.is_price_short:
        brand = _brand("MetricFlow", 0)
        shots, cuts, punches = [], [], []
        cursor = 0
        for index, scene in enumerate(script.scenes):
            look = Editorial(SHORT_VISUAL, "#9CEEDB", scene.chart_data["source_note"], lead=brand.name,
                             price_beat=index, loop_opening=script.scenes[0])
            shots.append(SceneShot(cursor, VisualBeat(SHORT_VISUAL, (), 0), look, {}))
            for cut in SHORT_CUTS[index]:
                frame = cursor + scene_frames(cut.seconds)
                cuts.append(frame)
                if cut.pop:
                    punches.append(frame)
            cursor += scene_frames(scene.duration_seconds)
        follow = shots[SHORT_FOLLOW_BEAT].start_frame + scene_frames(SHORT_FOLLOW_OFFSET)
        return (brand, brand), shots, {
            "logos": {}, "scenes": [SHORT_VISUAL] * len(shots), "photo_credits": [],
            "pattern_interrupt_frames": cuts, "number_punch_frames": punches,
            "follow_badge": {"handle": "@MetricFlowHQ", "start_frame": follow, "frames": FPS},
        }
    if mode == "shorts" and script.scenes[0].visual_type == "consumer_price":
        return _plan_consumer(script, fetch_logos)
    battle = get_battle(script.topic)
    labels = [battle.left, battle.right] if battle else next(
        (scene.chart_data["labels"] for scene in script.scenes if scene.visual_type == "bar_chart_race"),
        ["Side A", "Side B"],
    )
    brands = (_brand(labels[0], 0), _brand(labels[1], 1))
    beats = visual_beats(script)
    slugs = set() if all(scene.visual_type in EXPLAINER_VISUALS for scene in script.scenes) else {brand.asset for brand in brands}
    for beat in beats:
        for point in beat.snapshots:
            slugs.update(brand.asset for brand in _pair(point))
    for scene in script.scenes:
        if scene.visual_type in EXPLAINER_VISUALS:
            slugs.update(_brand(label, i % 2).asset for i, label in enumerate(scene.chart_data["brands"]))
        if scene.visual_type == "kpi_split":
            slugs.update(_brand(scene.chart_data[f"{side}_label"], i).asset
                         for i, side in enumerate(("left", "right")))
    logo_assets = preload_logos(slugs, network=fetch_logos)
    _logo_original.cache_clear()
    _icon.cache_clear()
    story = get_story(script.topic)
    week_two = get_week_two(script.topic)
    lead = story.brands[0] if story else ""
    iphone = lead == "Apple"
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    per_scene = {}
    if not story and not week_two and not battle:
        queries = {index: script.scenes[index].image_query for index in (0, 3)
                   if index < len(script.scenes) and script.scenes[index].image_query}
        per_scene = fetch_scene_photos(queries, network=fetch_logos)
    assets = tuple(per_scene.values()) if per_scene else fetch_photos(script.topic, network=fetch_logos)
    caption = LAUNCH_PHOTO_HOOKS.get(lead)
    covers = sorted(assets, key=lambda entry: caption[0] not in entry[1]["title"].casefold()) if caption else assets
    hook_asset = next(((path, path.with_name(credit["hook_file"]), credit["title"].casefold()) for path, credit in covers
                       if credit.get("hook_file") and Path(credit["hook_file"]).name == credit["hook_file"]
                       and path.with_name(credit["hook_file"]).is_file()), None)
    if 0 in per_scene:
        path, credit = per_scene[0]
        hook_asset = (path, path, credit["title"].casefold())
    if mode == "shorts" and fetch_logos and not hook_asset:
        raise RuntimeError(f"No attributed cover photo available for {script.topic}")
    hook_text = caption[1] if caption else photo_hook_text(script.topic, script.hook)
    shots, used, cursor = [], set(), 0
    scene_photos = []
    mood = STORY_MOODS.get(lead, "shock" if re.search(r"loss|crash|gap",script.topic,re.I) else "growth")
    if iphone:
        mood = "scale"
    source = {"Apple":"APPLE / TEARDOWN ESTIMATE","Nvidia":"SEC / MARKET DATA","Amazon":"SEC / FY2025",
              "Starbucks":"STARBUCKS FY2025","Costco":"COSTCO FILINGS","Ferrari":"COMPANY FILINGS / ECB",
              "OpenAI":"UBS / REUTERS ESTIMATES"}.get(lead,"ILLUSTRATIVE DATA" if not fetch_logos else "SEE SOURCE NOTES")
    if week_two:
        source = {"McDonald's":"MCDONALD’S · JUNE 2024", "Microsoft":"MICROSOFT ANNUAL REPORTS",
                  "Visa":"VISA FY2025 10-K", "OpenAI":"OPENAI · JULY 2025",
                  "Spotify":"SPOTIFY FY2025 20-F", "Netflix":"SEC FILINGS · 2007–2012",
                  "Walmart":"WALMART FY2026"}[week_two.brands[0]]
    hits = {index: tuple(sorted({math.floor(word.start*FPS+1e-7) for word in words or []
                                if word.scene_index == index and numeric_word(word.text)}))
            for index in range(len(script.scenes))}
    for index, (scene, beat) in enumerate(zip(script.scenes,beats,strict=True)):
        photos, labels = [], []
        requested = PHOTO_BEATS.get(lead, {}).get(index, ())
        if not story and index == 0 and assets and not (mode == "shorts" and hook_asset):
            requested = ((assets[0][1]["title"].casefold(), ""),)
        if index == 3 and index in per_scene:
            requested = ((per_scene[index][1]["title"].casefold(), ""),)
        elif not story and index == 3 and len(assets) > 1:
            requested = ((assets[1][1]["title"].casefold(), ""),)
        for needle, label in requested:
            match = next(((path, credit) for path, credit in assets
                          if needle in credit["title"].casefold() and path not in used), None)
            if match:
                path, _ = match
                photos.append(path)
                labels.append(label)
                used.add(path)
        kind = beat.kind
        if iphone:
            kind = IPHONE_BEATS[index]
        elif lead and index == 0:
            kind = "launch_hook"
        elif lead and index == REVEALS[lead][0]:
            kind = "launch_reveal"
        elif photos:
            kind = "photo_handoff" if len(photos) == 2 else "photo_callout"
        elif scene.visual_type == "scale_shock" and index in {2,3,5,6}:
            kind = "pictogram_scale"
        elif (lead, index) == ("Costco", 3):
            kind = "stamp_reveal"
        if lead:
            hits[index] = (reveal_frame(words or [],cursor,scene.duration_seconds,lead),) if index == REVEALS[lead][0] else ()
        look = Editorial(kind, MOODS[mood], source, tuple(map(_photo_plate, photos)), hits[index],
                         tuple(labels) if all(labels) else (), lead or None, total)
        if mode == "shorts" and index == 0 and hook_asset:
            plate, hook_path, photo_title = hook_asset
            used.add(plate)
            photos = [hook_path]
            hits[index] = ()
            center_x = next((value for prefix, value in HOOK_CROP_X.items() if photo_title.startswith(prefix)), .5)
            look = Editorial("kinetic_hook", MOODS[mood], source, (_hook_photo(hook_path, center_x),),
                             lead=lead or None, total_frames=total, hook_text=hook_text)
        scene_photos.append([path.name for path in photos])
        history = {}
        for point in beat.snapshots[:-1]:
            data = point.chart_data
            for label, value in zip(data["labels"], data["values"], strict=True):
                history.setdefault((_key(clean_entity(label)), data["unit"]), []).append(value)
        shots.append(SceneShot(cursor, beat, look, history))
        cursor += scene_frames(scene.duration_seconds)
    plan = {"logos": logo_assets, "scenes": [shot.look.kind for shot in shots], "mood": mood,
            "number_punch_frames": sorted({frame for frames in hits.values() for frame in frames}),
            "scene_photos": scene_photos, "photo_credits": [credit for path,credit in assets if path in used]}
    return brands, shots, plan


def transition_frame(script: VideoScript, shots: list[SceneShot], index: int, size: tuple[int, int],
                     brands: tuple[Brand, Brand], total: int) -> Image.Image | None:
    if index == 0 or script.chapters or shots[index].look.lead or shots[index].look.photos or shots[index-1].look.photos:
        return None
    frame = shots[index].start_frame-1
    previous = shots[index-1]
    return render_frame(script.scenes[index-1], size, 1, frame/FPS, brands, previous.history,
                        beat=previous.beat, look=previous.look, overall=frame/max(1,total-1))


def render_script(script: VideoScript, directory: Path, mode: str = "shorts",
                  *, fetch_logos: bool = False, words: list[WordTiming] | None = None) -> list[Path]:
    if mode == "shorts" and script.storyboard:
        directory.mkdir(parents=True, exist_ok=True)
        if script.is_micro_story:
            return _render_micro_story(script, directory, fetch_logos, words)
        return _render_storyboard(script, directory, fetch_logos, words)
    brands, shots, plan = plan_render(script, fetch_logos=fetch_logos, words=words, mode=mode)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "visual_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    size = SHORTS_SIZE if mode == "shorts" else LONG_SIZE
    def render(index: int) -> Path:
        scene, shot = script.scenes[index], shots[index]
        return render_scene(scene, directory / f"scene_{index:02d}.mp4", mode,
                            start_frame=shot.start_frame, brands=brands, history=shot.history,
                            beat=shot.beat, total_frames=total, look=shot.look,
                            previous=transition_frame(script, shots, index, size, brands, total))

    if not script.chapters:
        return [render(index) for index in range(len(shots))]
    clips = []
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="documentary-scene") as workers:
        try:
            for index, clip in enumerate(workers.map(render, range(len(shots))), 1):
                clips.append(clip)
                if index % 10 == 0 or index == len(shots):
                    print(f"  Rendered {index}/{len(shots)} documentary scenes", flush=True)
        except BaseException:
            workers.shutdown(cancel_futures=True)
            raise
    return clips
