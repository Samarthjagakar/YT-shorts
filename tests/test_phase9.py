from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.utils import format_datetime
import csv
import json
import sys

import pytest
import requests

import main
from src.auditor import audit_csv, format_report
from src.hooks import FORMULAS, HOOK_LIMIT, estimate_hook_seconds, score_hook
from src.metadata import make_metadata, write_metadata, write_upload_sheet
from src.scriptwriter import VideoScript, generate_script
from src import scriptwriter
from src.trend_miner import discover_topics, write_trending_topics


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Phase 9 tests must never use the network")
    monkeypatch.setattr(requests.sessions.Session, "request", forbidden)


def test_hook_scores_reward_curiosity_and_cost_and_penalize_jargon():
    assert sum(map(len, FORMULAS.values())) == 21
    assert score_hook("Just $7 left?", "A $7 Meal") > score_hook("It happened.", "A $7 Meal")
    assert score_hook("What pays the bills?", "What pays the bills?") < 0
    assert score_hook("Consolidated EBITDA and capital expenditure.", "Inside the Deal") < 0
    assert score_hook("One two three four five six seven eight nine ten eleven.", "") < 0
    assert estimate_hook_seconds("$1,250.99") > HOOK_LIMIT


@pytest.mark.parametrize("topic", [
    "Why Arizona Iced Tea Still Costs 99 Cents After 30 Years",
    "How IKEA Sells $20 Tables and Still Makes Billions",
    "Why Movie Theater Popcorn Costs $12 (90% Profit Margin)",
    "Why Ferrari Refuses to Sell Cars to Celebrities",
    "A new consumer topic",
])
def test_scored_openings_reach_the_script_and_round_trip(topic):
    script = generate_script(topic, mock=True)
    assert len(script.hook_options) == 3 and {item.formula for item in script.hook_options} == set(FORMULAS)
    selected = next(item for item in script.hook_options if item.lead == script.hook)
    assert selected.seconds <= HOOK_LIMIT
    assert selected.narration == script.scenes[0].narration
    assert script == VideoScript.from_dict(script.to_dict())
    assert script == generate_script(topic, mock=True)


def test_manifest_and_upload_sheet_keep_three_short_titles(tmp_path):
    script = generate_script("What You Really Pay For in a $7 Chipotle Burrito Bowl", mock=True)
    directory = tmp_path / "chipotle" / "shorts" / "preview"
    directory.mkdir(parents=True)
    video = directory / "video.mp4"
    video.write_bytes(b"fixture")
    manifest = make_metadata(script, video, tmp_path, "shorts", 6, date(2026, 12, 16), "mock", {"frames": 1320})
    assert manifest["opening_hook"] == script.hook and len(manifest["hook_options"]) == 3
    titles = [manifest[key] for key in ("title_a", "title_b", "title_c")]
    assert len(set(titles)) == 3 and all(0 < len(title) < 55 for title in titles)
    write_metadata(manifest, directory / "metadata.json")
    write_upload_sheet(tmp_path)
    with (tmp_path / "upload_sheet.csv").open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert [row[key] for key in ("title_a", "title_b", "title_c")] == titles


def test_live_script_scores_the_proposed_openers_locally(monkeypatch):
    topic = "The cost of a loaf"
    fixture = scriptwriter._illustrative_story(topic)
    base = {
        "openings": [["One coin left?", "One coin left? Picture this baker."],
                     ["Why bake one?", "Why bake one? Picture this baker."],
                     ["Just $1?", "Just $1? Picture this baker."]],
        "beats": [{"narration": scene.narration, "title": scene.chart_data["title"],
                   "callouts": scene.chart_data["callouts"]} for scene in fixture.scenes],
        "shots": [{"illustration_prompt": shot.illustration_prompt} for shot in fixture.storyboard],
        "titles": fixture.title_drafts,
        "description": fixture.description,
    }

    def post(url, **kwargs):
        assert "openings" in kwargs["json"]["messages"][0]["content"]
        reply = requests.Response()
        reply.status_code = 200
        reply._content = json.dumps({"success": True, "result": {"response": json.dumps(base)}}).encode()
        return reply

    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setattr(scriptwriter, "cloudflare_free_plan_confirmed", lambda: True)
    monkeypatch.setattr(scriptwriter, "cloudflare_credentials", lambda: ("offline", "fixture"))
    monkeypatch.setattr(scriptwriter.requests, "post", post)
    script = generate_script(topic)
    assert script.hook == "Just $1?"
    assert script.source != "fallback"


def test_discover_filters_dates_ranks_and_deduplicates():
    now = datetime(2026, 12, 16, tzinfo=timezone.utc)

    def fetch(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        if "reddit" in url:
            if "Business" in url:
                response.status_code = 403
            posts = [("TIL Costco still charges $1.50 for a combo", 2),
                     ("Why Apple changed iPhone prices", 31),
                     ("A very popular space discovery", 1)]
            response._content = json.dumps({"data": {"children": [{"data": {
                "created_utc": (now - timedelta(days=days)).timestamp(),
                "title": title, "permalink": f"/posts/{index}", "score": 800,
            }} for index, (title, days) in enumerate(posts)]}}).encode()
        else:
            stamp = format_datetime(now - timedelta(days=3))
            response._content = (
                "<rss><channel><item><title>How IKEA cuts shipping costs - Fixture News</title>"
                f"<pubDate>{stamp}</pubDate><source>Fixture News</source>"
                "<link>https://example.com/ikea</link></item></channel></rss>"
            ).encode()
        return response

    items, errors = discover_topics(7, now=now, fetch=fetch)
    assert [item.topic for item in items] == [
        "Costco still charges $1.50 for a combo", "How IKEA cuts shipping costs"]
    assert errors == ["r/Business unavailable (403)"]
    items, _ = discover_topics(7, now=now, fetch=fetch, exclude=[items[0].topic])
    assert [item.url for item in items] == ["https://example.com/ikea"]


def test_discover_cli_does_not_overwrite_last_good_list_on_shortfall(tmp_path, monkeypatch):
    path = tmp_path / "topics_trending.txt"
    path.write_text("Previous topic\n", encoding="utf-8")
    monkeypatch.setattr("src.trend_miner.discover_topics", lambda *args, **kwargs: ([], ["feed unavailable"]))
    with pytest.raises(ValueError, match="0 of 7"):
        write_trending_topics(7, path)
    assert path.read_text(encoding="utf-8") == "Previous topic\n"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["main.py", "--discover-topics", "0"])
    with pytest.raises(SystemExit) as error:
        main.main()
    assert error.value.code == 2


def test_audit_cli_ranks_watch_and_ctr_and_models_winner(tmp_path, monkeypatch, capsys):
    source = tmp_path / "Table data.csv"
    source.write_text(
        'Content,Video title,Views,Watch time (hours),Impressions,Impressions click-through rate (%)\n'
        'Total,,"1,102",3.1,300,4\n'
        'v1,What Did McDonald’s Put in a $5 Meal?,"1,000",3,200,2.5\n'
        'v2,How Rolex Sells Fewer Watches,100,0.2,100,7.5%\n'
        'v3,Untested title,2,,0,0\n', encoding="utf-8-sig")
    result = audit_csv(source)
    assert result.by_watch_time[0].watch_seconds_per_view == Decimal("10.8")
    assert result.by_ctr[0].ctr == Decimal("7.5")
    assert len(result.by_ctr) == len(result.by_watch_time) == 2
    assert result.patterns[0] == ("Value meals and bundles", 1)
    assert len(set(result.ideas)) == 5 and sum("combo" in idea.lower() or "bundle" in idea.lower()
                                                for idea in result.ideas) >= 3
    monkeypatch.setattr(sys, "argv", ["main.py", "--audit-csv", str(source)])
    main.main()
    assert capsys.readouterr().out.strip() == format_report(result)
