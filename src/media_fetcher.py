"""Attribution-aware editorial photo caches for Wikimedia Commons and Openverse."""
from __future__ import annotations

import html
import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from PIL import Image, ImageEnhance, ImageOps

from .consumer_pack import PHOTOS_PER_SHORT, PREFERRED_PHOTOS, TOPIC_QUERIES, consumer_topic
from .launch_pack import get_story
from .week_two import get_week_two

API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
PHOTO_ROOT = Path(__file__).resolve().parents[1] / "assets" / "photos"
MIN_PHOTO_SIDE = 720
MIN_PHOTO_LONG_SIDE = 1280


def scene_photo_path(filename: str) -> Path:
    return PHOTO_ROOT / "per-scene" / "images" / Path(filename).name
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


def _query(session: requests.Session, *, width: int = 1280, **query) -> list[dict]:
    response = session.get(API, params={"action": "query", "format": "json", "formatversion": 2,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width, **query}, timeout=(5, 15))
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


def _save(session: requests.Session, page: dict, folder: Path, refresh: bool,
          minimum: int = 430) -> dict | None:
    info = next(iter(page.get("imageinfo", [])), {})
    if (info.get("mime") not in {"image/jpeg", "image/png", "image/webp"}
            or min(info.get("width", 0), info.get("height", 0)) < minimum):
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
        with Image.open(hook) as pixels:
            if min(pixels.size) >= minimum:
                return dict(credit, pixels=list(pixels.size))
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
                if min(source.size) < minimum:
                    continue
                _plate(source).save(stage, format="JPEG", quality=88)
                pixels = ImageOps.exif_transpose(source).convert("RGB")
                pixels.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                ImageEnhance.Contrast(pixels).enhance(1.13).save(hook_stage, format="JPEG", quality=92)
            stage.replace(path)
            hook_stage.replace(hook)
            return dict(credit, pixels=list(pixels.size))
        except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
            continue
        finally:
            stage.unlink(missing_ok=True)
            hook_stage.unlink(missing_ok=True)
    return None


def _consumer_pages(session: requests.Session, topic: str, preferred: tuple[str, ...]):
    if preferred:
        try:
            yield from _query(session, width=1600, titles="|".join("File:" + title for title in preferred))
        except requests.RequestException:
            pass
    for search in TOPIC_QUERIES[topic]:
        try:
            pages = _query(session, width=1600, generator="search", gsrsearch=search + " filetype:bitmap",
                           gsrnamespace=6, gsrlimit=24)
        except requests.RequestException:
            continue
        yield from sorted(pages, key=lambda page: page.get("index", 0))


def _consumer_photo(title: str) -> bool:
    return not re.search(r"\b(?:terminology|diagram|homage|illustration|flag|icon|signage|logo|Lincoln Theat|coin machine|"
                         r"Dharma the Akbash|Poston, Arizona|Red Bell|Concrete lego|Workspace @ Nottingham|"
                         r"Wreckage|Yoga Lotus|Lego bricks \(banner\)|Chinese Version\s*\([23]\)|"
                         r"Mini Coke Pepsi Coca Cola \(49460023013\))",
                         title, re.I)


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
    consumer = consumer_topic(topic)
    limit = PHOTOS_PER_SHORT if consumer else 3
    if consumer:
        credits = [item for item in credits if min(item.get("pixels", [0])) >= 720 and _consumer_photo(item["title"])
                   and (folder / Path(item.get("hook_file") or ".").name).is_file()]
    preferred = WEEK_TWO_PHOTOS.get(week_two.brands[0], ()) if week_two else ()
    consumer_order = {title: index for index, title in enumerate(PREFERRED_PHOTOS.get(consumer, ()))}
    missing_preferred = tuple(title for title in consumer_order if all(item["title"] != title for item in credits))
    has_hook = any(item.get("hook_file") and Path(item["hook_file"]).name == item["hook_file"]
                   and (folder / item["hook_file"]).is_file() for item in credits)
    if network and (refresh or missing_preferred or len(credits) < (limit if consumer else 2) or not has_hook):
        story = get_story(topic)
        files = SOURCES.get(story.brands[0], ()) if story else preferred
        order = {name: i for i, name in enumerate(files)}
        folder.mkdir(parents=True, exist_ok=True)
        with requests.Session() as session:
            session.headers["User-Agent"] = "MetricFlow/1.0 (local editorial photo cache)"
            try:
                if consumer:
                    pages = _consumer_pages(session, consumer, missing_preferred)
                elif files:
                    pages = _query(session, titles="|".join("File:" + file for file in files))
                    pages.sort(key=lambda page: order.get(page["title"].removeprefix("File:"), len(files)))
                else:
                    pages = _query(session, generator="search", gsrsearch=topic[:90], gsrnamespace=6, gsrlimit=7)
                seen = {item["file"] for item in credits} if not refresh else set()
                for page in pages:
                    filename = f"{page.get('pageid')}.jpg"
                    if filename in seen or (consumer and not _consumer_photo(page["title"])):
                        continue
                    seen.add(filename)
                    record = _save(session, page, folder, refresh, 720 if consumer else 430)
                    if record:
                        existing = next((item for item in credits if item["file"] == record["file"]), None)
                        if existing:
                            existing.update(record)
                        else:
                            credits.append(record)
                    if len(credits) >= limit and (consumer or not refresh):
                        break
            except (requests.RequestException, ValueError):
                pass
        if consumer_order:
            credits.sort(key=lambda item: consumer_order.get(item["title"], len(consumer_order)))
        if credits:
            if preferred:
                credits.sort(key=lambda item: order.get(item["title"], len(order)))
            stage = folder / f".{uuid4().hex}.json"
            try:
                stage.write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
                stage.replace(manifest)
            finally:
                stage.unlink(missing_ok=True)
    if consumer_order:
        credits.sort(key=lambda item: consumer_order.get(item["title"], len(consumer_order)))
    return tuple((folder / item["file"], item) for item in credits[:limit])


def _commons_candidates(session: requests.Session, query: str):
    search = ({"titles": query} if query.startswith("File:") else
              {"generator": "search", "gsrsearch": query + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 15})
    pages = _query(session, width=1920, iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl", **search)
    for page in sorted(pages, key=lambda item: item.get("index", 0)):
        info = next(iter(page.get("imageinfo", [])), {})
        if info.get("mime") not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        metadata = info.get("extmetadata", {})
        fields = [_plain(metadata.get(key, {}).get("value", ""))
                  for key in ("Artist", "LicenseShortName", "LicenseUrl")]
        artist, license_name, license_url = fields
        title = page["title"].removeprefix("File:")
        url = info.get("descriptionurl", "")
        if not _host(url, "commons.wikimedia.org") or not _consumer_photo(title):
            continue
        downloads = [url for url in dict.fromkeys((info.get("thumburl"), info.get("url")))
                     if url and any(_host(url, host) for host in ("thumb.wikimedia.org", "upload.wikimedia.org"))]
        yield (dict(title=title, artist=artist, url=url, license=license_name,
                    license_url=license_url.replace("http://", "https://", 1),
                    provider="Wikimedia Commons", provider_id=str(page["pageid"])),
               downloads, info.get("width"), info.get("height"))


def _openverse_candidates(session: requests.Session, query: str):
    response = session.get(OPENVERSE_API, params={"q": query.replace("intitle:", ""), "license_type": "all", "page_size": 20,
                                                 "size": "large"}, timeout=(5, 15))
    response.raise_for_status()
    names = {"by": "CC BY", "by-sa": "CC BY-SA", "cc0": "CC0", "pdm": "Public domain"}
    for item in response.json().get("results", []):
        name = names.get(item.get("license"))
        if not name or item.get("mature") or item.get("category") not in {None, "photograph"}:
            continue
        title = _plain(item.get("title") or "Untitled photograph")
        url, download = item.get("foreign_landing_url"), item.get("url")
        if not url or not download or not _consumer_photo(title):
            continue
        version = item.get("license_version")
        yield (dict(title=title, artist=_plain(item.get("creator") or ""), url=url,
                    license=f"{name} {version}" if version and name != "Public domain" else name,
                    license_url=(item.get("license_url") or "").replace("http://", "https://", 1),
                    provider="Openverse", provider_id=item["id"], original_provider=item.get("source")),
               [download, item.get("thumbnail")], item.get("width"), item.get("height"))


def _usable_credit(credit: dict) -> bool:
    license_name = credit["license"]
    url = urlsplit(credit["url"])
    return (url.scheme == "https" and bool(url.hostname) and url.username is None
            and bool(re.fullmatch(r"CC BY(?:-SA)? [0-9.]+(?: [A-Z]+)?|CC0(?: [0-9.]+)?|Public domain|PDM",
                                  license_name, re.I))
            and (not license_name.upper().startswith("CC BY")
                 or bool(credit["artist"] and _host(credit["license_url"], "creativecommons.org"))))


def _photo_identifiers(photo: Image.Image) -> dict:
    gray = photo.convert("L").resize((9, 9), Image.Resampling.LANCZOS)
    pixels = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    comparisons = [pixels[y * 9 + x] > pixels[y * 9 + x + 1] for y in range(9) for x in range(8)]
    comparisons += [pixels[y * 9 + x] > pixels[(y + 1) * 9 + x] for y in range(8) for x in range(9)]
    return {"sha256": sha256(photo.tobytes()).hexdigest(),
            "visual_hash": f"{sum(bit << index for index, bit in enumerate(comparisons)):036x}"}


def duplicate_photo(first: dict, second: dict) -> bool:
    return (first["url"].rstrip("/") == second["url"].rstrip("/") or first["sha256"] == second["sha256"]
            or (int(first["visual_hash"], 16) ^ int(second["visual_hash"], 16)).bit_count() <= 10)


def audit_scene_photos(records: list[dict]) -> None:
    for index, record in enumerate(records):
        if any(duplicate_photo(record, earlier) for earlier in records[:index]):
            raise RuntimeError(f"Duplicate photo at scene {record['scene_index'] + 1}: {record['title']}")


def _download_photo(session: requests.Session, url: str) -> Image.Image | None:
    address = urlsplit(url)
    if address.scheme != "https" or not address.hostname or address.username:
        return None
    with session.get(url, stream=True, timeout=(5, 12)) as response:
        response.raise_for_status()
        data = BytesIO()
        for chunk in response.iter_content(65536):
            data.write(chunk)
            if data.tell() > 24_000_000:
                return None
    data.seek(0)
    with Image.open(data) as image:
        if (image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "is_animated", False)
                or not _large_enough(*image.size)):
            return None
        photo = ImageOps.exif_transpose(image).convert("RGB")
        photo.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
        return photo if _large_enough(*photo.size) else None


def _large_enough(width, height) -> bool:
    return (isinstance(width, int) and isinstance(height, int)
            and min(width, height) >= MIN_PHOTO_SIDE and max(width, height) >= MIN_PHOTO_LONG_SIDE)


def _honor_rate_limit(error: requests.HTTPError, cooldowns: dict[str, float]) -> bool:
    response = error.response
    if response is None or response.status_code != 429:
        return False
    host = urlsplit(response.url).hostname
    if host:
        retry = response.headers.get("Retry-After", "")
        cooldowns[host] = monotonic() + (max(1, int(retry)) if retry.isdecimal() else 60)
    return True


def _publish_photo(photo: Image.Image, credit: dict, images: Path, manifest: Path) -> Path:
    path = images / (credit["sha256"] + ".jpg")
    photo_stage = images / f".{uuid4().hex}.jpg"
    credit_stage = manifest.with_name(f".{uuid4().hex}.json")
    try:
        if not path.is_file():
            photo.save(photo_stage, format="JPEG", quality=94)
            photo_stage.replace(path)
        credit_stage.write_text(json.dumps(credit, ensure_ascii=False, indent=2), encoding="utf-8")
        credit_stage.replace(manifest)
    finally:
        photo_stage.unlink(missing_ok=True)
        credit_stage.unlink(missing_ok=True)
    return path


def _photo_for_query(session: requests.Session, query: str, used: list[dict],
                     network: bool, fallback: str, cooldowns: dict[str, float]) -> tuple[Path, dict] | None:
    root = PHOTO_ROOT / "per-scene"
    catalog = root / "queries" / sha256(query.casefold().encode()).hexdigest()[:24]
    images = root / "images"
    cached = []
    for manifest in sorted(catalog.glob("*.json")):
        try:
            credit = json.loads(manifest.read_text(encoding="utf-8"))
            path = images / Path(credit["file"]).name
            if (path.is_file() and _large_enough(*credit["pixels"]) and _usable_credit(credit)
                    and not any(duplicate_photo(credit, prior) for prior in used)):
                cached.append((path, credit))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    preferred = fallback.startswith("File:")
    if cached:
        preferred_title = Path(fallback.removeprefix("File:")).stem.casefold()
        match = next((record for record in cached
                      if Path(record[1]["title"].removeprefix("File:")).stem.casefold() == preferred_title), None)
        if match or not preferred or not network:
            return match or cached[0]
    if not network:
        return None
    catalog.mkdir(parents=True, exist_ok=True)
    images.mkdir(parents=True, exist_ok=True)
    searches = (query,)
    if fallback and fallback != query:
        searches = (fallback, query) if preferred else (query, fallback)
    seen = set()
    for provider in (_commons_candidates, _openverse_candidates):
        provider_host = urlsplit(API if provider is _commons_candidates else OPENVERSE_API).hostname
        if cooldowns.get(provider_host, 0) > monotonic():
            continue
        for search in searches:
            if search.startswith("File:") and provider is _openverse_candidates:
                continue
            try:
                for credit, downloads, width, height in provider(session, search):
                    key = (credit["provider"], credit["provider_id"])
                    if (key in seen or any(prior["url"].rstrip("/") == credit["url"].rstrip("/") or
                            (prior["provider"], prior["provider_id"]) == key for prior in used)
                            or not _usable_credit(credit)
                            or (width and height and not _large_enough(width, height))):
                        continue
                    seen.add(key)
                    for url in filter(None, downloads):
                        if cooldowns.get(urlsplit(url).hostname, 0) > monotonic():
                            continue
                        try:
                            photo = _download_photo(session, url)
                        except requests.HTTPError as exc:
                            _honor_rate_limit(exc, cooldowns)
                            continue
                        except (requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
                            continue
                        if photo is None:
                            continue
                        credit.update(_photo_identifiers(photo), pixels=list(photo.size), matched_query=search)
                        if any(duplicate_photo(credit, prior) for prior in used):
                            break
                        credit["file"] = credit["sha256"] + ".jpg"
                        manifest = catalog / f"{credit['sha256']}.json"
                        return _publish_photo(photo, credit, images, manifest), credit
            except requests.HTTPError as exc:
                if _honor_rate_limit(exc, cooldowns):
                    break
            except (requests.RequestException, ValueError):
                continue
    return cached[0] if cached else None


def fetch_scene_photos(queries: dict[int, str], *, network: bool = False,
                       fallbacks: dict[int, str] | None = None) -> dict[int, tuple[Path, dict]]:
    """Resolve one new attributable photo per beat, keeping uniqueness local to the edit."""
    photos = {}
    used = []
    cooldowns = {}
    with requests.Session() as session:
        session.headers["User-Agent"] = "MetricFlow/2.0 (local documentary photo cache)"
        for index, query in queries.items():
            result = _photo_for_query(session, query.strip(), used, network, (fallbacks or {}).get(index, ""), cooldowns)
            if result:
                path, credit = result
                record = dict(credit, scene_index=index, image_query=query)
                photos[index] = (path, record)
                used.append(record)
    return photos
