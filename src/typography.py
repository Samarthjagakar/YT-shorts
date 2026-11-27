"""Measured, full-text layouts shared by graphics and burned captions."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from PIL import ImageDraw, ImageFont


@lru_cache(maxsize=256)
def bold_font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("C:/Windows/Fonts/arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


@dataclass(frozen=True)
class TextLayout:
    lines: tuple[str, ...]
    size: int
    widths: tuple[int, ...]
    heights: tuple[int, ...]
    gap: int

    @property
    def width(self) -> int:
        return max(self.widths, default=0)

    @property
    def height(self) -> int:
        return sum(self.heights) + self.gap * max(0, len(self.lines) - 1)


@lru_cache(maxsize=4096)
def fit_text_to_box(text: str, width: int, height: int, preferred: int, max_lines: int = 2, *,
                    font_at: Callable[[int], ImageFont.FreeTypeFont] = bold_font) -> TextLayout:
    """Wrap at word breaks and shrink to the box while preserving the complete text."""
    words = text.split()
    if width <= 0 or height <= 0 or preferred < 1 or max_lines not in (1, 2):
        raise ValueError("Invalid text box")
    if not words:
        return TextLayout((), preferred, (), (), 0)
    candidates = [(" ".join(words),)]
    if max_lines == 2:
        candidates.extend((" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words)))
    # A binary search keeps layout cost small even for lengthy titles.
    low, high = 1, preferred
    chosen = None
    while low <= high:
        size = (low + high) // 2
        font = font_at(size)
        gap = max(2, round(.18 * size))
        fits = []
        for lines in candidates:
            boxes = [font.getbbox(line, anchor="lt") for line in lines]
            measured = TextLayout(lines, size, tuple(r - l for l, _, r, _ in boxes),
                                  tuple(b - t for _, t, _, b in boxes), gap)
            if measured.width <= width and measured.height <= height:
                fits.append(measured)
        if fits:
            chosen = min(fits, key=lambda option: (len(option.lines), max(option.widths) - min(option.widths)))
            low = size + 1
        else:
            high = size - 1
    if chosen is None:
        raise ValueError(f"Text cannot fit in {width}x{height}: {text!r}")
    return chosen


def paint_text(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str,
               preferred: int, color: str | tuple[int, int, int], *,
               lines: int = 2, center: bool = False,
               font_at: Callable[[int], ImageFont.FreeTypeFont] = bold_font) -> TextLayout:
    left, top, right, bottom = box
    layout = fit_text_to_box(text, right - left, bottom - top, preferred, lines, font_at=font_at)
    font = font_at(layout.size)
    y = top + (bottom - top - layout.height) // 2
    for line, width, height in zip(layout.lines, layout.widths, layout.heights, strict=True):
        x = left + ((right - left - width) // 2 if center else 0)
        offset, _, _, _ = font.getbbox(line, anchor="lt")
        draw.text((x - offset, y), line, font=font, fill=color, anchor="lt")
        y += height + layout.gap
    return layout
