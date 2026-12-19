"""Rank recent consumer-story leads from public feeds without API credentials."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from math import log1p
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from xml.etree import ElementTree

import requests

from .metadata import read_completed, read_topics


SUBREDDITS = ("todayilearned", "Damnthatsinteresting", "Business")
NEWS_QUERIES = (
    '(retail OR restaurant OR grocery) ("pricing strategy" OR "price increase" OR "unit price" OR "meal deal")',
    '(Rolex OR Ferrari OR Hermès OR "luxury brands") (price OR demand OR scarcity)',
    '(Costco OR IKEA OR McDonald OR Nike OR Starbucks OR Apple) (price OR strategy OR profit)',
    '("shrinkflation" OR "dynamic pricing" OR "subscription fees" OR "loss leader")',
)
BRAND = re.compile(
    r"\b(?:aldi|arizona|apple|amazon|chipotle|costco|dyson|ferrari|gillette|herm[eè]s|ikea|lego|"
    r"louis vuitton|mcdonald|netflix|nike|rolex|samsung|spotify|starbucks|target|tesla|trader joe|walmart)\b", re.I)
CONSUMER = re.compile(
    r"\b(?:airlines?|cars?|concerts?|consumers?|customers?|fast food|furniture|grocer\w*|hotels?|luxury|"
    r"phones?|popcorn|restaurants?|retail\w*|shoppers?|sneakers?|streaming|subscriptions?|watches)\b", re.I)
MONEY = re.compile(
    r"\b(?:allocations?|costs?|discount\w*|fees?|giveaways?|markups?|margins?|price\w*|pricing|profit\w*|"
    r"refills?|scarcity|shrinkflation|sold out|subscriptions?|waitlists?)\b|\$\d", re.I)
MECHANISM = re.compile(r"\b(?:behind|but|despite|how|instead|still|why|without)\b", re.I)
OFF_TOPIC = re.compile(r"\b(?:deals? starting at|shop the deals?|coupon code|best deals?|"
                       r"black friday sale|cyber monday sale|price target|per share|a share|stock picks?|"
                       r"with \$[\d,.]+ in savings|lowest price ever|drops? to \$[\d,.]+ at|"
                       r"apple import|apple harvest)\b", re.I)
STOP = set("a an and are as at be by for from how in is it of on or s that the to what why with".split())


@dataclass(frozen=True)
class Trend:
    topic: str
    url: str
    source: str
    published: datetime
    score: float


def _tokens(title: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", title.casefold())) - STOP


def _similar(left: set[str], right: set[str]) -> bool:
    return bool(left and right) and (left == right or len(left & right) / len(left | right) >= .78)


def _reddit(response, name: str):
    for child in response.json()["data"]["children"]:
        post = child["data"]
        published = datetime.fromtimestamp(float(post["created_utc"]), timezone.utc)
        yield post["title"], "https://www.reddit.com" + post["permalink"], name, published, max(0, post.get("score", 0))


def _news(response):
    for item in ElementTree.fromstring(response.content).findall("./channel/item"):
        title = item.findtext("title", "")
        publisher = item.findtext("source", "")
        suffix = " - " + publisher
        if publisher and title.endswith(suffix):
            title = title[:-len(suffix)]
        try:
            published = parsedate_to_datetime(item.findtext("pubDate", ""))
        except ValueError:
            continue
        yield title, item.findtext("link", ""), publisher or "Google News", published, 0


def discover_topics(count: int, *, now: datetime | None = None, exclude=(), fetch=None) -> tuple[list[Trend], list[str]]:
    if count < 1:
        raise ValueError("Request at least one topic")
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    fetch = fetch or requests.get
    feeds = [(f"r/{name}", f"https://www.reddit.com/r/{name}/top.json?t=month&limit=50", _reddit)
             for name in SUBREDDITS]
    feeds.extend((f"Google News query {i}", "https://news.google.com/rss/search?" + urlencode(
        {"q": f"{query} when:30d", "hl": "en-US", "gl": "US", "ceid": "US:en"}), _news)
        for i, query in enumerate(NEWS_QUERIES, 1))
    candidates, errors = [], []
    for name, url, parse in feeds:
        try:
            response = fetch(url, headers={"User-Agent": "MetricFlow/1.0 (public consumer trend research)"}, timeout=(5, 10))
            response.raise_for_status()
            entries = _reddit(response, name) if parse is _reddit else _news(response)
            for title, link, source, published, votes in entries:
                title = re.sub(r"^(?:TIL(?: that)?|today I learned(?: that)?)\s+", "", unescape(title), flags=re.I)
                title = " ".join(title.split()).strip("- ")
                published = published.replace(tzinfo=published.tzinfo or timezone.utc)
                if (not cutoff <= published <= now or not 12 <= len(title) <= 180 or not link.startswith("https://")
                        or OFF_TOPIC.search(title)
                        or not MONEY.search(title) or not (BRAND.search(title) or CONSUMER.search(title))):
                    continue
                age = (now - published).total_seconds() / 86400
                score = 4 * bool(BRAND.search(title)) + 2 * bool(CONSUMER.search(title))
                score += 2 * bool(MECHANISM.search(title)) + 2 * bool(re.search(r"\$\d", title))
                score += (30 - age) / 10 + min(3, log1p(votes) / 3)
                candidates.append(Trend(title[0].upper() + title[1:], link, source, published, round(score, 3)))
        except (requests.RequestException, OSError, KeyError, TypeError, ValueError, ElementTree.ParseError) as exc:
            status = exc.response.status_code if isinstance(exc, requests.HTTPError) and exc.response is not None else None
            errors.append(f"{name} unavailable ({status or type(exc).__name__})")
    used = [_tokens(title) for title in exclude]
    ranked = []
    for trend in sorted(candidates, key=lambda item: (-item.score, -item.published.timestamp(), item.topic.casefold(), item.url)):
        tokens = _tokens(trend.topic)
        if any(_similar(tokens, existing) for existing in used):
            continue
        ranked.append(trend)
        used.append(tokens)
        if len(ranked) == count:
            break
    return ranked, errors


def write_trending_topics(count: int, path: Path) -> tuple[list[Trend], list[str]]:
    queued = [
        topic for file in path.parent.glob("topics_*.txt") if file != path for topic in read_topics(file)
    ]
    queued.extend(row["topic"] for row in read_completed(path.parent / "output"))
    trends, errors = discover_topics(count, exclude=queued)
    if len(trends) < count:
        details = f" ({'; '.join(errors)})" if errors else ""
        raise ValueError(f"Found {len(trends)} of {count} fresh topics{details}")
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp", mode="w", encoding="utf-8") as stream:
        temporary = Path(stream.name)
        stream.write("".join(f"{trend.topic}\n" for trend in trends))
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return trends, errors
