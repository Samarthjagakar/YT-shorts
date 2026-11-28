"""Attribution-aware editorial plate cache for Wikimedia Commons."""
from __future__ import annotations

import html
import json
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from PIL import Image, ImageEnhance, ImageOps

from .launch_pack import get_story
from .week_two import get_week_two

API = "https://commons.wikimedia.org/w/api.php"
PHOTO_ROOT = Path(__file__).resolve().parents[1] / "assets" / "photos"
SOURCES = {
    "Apple": ("Back of iPhone 16 Pro Max Gold model.jpg", "Back view of iPhone 16 Pro Max Natural Titanium.jpg",
              "IPhone 16 Pro Max White 256g.jpg"),
    "Nvidia": ("IPhone 7 Matte Black.jpg", "NVIDIA Headquarters.jpg", "Nvidia sign.jpg"),
    "Amazon": ("Amazon fulfillment center (14544646554).jpg", "Amazon BHX2 - 18 June 2026.jpg",
               "AMAZÓN San Fernando de Henares.jpg"),
    "Starbucks": ("Coffee cup display at Starbucks.jpg", "Coffee in a Starbucks mug with creamer cups (2017).jpg",
                  "Original Starbucks mugs.jpg"),
    "Costco": ("$1.5 hot-dog combo at Costco Wholesale Queens, October 21 2023, New York.jpg",
               "Food court at Costco Wholesale Queens, October 21 2023, New York.jpg",
               "Costco Pizza and Hot Dog (52504855383).jpg"),
    "Ferrari": ("Ferrari 296 GTB IMG 8865.jpg", "2019 Toyota Corolla front (cropped).jpg",
                "Ferrari 296 GTB 1X7A6379.jpg"),
    "OpenAI": ("Pioneer Building, San Francisco (2019) -1.jpg", "1515 Third Street.jpg"),
}

WEEK_TWO_PHOTOS = {
    "McDonald's": ("McDonald's McDouble.jpg", "McDouble.jpg", "McDonalds burger shop.jpg"),
    "Microsoft": ("IPhone 1 and iPhone OS 1.jpg", "IPhone.jpg", "Apple iPhone 2G 8GB.jpg"),
    "Visa": ("Contactless payment 1 2023-06-17.jpeg", "Contactless-payment.jpg", "McDonald's card reader.jpg"),
    "OpenAI": ("Datacenter Server Racks (22370909788).jpg", "Rack with varoius servers.jpg"),
    "Spotify": ("Girl listening to music with a smartphone.jpg", "Spotify HK Stockholm.jpg", "Spotify HQ.jpg"),
    "Netflix": ("Netflix envelope (2655128664).jpg", "Netflix headquarters.jpg", "100 Winchester Circle.jpg"),
    "Walmart": ("Walmart Supercenter - Stuart, FL.jpg", "Walmart store exterior 5266815680.jpg", "Walmart store front.jpg"),
}


def _plain(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", value)).split())


def _host(url: str, host: str) -> bool:
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.hostname == host and parsed.username is None


def _query(session: requests.Session, **query) -> list[dict]:
    response = session.get(API, params={"action": "query", "format": "json", "formatversion": 2,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280, **query}, timeout=(5, 10))
    response.raise_for_status()
    return response.json().get("query", {}).get("pages", [])


def _plate(source: Image.Image) -> Image.Image:
    source = ImageOps.exif_transpose(source).convert("RGB")
    size = (1080, 1920)
    # Tall subjects need headroom before the landscape photo panel pans across the plate.
    tall = source.width / source.height <= .69
    blurred = ImageOps.fit(source, size).resize((45, 80)).resize(size, Image.Resampling.BILINEAR)
    plate = Image.blend(blurred, Image.new("RGB", size, "#0B0F19"), .72)
    subject = ImageOps.contain(source, (1000, 756 if tall else 1260), Image.Resampling.LANCZOS)
    plate.paste(subject, ((1080-subject.width)//2, (1720-subject.height)//2))
    return plate


def _save(session: requests.Session, page: dict, folder: Path, refresh: bool) -> dict | None:
    info = next(iter(page.get("imageinfo", [])), {})
    if info.get("mime") not in {"image/jpeg", "image/png", "image/webp"} or min(info.get("width", 0), info.get("height", 0)) < 430:
        return None
    metadata = info.get("extmetadata", {})
    def field(key):
        return _plain(metadata.get(key, {}).get("value", ""))
    license_name = field("LicenseShortName")
    if not re.fullmatch(r"CC BY(?:-SA)? [0-9.]+(?: [A-Z]+)?|CC0(?: [0-9.]+)?|Public domain|PDM", license_name, flags=re.I):
        return None
    license_url = field("LicenseUrl").replace("http://", "https://", 1)
    url, artist = info.get("descriptionurl", ""), field("Artist")
    if not _host(url, "commons.wikimedia.org") or (
        license_name.upper().startswith("CC BY") and (not artist or not _host(license_url, "creativecommons.org"))
    ):
        return None
    name = f"{page['pageid']}.jpg"
    path = folder / name
    hook = folder / f"{page['pageid']}_hook.jpg"
    credit = dict(file=name, hook_file=hook.name, title=page["title"].removeprefix("File:"), artist=artist, url=url,
                  license=license_name, license_url=license_url)
    if path.is_file() and hook.is_file() and not refresh:
        return credit
    for download in dict.fromkeys((info.get("thumburl"), info.get("url"))):
        if not download or not any(_host(download, host) for host in ("thumb.wikimedia.org", "upload.wikimedia.org")):
            continue
        stage = folder / f".{uuid4().hex}.jpg"
        hook_stage = folder / f".{uuid4().hex}.jpg"
        try:
            data = bytearray()
            with session.get(download, stream=True, timeout=(5, 12)) as response:
                response.raise_for_status()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 17_000_000:
                        raise ValueError("Photo exceeds size limit")
            with Image.open(BytesIO(data)) as source:
                _plate(source).save(stage, format="JPEG", quality=88)
                pixels = ImageOps.exif_transpose(source).convert("RGB")
                pixels.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                ImageEnhance.Contrast(pixels).enhance(1.13).save(hook_stage, format="JPEG", quality=92)
            stage.replace(path)
            hook_stage.replace(hook)
            return credit
        except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
            continue
        finally:
            stage.unlink(missing_ok=True)
            hook_stage.unlink(missing_ok=True)
    return None


def fetch_photos(topic: str, *, network: bool = False, refresh: bool = False) -> tuple[tuple[Path, dict], ...]:
    slug = re.sub(r"[^a-z0-9]+", "-", topic.casefold()).strip("-")[:72].rstrip("-") or "topic"
    folder = PHOTO_ROOT / slug
    manifest = folder / "credits.json"
    credits = []
    if manifest.is_file():
        try:
            credits = [item for item in json.loads(manifest.read_text(encoding="utf-8"))
                       if Path(item["file"]).name == item["file"] and (folder / item["file"]).is_file()]
        except (ValueError, TypeError, KeyError):
            credits = []
    week_two = get_week_two(topic)
    preferred = WEEK_TWO_PHOTOS.get(week_two.brands[0], ()) if week_two else ()
    has_hook = any(item.get("hook_file") and Path(item["hook_file"]).name == item["hook_file"]
                   and (folder / item["hook_file"]).is_file() for item in credits)
    if network and (refresh or len(credits) < 2 or not has_hook):
        story = get_story(topic)
        files = SOURCES.get(story.brands[0], ()) if story else preferred
        order = {name: i for i, name in enumerate(files)}
        folder.mkdir(parents=True, exist_ok=True)
        with requests.Session() as session:
            session.headers["User-Agent"] = "MetricFlow/1.0 (local editorial photo cache)"
            try:
                if files:
                    pages = _query(session, titles="|".join("File:" + file for file in files))
                    pages.sort(key=lambda page: order.get(page["title"].removeprefix("File:"), len(files)))
                else:
                    pages = _query(session, generator="search", gsrsearch=topic[:90], gsrnamespace=6, gsrlimit=7)
                for page in pages:
                    record = _save(session, page, folder, refresh)
                    if record:
                        existing = next((item for item in credits if item["file"] == record["file"]), None)
                        if existing:
                            existing.update(record)
                        else:
                            credits.append(record)
                    if len(credits) >= 3 and not refresh:
                        break
            except (requests.RequestException, ValueError):
                pass
        if credits:
            if preferred:
                credits.sort(key=lambda item: order.get(item["title"], len(order)))
            stage = folder / f".{uuid4().hex}.json"
            try:
                stage.write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
                stage.replace(manifest)
            finally:
                stage.unlink(missing_ok=True)
    return tuple((folder / item["file"], item) for item in credits[:3])
