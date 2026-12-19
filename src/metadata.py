"""Generate upload drafts and a resumable index from completed renders."""
from __future__ import annotations

import csv
import json
import os
import re
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .consumer_pack import LOUIS_VUITTON_TOPIC, STORIES as CONSUMER_STORIES, consumer_position, consumer_topic
from .dashboard import write_dashboard
from .hooks import title_options
from .launch_pack import STORIES, get_story
from .reviewed_shorts import REVIEWED_SHORTS
from .runtime import FPS, chapter_timestamp
from .week_two import get_week_two
from .scriptwriter import VideoScript
from .thumbnails import THUMBNAIL, THUMBNAIL_COLUMN, resolve_video_path
from .week1 import get_battle

IST = timezone(timedelta(hours=5, minutes=30), "IST")
UPLOAD_TIME = time(19, 30, tzinfo=IST)
TAGS = ("business analysis", "financial data", "technology stocks", "market trends",
        "investing education", "corporate strategy", "data visualization", "business news")
FIELDS = ("topic", "mode", "title", "description", "tags", "day", "scheduled_at_ist",
          "status", "script_source", "voice", "video_file", "metadata_file")
EDITORIAL_FIELDS = ("title_a", "title_b", "title_c", "series_name", "pinned_comment", "chapters",
                    "opening_a_frame", "opening_b_frame", "opening_b_file", "opening_test_seconds")
YOUTUBE_FIELDS = ("youtube_video_id", "youtube_studio_url", "youtube_privacy_status", "youtube_thumbnail_status")
LAUNCH_VARIANTS = {
    "Apple": ("The $714 Gap Inside a $1,199 iPhone", "What Does a $1,199 iPhone Really Cost to Build?", "Behind the Price"),
    "Nvidia": ("The $1,000 Nvidia Bet That Became $263K", "Would You Buy an iPhone or Nvidia in 2016?", "If You'd Invested"),
    "Amazon": ("Watch Amazon Ring Up $796K in 35 Seconds", "How Much Does Amazon Sell Before You Scroll?", "Money in Motion"),
    "Starbucks": ("The Biggest Cost in Every $100 at Starbucks", "What Starbucks Keeps From $100 in Sales", "Behind the Price"),
    "Costco": ("Why Costco Keeps Lunch at $1.50", "The $5B Business Behind Costco’s Hot Dog", "Behind the Price"),
    "Ferrari": ("What One Ferrari Is Worth in Toyota Profits", "Ferrari vs Toyota: What Does Each Car Earn?", "Scale Check"),
    "OpenAI": ("How ChatGPT Got to 100 Million So Fast", "ChatGPT vs TikTok: The 100 Million User Race", "Scale Check"),
}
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
    return (consumer_topic(topic) or " ".join(topic.split())).casefold()


def upload_receipt_path(root: Path, topic: str, mode: str) -> Path:
    key = sha256(topic_key(topic).encode("utf-8")).hexdigest()[:24]
    return root / ".youtube_uploads" / f"{key}-{mode}.json"


def read_topics(path: Path) -> list[str]:
    unique = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        topic = line.strip()
        if topic and not topic.startswith("#"):
            unique.setdefault(topic_key(topic), topic)
    return list(unique.values())


def queued_days() -> dict[str, int]:
    path = Path(__file__).resolve().parents[1] / "topics_days8_to_30.txt"
    return {topic_key(topic): day for day, topic in enumerate(read_topics(path), 8)} if path.is_file() else {}


def next_upload_date(now: datetime | None = None) -> date:
    now = now.astimezone(IST) if now else datetime.now(IST)
    return now.date() if now < datetime.combine(now.date(), UPLOAD_TIME) else now.date() + timedelta(days=1)


def week_one_slot(day: int) -> datetime:
    offset, evening = divmod(day - 2, 2)
    day_date = date(2026, 11, 28) + timedelta(days=offset)
    return datetime.combine(day_date, time(23 if evening else 19, 30, tzinfo=IST))


def consumer_slot(topic: str) -> datetime:
    position = consumer_position(topic)
    if position is None:
        raise ValueError(f"Consumer batch topic not found: {topic}")
    offset, second = divmod(position - 1, 2)
    return datetime.combine(date(2026, 12, 8) + timedelta(days=offset), time(23 if second else 19, 30, tzinfo=IST))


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
    if story := get_story(script.topic) or get_week_two(script.topic):
        return story.title, list(dict.fromkeys([*story.brands, *TAGS, "consumer business"]))[:10]
    if topic_key(script.topic) in queued_days():
        title = script.topic if len(script.topic) < 60 else script.topic[:56].rsplit(" ", 1)[0] + "…"
    tags = list(dict.fromkeys([lead_tag, second_tag, *TAGS, "company comparison", "tech finance"]))[:10]
    return title if len(title) < 60 else f"{subject[:24]}: 2 Rivals, Who Led?", tags


def editorial_fields(topic: str, title: str) -> dict:
    story = get_story(topic)
    if story:
        b, c, series = LAUNCH_VARIANTS[story.brands[0]]
        comment = f"{story.summary} Which number surprised you most?"
    elif story := get_week_two(topic):
        b = f"{story.brands[0]}: The Number Behind the Story"
        c = f"{title[:43].rstrip(' ?.!')} Explained"
        series, comment = "Behind the Numbers", story.summary
    else:
        b = f"{title[:40].rstrip(' ?.!')} Explained"
        c = f"The Data Behind {topic[:37].rstrip(' ?.!')}"
        series, comment = "Scale Check", "Which comparison would you like to see broken down next?"
    return {"title_a": title, "title_b": b, "title_c": c,
            "series_name": f"MetricFlow · {series}", "pinned_comment": comment}


def photo_credit_text(credits: list[dict]) -> str:
    if not credits:
        return ""
    lines = (f"{photo['title']} — {photo['artist'] or photo.get('provider', 'Wikimedia Commons')} · "
             f"{photo['license']} · {photo['url']} {photo['license_url']}".strip() for photo in credits)
    return "\n\nPhoto credits (cropped and color graded)\n" + "\n".join(lines)


def make_metadata(script: VideoScript, video: Path, root: Path, mode: str, day: int,
                  start: date, voice: str, verification: dict, photo_credits: list[dict] | None = None,
                  *, stock_credits: list[dict] | None = None) -> dict:
    points = _chart_points(script)
    title, tags = _title_and_tags(script, points)
    highlights = [points[index] for index in sorted({0, len(points) // 2, len(points) - 1})] if points else []
    live = script.source not in {"mock", "fallback"}
    note = "" if live else "\n\nOffline draft with illustrative data. Review before publishing."
    consumer = (CONSUMER_STORIES.get(consumer_topic(script.topic))
                if script.is_retention_short or script.scenes[0].visual_type == "consumer_price" else None)
    story = None if script.chapters else consumer or get_story(script.topic) or get_week_two(script.topic)
    editorial = editorial_fields(script.topic, title)
    if consumer:
        title = consumer.title
        tags = [consumer.brand, "consumer prices", "price breakdown", "business explained", "MetricFlow"]
        editorial = {"title_a": title, "title_b": f"{consumer.brand}: The Story Behind the Price",
                     "title_c": f"{consumer.brand} by the Numbers",
                     "series_name": "MetricFlow · Behind the Price",
                     "pinned_comment": "What price should we break down next?"}
        if not script.is_retention_short:
            points = [f"{scene.chart_data['stat']} · {scene.chart_data['label']}" for scene in script.scenes[1:-1]]
    description = (f"{script.hook}\n\n{story.summary}" if story else
                   f"{script.topic}. {script.hook}\n\n" + "\n".join(f"• {point}" for point in highlights))
    battle = get_battle(script.topic)
    refs = list(script.sources) or (list(story.sources) if story else list(battle.source_urls) if battle and live else [])
    if script.is_retention_short:
        reviewed = REVIEWED_SHORTS.get(script.topic.casefold())
        title = reviewed.title if reviewed else consumer.title if consumer else script.topic.strip()
        if "ferrari" in script.topic.casefold() and "celebrities" in script.topic.casefold():
            title = "The $3.9 Million Ferrari That Sold Out Before Its Reveal"
            tags = ["Ferrari", "Ferrari F80", "supercars", "limited edition", "MetricFlow"]
        title = re.sub(r"#\s*", "", title)[:100]
        points = [f"{callout['amount']} · {callout['label']}" for scene in script.scenes
                  for callout in scene.chart_data["callouts"]]
        if script.description:
            description = script.description
            note = ""
        else:
            scope = list(dict.fromkeys(scene.chart_data["source_note"] for scene in script.scenes))
            description = "\n".join((script.hook, *scope, "", *points))
        editorial = editorial_fields(script.topic, title)
        refs = list(script.sources)
    if script.chapters:
        known = CONSUMER_STORIES.get(consumer_topic(script.topic))
        title = known.title if known and consumer_topic(script.topic) == LOUIS_VUITTON_TOPIC else script.topic
        if known:
            tags = [known.brand, *TAGS]
        editorial = editorial_fields(script.topic, title)
        description = f"{script.hook}\n\n" + "\n".join(
            f"{chapter_timestamp(start // FPS)} {chapter}" for chapter, start, _ in script.chapter_frames)
        if not live:
            note = "\n\nOffline verification draft with procedural narration."
    if script.title_drafts:
        title = script.title_drafts[0]
        editorial.update(zip(("title_a", "title_b", "title_c"), script.title_drafts, strict=True))
        if not live:
            note = "\n\nOffline verification draft with procedural narration."
    elif mode == "shorts" and script.hook_options:
        subject = consumer.brand if consumer else story.brands[0] if story else title
        editorial.update(zip(("title_a", "title_b", "title_c"), title_options(title, script.hook, subject), strict=True))
    if refs:
        description += "\n\nSources\n" + "\n".join(refs)
    description += photo_credit_text(photo_credits or [])
    if stock_credits:
        description += "\n\nStock video by Pexels contributors\n" + "\n".join(
            f"{clip['artist'] or 'Pexels'} · {clip['url']}" for clip in stock_credits)
    description += note + ("\n\n#Shorts #TechBusiness #Finance" if mode == "shorts" else "\n\n#TechBusiness #Finance")
    thumbnail = video.with_name(THUMBNAIL)
    return {
        "topic": script.topic, "mode": mode, "title": title, "description": description,
        **editorial,
        **({"opening_hook": script.hook, "hook_options": script.to_dict()["hook_options"]} if script.hook_options else {}),
        "tags": tags, "key_data_points": points, "source_urls": refs, "day": day,
        "scheduled_at_ist": (consumer_slot(script.topic) if consumer
                             else week_one_slot(day) if get_story(script.topic) and 2 <= day <= 7
                             else datetime.combine(start + timedelta(days=day - 1), UPLOAD_TIME)).isoformat(),
        "status": "review_required" if live else "offline_draft",
        "script_source": script.source, "fallback_reason": script.fallback_reason, "voice": voice,
        "video_file": video.relative_to(root).as_posix(),
        "metadata_file": (video.parent / "metadata.json").relative_to(root).as_posix(),
        THUMBNAIL_COLUMN: thumbnail.relative_to(root).as_posix() if thumbnail.is_file() else "",
        "photo_credits": photo_credits or [],
        **({"stock_credits": stock_credits} if stock_credits else {}),
        "verification": verification,
    }


def read_completed(root: Path) -> list[dict]:
    rows = []
    directories = sorted(path for path in root.iterdir() if path.is_dir()) if root.is_dir() else []
    for directory in directories:
        # New renders and previews live below the topic folder, alongside any legacy export.
        for slot in ("shorts", "long", "preview", "render"):
            child = directory / slot
            if child.is_dir() and child.resolve().parent == directory.resolve():
                directories.append(child)
        path = directory / "metadata.json"
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            video = resolve_video_path(root, Path(item["video_file"]))
            if (video.is_file() and video.stat().st_size and all(key in item for key in FIELDS)
                    and item.get("verification")):
                item["video_file"] = Path(os.path.relpath(video, root.resolve())).as_posix()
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
        if prior and prior.get("youtube_video_id") and not row.get("youtube_video_id"):
            continue
        if prior is None or prior["status"] == "offline_draft" or row["status"] != "offline_draft":
            latest[key] = row
    launch = [latest.get((topic_key(story.topic), "shorts")) for story in STORIES]
    queue = queued_days()
    selected = ([*launch, *(row for (topic, _), row in latest.items() if topic in queue or consumer_topic(topic)
                            or row.get("youtube_video_id") or row.get("daily_queue")
                            or (row.get("hook_options") and row["status"] != "offline_draft"))]
                if all(row and row["status"] != "offline_draft" for row in launch) else latest.values())
    if any(row["script_source"] == "consumer-reviewed" for row in selected):
        selected = [row for row in selected if row["status"] != "offline_draft"]
    rows = sorted(selected, key=lambda row: (row["scheduled_at_ist"], row["topic"], row["status"]))
    temp = root / f".upload-sheet-{uuid4().hex}.tmp"
    data = []
    for row in rows:
        thumbnail = Path(row["metadata_file"]).with_name(THUMBNAIL)
        data.append({**editorial_fields(row["topic"],row["title"]), **row, "tags": ", ".join(row["tags"]),
                     "description": row.get("youtube_description", row["description"]),
                     THUMBNAIL_COLUMN: thumbnail.as_posix() if (root / thumbnail).is_file() else "",
                     "chapters": "\n".join(row.get("chapters", []))})
    try:
        with temp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=(*FIELDS, THUMBNAIL_COLUMN, *EDITORIAL_FIELDS, *YOUTUBE_FIELDS),
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(data)
        temp.replace(root / "upload_sheet.csv")
    finally:
        temp.unlink(missing_ok=True)
    write_dashboard(root, data)
