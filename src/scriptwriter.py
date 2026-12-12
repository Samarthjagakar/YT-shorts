"""Validated Cloudflare Workers AI script generation with an offline fixture."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from itertools import accumulate
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from .consumer_pack import (LOUIS_VUITTON_TOPIC, SCENE_IMAGE_QUERIES, STORIES as CONSUMER_STORIES,
                            SUBSCRIBE_LINE, TARGET_SECONDS, consumer_topic)
from .documentary import ROLEX_CHAPTERS, ROLEX_SHORT_QUERIES, ROLEX_SOURCES
from .launch_pack import get_story
from .week_two import get_week_two
from .runtime import FPS, scene_frames
from .week1 import get_battle

EXPLAINER_VISUALS = {"live_counter", "cost_breakdown", "wealth_race", "scale_shock", "bar_race", "finale"}
DOCUMENTARY_VISUALS = {"documentary_photo", "evidence_card", "documentary_graphic"}
SHORT_VISUAL = "price_short"
STORY_VISUAL = "story_short"
ILLUSTRATION_STYLE = "editorial dark-mode vector illustration, dramatic rim lighting, high contrast, no text"
SHORT_HOOK_SECONDS = 1.8
SHORT_BEAT_SECONDS = (SHORT_HOOK_SECONDS, 4.2, 6.0, 5.0, 5.0)
LEGACY_SHORT_BEAT_SECONDS = (2.5, 3.5, 6.0, 5.0, 5.0)
SHORT_DOLLARS = re.compile(r"\$(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d*)(?:\.\d{2})?(?![,.]?\w)")
SHORT_CONNECTORS = ("so", "which means", "that's why", "because")
SHORT_WORD = re.compile(r"\$[\d,.]+|[^\W_]+(?:['\u2019-][^\W_]+)*")
VISUALS = {SHORT_VISUAL, STORY_VISUAL, "hook_title", "bar_chart_race", "kpi_split", "consumer_price"} | EXPLAINER_VISUALS | DOCUMENTARY_VISUALS
DOCUMENTARY_CHAPTERS = 7
SCENES_PER_CHAPTER = 10
DOCUMENTARY_MIN_SCENES = 68
DOCUMENTARY_MAX_SCENES = 72
DOCUMENTARY_MIN_SECONDS = 480
DOCUMENTARY_CUT = 7.1
SFX = {"none", "whoosh", "pop"}
PRIMARY_MODEL = "@cf/meta/llama-3.1-8b-instruct"
REPLACEMENT_MODEL = "@cf/google/gemma-4-26b-a4b-it"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class ScriptValidationError(ValueError):
    pass


def _search_words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’.-][^\W_]+)*", text)


def _valid_query(query: Any) -> bool:
    return isinstance(query, str) and len(query) <= 100 and 2 <= len(_search_words(query)) <= 4


def _styled_illustration(prompt: str) -> str:
    prompt = prompt.strip()
    if ILLUSTRATION_STYLE.casefold() in prompt.casefold():
        return prompt
    return f"{prompt.rstrip('.')}. {ILLUSTRATION_STYLE}."


def _beat_query(scene, subject: str) -> str:
    stop = set("about after also before does every from have here more most only over some than that their them then these they this those very was were what when where which will with would your".split())
    anchor = [word for word in _search_words(subject) if word.casefold() not in stop][:2]
    detail = []
    for word in _search_words(scene.narration):
        if len(word) >= 4 and word.casefold() not in stop and word.casefold() not in {
                term.casefold() for term in [*anchor, *detail]}:
            detail.append(word)
    return " ".join([*anchor, *detail, "editorial", "photograph"][:4])


@dataclass(frozen=True)
class Scene:
    narration: str
    visual_type: str
    chart_data: dict[str, Any]
    sfx: str = "none"
    duration_seconds: float = 3.0
    image_query: str = ""
    illustration_prompt: str = ""

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> "Scene":
        if not isinstance(raw, dict):
            raise ScriptValidationError(f"scenes[{index}] must be an object")
        missing = {"narration", "visual_type", "chart_data"} - raw.keys()
        if missing:
            raise ScriptValidationError(f"scenes[{index}] missing {sorted(missing)}")
        extra = raw.keys() - {"narration", "visual_type", "chart_data", "sfx", "duration_seconds", "image_query",
                              "illustration_prompt"}
        if extra:
            raise ScriptValidationError(f"scenes[{index}] unexpected fields {sorted(extra)}")
        narration, kind, chart = raw["narration"], raw["visual_type"], raw["chart_data"]
        sfx, duration = raw.get("sfx", "none"), raw.get("duration_seconds", 3.0)
        if not isinstance(narration, str) or not narration.strip():
            raise ScriptValidationError(f"scenes[{index}].narration must be non-empty")
        if not isinstance(kind, str) or kind not in VISUALS:
            raise ScriptValidationError(f"scenes[{index}].visual_type invalid")
        if not isinstance(chart, dict):
            raise ScriptValidationError(f"scenes[{index}].chart_data must be an object")
        if not isinstance(sfx, str) or sfx not in SFX:
            raise ScriptValidationError(f"scenes[{index}].sfx invalid")
        if type(duration) not in (int, float) or not 0 < duration <= 60:
            raise ScriptValidationError(f"scenes[{index}].duration_seconds must be positive and at most 60")
        _validate_chart(kind, chart, index)
        query = raw.get("image_query", "")
        if query != "" and not _valid_query(query):
            raise ScriptValidationError(f"scenes[{index}].image_query must contain 2–4 descriptive terms")
        illustration = raw.get("illustration_prompt", "")
        if not isinstance(illustration, str) or illustration and not 30 <= len(illustration.strip()) <= 900:
            raise ScriptValidationError(f"scenes[{index}].illustration_prompt must describe a concrete action")
        return cls(narration.strip(), kind, chart, sfx, float(duration), query.strip(),
                   _styled_illustration(illustration) if illustration else "")


@dataclass(frozen=True)
class Chapter:
    title: str
    scene_index: int


@dataclass(frozen=True)
class ShortCut:
    seconds: float
    callout: int | None = None
    pop: bool = False
    reprise: bool = False


@dataclass(frozen=True)
class IllustrationShot:
    illustration_prompt: str
    duration_seconds: float

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> "IllustrationShot":
        if (not isinstance(raw, dict) or raw.keys() != {"illustration_prompt", "duration_seconds"}
                or not isinstance(raw["illustration_prompt"], str)
                or not 30 <= len(raw["illustration_prompt"].strip()) <= 900
                or type(raw["duration_seconds"]) not in (int, float)
                or not (2.5 <= raw["duration_seconds"] <= 3.5
                        or index == 0 and raw["duration_seconds"] == SHORT_HOOK_SECONDS)):
            raise ScriptValidationError("Storyboard shots need a specific prompt and a 2.5–3.5s duration (1.8s opener)")
        return cls(_styled_illustration(raw["illustration_prompt"]), raw["duration_seconds"])


# The first cut in each row starts at the corresponding narration beat.
SHORT_CUTS = (
    (ShortCut(0, 0, pop=True),),
    (ShortCut(0), ShortCut(1.75)),
    (ShortCut(0, 0, pop=True), ShortCut(2, 0), ShortCut(4, 1, pop=True)),
    (ShortCut(0, 0, pop=True), ShortCut(2.5, 0)),
    (ShortCut(0, 0, pop=True), ShortCut(2.5, 0), ShortCut(4.4, reprise=True)),
)
SHORT_FOLLOW_BEAT = 4
SHORT_FOLLOW_OFFSET = 2.5


@dataclass(frozen=True)
class VideoScript:
    topic: str
    hook: str
    scenes: list[Scene]
    source: str = "mock"
    fallback_reason: str | None = None
    chapters: tuple[Chapter, ...] = ()
    sources: tuple[str, ...] = ()
    storyboard: tuple[IllustrationShot, ...] = ()

    @property
    def is_price_short(self) -> bool:
        return not self.chapters and bool(self.scenes) and self.scenes[0].visual_type == SHORT_VISUAL

    @property
    def is_retention_short(self) -> bool:
        return self.is_price_short or (bool(self.scenes) and self.scenes[0].visual_type == STORY_VISUAL)

    @property
    def storyboard_frames(self) -> list[int]:
        return list(accumulate((scene_frames(shot.duration_seconds) for shot in self.storyboard), initial=0))

    @property
    def chapter_frames(self) -> list[tuple[str, int, int]]:
        cuts = list(accumulate((scene_frames(scene.duration_seconds) for scene in self.scenes), initial=0))
        starts = [chapter.scene_index for chapter in self.chapters]
        return [(chapter.title, cuts[chapter.scene_index], cuts[end])
                for chapter, end in zip(self.chapters, [*starts[1:], len(self.scenes)])]

    @classmethod
    def from_dict(cls, raw: Any) -> "VideoScript":
        if not isinstance(raw, dict):
            raise ScriptValidationError("script root must be an object")
        extra = set(raw) - {"topic", "hook", "scenes", "chapters", "sources", "storyboard"}
        if extra:
            raise ScriptValidationError(f"unexpected root keys: {sorted(extra)}")
        topic, hook, scenes = raw.get("topic"), raw.get("hook"), raw.get("scenes")
        if not isinstance(topic, str) or not topic.strip():
            raise ScriptValidationError("topic must be non-empty")
        if not isinstance(hook, str) or not hook.strip():
            raise ScriptValidationError("hook must be non-empty")
        chapters = raw.get("chapters", [])
        if not isinstance(chapters, list):
            raise ScriptValidationError("chapters must be a list")
        minimum, maximum = (45, 60) if chapters else (3, 12)
        if not isinstance(scenes, list) or not (minimum <= len(scenes) <= maximum or
                chapters and DOCUMENTARY_MIN_SCENES <= len(scenes) <= DOCUMENTARY_MAX_SCENES):
            expected = "45–60 for legacy documentaries or 68–72 for new ones" if chapters else "3–12"
            raise ScriptValidationError(f"scenes must contain {expected} items")
        parsed = [Scene.from_dict(x, i) for i, x in enumerate(scenes)]
        markers = []
        for chapter in chapters:
            if (not isinstance(chapter, dict) or chapter.keys() != {"title", "scene_index"}
                    or not isinstance(chapter["title"], str) or not 1 <= len(chapter["title"].strip()) <= 75
                    or len(chapter["title"].splitlines()) != 1 or type(chapter["scene_index"]) is not int):
                raise ScriptValidationError("each chapter needs a short title and starting scene_index")
            markers.append(Chapter(chapter["title"].strip(), chapter["scene_index"]))
        if markers:
            indices = [chapter.scene_index for chapter in markers]
            if (len(indices) < 3 or indices[0] != 0 or indices != sorted(set(indices)) or indices[-1] >= len(parsed)
                    or any(scene.visual_type not in DOCUMENTARY_VISUALS or not scene.image_query for scene in parsed)
                    or sum(scene.visual_type != "documentary_graphic" for scene in parsed) < 40):
                raise ScriptValidationError("documentaries require ordered chapters, 40 photo beats, and a query for every beat")
        sources = raw.get("sources", [])
        if not isinstance(sources, list) or any(not isinstance(url, str) or not url.startswith("https://") for url in sources):
            raise ScriptValidationError("sources must be HTTPS URLs")
        storyboard = raw.get("storyboard", [])
        if not isinstance(storyboard, list):
            raise ScriptValidationError("The storyboard must be an ordered list of shots")
        shots = tuple(IllustrationShot.from_dict(shot, index) for index, shot in enumerate(storyboard))
        script = cls(topic.strip(), hook.strip(), parsed, chapters=tuple(markers), sources=tuple(sources), storyboard=shots)
        if shots and (not script.is_retention_short or len(shots) != 8 or any(not scene.illustration_prompt for scene in parsed)
                      or sum(scene_frames(shot.duration_seconds) for shot in shots) != scene_frames(sum(SHORT_BEAT_SECONDS))
                      or len({shot.illustration_prompt.casefold() for shot in shots}) != len(shots)):
            raise ScriptValidationError("The Short storyboard needs eight distinct shots totaling exactly 22 seconds")
        if any(scene.visual_type in {SHORT_VISUAL, STORY_VISUAL} for scene in parsed):
            _validate_price_short(script)
        return script

    def to_dict(self) -> dict[str, Any]:
        data = {"topic": self.topic, "hook": self.hook, "scenes": [asdict(scene) for scene in self.scenes]}
        if self.chapters:
            data["chapters"] = [asdict(chapter) for chapter in self.chapters]
        if self.sources:
            data["sources"] = list(self.sources)
        if self.storyboard:
            data["storyboard"] = [asdict(shot) for shot in self.storyboard]
        return data


def _validate_chart(kind: str, data: dict[str, Any], index: int) -> None:
    if kind in {SHORT_VISUAL, STORY_VISUAL}:
        if (data.keys() != {"title", "source_note", "callouts"}
                or not isinstance(data["title"], str) or not 1 <= len(data["title"].strip()) <= 44
                or not isinstance(data["source_note"], str) or not 1 <= len(data["source_note"].strip()) <= 64
                or not isinstance(data["callouts"], list) or len(data["callouts"]) > 2):
            raise ScriptValidationError(f"scenes[{index}] needs a short title, source note and up to two callouts")
        for callout in data["callouts"]:
            if (not isinstance(callout, dict) or callout.keys() not in ({"amount", "label"}, {"amount", "label", "cue"})
                    or not isinstance(callout["amount"], str) or not 1 <= len(callout["amount"]) <= 15
                    or kind == SHORT_VISUAL and not SHORT_DOLLARS.fullmatch(callout["amount"])
                    or not isinstance(callout["label"], str) or not 1 <= len(callout["label"].strip()) <= 40
                    or "cue" in callout and (not isinstance(callout["cue"], str) or not 1 <= len(callout["cue"]) <= 50)):
                raise ScriptValidationError(f"scenes[{index}] callouts need an exact dollar amount and a short label")
        return
    if kind in DOCUMENTARY_VISUALS:
        if data.keys() != {"title", "source_note"} or any(
                not isinstance(value, str) or not 1 <= len(value.strip()) <= 110 for value in data.values()):
            raise ScriptValidationError(f"scenes[{index}] needs a headline and a short source_note")
        return
    if kind in EXPLAINER_VISUALS:
        _validate_explainer(kind, data, index)
        return
    required = {
        "consumer_price": {"brand", "stat", "label"},
        "hook_title": {"title", "subtitle"},
        "bar_chart_race": {"title", "unit"},
        "kpi_split": {"metric", "left_label", "left_value", "right_label", "right_value"},
    }[kind]
    optional = {
        "consumer_price": set(),
        "hook_title": {"accent", "source_note"},
        "bar_chart_race": {"labels", "values", "source_note"},
        "kpi_split": {"footer", "source_note"},
    }[kind]
    for key in required | (data.keys() & {"footer", "source_note"}):
        if not isinstance(data.get(key), str) or not data[key].strip() or len(data[key]) > 160:
            raise ScriptValidationError(f"scenes[{index}].chart_data.{key} must be short text")
    if data.keys() - required - optional:
        raise ScriptValidationError(f"scenes[{index}].chart_data has unexpected fields")
    if "accent" in data and (not isinstance(data["accent"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", data["accent"])):
        raise ScriptValidationError(f"scenes[{index}] accent must be a hex color")
    if kind == "bar_chart_race":
        labels, values = data.get("labels"), data.get("values")
        if not isinstance(labels, list) or not isinstance(values, list) or len(labels) != 2 or len(values) != 2:
            raise ScriptValidationError(f"scenes[{index}] needs exactly two labels and values")
        if (not all(isinstance(x, str) and 0 < len(x.strip()) <= 32 for x in labels)
                or not all(type(x) in (int, float) and 0 <= x <= 1e18 for x in values)
                or max(values) == 0):
            raise ScriptValidationError(f"scenes[{index}] has invalid bar data")


def _validate_explainer(kind: str, data: dict[str, Any], index: int) -> None:
    def words(value, limit=100):
        return isinstance(value, str) and 0 < len(value.strip()) <= limit

    def number(value):
        return type(value) in (int, float) and 0 <= value <= 1e18

    def sequence(value, check, minimum, maximum):
        return isinstance(value, list) and minimum <= len(value) <= maximum and all(map(check, value))

    fields = {
        "live_counter": {"rate", "source_note"},
        "cost_breakdown": {"values", "labels", "unit", "source_note"},
        "scale_shock": {"values", "labels", "unit", "source_note"},
        "bar_race": {"values", "labels", "unit", "source_note"},
        "wealth_race": {"years", "series", "labels", "pins", "pin_indices", "source_note"},
        "finale": {"subtitle"},
    }[kind] | {"title", "brands"}
    actual = data.keys() - ({"reveal_until"} if kind == "wealth_race" else set())
    valid = (actual == fields and words(data.get("title"), 58)
             and sequence(data.get("brands"), lambda v: words(v, 25), 1, 3))
    if valid and "source_note" in fields:
        valid = words(data["source_note"], 100)
    if valid and "values" in fields:
        count = 4 if kind == "cost_breakdown" else 2 if kind == "bar_race" else 3
        valid = (sequence(data["values"], number, 2, count) and max(data["values"]) > 0
                 and sequence(data["labels"], lambda v: words(v, 32), len(data["values"]), len(data["values"]))
                 and words(data["unit"], 12))
    if valid and kind == "live_counter":
        valid = number(data["rate"]) and data["rate"] > 0
    if valid and kind == "finale":
        valid = words(data["subtitle"], 65)
    if valid and kind == "wealth_race":
        years = data["years"]
        reveal = data.get("reveal_until", 1)
        valid = (sequence(years, lambda v: type(v) is int and 1900 <= v <= 2200, 2, 30)
                 and years == sorted(set(years))
                 and sequence(data["series"], lambda row: sequence(row, number, len(years), len(years)), 2, 2)
                 and max(map(max, data["series"])) > 0
                 and sequence(data["labels"], lambda v: words(v, 25), 2, 2)
                 and sequence(data["pins"], lambda v: words(v, 20), 0, 4)
                 and sequence(data["pin_indices"], lambda v: type(v) is int and 0 <= v < len(years),
                              len(data["pins"]), len(data["pins"]))
                 and number(reveal) and 0 < reveal <= 1)
    if not valid:
        raise ScriptValidationError(f"scenes[{index}] has invalid {kind} chart data")


def consumer_script(topic: str, *, mock: bool = False, trailer: bool = False) -> VideoScript:
    story = CONSUMER_STORIES[consumer_topic(topic)]
    _, stat, label = story.beats[-1]
    outro = "Watch the full story on MetricFlow." if trailer else SUBSCRIBE_LINE
    beats = (*story.beats, (outro, stat, label))
    plan = [Scene(line, "consumer_price", {"brand": story.brand, "stat": value, "label": detail},
                  "pop" if index == 4 else "none",
                  3.4 if index == len(beats) - 1 else 3.2 if index == 0
                  else (TARGET_SECONDS - 6.6) / (len(beats) - 2))
            for index, (line, value, detail) in enumerate(beats)]
    if len(plan) != 9 or not all(5 <= len(scene.narration.split()) <= 12 for scene in plan):
        raise ScriptValidationError(f"Expected a hook, seven short body lines and one subscribe line for {topic}")
    queries = ROLEX_SHORT_QUERIES if story.brand == "Rolex" else SCENE_IMAGE_QUERIES.get(story.brand)
    if queries:
        plan = [replace(scene, image_query=query) for scene, query in zip(plan, queries, strict=True)]
    script = VideoScript(topic, plan[0].narration, plan)
    return replace(VideoScript.from_dict(script.to_dict()), source="mock" if mock else "consumer-reviewed")


def _parse_json(text: str, *, allow_array: bool = False) -> dict[str, Any] | list:
    fence = chr(96) * 3
    fenced = re.findall(f"{fence}(?:json)?\\s*(.*?)\\s*{fence}", text, re.I | re.S)
    decoder = json.JSONDecoder()
    for candidate in [*fenced, text]:
        opening = re.search(r"[\[{]" if allow_array else r"\{", candidate)
        start = opening.start() if opening else -1
        if start < 0:
            continue
        candidate = candidate[start:]
        # Strip dangling commas outside quoted strings.
        repaired = re.sub(r'("(?:\\.|[^"\\])*")|,\s*(?=[}\]])',
                          lambda match: match[1] or "", candidate)
        for version in (candidate, repaired):
            try:
                value, _ = decoder.raw_decode(version)
                if isinstance(value, dict) or allow_array and isinstance(value, list):
                    return value
            except json.JSONDecodeError:
                continue
    raise ScriptValidationError("model response did not contain a valid JSON object")


def mock_requested(mock: bool = False) -> bool:
    load_dotenv(ENV_FILE)
    return mock or os.getenv("MOCK_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def cloudflare_free_plan_confirmed() -> bool:
    return os.getenv("CF_WORKERS_FREE_PLAN", "").strip().lower() == "true"


def _validate_price_short(script: VideoScript) -> None:
    durations = tuple(scene.duration_seconds for scene in script.scenes)
    legacy = durations == LEGACY_SHORT_BEAT_SECONDS
    if (script.chapters or durations not in (SHORT_BEAT_SECONDS, LEGACY_SHORT_BEAT_SECONDS)
            or any(scene.visual_type != script.scenes[0].visual_type for scene in script.scenes)):
        raise ScriptValidationError("Shorts require five matching beats with a 1.8-second opener")
    if script.storyboard and script.storyboard_frames[1] != scene_frames(durations[0]):
        raise ScriptValidationError("The opening shot must cut at the end of beat one")
    lines = [scene.narration for scene in script.scenes]
    counts = [len(SHORT_WORD.findall(line)) for line in lines]
    hook_budget = (5, 9) if legacy else (8, 10)
    if not 52 <= sum(counts) <= 62 or any(not low <= count <= high for count, (low, high) in zip(
            counts, (hook_budget, (8, 13), (10, 18), (9, 16), (10, 16)), strict=True)):
        raise ScriptValidationError("Shorts need 52–62 narration words and an 8–10-word opening hook")
    if not legacy:
        hook_tokens = SHORT_WORD.findall(script.hook.casefold())
        for title in (script.topic, script.scenes[0].chart_data["title"]):
            title_tokens = SHORT_WORD.findall(title.casefold())
            if any(hook_tokens[i:i + len(title_tokens)] == title_tokens
                   for i in range(len(hook_tokens) - len(title_tokens) + 1)):
                raise ScriptValidationError("The hook must open mid-conflict without repeating the title")
    if (script.hook != lines[0] or script.is_price_short and not SHORT_DOLLARS.search(" ".join(lines[0].split()[:4]))
            or "?" in lines[0] or re.match(
            r"(welcome|hey|hi|imagine|did you know|have you ever wondered|today|let's)\b", lines[0], re.I)):
        raise ScriptValidationError("The hook must match beat one and open directly on the price contradiction")
    if script.is_price_short:
        for scene, count in zip(script.scenes, (1, 0, 2, 1, 1), strict=True):
            amounts = [callout["amount"] for callout in scene.chart_data["callouts"]]
            if len(amounts) != count or SHORT_DOLLARS.findall(scene.narration) != amounts:
                raise ScriptValidationError("The beats must speak their exact dollar callouts in order (1, 0, 2, 1, 1)")
        price, _, breakdown, other, payoff = [scene.chart_data["callouts"] for scene in script.scenes]

        def dollars(callout):
            return Decimal(callout["amount"][1:].replace(",", ""))
        if (dollars(payoff[0]) >= dollars(price[0])
                or abs(sum(map(dollars, [*breakdown, *other, *payoff])) - dollars(price[0])) > Decimal(".02")):
            raise ScriptValidationError("The three costs and the margin must reconcile to the price within two cents")
    elif not script.storyboard:
        raise ScriptValidationError("Illustrated stories require a storyboard")
    ending = lines[-1].casefold().replace("\u2019", "'")
    if not any(re.search(rf"[.!?] {re.escape(connector)}$", ending) for connector in (*SHORT_CONNECTORS, "that's how")):
        raise ScriptValidationError("The last sentence must stop on an unfinished connector with no trailing punctuation")
    if any("..." in line or "\u2026" in line for line in lines):
        raise ScriptValidationError("Avoid ellipses and authored pauses in Shorts")
    if re.search(r"\b(?:follow|subscribe)\b", ending):
        raise ScriptValidationError("Keep the follow cue visual and end the narration on the loop")


def _price_short(topic: str, beats: list, note: str, sources=()) -> VideoScript:
    scenes = [Scene(line, SHORT_VISUAL, {"title": title, "source_note": note,
                                        "callouts": [{"amount": amount, "label": label} for amount, label in values]},
                    "whoosh", seconds)
              for (line, title, values), seconds in zip(beats, SHORT_BEAT_SECONDS, strict=True)]
    return VideoScript.from_dict(VideoScript(topic, scenes[0].narration, scenes, sources=tuple(sources)).to_dict())


def _with_storyboard(script: VideoScript, prompts: tuple[str, ...]) -> VideoScript:
    shots = tuple(IllustrationShot(prompt, seconds) for prompt, seconds in zip(
        prompts, (SHORT_HOOK_SECONDS, 3.45, 2.75, 2.75, 2.75, 2.75, 2.75, 3.0), strict=True))
    scenes = [replace(scene, illustration_prompt=prompts[index])
              for scene, index in zip(script.scenes, (0, 1, 2, 4, 6), strict=True)]
    return VideoScript.from_dict(replace(script, scenes=scenes, storyboard=shots).to_dict())


def _sample_storyboard(script: VideoScript) -> VideoScript:
    subject = script.topic[:110]
    character = "A dark-haired shopkeeper in a teal work jacket with an amber cuff"
    actions = (
        f"{character} lifts the featured product onto a bright counter, framed by tall dark shelves",
        f"{character} leans forward to inspect a small pile of coins in an open till",
        "A worker in a rolled-sleeve teal jacket turns a brass gear at a production bench",
        "A courier in a teal cap carries a stack of sealed parcels in a loading bay",
        f"{character} weighs several small brass weights on a counter scale",
        f"{character} counts the remaining coins beside dark stockroom crates",
        f"{character} tilts an open palm holding a single gold coin into a spotlight",
        f"{character} reaches back toward the featured product on the bright shop counter",
    )
    return _with_storyboard(script, tuple(f"Context: {subject}. {action}." for action in actions))


def _rolex_short(topic: str) -> VideoScript:
    note = "2025 estimates · Morgan Stanley / LuxeConsult"
    data = (
        ("Rolex cut output and topped eleven billion francs.", "Fewer watches. Higher sales.",
         [("CHF 11B+", "Estimated sales", "eleven billion")]),
        ("Analysts estimate the watchmaker sold fewer pieces while its revenue climbed again.", "Fewer pieces", []),
        ("Morgan Stanley and LuxeConsult put Rolex at roughly one point one five million watches.",
         "How many watches?", [("1.15M", "Estimated watches", "one point one five")]),
        ("That's about two percent fewer watches. Yet estimated revenue climbed roughly four percent.",
         "Sales went the other way", [("−2%", "Estimated output", "two percent"),
                                       ("+4%", "Estimated sales growth", "four percent")]),
        ("The payoff was over eleven billion Swiss francs in estimated sales. That's how",
         "The Rolex payoff", [("CHF 11B+", "Estimated annual sales", "eleven billion")]),
    )
    scenes = [Scene(line, STORY_VISUAL, {"title": title, "source_note": note,
                                        "callouts": [{"amount": amount, "label": label, "cue": cue}
                                                     for amount, label, cue in values]},
                    "whoosh", length)
              for (line, title, values), length in zip(data, SHORT_BEAT_SECONDS, strict=True)]
    watchmaker = "The recurring Swiss watchmaker, swept-back dark hair, teal tailoring, rust-red cuff"
    prompts = (
        f"{watchmaker}, holds a gleaming gold wristwatch under a circular beam over a near-black boutique counter",
        f"{watchmaker}, raises a wrist to study a gold watch, with a mostly empty glass display case behind him",
        f"{watchmaker}, guides watch cases along a diagonal assembly rail in a shadowy Swiss workshop",
        "Macro view of brass and dark steel cogs turning inside a gold wristwatch, with a teal-lit gloved hand",
        f"{watchmaker}, lifts an almost empty velvet watch tray from his workbench, seen in profile",
        "A boutique customer in a rust coat reaches for a single gold watch while thin piles of gold coins rise behind the counter",
        f"{watchmaker}, looks toward tall stacks of gold coins beside a lone gold watch on blue velvet",
        f"{watchmaker}, turns a gold watch back toward the original circular spotlight above the boutique counter",
    )
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://www.hodinkee.com/articles/with-rolex-and-cartier-in-another-league-a-deep-dive-on-whos-making-gains-and-whos-feeling-pain-in-t",
    )), prompts)


def mock_script(topic: str) -> VideoScript:
    return _price_short(topic, [
        ("A $7 sale can leave just pocket change.", "The $7 sale", [("$7", "Sample selling price")]),
        ("The last number shows what survives after the everyday bills come due.",
         "What actually stays?", []),
        ("Running the shop takes $3.20 right away. Stock and delivery take another $2.15.",
         "Where the money goes", [("$3.20", "Shop operations"), ("$2.15", "Stock and delivery")]),
        ("Then overhead takes $1.10 out of whatever is still on the table.",
         "The next expense", [("$1.10", "Other overhead")]),
        ("That leaves only $0.55 in operating income on the whole sale. That's why",
         "The amount left", [("$0.55", "Operating income")]),
    ], "Illustrative price breakdown")


def _latte_short(topic: str) -> VideoScript:
    script = _price_short(topic, [
        ("A $7 latte can leave just pocket change.", "The $7 Starbucks latte", [("$7", "Illustrative selling price")]),
        ("Scale Starbucks' fiscal twenty twenty-five results to one cup. Watch what survives.",
         "What does Starbucks keep?", []),
        ("Store operations take $3.21 off the top. Product and distribution take another $2.19.",
         "The biggest costs", [("$3.21", "Store operations"), ("$2.19", "Product and distribution")]),
        ("Other operating costs net to $1.04. Now look at what Starbucks would keep.",
         "The remaining costs", [("$1.04", "Other costs, net")]),
        ("That's just $0.55 in operating income, under eight percent of the sale. That's why",
         "The operating margin", [("$0.55", "7.9% operating margin")]),
    ], "FY2025 company-wide figures scaled to $7", (
        "https://www.sec.gov/Archives/edgar/data/829224/000082922425000114/sbux-20250928.htm",
    ))
    barista = "The recurring barista in a cream shirt and forest-green apron"
    return _with_storyboard(script, (
        f"{barista} lifts a chilled glass of marbled iced latte into a shaft of warm light",
        f"{barista} stands alone beside an espresso machine and register before the coffee shop opens",
        f"{barista} cleans the steam wand at the busy counter between orders, shown in profile",
        "An overhead close-up of coffee beans, a portafilter and a milk jug on a dark worktop",
        f"{barista} studies an unmarked ledger under a lamp with shop equipment in the background",
        "A hand sets a few copper coins on a walnut coffee counter beside an iced latte",
        "A single iced latte and a small pile of copper coins catch the light on a dark walnut counter",
        f"{barista} raises the finished iced latte toward the window, echoing the opening shot",
    ))


def _ferrari_short(topic: str) -> VideoScript:
    data = (
        ("Even millions couldn't get you this new Ferrari.", "Already sold out", []),
        ("The F eighty launched at three point six million euros.", "The F80 launch",
         [("€3.6M", "Base price at launch", "three point six million")]),
        ("Ferrari announced just seven hundred ninety nine cars, each already assigned to a specific customer.",
         "Every car was spoken for", [("799", "Cars allocated", "seven hundred ninety nine")]),
        ("Demand ran about three times supply. Ferrari denied a blanket ban on celebrity buyers.",
         "Demand exceeded supply", [("3×", "Requests vs. cars", "three times")]),
        ("For this limited edition, an allocation beat a bank balance. That's why",
         "Allocation decided it", []),
    )
    scenes = [Scene(line, STORY_VISUAL, {"title": title, "source_note": "F80 launch · Ferrari / Reuters, October 2024",
                                        "callouts": [{"amount": amount, "label": label, "cue": cue}
                                                     for amount, label, cue in callouts]}, "whoosh", duration)
              for (line, title, callouts), duration in zip(data, SHORT_BEAT_SECONDS, strict=True)]
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://cdn.ferrari.com/cms/network/media/pdf/CS_F80_gbr_v2.pdf",
        "https://www.latribune.fr/depeches/reuters/KBN3BN112/ferrari-devoile-sa-supercar-f80-a-3-6-millions-d-euros.html",
        "https://www.thedrive.com/news/ferrari-reveals-the-truth-about-rumored-kardashian-bieber-ban",
    )), (
        "Bright front three-quarter view of a red Italian hypercar under strong white showroom skylights",
        "A collector pauses at a showroom rope facing a red hypercar displayed behind the barrier",
        "Photographers' flashbulbs reflect across the red hood of a hypercar at its unveiling",
        "Three red hypercars line up under the bright roof of an Italian assembly bay",
        "A low view past the noses of several red hypercars parked in a spotless showroom",
        "An associate slides an envelope and a single key fob across a glass desk toward a collector",
        "Two visitors study a red hypercar through showroom glass while a host stands beyond",
        "A red hypercar rolls out from a glass delivery bay into bright golden daylight",
    ))


def _generate_short(topic: str, mock: bool, trailer: bool) -> VideoScript:
    if "ferrari" in topic.casefold() and "celebrities" in topic.casefold():
        return replace(_ferrari_short(topic), source="mock" if mock else "story-reviewed")
    if "rolex" in topic.casefold() and "fewer watches" in topic.casefold():
        return replace(_rolex_short(topic), source="mock" if mock else "story-reviewed")
    if "starbucks" in topic.casefold() and re.search(r"\$7\b", topic) and "latte" in topic.casefold():
        return replace(_latte_short(topic), source="mock" if mock else "price-reviewed")
    fallback = _sample_storyboard(mock_script(topic))
    if mock:
        return fallback
    if not cloudflare_free_plan_confirmed():
        return replace(fallback, source="fallback", fallback_reason="Workers Free plan has not been confirmed")
    account, token = (os.getenv(key, "").strip() for key in ("CF_ACCOUNT_ID", "CF_API_TOKEN"))
    if not account or not token:
        return replace(fallback, source="fallback", fallback_reason="Cloudflare credentials missing")
    story = CONSUMER_STORIES.get(consumer_topic(topic)) or get_story(topic) or get_week_two(topic)
    battle = get_battle(topic)
    summary = story.summary if story else ""
    refs = list(story.sources) if story else list(battle.source_urls) if battle else []
    template = fallback.to_dict()
    prompt = f"""Write a consumer-price YouTube Short for {topic!r}.
{"Tie the example to the documentary topic." if trailer else ""}
The narration must have 52–62 words total. Count each written dollar token as one word.
Beat budgets are 8–10, 8–13, 10–18, 9–16, and 10–16 words. Deliver exactly five beats:
1. Open mid-conflict with a surprising price/margin contradiction in 1.8 seconds. Use short words
   and avoid filler or repeating either the video title or the opening headline.
2. Tease the surprising final leftover without saying its amount. State the basis for the example.
3. Deliver two exact dollar costs with punchy rhythm.
4. Deliver the third exact dollar cost and build anticipation for the amount left.
5. Reveal the dollar margin and what it represents. End with a complete payoff sentence followed
   by 'That's why', 'Which means', 'Because' or 'So', with no trailing punctuation. The connector
   and the opening words must make one natural sentence across replay. No spoken call to action.
Use exact dollar tokens in narration (e.g. '$3.21'), matched to the callouts in order.
Every beat has a short, factual headline. The three costs plus the margin must equal the price
within two cents. Use the supplied summary if it supports a breakdown. Otherwise use an explicitly
illustrative scenario relevant to the topic or a dated published aggregate scaled to an example
price; disclose the scope in narration and source_note. Never invent company or product economics.
Keep dated sources as HTTPS URLs, or omit sources for a fully illustrative example.
Reviewed topic context: {summary}
Reviewed URLs: {json.dumps(refs)}
Return strict JSON using this exact shape and timing. The example figures are placeholders:
Write eight unique storyboard illustration_prompt values with specific characters, physical actions,
lighting, camera composition and concrete props linked to that point in the story. Keep their durations
as supplied. Use a consistent character design and palette across shots. Populate each beat's
illustration_prompt with the matching scene action. Art direction: {ILLUSTRATION_STYLE}.
{json.dumps(template, ensure_ascii=False)}"""
    model = PRIMARY_MODEL
    correction = ""
    reason = "Cloudflare did not return a validated script"
    for _ in range(4):
        try:
            response = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                headers={"Authorization": f"Bearer {token}"},
                json={"messages": [{"role": "user", "content": prompt + correction}],
                      "max_tokens": 1600, "temperature": .15},
                timeout=(10, 50),
            )
            if response.status_code in {404, 410} and model == PRIMARY_MODEL:
                model = REPLACEMENT_MODEL
                continue
            response.raise_for_status()
            payload = response.json()
            result = payload.get("result") or {}
            if not payload.get("success"):
                break
            content = result.get("response")
            if not content and result.get("choices"):
                content = result["choices"][0].get("message", {}).get("content")
            data = _parse_json(content) if isinstance(content, str) else content
            script = VideoScript.from_dict(data)
            if (not script.is_price_short or not script.storyboard
                    or script.scenes[0].duration_seconds != SHORT_HOOK_SECONDS):
                raise ScriptValidationError("Every scene must use price_short and include the illustrated storyboard")
            return replace(script, topic=topic, source=result.get("model") or model)
        except ScriptValidationError as exc:
            reason = f"Cloudflare script failed validation ({exc})"
            correction = "\nCorrect this validation error in the next JSON: " + str(exc)
        except requests.HTTPError as exc:
            reason = f"Cloudflare HTTP {exc.response.status_code}"
            if exc.response.status_code < 500:
                break
        except (requests.RequestException, ValueError, AttributeError, TypeError, KeyError) as exc:
            reason = f"Cloudflare request or response failed ({type(exc).__name__})"
    return replace(fallback, source="fallback", fallback_reason=reason)


def _documentary_script(topic: str, mock: bool) -> VideoScript:
    if (name := consumer_topic(topic)) and CONSUMER_STORIES[name].brand == "Rolex":
        scenes, chapters = [], []
        for chapter, source, beats in ROLEX_CHAPTERS:
            chapters.append(Chapter(chapter, len(scenes)))
            for index, (query, title, line) in enumerate(beats):
                kind = "documentary_graphic" if title.startswith("* ") else (
                    "evidence_card" if index % 3 == 1 else "documentary_photo")
                scenes.append(Scene(line, kind, {"title": title.removeprefix("* "), "source_note": source},
                                    "whoosh" if index == 0 else "none", DOCUMENTARY_CUT, query))
        return replace(VideoScript.from_dict(VideoScript(
            topic, scenes[0].narration, scenes, chapters=tuple(chapters), sources=ROLEX_SOURCES
        ).to_dict()), source="mock" if mock else "documentary-reviewed")
    if mock:
        scenes, chapters = [], []
        for chapter, focus in (
            ("The Opening Question", "what people see"), ("The Backstory", "how the story started"),
            ("Inside the Process", "how the work gets done"), ("The Economics", "who pays and who benefits"),
            ("Who Sets the Price", "retail price"), ("What the Data Shows", "market evidence"),
            ("What Changes Next", "future outlook"),
        ):
            chapters.append(Chapter(chapter, len(scenes)))
            for index, (title, line) in enumerate((
                ("First Impressions", "Start with what somebody encounters first. That is usually where a larger change becomes visible in daily life."),
                ("People at Work", "Follow the people involved. Their everyday decisions often explain details that a wide view of the story can hide."),
                ("A Moment of Change", "Look for the moment when the old arrangement began giving way. A change usually takes time to reach everyone."),
                ("Trace the Decision", "Find out who could make a decision and who had to live with it. Those are sometimes entirely different groups."),
                ("The Physical Evidence", "A photograph can show where something happened or who was there. The context still has to come from the record."),
                ("The View From Outside", "Compare what the people inside a system see with what their customers, neighbors, or competitors can see from outside."),
                ("Two Scales", "Local events can look different at a larger scale. Check how representative that one case is before drawing a conclusion."),
                ("The Trade-Off", "A decision can make life easier in one part of a system while passing extra work to someone farther down."),
                ("What We Know", "Collect the parts that can be checked today. Keep track of the claims that still need more evidence before publication."),
                ("The Next Question", "Return to the opening question and ask what would change the answer. That is a natural place to start looking next."),
            )):
                kind = "documentary_graphic" if index in {3, 9} else "evidence_card" if index % 3 == 1 else "documentary_photo"
                scene = Scene(line, kind, {"title": f"{title} · {chapter}", "source_note": "Offline rehearsal"},
                              duration_seconds=DOCUMENTARY_CUT)
                scenes.append(replace(scene, image_query=_beat_query(scene, f"{focus} {topic}")))
        return VideoScript(topic, topic, scenes, chapters=tuple(chapters))
    return _live_documentary(topic)


def _normalize_documentary_chapters(raw: Any, subject: str) -> list[str]:
    entries = raw.get("chapters") if isinstance(raw, dict) else raw
    titles = {}
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, str):
                continue
            title = " ".join(entry.split())
            title = re.sub(r"^(?:chapter\s+)?\d+\s*[:.)–—-]\s*", "", title, flags=re.I)
            if 1 <= len(title) <= 75:
                titles.setdefault(title.casefold(), title)
    if len(titles) >= DOCUMENTARY_CHAPTERS:
        return list(titles.values())[:DOCUMENTARY_CHAPTERS]

    # Use a complete outline so the replacement chapters follow a coherent arc.
    subject = " ".join(_search_words(subject)[:6])[:44].rstrip() or "the Story"
    return [
        f"The Hook · {subject}",
        f"How It Started · {subject}",
        f"The Cost Breakdown · {subject}",
        f"The Hidden Margin · {subject}",
        f"Global Scale · {subject}",
        f"The Competition · {subject}",
        f"What Comes Next · {subject}",
    ]


def _live_documentary(topic: str) -> VideoScript:
    account, token = (os.getenv(key, "").strip() for key in ("CF_ACCOUNT_ID", "CF_API_TOKEN"))
    if not account or not token:
        raise ScriptValidationError("Live documentary generation requires Cloudflare credentials; use --mock for an offline draft")
    model = PRIMARY_MODEL
    story = CONSUMER_STORIES.get(consumer_topic(topic))
    subject = story.title if story and topic == LOUIS_VUITTON_TOPIC else topic
    evidence = (f" Use this reviewed factual context: {story.summary} Sources: {', '.join(story.sources)}."
                if story else "")

    def request(prompt: str, validate, *, repair_outline: bool = False):
        nonlocal model
        reason = ""
        for _ in range(3):
            try:
                response = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"messages": [{"role": "user", "content": prompt + reason}],
                          "max_tokens": 3200, "temperature": .2}, timeout=(10, 65),
                )
                if response.status_code in {404, 410} and model == PRIMARY_MODEL:
                    model = REPLACEMENT_MODEL
                    continue
                response.raise_for_status()
                result = response.json()["result"]
                content = result.get("response")
                if not content and result.get("choices"):
                    content = result["choices"][0]["message"]["content"]
                if isinstance(content, str):
                    try:
                        content = _parse_json(content, allow_array=True)
                    except ScriptValidationError:
                        if not repair_outline:
                            raise
                        content = None
                return validate(content)
            except ScriptValidationError as exc:
                reason = f"\nCorrect this validation error: {exc}"
            except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
                reason = f"\nPrevious request failed ({type(exc).__name__})."
        raise ScriptValidationError(f"Cloudflare documentary generation failed.{reason}")

    chapter_subject = story.brand if story else subject
    example = json.dumps({"chapters": _normalize_documentary_chapters(None, chapter_subject)}, ensure_ascii=False)
    total_scenes = DOCUMENTARY_CHAPTERS * SCENES_PER_CHAPTER
    titles = request(
        f"Outline a factual documentary on {subject!r}. Output exactly {DOCUMENTARY_CHAPTERS} distinct chapter "
        f"titles as a JSON object with one key, \"chapters\", whose value is a list of "
        f"{DOCUMENTARY_CHAPTERS} unique strings. Give every chapter a different editorial purpose and a short, "
        f"topic-specific title. Plan {SCENES_PER_CHAPTER} scenes per chapter, or {total_scenes} scenes total. "
        f"Return the outline only, in this shape: {example}. Use just JSON. "
        f"Treat an unproven premise as a question.{evidence}",
        lambda raw: _normalize_documentary_chapters(raw, chapter_subject), repair_outline=True,
    )
    scenes, markers, prior_queries = [], [], set()
    scene_fields = {"narration", "visual_type", "chart_data", "sfx", "duration_seconds", "image_query"}
    for title in titles:
        def chapter_beats(raw, count, graphic_limit):
            entries = raw.get("scenes") if isinstance(raw, dict) else raw
            if not isinstance(entries, list) or len(entries) < count:
                raise ScriptValidationError(f"return exactly {count} scenes (received {len(entries) if isinstance(entries, list) else 0})")
            parsed = []
            for index, entry in enumerate(entries[:count]):
                if isinstance(entry, dict):
                    # Model-added shot numbers and verbose search phrases are presentation details.
                    chart = entry.get("chart_data")
                    chart = chart if isinstance(chart, dict) else {}
                    headline = chart.get("title") or entry.get("title")
                    note = chart.get("source_note") or entry.get("source_note")
                    narration = entry.get("narration") or entry.get("voiceover")
                    entry = {key: value for key, value in entry.items() if key in scene_fields}
                    entry["narration"] = narration
                    entry["chart_data"] = {
                        "title": headline.strip()[:110] if isinstance(headline, str) and headline.strip() else title,
                        "source_note": note.strip()[:110] if isinstance(note, str) and note.strip() else "Context",
                    }
                    query = entry.get("image_query")
                    query = " ".join(_search_words(query)[:4]) if isinstance(query, str) else ""
                    if not _valid_query(query):
                        chart = entry.get("chart_data")
                        cue = chart.get("title", "") if isinstance(chart, dict) else ""
                        query = " ".join(_search_words(f"{chapter_subject} {cue} editorial photo")[:4])
                    entry["image_query"] = query
                    if entry.get("visual_type") not in DOCUMENTARY_VISUALS:
                        entry["visual_type"] = "documentary_photo"
                parsed.append(Scene.from_dict(entry, index))
            for index, scene in enumerate(parsed, 1):
                if not 8 <= len(_search_words(scene.narration)) <= 38:
                    raise ScriptValidationError(f"scene {index} needs one concise spoken beat")
            if sum(scene.visual_type == "documentary_graphic" for scene in parsed) > graphic_limit:
                raise ScriptValidationError(f"use at most {graphic_limit} documentary_graphic scenes")
            return [replace(scene, duration_seconds=DOCUMENTARY_CUT) for scene in parsed]

        def section(count, graphic_limit, continuation=""):
            sample = json.dumps({"scenes": [{"narration": "Customers can buy a product directly from the company or through a wholesale partner at a different price.",
                                             "visual_type": "documentary_photo",
                                             "chart_data": {"title": "Where Sales Happen", "source_note": "Context"},
                                             "image_query": f"{chapter_subject} retail store"}]})
            return request(f"Write chapter {len(markers) + 1} of {DOCUMENTARY_CHAPTERS}, {title!r}, for a documentary "
                        f"on {subject!r}. Full outline: {titles!r}. {continuation} "
                        f"Return exactly {count} consecutive scenes for this request. "
                        "Advance its story with concrete examples, "
                        "spell out numbers, and avoid invented quotes, financial figures, or references. Return JSON "
                        "with key scenes. Each item has narration (15–22 spoken words), visual_type "
                        f"(documentary_photo, evidence_card, or documentary_graphic, max {graphic_limit} graphics), chart_data "
                        "(title and source_note only, cite an identified source or say Context), and image_query "
                        "(2–4 descriptive terms focused on an actual place, person, object or event specific to this beat). "
                        f"Follow this shape with {count} entries: {sample}. Use only JSON. "
                        f"Qualify unproven claims.{evidence} Avoid previous queries: {', '.join(sorted(prior_queries))}.",
                        lambda raw: chapter_beats(raw, count, graphic_limit))

        try:
            beats = section(SCENES_PER_CHAPTER, 2)
        except ScriptValidationError:
            print(f"Retrying chapter {len(markers) + 1} in two smaller scene batches.", flush=True)
            first = section(SCENES_PER_CHAPTER // 2, 1, "Write the first half of this chapter.")
            prior_queries.update(scene.image_query.casefold() for scene in first)
            second = section(SCENES_PER_CHAPTER // 2, 1,
                             f"Continue from this preceding beat: {first[-1].narration!r}. Write the second half.")
            beats = first + second
        markers.append(Chapter(title, len(scenes)))
        scenes.extend(beats)
        prior_queries.update(scene.image_query.casefold() for scene in beats)
    script = VideoScript(topic, scenes[0].narration, scenes, chapters=tuple(markers),
                         sources=story.sources if story else ())
    return replace(VideoScript.from_dict(script.to_dict()), source=model)


def generate_script(topic: str, mock: bool = False, *, mode: str = "shorts", trailer: bool = False) -> VideoScript:
    offline = mock_requested(mock)
    if mode == "long":
        return _documentary_script(topic, offline)
    return _generate_short(topic, offline, trailer)


def save_script(script: VideoScript, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(script.to_dict(), indent=2), encoding="utf-8")
