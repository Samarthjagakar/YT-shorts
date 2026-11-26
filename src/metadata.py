"""Generate upload drafts and a resumable index from completed renders."""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from .launch_pack import STORIES, get_story
from .scriptwriter import VideoScript
from .week1 import get_battle

IST = timezone(timedelta(hours=5, minutes=30), "IST")
UPLOAD_TIME = time(19, 30, tzinfo=IST)
TAGS = ("business analysis", "financial data", "technology stocks", "market trends",
        "investing education", "corporate strategy", "data visualization", "business news")
FIELDS = ("topic", "mode", "title", "description", "tags", "day", "scheduled_at_ist",
          "status", "script_source", "voice", "video_file", "metadata_file")
WEEK_TITLES = {
    "Nvidia": "Nvidia vs Apple: How Did a 10× Gap Flip?",
    "OpenAI": "OpenAI vs Anthropic: How Did a 5× Gap Flip?",
    "Netflix": "Netflix vs Disney+: 3 Snapshots, Who Pulled Away?",
    "Tesla": "Tesla vs BYD: Who Won the 2 Million EV Race?",
    "Microsoft": "Microsoft vs Google: Who Grew Faster in 3 Years?",
    "Amazon": "Amazon vs Walmart: How Did a $73B Lead Vanish?",
    "Falcon 9": "SpaceX vs NASA: Why the 13× Cost-per-Kilo Gap?",
}


def topic_key(topic: str) -> str:
    return " ".join(topic.casefold().split())


def next_upload_date(now: datetime | None = None) -> date:
    now = now.astimezone(IST) if now else datetime.now(IST)
    return now.date() if now < datetime.combine(now.date(), UPLOAD_TIME) else now.date() + timedelta(days=1)


def _chart_points(script: VideoScript) -> list[str]:
    points = []
    for scene in script.scenes:
        data = scene.chart_data
        if scene.visual_type == "bar_chart_race":
            unit = data["unit"].strip()
            pairs = [f"{label} ${value:,g}{unit[1:]}" if unit.startswith("$")
                     else f"{label} {value:,g} {unit}"
                     for label, value in zip(data["labels"], data["values"], strict=True)]
            point = f"{data['title']}: {' vs '.join(pairs)}"
        elif scene.visual_type == "kpi_split":
            point = (f"{data['metric']}: {data['left_label']} {data['left_value']} vs "
                     f"{data['right_label']} {data['right_value']}")
        else:
            continue
        if data.get("source_note"):
            point += f" ({data['source_note']})"
        if point not in points:
            points.append(point)
    return points


def _title_and_tags(script: VideoScript, points: list[str]) -> tuple[str, list[str]]:
    opening = script.scenes[0].chart_data.get("title", script.topic)
    topic_words = script.topic.split()
    matchup = re.split(r"\s+vs\.?\s+", opening, maxsplit=1, flags=re.I)
    lead_tag = topic_words[0]
    second_tag = re.split(r"\s+vs\.?\s+", script.topic, maxsplit=1, flags=re.I)
    second_tag = second_tag[-1].split()[0] if len(second_tag) > 1 else "tech business"
    if len(matchup) == 2 and len(opening) <= 32:
        subject = opening.title()
    else:
        subject = script.topic[:28].rsplit(" ", 1)[0] if len(script.topic) > 28 else script.topic
    if len(points) >= 3:
        title = f"{subject}: {len(points)} Data Points, Who Led?"
    else:
        title = f"{subject}: 2 Rivals, Who Took the Lead?"
    battle = get_battle(script.topic)
    if battle and script.source not in {"mock", "fallback"}:
        title = WEEK_TITLES[battle.left]
        lead_tag, second_tag = ("SpaceX", "NASA") if battle.left == "Falcon 9" else (battle.left, battle.right)
    if story := get_story(script.topic):
        return story.title, list(dict.fromkeys([*story.brands, *TAGS, "consumer business"]))[:10]
    tags = list(dict.fromkeys([lead_tag, second_tag, *TAGS, "company comparison", "tech finance"]))[:10]
    return title if len(title) < 60 else f"{subject[:24]}: 2 Rivals, Who Led?", tags


def make_metadata(script: VideoScript, video: Path, root: Path, mode: str, day: int,
                  start: date, voice: str, verification: dict) -> dict:
    points = _chart_points(script)
    title, tags = _title_and_tags(script, points)
    highlights = [points[index] for index in sorted({0, len(points) // 2, len(points) - 1})] if points else []
    live = script.source not in {"mock", "fallback"}
    note = "" if live else "\n\nOffline draft with illustrative data. Review before publishing."
    story = get_story(script.topic)
    description = (f"{script.hook}\n\n{story.summary}" if story else
                   f"{script.topic}. {script.hook}\n\n" + "\n".join(f"• {point}" for point in highlights))
    battle = get_battle(script.topic)
    refs = list(story.sources) if story else list(battle.source_urls) if battle and live else []
    if refs:
        description += "\n\nSources\n" + "\n".join(refs)
    description += note + ("\n\n#Shorts #TechBusiness #Finance" if mode == "shorts" else "\n\n#TechBusiness #Finance")
    return {
        "topic": script.topic, "mode": mode, "title": title, "description": description,
        "tags": tags, "key_data_points": points, "source_urls": refs, "day": day,
        "scheduled_at_ist": datetime.combine(start + timedelta(days=day - 1), UPLOAD_TIME).isoformat(),
        "status": "review_required" if live else "offline_draft",
        "script_source": script.source, "fallback_reason": script.fallback_reason, "voice": voice,
        "video_file": video.relative_to(root).as_posix(),
        "metadata_file": (video.parent / "metadata.json").relative_to(root).as_posix(),
        "verification": verification,
    }


def read_completed(root: Path) -> list[dict]:
    rows = []
    for path in sorted(root.glob("*/metadata.json")):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            video = path.parent / Path(item["video_file"]).name
            if (video.is_file() and video.stat().st_size and all(key in item for key in FIELDS)
                    and item.get("verification")):
                rows.append(item)
        except (ValueError, OSError, KeyError, TypeError):
            continue
    return rows


def write_metadata(item: dict, path: Path) -> None:
    temp = path.with_name("metadata.partial.json")
    temp.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def write_upload_sheet(root: Path) -> None:
    latest = {}
    for row in read_completed(root):
        key = (topic_key(row["topic"]), row["mode"])
        prior = latest.get(key)
        if prior is None or prior["status"] == "offline_draft" or row["status"] != "offline_draft":
            latest[key] = row
    launch = [latest.get((topic_key(story.topic), "shorts")) for story in STORIES]
    selected = launch if all(row and row["status"] != "offline_draft" for row in launch) else latest.values()
    rows = sorted(selected, key=lambda row: (row["scheduled_at_ist"], row["topic"], row["status"]))
    temp = root / "upload_sheet.partial.csv"
    with temp.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "tags": ", ".join(row["tags"])})
    temp.replace(root / "upload_sheet.csv")
