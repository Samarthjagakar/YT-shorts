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
from .hooks import FORMULAS, HOOK_LIMIT, HookOption, estimate_hook_seconds, rank_hooks, repeats_title, score_hook
from .launch_pack import get_story
from .reviewed_shorts import REVIEWED_SHORTS, ReviewedShort
from .week_two import get_week_two
from .runtime import FPS, scene_frames
from .week1 import get_battle

EXPLAINER_VISUALS = {"live_counter", "cost_breakdown", "wealth_race", "scale_shock", "bar_race", "finale"}
DOCUMENTARY_VISUALS = {"documentary_photo", "evidence_card", "documentary_graphic"}
SHORT_VISUAL = "price_short"
STORY_VISUAL = "story_short"
MICRO_STORY = "micro_story"
MICRO_BEATS = (2.0, 4.0, 10.0, 6.0)
MICRO_SHOTS = (120, 120, 120, 100, 100, 100, 100, 100, 100, 120, 120, 120)
CINEMA_PREFIX = ("35mm live-action cinema still, photorealistic film photography, shot on ARRI Alexa, "
                 "shallow depth of field, warm dramatic lighting, crisp focus")
CINEMA_EXCLUSIONS = ("Avoid sketch, illustration, cartoon, painting, drawing, vector, anime, "
                     "deformed hands, distorted text. No lettering, logos, watermarks, or borders.")
LEGACY_PHOTO_DIRECTIONS = (
    r"editorial (?:dark-mode )?vector illustration, dramatic rim lighting, high contrast, no text",
    r"bright vibrant lighting, cinematic action close-up, expressive character emotion, no text",
)
NON_PHOTO_DIRECTION = re.compile(r"\b(?:sketch(?:es)?|illustrations?|cartoons?|paintings?|drawings?|"
                                 r"vectors?|anime|handshakes?|shak(?:e|es|ing) hands)\b", re.I)
BANNED_NARRATION = re.compile(r"\b(?:estimat(?:e|es|ed|ing|ions?)|revenues?|distribution|partners?|company[-\s]wide|margins?)\b", re.I)
COSTCO_TOPIC = "Costco Changed Its $1.50 Hot Dog Combo"
PRODUCT_PHOTO_STYLE = "photorealistic luxury product photography, realistic metal and glass, soft studio light"
SHORT_HOOK_SECONDS = 1.8
SHORT_BEAT_SECONDS = (SHORT_HOOK_SECONDS, 4.2, 6.0, 5.0, 5.0)
LEGACY_SHORT_BEAT_SECONDS = (2.5, 3.5, 6.0, 5.0, 5.0)
SHORT_DOLLARS = re.compile(r"\$(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d*)(?:\.\d{2})?(?![,.]?\w)")
SHORT_CONNECTORS = ("so", "which means", "that's why", "because")
SHORT_WORD = re.compile(r"\$[\d,.]+|[^\W_]+(?:['\u2019-][^\W_]+)*")
STORY_LOOP = "It explains why"
STORY_DOLLARS = re.compile(r"(?<!\$)\$\d+(?:[,.]\d+)*(?![\w$])")
DUPLICATE_DOLLARS = re.compile(r"\$\s*\$|\bUSD\s*\$|\$\d[\d,.]*(?:\s+(?:million|billion|trillion))?\s+dollars\b", re.I)
VISUALS = {SHORT_VISUAL, STORY_VISUAL, MICRO_STORY, "hook_title", "bar_chart_race", "kpi_split", "consumer_price"} | EXPLAINER_VISUALS | DOCUMENTARY_VISUALS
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


def cinema_action(prompt: str) -> str:
    """Recover the shot direction from both current and archived storyboard prompts."""
    action = prompt.strip().removeprefix(CINEMA_PREFIX).removesuffix(CINEMA_EXCLUSIONS)
    for direction in LEGACY_PHOTO_DIRECTIONS:
        action = re.sub(rf"\s*{direction}\.?\s*$", "", action, flags=re.I)
    return action.strip(" .")


def cinema_prompt(action: str) -> str:
    return f"{CINEMA_PREFIX}. {action.rstrip('.')}. {CINEMA_EXCLUSIONS}"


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
        if not isinstance(illustration, str) or illustration and not 30 <= len(cinema_action(illustration)) <= 900:
            raise ScriptValidationError(f"scenes[{index}].illustration_prompt must describe a concrete action")
        return cls(narration.strip(), kind, chart, sfx, float(duration), query.strip(),
                   cinema_prompt(cinema_action(illustration)) if illustration else "")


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
    video_query: str = ""

    @classmethod
    def from_dict(cls, raw: Any, index: int, *, micro: bool = False) -> "IllustrationShot":
        fields = {"illustration_prompt", "duration_seconds"}
        if (not isinstance(raw, dict) or not fields <= raw.keys() <= fields | ({"video_query"} if micro else set())
                or not isinstance(raw["illustration_prompt"], str)
                or not 30 <= len(cinema_action(raw["illustration_prompt"])) <= 900
                or type(raw["duration_seconds"]) not in (int, float)):
            raise ScriptValidationError("Storyboard shots need a specific prompt and a numeric duration")
        duration = raw["duration_seconds"]
        query = raw.get("video_query", "")
        if micro:
            if not 1.5 <= duration <= 2 or (query != "" and not _valid_query(query)):
                raise ScriptValidationError("Micro-story shots need 1.5–2s cuts and optional stock search terms")
            return cls(cinema_prompt(cinema_action(raw["illustration_prompt"])), duration, query.strip())
        if not (2.5 <= duration <= 3.5 or index == 0 and duration == SHORT_HOOK_SECONDS):
            raise ScriptValidationError("Storyboard shots need a 2.5–3.5s duration (1.8s opener)")
        return cls(cinema_prompt(cinema_action(raw["illustration_prompt"])), duration)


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
    recurring_character: str = ""
    description: str = ""
    hook_options: tuple[HookOption, ...] = ()
    title_drafts: tuple[str, ...] = ()

    @property
    def is_micro_story(self) -> bool:
        return bool(self.scenes) and self.scenes[0].visual_type == MICRO_STORY

    @property
    def is_price_short(self) -> bool:
        return not self.chapters and bool(self.scenes) and self.scenes[0].visual_type == SHORT_VISUAL

    @property
    def is_retention_short(self) -> bool:
        return self.is_micro_story or self.is_price_short or (bool(self.scenes) and self.scenes[0].visual_type == STORY_VISUAL)

    @property
    def uses_latte_edit(self) -> bool:
        return (self.is_price_short and bool(self.storyboard)
                and "starbucks" in self.topic.casefold() and "latte" in self.topic.casefold()
                and PRODUCT_PHOTO_STYLE in self.storyboard[0].illustration_prompt)

    @property
    def uses_comparison_edit(self) -> bool:
        return (bool(self.storyboard) and self.scenes[0].visual_type == STORY_VISUAL
                and PRODUCT_PHOTO_STYLE in self.storyboard[0].illustration_prompt
                and bool(self.scenes[1].chart_data["callouts"]) and bool(self.scenes[2].chart_data["callouts"]))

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
        extra = set(raw) - {"topic", "hook", "scenes", "chapters", "sources", "storyboard",
                            "recurring_character", "description", "hook_options", "title_drafts"}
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
        micro = parsed[0].visual_type == MICRO_STORY
        shots = tuple(IllustrationShot.from_dict(shot, index, micro=micro) for index, shot in enumerate(storyboard))
        character = raw.get("recurring_character", "")
        description = raw.get("description", "")
        if not isinstance(character, str) or not isinstance(description, str):
            raise ScriptValidationError("The recurring character and description must be text")
        character, description = character.strip(), description.strip()
        options = _read_hook_options(raw.get("hook_options", []), hook.strip(), parsed[0].narration)
        titles = raw.get("title_drafts", [])
        if micro and (not isinstance(titles, list) or len(titles) != 3
                      or any(not isinstance(title, str) or not 1 <= len(title.strip()) < 55
                             or len(title.splitlines()) != 1 for title in titles)
                      or len({title.strip().casefold() for title in titles}) != 3):
            raise ScriptValidationError("Micro-stories require three distinct titles under 55 characters")
        if not micro and titles:
            raise ScriptValidationError("Title drafts belong to micro-stories")
        script = cls(topic.strip(), hook.strip(), parsed, chapters=tuple(markers), sources=tuple(sources),
                     storyboard=shots, recurring_character=character, description=description, hook_options=options,
                     title_drafts=tuple(title.strip() for title in titles))
        if micro:
            _validate_micro_story(script)
            if not options:
                raise ScriptValidationError("Micro-stories require three scored hooks")
            return script
        if any(scene.visual_type == MICRO_STORY for scene in parsed):
            raise ScriptValidationError("Micro-story beats cannot be mixed with other visual types")
        if shots and (not script.is_retention_short or len(shots) != 8 or any(not scene.illustration_prompt for scene in parsed)
                      or sum(scene_frames(shot.duration_seconds) for shot in shots) != scene_frames(sum(SHORT_BEAT_SECONDS))
                      or len({shot.illustration_prompt.casefold() for shot in shots}) != len(shots)):
            raise ScriptValidationError("The Short storyboard needs eight distinct shots totaling exactly 22 seconds")
        if any(scene.visual_type in {SHORT_VISUAL, STORY_VISUAL} for scene in parsed):
            _validate_price_short(script)
        if character or description:
            if (not shots or not 15 <= len(character) <= 220
                    or any(character not in shot.illustration_prompt for shot in shots)):
                raise ScriptValidationError("Repeat the same recurring character description in all eight prompts")
            sentences = re.split(r"(?<=[.!?])\s+", description)
            if (len(sentences) != 2 or any(not sentence or sentence[-1] not in ".!?" for sentence in sentences)
                    or "\n" in description or DUPLICATE_DOLLARS.search(description)):
                raise ScriptValidationError("Write a two-sentence YouTube description with clean dollar amounts")
        return script

    def to_dict(self) -> dict[str, Any]:
        data = {"topic": self.topic, "hook": self.hook, "scenes": [asdict(scene) for scene in self.scenes]}
        if self.chapters:
            data["chapters"] = [asdict(chapter) for chapter in self.chapters]
        if self.sources:
            data["sources"] = list(self.sources)
        if self.storyboard:
            data["storyboard"] = [{key: value for key, value in asdict(shot).items()
                                   if key != "video_query" or value} for shot in self.storyboard]
        if self.recurring_character or self.description:
            data.update(recurring_character=self.recurring_character, description=self.description)
        if self.hook_options:
            data["hook_options"] = [asdict(option) for option in self.hook_options]
        if self.title_drafts:
            data["title_drafts"] = list(self.title_drafts)
        return data


def _read_hook_options(raw: Any, selected: str, opening: str) -> tuple[HookOption, ...]:
    if raw == []:
        return ()
    try:
        if not isinstance(raw, list) or len(raw) != 3:
            raise ValueError
        options = tuple(HookOption(**option) for option in raw)
        if ({option.formula for option in options} != set(FORMULAS)
                or len({option.lead.casefold() for option in options}) != 3
                or any(not 1 <= len(option.lead) <= 90
                       or not option.narration.startswith(option.lead + " ")
                       or option.seconds != estimate_hook_seconds(option.lead)
                       or type(option.score) is not int for option in options)
                or not any(option.lead == selected and option.narration == opening
                           and 0 < option.seconds <= HOOK_LIMIT for option in options)):
            raise ValueError
        return options
    except (AttributeError, TypeError, ValueError) as exc:
        raise ScriptValidationError("Expected three distinct scored hooks and a selected lead within 1.8s") from exc


def _lock_hook(script: VideoScript, drafts: tuple[tuple[str, str], ...]) -> VideoScript:
    if any(not isinstance(lead, str) or not isinstance(line, str) or not 1 <= len(lead) <= 90
           or len(SHORT_WORD.findall(lead)) > 10 or not line.startswith(lead + " ")
           for lead, line in drafts) or len({lead.casefold() for lead, _ in drafts}) != 3:
        raise ScriptValidationError("Write three distinct short leads at the start of their opening narration")
    headline = script.scenes[0].chart_data.get("title", "")
    options = rank_hooks(drafts, script.topic, headline)
    for option in options:
        if option.seconds > HOOK_LIMIT or repeats_title(option.lead, script.topic) or repeats_title(option.lead, headline):
            continue
        first = script.scenes[0]
        if any(callout.get("cue") and callout["cue"].casefold() not in option.narration.casefold()
               for callout in first.chart_data.get("callouts", [])):
            continue
        candidate = replace(script, hook=option.lead,
                            scenes=[replace(first, narration=option.narration), *script.scenes[1:]],
                            hook_options=options)
        if candidate.is_retention_short:
            try:
                if candidate.is_micro_story:
                    _validate_micro_story(candidate)
                else:
                    _validate_price_short(candidate)
            except ScriptValidationError:
                continue
        return candidate
    raise ScriptValidationError("No hook fits the 1.8s budget and opening scene requirements")


def _validate_chart(kind: str, data: dict[str, Any], index: int) -> None:
    if kind in {SHORT_VISUAL, STORY_VISUAL, MICRO_STORY}:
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


def cloudflare_credentials() -> tuple[str, str]:
    return os.getenv("CF_ACCOUNT_ID", "").strip(), os.getenv("CF_API_TOKEN", "").strip()


def _validate_price_short(script: VideoScript) -> None:
    durations = tuple(scene.duration_seconds for scene in script.scenes)
    legacy = durations == LEGACY_SHORT_BEAT_SECONDS
    audio_timed = (script.storyboard and len(durations) == len(SHORT_BEAT_SECONDS)
                   and sum(map(scene_frames, durations)) == script.storyboard_frames[-1])
    if (script.chapters or not (audio_timed or durations in (SHORT_BEAT_SECONDS, LEGACY_SHORT_BEAT_SECONDS))
            or any(scene.visual_type != script.scenes[0].visual_type for scene in script.scenes)):
        raise ScriptValidationError("Shorts require five matching beats")
    if script.storyboard and script.storyboard_frames[1] not in (
            scene_frames(SHORT_HOOK_SECONDS), scene_frames(LEGACY_SHORT_BEAT_SECONDS[0])):
        raise ScriptValidationError("The first storyboard shot must use the opening cut")
    lines = [scene.narration for scene in script.scenes]
    counts = [len(SHORT_WORD.findall(line)) for line in lines]
    costco = script.topic.casefold() == COSTCO_TOPIC.casefold()
    hook_budget = (7, 17) if script.hook_options else (5, 9) if legacy else (8, 11 if costco else 10)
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
    if ((not script.hook_options and (
            script.hook != lines[0] or "?" in lines[0]
            or script.is_price_short and not SHORT_DOLLARS.search(" ".join(lines[0].split()[:4])))
            ) or re.match(
            r"(welcome|hey|hi|imagine|did you know|have you ever wondered|today|let's)\b", lines[0], re.I)):
        raise ScriptValidationError("The hook must match beat one and open directly on the price contradiction")
    has_dollar_hook = STORY_DOLLARS.search(lines[0]) or costco and "a buck fifty" in lines[0].casefold()
    if script.recurring_character and (
            (not has_dollar_hook and script.topic.casefold() not in REVIEWED_SHORTS)
            or DUPLICATE_DOLLARS.search(lines[0])):
        raise ScriptValidationError("Open on the contradiction using a clean US-dollar amount")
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
    connectors = ((STORY_LOOP.casefold(),) if script.recurring_character
                  else (*SHORT_CONNECTORS, "that's how", STORY_LOOP.casefold()))
    has_loop = any(re.search(rf"[.!?] {re.escape(connector)}$", ending) for connector in connectors)
    if not has_loop and not ((script.uses_latte_edit or script.uses_comparison_edit) and ending.endswith(".")):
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


def _with_storyboard(script: VideoScript, character: str, actions: tuple[str, ...], description: str,
                     *, shot_seconds=(SHORT_HOOK_SECONDS, 2.90, 2.85, 2.85, 2.90, 2.85, 2.85, 3.0)) -> VideoScript:
    prompts = tuple(f"{action} Any visible hands belong to {character}."
                    if PRODUCT_PHOTO_STYLE in action else f"Recurring character: {character}. {action}"
                    for action in actions)
    shots = tuple(IllustrationShot(prompt, seconds) for prompt, seconds in zip(
        prompts, shot_seconds, strict=True))
    scenes = [replace(scene, illustration_prompt=prompts[index])
              for scene, index in zip(script.scenes, (0, 1, 2, 4, 6), strict=True)]
    return VideoScript.from_dict(replace(script, scenes=scenes, storyboard=shots,
                                         recurring_character=character, description=description).to_dict())


def _sample_storyboard(script: VideoScript) -> VideoScript:
    subject = script.topic[:110]
    character = "A dark-haired shopkeeper in a teal work jacket with an amber cuff"
    actions = (
        "The shopkeeper lifts the featured product into a bright spotlight above the counter",
        "The shopkeeper leans forward to inspect a small pile of coins in an open till",
        "The shopkeeper turns a brass gear at a production bench",
        "The shopkeeper carries sealed parcels through the loading bay",
        "The shopkeeper weighs several small brass weights on a counter scale",
        "The shopkeeper counts the remaining coins beside dark stockroom crates",
        "The shopkeeper tilts an open palm holding a single gold coin into a spotlight",
        "The shopkeeper reaches back toward the featured product on the bright counter",
    )
    return _with_storyboard(script, character, tuple(f"Context: {subject}. {action}." for action in actions),
                            "A $7 sale can leave just 55 cents in operating income. "
                            "This illustrative breakdown shows where the rest goes.")


def _rolex_short(topic: str) -> VideoScript:
    note = "2025 estimates · Morgan Stanley / LuxeConsult"
    data = (
        ("Rolex sold fewer watches and made $13 billion.", "Fewer watches. Higher sales.",
         [("$13B", "Estimated sales", "$13")]),
        ("Analysts estimate Rolex sold about two percent fewer watches that year.", "Fewer watches",
         [("−2%", "Watches", "two percent")]),
        ("Yet estimated sales rose roughly four percent, reaching thirteen billion dollars in twenty twenty-five.",
         "Higher sales", [("+4%", "Sales", "four percent")]),
        ("Divide sales by the number of watches sold and compare the two years.", "Sales per watch", []),
        ("That works out to roughly six percent more sales per watch.", "The Rolex payoff",
         [("~6%", "More sales per watch", "six percent")]),
    )
    scenes = [Scene(line, STORY_VISUAL, {"title": title, "source_note": note,
                                        "callouts": [{"amount": amount, "label": label, "cue": cue}
                                                     for amount, label, cue in values]},
                    "whoosh", length)
              for (line, title, values), length in zip(data, SHORT_BEAT_SECONDS, strict=True)]
    watchmaker = "the same watch technician wearing white cotton gloves and a dark teal cuff"
    watch = "a yellow-gold Rolex-style wristwatch with a fluted bezel, champagne dial and gold bracelet"
    prompts = (
        f"Hero macro of {watch}, face and bracelet lit by a bright spotlight against navy velvet",
        f"Close shot of {watch} in a boutique display with several empty neighboring watch stands",
        f"Overhead inventory shot of {watch} and two matching watches in a mostly empty dispatch tray",
        f"Macro down a diagonal row of assembled watches, with {watch} and its dial large in the foreground",
        f"Overhead comparison of a fuller watch tray and a less full tray, with {watch} prominent on the right",
        f"Close overhead shot of {watch} next to empty slots as gloved fingertips pull the sparse tray forward",
        f"Retail counter close-up with {watch} prominently in focus next to a card terminal",
        f"Hero macro of {watch}, with an understated blank price tag beside the bracelet on dark blue velvet",
    )
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://www.hodinkee.com/articles/with-rolex-and-cartier-in-another-league-a-deep-dive-on-whos-making-gains-and-whos-feeling-pain-in-t",
        "https://fred.stlouisfed.org/series/AEXSZUS",
    )), watchmaker, tuple(f"{prompt}. {PRODUCT_PHOTO_STYLE}." for prompt in prompts),
        "Analysts estimate Rolex brought in about $13 billion in 2025 sales at the year's average exchange rate. "
        "Sales rose about 4% while volumes fell about 2%, implying roughly 6% more sales per watch.",
        shot_seconds=(SHORT_HOOK_SECONDS, 3.25, 3.50, 2.55, 2.55, 2.55, 2.90, 2.90))


def mock_script(topic: str) -> VideoScript:
    return _price_short(topic, [
        ("A $7 sale can leave just pocket change.", "The $7 sale", [("$7", "Sample selling price")]),
        ("The last number shows what survives after the everyday bills come due.",
         "What actually stays?", []),
        ("Running the shop takes $3.20 right away. Stock and delivery take another $2.15.",
         "Where the money goes", [("$3.20", "Shop operations"), ("$2.15", "Stock and delivery")]),
        ("Then overhead takes $1.10 out of whatever is still on the table.",
         "The next expense", [("$1.10", "Other overhead")]),
        ("That leaves only $0.55 in operating income on the whole sale. It explains why",
         "The amount left", [("$0.55", "Operating income")]),
    ], "Illustrative price breakdown")


def _latte_short(topic: str) -> VideoScript:
    beats = (
        ("A $7 latte leaves less than a dollar.", "The $7 Starbucks latte", [("$7", "Illustrative price")]),
        ("We scaled Starbucks' yearly numbers to the price of one cup.", "One illustrative cup", []),
        ("Staff and store operations take $3.21. Products and distribution take another $2.19.",
         "The biggest costs", [("$3.21", "Store operations"), ("$2.19", "Products and delivery")]),
        ("Other operating costs take another $1.04, leaving a thin slice of the sale.",
         "The remaining costs", [("$1.04", "Other operating costs")]),
        ("That leaves $0.55 in operating income. About eight cents out of every dollar.",
         "The amount left", [("$0.55", "Operating income")]),
    )
    note = "FY2025 company-wide figures scaled to $7"
    scenes = [Scene(line, SHORT_VISUAL, {"title": title, "source_note": note,
                                        "callouts": [{"amount": amount, "label": label} for amount, label in values]},
                    "whoosh", seconds)
              for (line, title, values), seconds in zip(beats, SHORT_BEAT_SECONDS, strict=True)]
    barista = "a cafe worker in a cream shirt with a forest-green apron"
    drink = "a clear takeaway cup of marbled iced latte with a plain forest-green sleeve"
    actions = (
        f"Hero shot of {drink}, crisp ice and condensation against a sunny cafe window",
        f"Overhead photo of {drink} beside a blank receipt on a light walnut cafe counter",
        f"Wide cafe-counter photo of {drink} beside a stainless espresso machine and clean service tools",
        f"Macro of milk pouring into {drink}, with coffee beans and a stainless pitcher in the background",
        f"Product still of {drink} by a carton of milk and a stack of takeaway cup lids",
        f"Overhead photo of {drink} next to a plain calculator and a few coins on walnut",
        f"Close-up of {drink} with a small pile of US coins in sharp focus beside it",
        f"Hero close-up of {drink} catching window light, matching the sunny opening composition",
    )
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://www.sec.gov/Archives/edgar/data/829224/000082922425000114/sbux-20250928.htm",
    )), barista, tuple(f"{action}. {PRODUCT_PHOTO_STYLE}." for action in actions),
        "Scaling Starbucks' fiscal 2025 company-wide results to a $7 iced latte leaves about $0.55 "
        "in operating income. Store operations take the biggest share of this illustrative breakdown.")


def _ferrari_short(topic: str) -> VideoScript:
    data = (
        ("Even $3.9 million couldn't buy you this new Ferrari.", "Already sold out",
         [("$3.9M", "Launch price", "$3.9")]),
        ("All seven hundred ninety nine F eighties had buyers before the reveal.",
         "Every car was spoken for", [("799", "Cars allocated", "seven hundred ninety nine")]),
        ("Ferrari said there were about three requests for every car it planned to build.",
         "Demand exceeded supply", [("3×", "Requests vs. cars", "three requests")]),
        ("Ferrari denied a blanket celebrity ban. The issue was getting an allocation.",
         "Ferrari's allocation list", []),
        ("By the time the public saw the F eighty, every car already had a buyer.",
         "Allocation decided it", []),
    )
    scenes = [Scene(line, STORY_VISUAL, {"title": title, "source_note": "F80 launch · Ferrari / Reuters, October 2024",
                                        "callouts": [{"amount": amount, "label": label, "cue": cue}
                                                     for amount, label, cue in callouts]}, "whoosh", duration)
              for (line, title, callouts), duration in zip(data, SHORT_BEAT_SECONDS, strict=True)]
    collector = "the same showroom attendant wearing a charcoal cuff and white cotton gloves"
    car = "a bright red Ferrari F80 with its black nose panel and low angular body"
    shots = (
        f"Full front three-quarter view of {car} under a bright neutral showroom spotlight",
        f"Wide product reveal of {car} behind a velvet showroom rope",
        f"Low-angle detail of {car} and the sharp front splitter under exhibition lights",
        f"Side profile of {car} on a display platform behind a glass showroom wall",
        f"A tight camera angle on the side air intake and door of {car}",
        f"Close-up of a key fob on a black desk with {car} in the background",
        f"Rear three-quarter view of {car} at the edge of a glass delivery bay",
        f"Bright three-quarter hero view of {car} mirroring the opening light and framing",
    )
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://cdn.ferrari.com/cms/network/media/pdf/CS_F80_gbr_v2.pdf",
        "https://www.gmanetwork.com/news/money/motoring/924051/ferrari-unveils-new-3-9-million-f80-supercar/story/",
        "https://www.thedrive.com/news/ferrari-reveals-the-truth-about-rumored-kardashian-bieber-ban",
    )), collector, tuple(f"{shot}. {PRODUCT_PHOTO_STYLE}." for shot in shots),
       "Ferrari assigned all 799 F80s before the $3.9 million supercar was unveiled. "
       "Demand was roughly three times supply, and Ferrari denied a blanket celebrity ban.")


def _costco_short(topic: str) -> VideoScript:
    beats = (
        ("Costco changed its hot dog combo. It's still a buck fifty.", "Same price, new drink",
         [("$1.50", "Combo price", "buck fifty")]),
        ("For decades, the usual deal paired a hot dog with fountain soda.", "The original combo",
         [("SODA", "Original drink", "fountain soda")]),
        ("Now some American food courts offer bottled water instead, for the same price.", "The new choice",
         [("WATER", "New option", "bottled water")]),
        ("You can still get the fountain drink if that's what you want.", "Both drinks are options", []),
        ("Same hot dog, same price, one more choice at the counter.", "What changed", []),
    )
    note = "U.S. food court options reported by Axios, May 2026"
    scenes = [Scene(line, STORY_VISUAL, {"title": title, "source_note": note,
                                        "callouts": [{"amount": amount, "label": label, "cue": cue}
                                                     for amount, label, cue in callouts]},
                    "whoosh", seconds)
              for (line, title, callouts), seconds in zip(beats, SHORT_BEAT_SECONDS, strict=True)]
    vendor = "the same food court worker wearing a red apron and clean clear gloves"
    food = "a plain extra-long beef hot dog in a soft bun on white deli paper"
    actions = (
        f"Hero food photograph of {food} beside a red fountain cup on a bright white counter",
        f"Three-quarter close-up of {food} on a stainless food court counter with a red cup behind it",
        f"Overhead still life of {food} with a large red fountain soda cup on a white tray",
        f"Close food photograph of {food} beside a fountain cup with ice on a neutral counter",
        f"A clear single-serve water bottle with a blue cap beside {food}, bottle and food both in sharp focus",
        f"Overhead food court tray holding {food} and one sealed clear water bottle, on a neutral table",
        f"Side-by-side still life of a red soda cup and a clear water bottle beside {food}",
        f"Closing three-quarter plate of {food}, with a red soda cup and a clear bottle set behind it",
    )
    return _with_storyboard(VideoScript(topic, scenes[0].narration, scenes, sources=(
        "https://www.axios.com/2026/05/02/costco-hot-dog-combo-options-water",
        "https://www.sec.gov/Archives/edgar/data/909832/000090983226000178/costannualreport2026flat.pdf#page=1",
    )), vendor, tuple(f"{action}. {PRODUCT_PHOTO_STYLE}." for action in actions),
        "Some American Costco food courts now offer bottled water as an alternative to fountain soda with the $1.50 combo. "
        "The hot dog and the price stay the same.")


def _reviewed_short(topic: str, story: ReviewedShort) -> VideoScript:
    scenes = []
    for index, ((line, title), duration) in enumerate(zip(story.beats, SHORT_BEAT_SECONDS, strict=True)):
        callouts = []
        if index in (1, 2):
            amount, label, cue = story.comparison[index - 1]
            callouts.append({"amount": amount, "label": label, "cue": cue})
        scenes.append(Scene(line, STORY_VISUAL, {"title": title, "source_note": story.note, "callouts": callouts},
                            "whoosh", duration))
    script = VideoScript(topic, scenes[0].narration, scenes, sources=story.sources)
    return _with_storyboard(script, story.hands, tuple(f"{shot}. {PRODUCT_PHOTO_STYLE}." for shot in story.shots),
                            story.description)


def _legacy_short(topic: str) -> VideoScript:
    if reviewed := REVIEWED_SHORTS.get(topic.casefold()):
        return _reviewed_short(topic, reviewed)
    if topic.casefold() == COSTCO_TOPIC.casefold():
        return _costco_short(topic)
    if "ferrari" in topic.casefold() and "celebrities" in topic.casefold():
        return _ferrari_short(topic)
    if "rolex" in topic.casefold() and "fewer watches" in topic.casefold():
        return _rolex_short(topic)
    if "starbucks" in topic.casefold() and re.search(r"\$7\b", topic) and "latte" in topic.casefold():
        return _latte_short(topic)
    return _sample_storyboard(mock_script(topic))


def _validate_micro_story(script: VideoScript) -> None:
    cuts = script.storyboard_frames
    beat_cuts = list(accumulate(map(scene_frames, MICRO_BEATS), initial=0))
    if (script.chapters or len(script.scenes) != len(MICRO_BEATS)
            or any(scene.visual_type != MICRO_STORY for scene in script.scenes)
            or tuple(scene.duration_seconds for scene in script.scenes) != MICRO_BEATS
            or not 11 <= len(script.storyboard) <= 13 or cuts[-1] != beat_cuts[-1]
            or any(cut not in cuts for cut in beat_cuts)
            or any(not 90 <= b - a <= 120 for a, b in zip(cuts, cuts[1:]))
            or len({shot.illustration_prompt.casefold() for shot in script.storyboard}) != len(script.storyboard)):
        raise ScriptValidationError("Use four beats at 0, 2, 6 and 16s, with 11–13 distinct shots of 1.5–2s")
    lines = [scene.narration for scene in script.scenes]
    counts = [len(SHORT_WORD.findall(line)) for line in lines]
    if (not 55 <= sum(counts) <= 65 or any(not low <= count <= high for count, (low, high)
            in zip(counts, ((4, 8), (8, 14), (21, 32), (12, 20)), strict=True))):
        raise ScriptValidationError("Use 55–65 words, distributed across the four beat budgets")
    text = " ".join([*lines, *(option.narration for option in script.hook_options)])
    if BANNED_NARRATION.search(text) or re.search(r"\.{3,}|…", text):
        raise ScriptValidationError("Use conversational narration without corporate terms or authored pauses")
    for scene in script.scenes:
        spoken = " ".join(SHORT_WORD.findall(scene.narration.casefold())).rstrip(".,")
        for callout in scene.chart_data["callouts"]:
            cue = " ".join(SHORT_WORD.findall(callout.get("cue", "").casefold())).rstrip(".,")
            if not cue or f" {cue} " not in f" {spoken} ":
                raise ScriptValidationError("Each callout needs a cue spoken in its own beat")


def _micro_story(topic: str, openings: list, beats: list, shots: list, titles: list,
                 description: str, sources: tuple[str, ...], source: str) -> VideoScript:
    if (not isinstance(openings, list) or len(openings) != 3
            or any(not isinstance(item, list) or len(item) != 2 for item in openings)
            or not isinstance(beats, list) or len(beats) != 4
            or not isinstance(shots, list) or len(shots) != len(MICRO_SHOTS)
            or not isinstance(titles, list)
            or not isinstance(description, str) or not description.strip()):
        raise ScriptValidationError("Supply three openings, four beats, twelve pictures, and a description")
    note = "See linked sources" if sources else "Illustrative story"
    scenes = [Scene.from_dict({"narration": beat["narration"], "visual_type": MICRO_STORY,
                              "chart_data": {"title": beat["title"], "source_note": note,
                                             "callouts": beat.get("callouts", [])},
                              "duration_seconds": duration}, index)
              for index, (beat, duration) in enumerate(zip(beats, MICRO_BEATS, strict=True))]
    board = tuple(IllustrationShot.from_dict({**shot, "duration_seconds": frames / FPS}, index, micro=True)
                  for index, (shot, frames) in enumerate(zip(shots, MICRO_SHOTS, strict=True)))
    if any(NON_PHOTO_DIRECTION.search(cinema_action(shot.illustration_prompt)) for shot in board):
        raise ScriptValidationError("Use live-action shot directions with one subject and no handshakes")
    script = _lock_hook(VideoScript(topic, scenes[0].narration, scenes, sources=sources, storyboard=board,
                                   description=description.strip(), title_drafts=tuple(titles)),
                        tuple(map(tuple, openings)))
    return replace(VideoScript.from_dict(script.to_dict()), source=source)


RED_BULL_STORY = "How a Broke Toothpaste Salesman Built Red Bull Without a Factory"


def _red_bull_story(topic: str, mock: bool) -> VideoScript:
    openings = [
        ["Jet lag, gone?", "Jet lag, gone? One Thai tonic."],
        ["Germany said no.", "Germany said no. One Thai tonic started it."],
        ["A $1 million bet?", "A $1 million bet? One sip did it."],
    ]
    beats = [
        {"narration": openings[0][1], "title": "One sip"},
        {"narration": "A toothpaste salesman saw a hit. Germany wouldn't let him sell it.",
         "title": "Germany says no", "callouts": [{"amount": "BLOCKED", "label": "Germany", "cue": "Germany"}]},
        {"narration": "He and the drink's Thai maker put up a million dollars. They added fizz. Other factories filled the cans. Austria got the first taste.",
         "title": "From tonic to can", "callouts": [
             {"amount": "$1M", "label": "Put up by the founders", "cue": "a million dollars"},
             {"amount": "FIZZ", "label": "A new recipe", "cue": "added fizz"}]},
        {"narration": "But before Red Bull took off, that little bottle was already waking up Thai workers.",
         "title": "It started in Thailand"},
    ]
    hero = "A tired 1980s Austrian traveler with sandy hair, white shirt and loosened navy tie"
    actions = [
        (f"{hero} jolts awake as the neck of a bare amber glass bottle touches his lips at a sunlit Bangkok counter", ""),
        ("Over the shoulder of a sandy-haired salesman looking down into his open sample case, rows of plain toothpaste tubes in sharp focus", "toothpaste tube closeup"),
        ("Macro at a customs counter, one small glass bottle in deep silhouette against a closed ribbed steel shutter, amber rim light traces the glass outline, the bottle's front is in shadow", ""),
        ("Single-subject close-up in tight side profile of a middle-aged Thai drink maker in a cream shirt, studying something below camera under a warm desk lamp. Crop tight from forehead to collarbone", ""),
        ("Extreme low-angle macro of two bundles of banknotes on a teak desk, focus on the compressed paper edges and plain paper bands. Printed faces of the banknotes point away from the camera", "banknote stacks closeup"),
        ("Explosive macro of soda bubbles racing up inside a glass of amber tonic", "carbonated drink bubbles"),
        ("A silver steel filling nozzle lowers into a row of unmarked slender silver and blue cans", "beverage can factory"),
        ("A conveyor whips rows of slender silver cans around a stainless steel turn, low tracking angle", "aluminum cans conveyor"),
        ("Table-height macro of one smooth silver aluminum can at a sunny Austrian cafe, focus on condensation and bare brushed metal. Cafe windows blur in the background, upper rim cropped out", "chilled soda can"),
        ("A tiny amber glass flask and a taller plain aluminum can in shadow on a warm studio table, strong amber backlight traces the outlines and reveals the different silhouettes", ""),
        ("Tight side profile of a Thai delivery worker in a teal work shirt, lips touch the neck of one small amber bottle entering from the right edge. Crop below the collarbones", ""),
        (f"{hero} holds a bare amber glass bottle just below his lips at the same sunlit Bangkok counter, one face in sharp focus", ""),
    ]
    return _micro_story(topic, openings, beats,
                        [{"illustration_prompt": action, "video_query": query} for action, query in actions],
                        ["The Thai Tonic That Became Red Bull", "Germany Blocked Red Bull. Austria Got It.",
                         "How One Sip Started Red Bull"],
                        "A toothpaste salesman and a Thai drink maker turned a tonic into Red Bull. Germany initially blocked the drink, while Austria got the first launch.",
                        ("https://www.formula1.com/en/latest/article/obituary-remembering-dietrich-mateschitz-red-bull-and-alphatauris-quiet.7CNRiGEhYVanRPbQAx79y",
                         "https://www.uni-potsdam.de/fileadmin/projects/professional-services/downloads/skripte-ws/Wintersemester2018/MS270_Red_Bull_Business_Case_080415.pdf"),
                        "mock" if mock else "story-reviewed")


def _illustrative_story(topic: str) -> VideoScript:
    openings = [
        ["One coin left?", "One coin left? Picture this baker."],
        ["Why bake one?", "Why bake one? Picture this baker."],
        ["Just one dollar?", "Just one dollar? Picture this baker."],
    ]
    beats = [
        {"narration": openings[0][1], "title": "One last coin"},
        {"narration": "Her oven was cold, and she had flour for one loaf.",
         "title": "One loaf left", "callouts": [{"amount": "1 LOAF", "label": "Flour left", "cue": "one loaf"}]},
        {"narration": "She put that loaf in the window with a knife. One free bite brought in a neighbor. By noon, the whole street wanted a taste.",
         "title": "The free bite"},
        {"narration": "The loaf never sold. Each bite bought her an order for tomorrow, starting with one coin.",
         "title": "The first order"},
    ]
    actions = ("holds one copper coin up to the camera", "stares into a dark oven",
               "shakes the last flour onto a scale", "folds dough on a floury counter",
               "slides a loaf onto a window ledge", "sets a bread knife next to the loaf",
               "offers a bread sample through her window", "watches a customer bite a slice",
               "leans out as customers line up on the street", "looks down at an empty bread board",
               "accepts a coin from a customer", "lifts the same copper coin toward the camera")
    shots = [{"illustration_prompt": f"A baker in a teal apron {action}, tiny sunlit bakery"}
             for action in actions]
    return _micro_story(topic, openings, beats, shots,
                        ["The Baker With One Loaf Left", "How a Free Bite Won a Customer",
                         "Why the Last Loaf Never Sold"],
                        "An illustrative micro-story about a baker with one loaf left. She uses samples to take orders for tomorrow.",
                        (), "mock")


def _generate_short(topic: str, mock: bool, trailer: bool) -> VideoScript:
    key = topic.casefold()
    if key == RED_BULL_STORY.casefold() or (consumer_topic(topic) or "").casefold().startswith("how red bull "):
        return _red_bull_story(topic, mock)
    fallback = _illustrative_story(topic)
    if mock:
        return fallback
    if not cloudflare_free_plan_confirmed():
        return replace(fallback, source="fallback", fallback_reason="Workers Free plan has not been confirmed")
    account, token = cloudflare_credentials()
    if not account or not token:
        return replace(fallback, source="fallback", fallback_reason="Cloudflare credentials missing")
    legacy = _legacy_short(topic)
    story = CONSUMER_STORIES.get(consumer_topic(topic)) or get_story(topic) or get_week_two(topic)
    sources = legacy.sources or (tuple(story.sources) if story else ())
    context = " ".join(beat.narration for beat in legacy.scenes) if legacy.sources else story.summary if story else ""
    prompt = f"""Write a 22-second dramatic micro-story about {topic!r}.
{"Connect it to the documentary subject." if trailer else ""}
Evidence: {context or "No verified premise. Use an explicitly labeled fictional example specific to the topic."}
Keep the supplied evidence and its scope. Invent no dialogue, personal details, prices, events, or motives for real people.
Use a human protagonist and four spoken beats, 55–65 words total: shock at 0–2s (4–8 words),
trap at 2–6s (8–14), exact clever move at 6–16s (21–32), and a twist at 16–22s (12–20).
Give the last beat a complete payoff that leads naturally back to the first action.
Use concrete verbs and simple spoken words. Ban estimates, revenue, distribution, partners,
company-wide, and margin. Skip ellipses and calls to action.
Return JSON with openings, beats, shots, titles and description.
openings: exactly three [lead, full opening beat] pairs, for a hidden contradiction, a secret rule,
and a surprising dollar breakdown, in that order. Use an evidence-backed question when needed.
Each lead must have punctuation and at most six short syllables. Follow it with a space and context.
beats: four objects with narration and title. Optional callouts have amount, label and verbatim spoken cue.
Keep any beat-one cue in all three openings. The selected opening will replace beats[0].narration.
shots: exactly 12 objects with illustration_prompt and optional video_query (2–4 generic stock terms
for objects or actions only, never for reenactments of a real person). The shot counts per beat are 1, 2, 6, 3.
Use dramatic macro object shots, over-the-shoulder perspectives, and single-subject close-ups.
Avoid visible hand-to-hand contact and complex hand poses. Show a deal through a prop or one person's reaction.
Repeat recurring character details consistently. Match the last framing to the first shot.
Give actionable stock queries on some middle shots for visual variety.
Visual style: {CINEMA_PREFIX}. {CINEMA_EXCLUSIONS}
Write only the action in each illustration_prompt. The renderer supplies the shared style and exclusions.
titles: three distinct specific titles under 55 characters. description: two sentences.
"""
    model, correction = PRIMARY_MODEL, ""
    reason = "Cloudflare did not return a validated micro-story"
    for _ in range(4):
        try:
            response = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                headers={"Authorization": f"Bearer {token}"},
                json={"messages": [{"role": "user", "content": prompt + correction}],
                      "max_tokens": 3000, "temperature": .25},
                timeout=(10, 50),
            )
            if response.status_code in {404, 410} and model == PRIMARY_MODEL:
                model = REPLACEMENT_MODEL
                continue
            response.raise_for_status()
            result = response.json()["result"]
            content = result.get("response") or result["choices"][0]["message"]["content"]
            data = _parse_json(content) if isinstance(content, str) else content
            script = _micro_story(topic, data["openings"], data["beats"], data["shots"], data["titles"],
                                  data["description"], sources, result.get("model") or model)
            return script
        except ScriptValidationError as exc:
            reason = f"Cloudflare script failed validation ({exc})"
            correction = "\nCorrect this validation error: " + str(exc)
        except requests.HTTPError as exc:
            reason = f"Cloudflare HTTP {exc.response.status_code}"
            if exc.response.status_code < 500:
                break
        except (requests.RequestException, ValueError, AttributeError, TypeError, KeyError, IndexError) as exc:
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
    account, token = cloudflare_credentials()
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
        script = _documentary_script(topic, offline)
        first = script.scenes[0]
        leads = [max(phrases, key=lambda lead: (score_hook(lead, topic) + 2 * sum(
            word.casefold() in first.narration.casefold().split() for word in SHORT_WORD.findall(lead))))
                 for phrases in FORMULAS.values()]
        return _lock_hook(script, tuple((lead, f"{lead} {first.narration}") for lead in leads))
    return _generate_short(topic, offline, trailer)


def save_script(script: VideoScript, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(script.to_dict(), indent=2), encoding="utf-8")
