"""Render and upload the next documentary and Short trailer as private drafts."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageFilter, ImageOps

from main import build
from src.metadata import (next_upload_date, photo_credit_text, read_completed, read_topics, topic_key,
                          write_metadata, write_upload_sheet)
from src.scriptwriter import DOCUMENTARY_MAX_SCENES, DOCUMENTARY_MIN_SCENES, DOCUMENTARY_MIN_SECONDS, mock_requested
from src.youtube_uploader import (DESCRIPTION_LIMIT, UploadError, save_local_json, studio_url, upload_payload,
                                  upload_video, youtube_service)

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "topics_long_queue.txt"
MODES = ("long", "shorts")


@contextmanager
def daily_lock(root: Path):
    with (root / ".daily.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise UploadError("A daily run is already active.") from exc
        else:
            import fcntl

            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise UploadError("A daily run is already active.") from exc
        yield


def receipt_path(root: Path, topic: str, mode: str) -> Path:
    key = sha256(topic_key(topic).encode("utf-8")).hexdigest()[:24]
    return root / ".youtube_uploads" / f"{key}-{mode}.json"


def next_topic(root: Path, topics: list[str]) -> tuple[int, str, dict[str, dict]] | None:
    for day, topic in enumerate(topics, 1):
        states = {}
        for mode in MODES:
            path = receipt_path(root, topic, mode)
            states[mode] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if not all(state.get("video_id") and state.get("indexed_status") == "attached" for state in states.values()):
            return day, topic, states
    return None


def _completed_pair(root: Path, topic: str, states: dict[str, dict], mock: bool) -> dict[str, dict]:
    rows = list(reversed(read_completed(root)))
    result = {}
    for mode in MODES:
        pinned = states[mode].get("metadata_file")
        for row in rows:
            if row["mode"] != mode or topic_key(row["topic"]) != topic_key(topic):
                continue
            if pinned:
                if row["metadata_file"] == pinned:
                    result[mode] = row
                    break
                continue
            if (row["status"] == "offline_draft") != mock:
                continue
            verification = row["verification"]
            seconds = verification.get("video_seconds", 0)
            if mode == "long":
                eligible = (seconds >= DOCUMENTARY_MIN_SECONDS and row.get("chapters")
                            and DOCUMENTARY_MIN_SCENES <= verification.get("scene_count", 0) <= DOCUMENTARY_MAX_SCENES)
            else:
                eligible = row.get("trailer") and verification.get("illustration_shots") == 8 and 20 <= seconds <= 23
            if eligible:
                result[mode] = row
                break
        if pinned and mode not in result:
            raise UploadError(f"The saved {mode} upload needs its original local render at {pinned}.")
    return result


def _source_link(credit: dict) -> str:
    url = urlsplit(credit["url"])
    if url.hostname == "commons.wikimedia.org":
        commons_id = (credit.get("provider_id") if credit.get("provider") == "Wikimedia Commons"
                      else next(iter(parse_qs(url.query).get("curid", [])), None))
        if commons_id and str(commons_id).isdigit():
            return f"https://commons.wikimedia.org/?curid={commons_id}"
    return credit["url"]


def _upload_description(item: dict, episode_id: str | None = None) -> str:
    description = item["description"]
    chapters = item.get("chapters", [])
    if chapters and "\n".join(chapters) not in description:
        description += "\n\n" + "\n".join(chapters)
    if episode_id:
        description += f"\n\nFull documentary\nhttps://www.youtube.com/watch?v={episode_id}"
    description = description.replace("<", "‹").replace(">", "›")
    if len(description.encode("utf-8")) <= DESCRIPTION_LIMIT:
        return description
    credits = item.get("photo_credits", [])
    original = photo_credit_text(credits).replace("<", "‹").replace(">", "›")
    if item["mode"] != "long" or not original or original not in description:
        raise ValueError("The editorial description exceeds YouTube's size limit.")
    groups = {}
    for credit in credits:
        if "scene_index" not in credit:
            raise ValueError("Overlength photo credits need scene numbers for compact attribution.")
        license_note = f"{credit['license']} {credit['license_url']}".strip()
        groups.setdefault(license_note, []).append(f"{credit['scene_index'] + 1}. {_source_link(credit)}")
    compact = "\n\nPhoto sources by scene (cropped and graded, with creator and title on screen)\n" + "\n".join(
        f"{license_note}\n" + "\n".join(links) for license_note, links in groups.items())
    prepared = description.replace(original, compact, 1)
    if len(prepared.encode("utf-8")) > DESCRIPTION_LIMIT:
        raise ValueError("The description and photo source links exceed YouTube's size limit.")
    return prepared


def _thumbnail_for_youtube(root: Path, item: dict) -> Path:
    source = root / item["thumbnail_path"]
    with Image.open(source) as original:
        if original.size == (1280, 720):
            return source
        photo = original.convert("RGB")
    size = (1280, 720)
    background = ImageOps.fit(photo, size).filter(ImageFilter.GaussianBlur(34))
    background = Image.blend(background, Image.new("RGB", size, "#0b0f19"), .66)
    frame = ImageOps.contain(photo, size, Image.Resampling.LANCZOS)
    background.paste(frame, ((size[0] - frame.width) // 2, (size[1] - frame.height) // 2))
    target = source.with_name("youtube_thumbnail.jpg")
    background.save(target, quality=91)
    return target


def _prepare_pair(root: Path, topic: str, day: int, states: dict[str, dict], mock: bool) -> dict[str, dict]:
    pair = _completed_pair(root, topic, states, mock)
    start = next_upload_date() - timedelta(days=day - 1)
    for mode in MODES:
        if mode not in pair:
            pair[mode] = build(topic, mode, mock, root, day, start, trailer=mode == "shorts")
        if not mock and pair[mode]["status"] == "offline_draft":
            raise UploadError(f"The {mode} render used offline fallback. A live render is required.")
    return pair


def _upload_pair(root: Path, topic: str, pair: dict[str, dict], states: dict[str, dict], service) -> None:
    thumbnails = {mode: _thumbnail_for_youtube(root, pair[mode]) for mode in MODES}
    for mode in MODES:
        row = pair[mode]
        preview_id = "aaaaaaaaaaa" if mode == "shorts" else None
        upload_payload(row["title"], _upload_description(row, preview_id), row["tags"])

    def upload(mode: str, *, attach_thumbnail: bool) -> None:
        row, state = pair[mode], states[mode]
        receipt = receipt_path(root, topic, mode)
        receipt.parent.mkdir(exist_ok=True)
        state["metadata_file"] = row["metadata_file"]
        row["daily_queue"] = True
        episode_id = states["long"].get("video_id") if mode == "shorts" else None
        row["youtube_description"] = _upload_description(row, episode_id)

        def checkpoint() -> None:
            save_local_json(receipt, state)
            if video_id := state.get("video_id"):
                row.update(youtube_video_id=video_id, youtube_studio_url=studio_url(video_id),
                           youtube_privacy_status="private", youtube_thumbnail_status=state["thumbnail_status"])
                write_metadata(row, root / row["metadata_file"])
                write_upload_sheet(root)
                state["indexed_status"] = state["thumbnail_status"]
                save_local_json(receipt, state)

        # Reconcile the public index if an earlier run stopped after saving its receipt.
        checkpoint()
        upload_video(root / row["video_file"], row["title"], row["youtube_description"], row["tags"],
                     thumbnails[mode], service=service, state=state, checkpoint=checkpoint,
                     attach_thumbnail=attach_thumbnail)

    for mode in MODES:
        upload(mode, attach_thumbnail=False)
    for mode in MODES:
        if states[mode].get("indexed_status") != "attached":
            upload(mode, attach_thumbnail=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render and privately upload the next daily documentary and trailer")
    parser.add_argument("--dry-run", action="store_true", help="Preview the next pair without OAuth or uploads")
    parser.add_argument("--mock", action="store_true", help="With --dry-run, render an isolated offline pair and validate it")
    args = parser.parse_args()
    if args.mock and not args.dry_run:
        parser.error("--mock requires --dry-run")
    root = ROOT / "output"
    try:
        topics = read_topics(QUEUE)
        if not topics:
            raise ValueError("The daily queue is empty.")
        if args.dry_run:
            next_item = next_topic(root, topics)
            if next_item is None:
                print("All daily topics have both private upload receipts.")
                return
            day, topic, states = next_item
            print(f"Day {day} · {topic}\nPrivate documentary · 68–72 cuts · 8+ minutes\nPrivate Short trailer · about 22 seconds")
            for mode, state in states.items():
                if state.get("video_id"):
                    print(f"Existing {mode} draft · {studio_url(state['video_id'])}")
            if args.mock:
                local = root / "verification" / "phase17" / "output"
                local.mkdir(parents=True, exist_ok=True)
                pair = _prepare_pair(local, topic, day, {mode: {} for mode in MODES}, mock=True)
                for row in pair.values():
                    upload_video(local / row["video_file"], row["title"], _upload_description(row), row["tags"],
                                 _thumbnail_for_youtube(local, row), dry_run=True)
            print("Dry run finished. No YouTube API requests were made.")
            return
        root.mkdir(exist_ok=True)
        with daily_lock(root):
            next_item = next_topic(root, topics)
            if next_item is None:
                print("All daily topics have both private upload receipts.")
                return
            if mock_requested():
                raise UploadError("Set MOCK_MODE=false for a live daily upload.")
            day, topic, states = next_item
            service = youtube_service()
            try:
                pair = _prepare_pair(root, topic, day, states, mock=False)
                _upload_pair(root, topic, pair, states, service)
            finally:
                service.close()
        print(f"Completed both private drafts for {topic}.")
    except (UploadError, OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Daily run: {exc}") from None


if __name__ == "__main__":
    main()
