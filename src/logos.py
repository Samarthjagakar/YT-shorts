"""Resolve, validate and cache raster logos before local frame rendering."""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

import requests
from PIL import Image, PngImagePlugin, UnidentifiedImageError

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LOGOS = ASSETS / "logos"
ICONS = ASSETS / "icons"
DOMAINS = {
    "nvidia": "nvidia.com", "apple": "apple.com", "openai": "openai.com",
    "anthropic": "anthropic.com", "netflix": "netflix.com", "disney-plus": "disneyplus.com",
    "tesla": "tesla.com", "byd": "byd.com", "microsoft": "microsoft.com", "google": "google.com",
    "amazon": "amazon.com", "walmart": "walmart.com", "spacex": "spacex.com", "nasa": "nasa.gov",
    "starbucks": "starbucks.com", "costco": "costco.com", "ferrari": "ferrari.com",
    "toyota": "toyota.com", "tiktok": "tiktok.com", "instagram": "instagram.com",
    "mcdonalds": "mcdonalds.com", "visa": "visa.com", "spotify": "spotify.com",
}
COMMONS = {
    "byd": ("BYD_Auto_2022_logo.svg", 500),
    "walmart": ("Walmart_spark_(2025).svg", 500),
    "spacex": ("SpaceX_logo_black.svg", 960),
    "nvidia": ("Nvidia_Logo.svg", 960), "apple": ("Apple_logo_black.svg", 500),
    "openai": ("OpenAI_Logo.svg", 500), "netflix": ("Netflix_icon.svg", 500),
    "tesla": ("Tesla_Motors.svg", 500), "google": ('Google_"G"_logo.svg', 500),
    "microsoft": ("Microsoft_logo.svg", 500),
    "nasa": ("NASA_logo.svg", 500),
    "amazon": ("Amazon_2024.svg", 960),
    "starbucks": ("Starbucks_Corporation_Logo.svg", 500),
    "costco": ("Costco_Wholesale_logo_2010-10-26.svg", 500),
    "ferrari": ("Ferrari-Logo.svg", 500), "toyota": ("Toyota_carlogo.svg", 500),
    "tiktok": ("TikTok_logo.svg", 500), "instagram": ("Instagram_logo_2022.svg", 500),
    "mcdonalds": ("McDonald's_Golden_Arches.svg", 500),
    "visa": ("Visa_Inc._logo_(2021–present).svg", 500), "spotify": ("Spotify_icon.svg", 500),
}
HEADERS = {"User-Agent": "YTVideoEngine/1.0 (local editorial logo cache)"}
MAX_BYTES = 4 * 1024 * 1024


def _valid_slug(slug: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]|[a-z0-9]", slug))


def _asset(path: Path, minimum: int = 1) -> dict | None:
    try:
        with Image.open(path) as image:
            if max(image.size) < minimum:
                return None
            info = {"path": str(path.relative_to(ASSETS.parent).as_posix()), "size": list(image.size),
                    "source": image.info.get("source"), "provider": image.info.get("provider", "local")}
            image.verify()
        return info
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def logo_path(slug: str) -> Path | None:
    if not _valid_slug(slug):
        return None
    for ext in (".png", ".webp", ".jpg", ".jpeg"):
        local = ICONS / (slug + ext)
        if local.is_file() and _asset(local):
            return local
    cached = LOGOS / (slug + ".png")
    return cached if _asset(cached, 48) else None


def _sources(slug: str, domain: str):
    if slug in COMMONS:
        name, width = COMMONS[slug]
        encoded = quote(name)
        key = hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()
        url = f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{key[0]}/{key[:2]}/{encoded}/{width}px-{encoded}.png"
        yield "Wikimedia Commons", url, f"https://commons.wikimedia.org/wiki/File:{encoded}", 200
    if slug == "nvidia":
        root = "https://raw.githubusercontent.com/NVIDIA/TensorRT/main"
        yield "NVIDIA TensorRT", root + "/tools/onnx-graphsurgeon/docs/_static/img/nvlogo_white.png", root, 200
    yield "Google favicon", f"https://www.google.com/s2/favicons?domain={domain}&sz=256", f"https://{domain}", 48


def _download(url: str, minimum: int) -> Image.Image:
    with requests.get(url, headers=HEADERS, timeout=(4, 8), stream=True) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Logo download exceeds size limit")
    with Image.open(BytesIO(data)) as image:
        if max(image.size) < minimum or image.width * image.height > 16_000_000:
            raise ValueError("Logo dimensions are outside cache limits")
        mark = image.convert("RGBA")
    alpha = mark.getchannel("A").getbbox()
    if alpha is None:
        raise ValueError("Logo is fully transparent")
    visible = mark.crop(alpha)
    if min(visible.size) < 18:
        raise ValueError("Logo has insufficient visible resolution")
    if max(visible.size) >= 48:
        mark = visible
    mark.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    return mark


def _ensure(slug: str, network: bool) -> dict:
    local = logo_path(slug)
    existing = _asset(local) if local else None
    upgrade = (network and slug in COMMONS and existing and existing["provider"] == "Google favicon"
               and max(existing["size"]) < 128)
    if existing and not upgrade:
        return existing
    if not network or not _valid_slug(slug):
        return {"provider": "wordmark"}
    domain = DOMAINS.get(slug, slug.replace("-", "") + ".com")
    target = LOGOS / (slug + ".png")
    for provider, url, source, minimum in _sources(slug, domain):
        try:
            image = _download(url, minimum)
            if existing and max(image.size) <= max(existing["size"]):
                continue
            png = PngImagePlugin.PngInfo()
            png.add_text("source", source)
            png.add_text("provider", provider)
            png.add_text("download_url", url)
            LOGOS.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=LOGOS, suffix=".png", delete=False) as stream:
                temp = Path(stream.name)
            try:
                image.save(temp, pnginfo=png)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
            return _asset(target) or {"provider": "wordmark"}
        except (requests.RequestException, UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            continue
    return existing or {"provider": "wordmark"}


def preload_logos(slugs: set[str], *, network: bool = False) -> dict[str, dict]:
    ordered = sorted(slugs)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(ordered, pool.map(lambda slug: _ensure(slug, network), ordered), strict=True))
