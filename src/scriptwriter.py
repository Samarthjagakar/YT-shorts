"""Validated Cloudflare Workers AI script generation with an offline fixture."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from .launch_pack import get_story
from .week_two import get_week_two
from .runtime import FPS, scene_frames
from .week1 import FOLLOWUP, Battle, get_battle

EXPLAINER_VISUALS = {"live_counter", "cost_breakdown", "wealth_race", "scale_shock", "bar_race", "finale"}
VISUALS = {"hook_title", "bar_chart_race", "kpi_split"} | EXPLAINER_VISUALS
SFX = {"none", "whoosh", "pop"}
PRIMARY_MODEL = "@cf/meta/llama-3.1-8b-instruct"
REPLACEMENT_MODEL = "@cf/google/gemma-4-26b-a4b-it"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class ScriptValidationError(ValueError):
    pass


@dataclass(frozen=True)
class Scene:
    narration: str
    visual_type: str
    chart_data: dict[str, Any]
    sfx: str = "none"
    duration_seconds: float = 3.0

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> "Scene":
        if not isinstance(raw, dict):
            raise ScriptValidationError(f"scenes[{index}] must be an object")
        missing = {"narration", "visual_type", "chart_data"} - raw.keys()
        if missing:
            raise ScriptValidationError(f"scenes[{index}] missing {sorted(missing)}")
        extra = raw.keys() - {"narration", "visual_type", "chart_data", "sfx", "duration_seconds"}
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
        return cls(narration.strip(), kind, chart, sfx, float(duration))


@dataclass(frozen=True)
class VideoScript:
    topic: str
    hook: str
    scenes: list[Scene]
    source: str = "mock"
    fallback_reason: str | None = None

    @classmethod
    def from_dict(cls, raw: Any) -> "VideoScript":
        if not isinstance(raw, dict):
            raise ScriptValidationError("script root must be an object")
        extra = set(raw) - {"topic", "hook", "scenes"}
        if extra:
            raise ScriptValidationError(f"unexpected root keys: {sorted(extra)}")
        topic, hook, scenes = raw.get("topic"), raw.get("hook"), raw.get("scenes")
        if not isinstance(topic, str) or not topic.strip():
            raise ScriptValidationError("topic must be non-empty")
        if not isinstance(hook, str) or not hook.strip():
            raise ScriptValidationError("hook must be non-empty")
        if not isinstance(scenes, list) or not 3 <= len(scenes) <= 12:
            raise ScriptValidationError("scenes must contain 3-12 items")
        return cls(topic.strip(), hook.strip(), [Scene.from_dict(x, i) for i, x in enumerate(scenes)])

    def to_dict(self) -> dict[str, Any]:
        return {"topic": self.topic, "hook": self.hook, "scenes": [asdict(scene) for scene in self.scenes]}


def _validate_chart(kind: str, data: dict[str, Any], index: int) -> None:
    if kind in EXPLAINER_VISUALS:
        _validate_explainer(kind, data, index)
        return
    required = {
        "hook_title": {"title", "subtitle"},
        "bar_chart_race": {"title", "unit"},
        "kpi_split": {"metric", "left_label", "left_value", "right_label", "right_value"},
    }[kind]
    optional = {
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


def _launch_plan(story) -> VideoScript:
    plan = [Scene(line, kind, data, "whoosh" if i == 0 else "pop" if i % 3 == 2 else "none", 3.5)
            for i, (kind, line, data) in enumerate(story.beats)]
    if not all(_natural_line(scene.narration, 11) for scene in plan):
        raise ScriptValidationError(f"Review 8–11-word delivery in {story.title}")
    return replace(VideoScript.from_dict(VideoScript(story.topic, plan[0].narration, plan).to_dict()),
                   source="launch-reviewed")


def _launch_script(raw, reviewed, model) -> VideoScript:
    if not isinstance(raw, dict) or raw.keys() != {"scenes"} or not isinstance(raw["scenes"], list):
        raise ScriptValidationError("return an object with exactly scenes")
    if len(raw["scenes"]) != len(reviewed.scenes):
        raise ScriptValidationError("return all eight scenes")
    scenes = []
    for i, (entry, scene) in enumerate(zip(raw["scenes"], reviewed.scenes, strict=True)):
        line = entry.get("narration") if isinstance(entry, dict) and entry.get("visual_type") == scene.visual_type else None
        # Preserve the wording of the hook and factual claims. Keep a reviewed line
        # when an AI edit changes its word order, introduces terms, or misses its brief.
        if (i and isinstance(line, str) and _natural_line(line, 11)
                and re.findall(r"[^\W_]+(?:['’][^\W_]+)*", line.casefold())
                == re.findall(r"[^\W_]+(?:['’][^\W_]+)*", scene.narration.casefold())):
            scene = replace(scene, narration=line.strip())
        scenes.append(scene)
    if scenes == reviewed.scenes:
        raise ScriptValidationError("no usable narration edits; preserve reviewed words and adjust punctuation")
    return replace(reviewed, scenes=scenes, source=model)


def mock_script(topic: str) -> VideoScript:
    """Deterministic Tech/Big-Business battle suitable for offline E2E tests."""
    if not ("nvidia" in topic.casefold() and "apple" in topic.casefold()):
        return VideoScript(topic, "What changes across 3 data snapshots?", [
            Scene("Here is an illustrative data battle.", "hook_title",
                  {"title": topic[:75], "subtitle": "OFFLINE DEMO"}, "whoosh"),
            Scene("Both sides start close in this sample.", "bar_chart_race",
                  {"title": "SAMPLE · START", "labels": ["Side A", "Side B"], "values": [40, 30], "unit": "pts"}, "pop"),
            Scene("In the sample, the lead changes hands.", "bar_chart_race",
                  {"title": "SAMPLE · MIDPOINT", "labels": ["Side A", "Side B"], "values": [50, 65], "unit": "pts"}, "whoosh"),
            Scene("Here is how the illustrative numbers finish.", "kpi_split",
                  {"metric": "SAMPLE · FINAL", "left_label": "SIDE A", "right_label": "SIDE B",
                   "left_value": "70", "right_value": "85", "footer": "Illustrative data"}, "pop"),
        ])
    return VideoScript.from_dict({
        "topic": topic,
        "hook": "Nvidia versus Apple: the trillion-dollar market-cap race",
        "scenes": [
            {"narration": "Two tech giants. One astonishing market cap race.", "visual_type": "hook_title",
             "chart_data": {"title": "NVIDIA vs APPLE", "subtitle": "THE $4T RACE", "accent": "#76B900"}, "sfx": "whoosh", "duration_seconds": 3.0},
            {"narration": "In 2015 Apple towered over Nvidia by twenty times.", "visual_type": "bar_chart_race",
             "chart_data": {"title": "MARKET CAP · 2015", "labels": ["Apple", "Nvidia"], "values": [583, 29], "unit": "$B"}, "sfx": "pop", "duration_seconds": 3.2},
            {"narration": "By 2024 AI demand launched Nvidia into the lead.", "visual_type": "bar_chart_race",
             "chart_data": {"title": "MARKET CAP · 2024", "labels": ["Nvidia", "Apple"], "values": [3335, 3285], "unit": "$B"}, "sfx": "whoosh", "duration_seconds": 3.2},
            {"narration": "The winner changed, but both reshaped global technology.", "visual_type": "kpi_split",
             "chart_data": {"metric": "PEAK VALUE", "left_label": "NVIDIA", "left_value": "$4.5T", "right_label": "APPLE", "right_value": "$4.0T", "footer": "Illustrative 2026 scenario"}, "sfx": "pop", "duration_seconds": 3.1},
        ],
    })


def _parse_json(text: str) -> dict[str, Any]:
    fence = chr(96) * 3
    fenced = re.findall(f"{fence}(?:json)?\\s*(.*?)\\s*{fence}", text, re.I | re.S)
    decoder = json.JSONDecoder()
    for candidate in [*fenced, text]:
        start = candidate.find("{")
        if start < 0:
            continue
        candidate = candidate[start:]
        # Strip dangling commas outside quoted strings.
        repaired = re.sub(r'("(?:\\.|[^"\\])*")|,\s*(?=[}\]])',
                          lambda match: match[1] or "", candidate)
        for version in (candidate, repaired):
            try:
                value, _ = decoder.raw_decode(version)
                if isinstance(value, dict):
                    return value
            except json.JSONDecodeError:
                continue
    raise ScriptValidationError("model response did not contain a valid JSON object")


def mock_requested(mock: bool = False) -> bool:
    load_dotenv(ENV_FILE)
    return mock or os.getenv("MOCK_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def _live_script(raw: dict[str, Any], topic: str, model: str) -> VideoScript:
    script = VideoScript.from_dict(raw)
    frames = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    if not 8 <= len(script.scenes) <= 11 or not 28 * FPS <= frames <= 38 * FPS:
        raise ScriptValidationError("use 8–11 scenes totaling 28–38 seconds")
    if script.scenes[0].visual_type != "hook_title":
        raise ScriptValidationError("the first scene must be hook_title")
    if any(not _natural_line(scene.narration) for scene in script.scenes):
        raise ScriptValidationError("narration needs 8–12 spoken words per scene with numerals spelled out")
    comparisons = [scene for scene in script.scenes if scene.visual_type not in {"hook_title", "finale"}]
    if len(comparisons) < 3 or any("source_note" not in scene.chart_data for scene in comparisons):
        raise ScriptValidationError("include at least three comparison scenes and a source_note on every chart")
    return replace(script, topic=topic, source=model)


def _natural_line(text: str, maximum: int = 12) -> bool:
    return not any(char.isdigit() for char in text) and 8 <= len(
        re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text)
    ) <= maximum


def _grounded_plan(battle: Battle) -> list[Scene]:
    def card(title: str, subtitle: str, narration: str, sfx: str = "none") -> Scene:
        return Scene(narration, "hook_title", {"title": title, "subtitle": subtitle}, sfx, 3.2)

    def comparison(index: int) -> Scene:
        point = battle.snapshots[index]
        return Scene(point.narration, "bar_chart_race",
                     {"title": point.title, "labels": [battle.left, battle.right],
                      "values": [point.left, point.right], "unit": point.unit,
                      "source_note": point.source}, "pop", 3.2)

    scenes = [
        card(f"{battle.left.upper()} VS {battle.right.upper()}", battle.subtitle, battle.hook, "whoosh"),
        card("THE METRIC", battle.subtitle, battle.scope),
        comparison(0),
        card("THE STARTING GAP", battle.snapshots[0].title, battle.between[0]),
        comparison(1),
        card("THE MIDDLE SNAPSHOT", battle.snapshots[1].title, battle.between[1]),
        comparison(2),
        card("THE FINAL SNAPSHOT", battle.snapshots[2].title, FOLLOWUP[battle.left]),
        card("THE FINE PRINT", "CHECK THE DEFINITIONS", battle.caveat),
        card("THE TAKEAWAY", battle.subtitle, battle.ending, "pop"),
    ]
    if (battle.left, battle.right) == ("Nvidia", "Apple"):
        # Editorial anchors keep the sourced story beats and intentional pauses intact.
        story = (
            "Apple was ten times bigger. So how did Nvidia catch up?",
            "Let's rewind to the start, when Apple seemed untouchable.",
            "Back then, Apple was worth more than ten Nvidias.",
            "That lead looked enormous... until you see what happened next.",
            "Fast forward... Apple's relative lead was much smaller by March.",
            "Here's the turn... the ranking flipped within one year.",
            "The new ranking had Nvidia ahead... by about half a trillion.",
            "That's the March snapshot where Nvidia took first place.",
            "Remember, this is one day in a much longer race.",
            "A tenfold gap, then a reversal. That's the Nvidia story.",
        )
        scenes = [replace(scene, narration=line) for scene, line in zip(scenes, story, strict=True)]
    return scenes


def _grounded_script(raw: dict[str, Any], topic: str, model: str, plan: list[Scene]) -> VideoScript:
    lines, hook = raw.get("narration"), raw.get("hook")
    if (raw.keys() != {"hook", "narration"} or not isinstance(hook, str) or not hook.strip()
            or not isinstance(lines, list) or len(lines) != len(plan)
            or not all(isinstance(line, str) and 2 <= len(line.split()) <= 13 for line in lines)):
        raise ScriptValidationError("return exactly hook (string) and narration (ten short strings)")
    # Keep the reviewed hook, follow-up and caveat. Use reviewed wording on rejected rewrites.
    fixed_lines = {0, 7, 8}
    if "nvidia" in topic.casefold() and "apple" in topic.casefold():
        fixed_lines |= {3, 5, 6, 9}
    merged = [scene if i in fixed_lines or not _natural_line(line) else replace(scene, narration=line.strip())
              for i, (scene, line) in enumerate(zip(plan, lines, strict=True))]
    return _live_script(VideoScript(topic, plan[0].narration, merged).to_dict(), topic, model)


def generate_script(topic: str, mock: bool = False) -> VideoScript:
    story = get_story(topic) or get_week_two(topic)
    launch = _launch_plan(story) if story else None
    if mock_requested(mock):
        return replace(launch, source="mock") if launch else mock_script(topic)
    account, token = (os.getenv(key, "").strip() for key in ("CF_ACCOUNT_ID", "CF_API_TOKEN"))
    if not account or not token:
        if launch:
            return replace(launch, fallback_reason="Cloudflare credentials missing")
        return replace(mock_script(topic), source="fallback", fallback_reason="Cloudflare credentials missing")
    prompt = f"""Write a punchy consumer-first Tech, AI, or Business YouTube Short on {topic!r}.
Use ten scenes and enter 3.2 for each draft duration_seconds. Actual cuts follow the recording.
Write exactly 8–12 conversational spoken words per narration line. Spell out spoken numbers.
Write like a sharp tech storyteller speaking to one person. Have each beat move the story
from setup to contrast to payoff. Let the charts carry most numbers. Use contractions, a
rhetorical question, short contrasting clauses, and commas or an occasional ... for a breath.
Avoid stat-list phrasing, repeated transitions, tongue-twisters, and empty hype. Open with
a numeric curiosity gap and pay it off at the end. Include at least
three dated quantitative scenes in the format that fits the story. The final spoken line
should lead naturally back into the opening hook on replay. Prefer audited
filings, company reports or comparable dated snapshots and the latest reliably known figures.
Do not invent 2026 figures or call older data current. Compare the same units and periods,
flag estimates and differences in definitions, and use an earlier dated comparison if unsure.
Return one JSON object with exactly topic, hook, scenes. The root hook MUST be a plain
one-sentence string. The opening hook_title belongs inside scenes[0].
This abbreviated JSON example shows the shape; the actual scenes array must have ten items:
{{"topic":"Company A vs Company B","hook":"Can a 20 point gap disappear?","scenes":[
{{"narration":"Could a twenty point gap really disappear that quickly?","visual_type":"hook_title","chart_data":
{{"title":"A VS B","subtitle":"A 20 POINT GAP"}},"sfx":"whoosh","duration_seconds":3.2}},
{{"narration":"A led by twenty points at the start.","visual_type":"bar_chart_race","chart_data":
{{"title":"2020 SNAPSHOT","labels":["A","B"],"values":[80,60],"unit":"pts",
"source_note":"Example only, 2020"}},"sfx":"pop","duration_seconds":3.2}}]}}
Each scene has narration,
visual_type, chart_data, sfx (none, whoosh or pop), duration_seconds. First scene:
hook_title with chart_data title and subtitle. Bar charts: bar_chart_race with title,
two labels, two nonnegative numeric values, unit (e.g. "$B") and source_note. KPI cards:
kpi_split with metric, left_label, left_value, right_label, right_value, source_note and
optional footer. KPI values are strings with units. Include source and date in each source_note.
Use these other templates when they fit the supplied topic. Each needs title and brands
(one to three company names). A live_counter also needs rate (USD per second) and
source_note. A cost_breakdown or scale_shock also needs labels, values, unit, and
source_note. Use two to four labeled values for a receipt and two or three for a scale
comparison. A wealth_race needs years, labels for the investment and benchmark,
series (two arrays of portfolio values, one value per year), pins and pin_indices
(matching milestone labels and year indices, or two empty arrays), and source_note.
Finish on a finale with title, brands, and subtitle if the story suits it.
For private unit costs, show published aggregates or label estimates. For clocks,
state the dated averaging period. Label simulated returns with the start/end dates
and treatment of dividends. Never present unverifiable 2026 figures as facts.
Keep display titles and labels short. JSON only, no extra keys."""
    battle = get_battle(topic)
    plan = _grounded_plan(battle) if battle else []
    if battle:
        lines = "\n".join(f"{index + 1}. {scene.narration}" for index, scene in enumerate(plan))
        prompt = f"""You are writing a fast YouTube Tech Data Battle about {topic}.
Polish the 10 fact-checked voiceover lines below while preserving their order, dates,
meaning and scope. Each line must have 8 to 12 easy spoken words and one clear thought.
Talk to one listener and carry the tension across scenes. Use contractions, short contrasts,
and natural transitions instead of reading chart labels. Preserve commas and intentional ...
pauses where the reveal lands. Spell out numbers. Do not add facts or empty hype.
The output is compact JSON only, with exactly these two keys:
{{"hook":"one short hook sentence", "narration":["line 1","line 2","line 3","line 4",
"line 5","line 6","line 7","line 8","line 9","line 10"]}}.
Here are the lines to polish:
{lines}"""
    if launch:
        beats = [{"visual_type": scene.visual_type, "narration": scene.narration} for scene in launch.scenes]
        prompt = f"""Polish a consumer-first YouTube Short called {story.title!r} for Christopher Neural at natural speed.
The first three seconds should put the curiosity question up front. Write eight to eleven easy spoken
words per scene. Keep the supplied template for each beat because its data is independently sourced.
Keep the reviewed words and their order. Adjust punctuation for natural delivery at neutral speed.
Keep contractions and spelled-out numbers. Do not add claims, figures, or caveats.
Return this JSON shape exactly, preserving all eight entries. Adjust delivery punctuation where useful.
{json.dumps({"scenes": beats}, ensure_ascii=False)}"""
    model, correction = PRIMARY_MODEL, ""
    reason = "Cloudflare did not return a validated script"
    for _ in range(2):
        try:
            response = requests.post(
                f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                headers={"Authorization": f"Bearer {token}"},
                json={"messages": [{"role": "user", "content": prompt + correction}],
                      "max_tokens": 1000 if plan or launch else 4000, "temperature": 0.15},
                timeout=(10, 50),
            )
            if response.status_code in {404, 410} and model == PRIMARY_MODEL:
                reason = f"requested model unavailable (HTTP {response.status_code})"
                model = REPLACEMENT_MODEL
                continue
            if response.status_code >= 400:
                reason = f"Cloudflare HTTP {response.status_code}"
                if response.status_code < 500:
                    break
                continue
            payload = response.json()
            if not payload.get("success"):
                reason = "Cloudflare returned an unsuccessful response"
                break
            result = payload.get("result") or {}
            content = result.get("response")
            if not content and result.get("choices"):
                content = result["choices"][0].get("message", {}).get("content")
            if isinstance(content, str):
                content = _parse_json(content)
            reported_model = result.get("model") or model
            if launch:
                return _launch_script(content, launch, reported_model)
            if plan and isinstance(content, dict):
                return _grounded_script(content, topic, reported_model, plan)
            return _live_script(content, topic, reported_model)
        except ScriptValidationError as exc:
            reason = f"Cloudflare script failed validation ({exc})"
            correction = "\nCorrect this validation error in a fresh JSON object: " + str(exc)
        except (requests.RequestException, ValueError, AttributeError, TypeError, KeyError) as exc:
            reason = f"Cloudflare request or response failed ({type(exc).__name__})"
    if launch:
        return replace(launch, fallback_reason=reason)
    if plan:
        reviewed = VideoScript(topic, plan[0].narration, plan)
        return replace(_live_script(reviewed.to_dict(), topic, "week1-reviewed"), fallback_reason=reason)
    return replace(mock_script(topic), source="fallback", fallback_reason=reason)


def save_script(script: VideoScript, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(script.to_dict(), indent=2), encoding="utf-8")
