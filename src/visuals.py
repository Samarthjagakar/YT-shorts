"""Branded motion graphics streamed as full-resolution RGB to local FFmpeg."""
from __future__ import annotations

import json
import math
import re
import subprocess
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterator

import numpy as np
from matplotlib.colors import to_rgb
from PIL import Image, ImageDraw, ImageOps

from .logos import logo_path, preload_logos
from .launch_pack import get_story
from .launch_visuals import Canvas, opening as launch_opening, payoff as launch_payoff
from .media_fetcher import fetch_photos
from .week_two import get_week_two, photo_hook_text
from .runtime import FPS, atomic_mp4, ffmpeg_path, scene_frames
from .scriptwriter import EXPLAINER_VISUALS, Scene, VideoScript
from .story_edits import BUILD_COST, GAP, IPHONE_BEATS, RETAIL_PRICE, REVEALS, reveal_frame
from .typography import paint_text
from .week1 import get_battle
from .voiceover import WordTiming, numeric_word

SHORTS_SIZE = (1080, 1920)
LONG_SIZE = (1920, 1080)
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


def render_frame(scene: Scene, size: tuple[int, int], progress: float, clock: float = 0,
                 brands: tuple[Brand, Brand] | None = None,
                 history: dict[tuple[str, str], list[float]] | None = None,
                 opening: bool = False, *, beat: VisualBeat | None = None,
                 overall: float = 0, look: Editorial | None = None) -> Image.Image:
    stage = Stage(*size, clock)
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


def render_scene(scene: Scene, path: Path, mode: str = "shorts", *, start_frame: int = 0,
                 brands: tuple[Brand, Brand] | None = None,
                 history: dict[tuple[str, str], list[float]] | None = None,
                 beat: VisualBeat | None = None, total_frames: int | None = None,
                 look: Editorial | None = None, previous: Image.Image | None = None,
                 frame_limit: int | None = None) -> Path:
    size = SHORTS_SIZE if mode == "shorts" else LONG_SIZE
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg_path(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{size[0]}x{size[1]}", "-framerate", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "ultrafast", "-threads", "3", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    with atomic_mp4(path) as staging:
        with subprocess.Popen([*command, str(staging)], stdin=subprocess.PIPE) as process:
            try:
                assert process.stdin is not None
                total = total_frames or scene_frames(scene.duration_seconds)
                for frame in _frames(scene, size, start_frame, brands, history or {}, beat, total, look, previous,
                                     frame_limit):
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


def plan_render(script: VideoScript, *, fetch_logos: bool = False,
                words: list[WordTiming] | None = None, mode: str = "shorts") -> tuple[tuple[Brand, Brand], list[SceneShot], dict]:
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
    lead = story.brands[0] if story else ""
    iphone = lead == "Apple"
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    assets = fetch_photos(script.topic, network=fetch_logos)
    caption = LAUNCH_PHOTO_HOOKS.get(lead)
    covers = sorted(assets, key=lambda entry: caption[0] not in entry[1]["title"].casefold()) if caption else assets
    hook_asset = next(((path, path.with_name(credit["hook_file"]), credit["title"].casefold()) for path, credit in covers
                       if credit.get("hook_file") and Path(credit["hook_file"]).name == credit["hook_file"]
                       and path.with_name(credit["hook_file"]).is_file()), None)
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
    if week_two := get_week_two(script.topic):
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
        if not story and index == 3 and len(assets) > 1:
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
    if index == 0 or shots[index].look.lead or shots[index].look.photos or shots[index-1].look.photos:
        return None
    frame = shots[index].start_frame-1
    previous = shots[index-1]
    return render_frame(script.scenes[index-1], size, 1, frame/FPS, brands, previous.history,
                        beat=previous.beat, look=previous.look, overall=frame/max(1,total-1))


def render_script(script: VideoScript, directory: Path, mode: str = "shorts",
                  *, fetch_logos: bool = False, words: list[WordTiming] | None = None) -> list[Path]:
    brands, shots, plan = plan_render(script, fetch_logos=fetch_logos, words=words, mode=mode)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "visual_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    size = SHORTS_SIZE if mode == "shorts" else LONG_SIZE
    clips = []
    for index, (scene, shot) in enumerate(zip(script.scenes, shots, strict=True)):
        clips.append(render_scene(scene, directory / f"scene_{index:02d}.mp4", mode,
                                  start_frame=shot.start_frame, brands=brands, history=shot.history,
                                  beat=shot.beat, total_frames=total, look=shot.look,
                                  previous=transition_frame(script, shots, index, size, brands, total)))
    return clips
