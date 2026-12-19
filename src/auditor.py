"""Analyze the per-video Table data.csv export from YouTube Studio."""

from collections import Counter
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re


@dataclass(frozen=True)
class VideoMetrics:
    title: str
    views: int
    watch_seconds_per_view: Decimal | None
    ctr: Decimal | None
    impressions: int | None


@dataclass(frozen=True)
class AuditReport:
    by_watch_time: tuple[VideoMetrics, ...]
    by_ctr: tuple[VideoMetrics, ...]
    patterns: tuple[tuple[str, int], ...]
    ideas: tuple[str, ...]


def _number(value: str | None) -> Decimal | None:
    if not value or value.strip() in {"—", "–", "-", "N/A"}:
        return None
    try:
        number = Decimal(value.strip().rstrip("%").replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def _pattern(title: str) -> str:
    for pattern, label in (
        (r"\b(meal|combo|bundle|value menu|family deal)\b", "Value meals and bundles"),
        (r"\b(fewer|scarce|scarcity|limit\w*|allocation|waitlist|sold out)\b", "Scarcity and access"),
        (r"\b(vs\.?|versus|compared to)\b", "Head-to-head comparisons"),
        (r"\b(profit|costs?|margin|keeps?|takes?|parts|pays?)\b", "Price and cost breakdowns"),
        (r"\b(fees?|subscriptions?|memberships?|refills?|rewards?)\b", "Recurring fees and add-ons"),
        (r"\$\d|\b(?:price|pricing|cents?|dollars?)\b", "Familiar product and specific price"),
    ):
        if re.search(pattern, title, re.I):
            return label
    return "Business model explainers"


FOLLOW_UPS = {
    "Value meals and bundles": (
        "Why Fast-Food Apps Bundle Fries and a Drink",
        "What Goes Into a Supermarket Meal Deal?",
        "How Convenience Stores Price Breakfast Combos",
        "Why Pizza Chains Bundle Sides for Families",
        "What You Get in a Cinema Snack Combo",
    ),
    "Scarcity and access": (
        "How Sneaker Draws Decide Who Gets a Pair",
        "How Luxury Car Makers Allocate Limited Editions",
        "Why Collectibles Sell in Numbered Runs",
        "How Handbag Waitlists Work",
        "Why Concert Presales Open in Batches",
    ),
    "Head-to-head comparisons": (
        "Budget Airlines vs Full-Service Airlines on Bag Fees",
        "Warehouse Clubs vs Supermarkets on Unit Price",
        "Fast Food vs Fast Casual on Drink Pricing",
        "Hotel Booking Sites vs Direct Booking on Fees",
        "Independent Cinemas vs Multiplexes on Ticket Prices",
    ),
    "Price and cost breakdowns": (
        "Where the Money Goes on a Pair of Running Shoes",
        "What a Restaurant Pays for a Cup of Coffee",
        "How an Airline Splits a Ticket Price",
        "Where Movie Theater Snack Revenue Goes",
        "What Makes Up the Price of a Hotel Room",
    ),
    "Recurring fees and add-ons": (
        "How Razor Blade Refills Create Repeat Sales",
        "Why Printers Use Different Ink Subscription Plans",
        "How Airline Credit Card Rewards Are Funded",
        "What Warehouse Club Fees Pay For",
        "What a Streaming Plan Charges for Extra Households",
    ),
    "Familiar product and specific price": (
        "Why AriZona Prints a Price on the Can",
        "How IKEA's Flat-Pack Tables Save on Shipping",
        "What Changed in Costco's Hot Dog Combo",
        "Where the Price of a Fountain Drink Comes From",
        "How Store-Brand Cereal Gets Its Price",
    ),
    "Business model explainers": (
        "How Grocery Stores Make Money on Their Own Brands",
        "Why Furniture Stores Sell Flat-Pack Tables",
        "How Concert Venues Split Ticket Revenue",
        "How Discount Airlines Price Seat Selection",
        "Why Cafés Offer Loyalty Stamps",
    ),
}


def audit_csv(path: Path) -> AuditReport:
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = {" ".join(label.casefold().split()): label for label in reader.fieldnames or ()}

        def column(*aliases):
            return next((headers[alias] for alias in aliases if alias in headers), None)

        title = column("video title", "title")
        views = column("views")
        hours = column("watch time (hours)")
        ctr = column("impressions click-through rate (%)", "impressions click-through rate",
                     "thumbnail click-through rate (%)", "thumbnail click-through rate", "ctr")
        impressions = column("impressions", "thumbnail impressions")
        if not all((title, views, hours, ctr)):
            raise ValueError("Use Studio Table data.csv with Video title, Views, Watch time (hours), and impression CTR")
        for entry in reader:
            name = (entry.get(title) or "").strip()
            if not name or name.casefold() in {"total", "totals"}:
                continue
            count = _number(entry.get(views))
            watched = _number(entry.get(hours))
            rate = _number(entry.get(ctr))
            shown = _number(entry.get(impressions)) if impressions else None
            if count is None:
                continue
            rows.append(VideoMetrics(name, int(count), watched * 3600 / count if count and watched is not None else None,
                                     rate if rate is not None and rate <= 100 and shown != 0 else None,
                                     int(shown) if shown is not None else None))
    by_watch = tuple(sorted((row for row in rows if row.watch_seconds_per_view is not None),
                            key=lambda row: (-row.watch_seconds_per_view, -row.views, row.title.casefold())))
    by_ctr = tuple(sorted((row for row in rows if row.ctr is not None),
                           key=lambda row: (-row.ctr, -(row.impressions or 0), row.title.casefold())))
    if not by_watch and not by_ctr:
        raise ValueError("No per-video rows have usable watch time or CTR")
    winners = by_watch or by_ctr
    patterns = tuple(Counter(_pattern(row.title) for row in winners[:5]).most_common())
    winner = winners[0]
    winner_pattern = _pattern(winner.title)
    known = {row.title.casefold().rstrip("?.!") for row in rows}
    ideas = tuple(idea for idea in (*FOLLOW_UPS[winner_pattern], *(
        idea for pattern, options in FOLLOW_UPS.items() if pattern != winner_pattern for idea in options))
                  if idea.casefold().rstrip("?.!") not in known)[:5]
    return AuditReport(by_watch, by_ctr, patterns, ideas)


def format_report(report: AuditReport) -> str:
    lines = ["Watch time per view"]
    lines.extend(f"{i}. {row.title} | {row.watch_seconds_per_view:.2f}s | {row.views:,} views"
                 for i, row in enumerate(report.by_watch_time, 1))
    lines.append("\nImpression click-through rate")
    lines.extend(f"{i}. {row.title} | {row.ctr:.2f}% | "
                 f"{format(row.impressions, ',') if row.impressions is not None else 'unknown'} impressions"
                 for i, row in enumerate(report.by_ctr, 1))
    winner = (report.by_watch_time or report.by_ctr)[0]
    lines.append("\nTopic patterns among the top five")
    lines.extend(f"- {pattern} ({count})" for pattern, count in report.patterns)
    lines.append(f"\nFive follow-up ideas from {winner.title}")
    lines.extend(f"- {idea}" for idea in report.ideas)
    return "\n".join(lines)
