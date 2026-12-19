import base64
import io
import re

import pytest
from PIL import Image, ImageChops

from src.assembler import _story_caption_chunks
from src.hooks import reviewed_drafts
from src.runtime import FPS
from src.scriptwriter import (CINEMA_EXCLUSIONS, CINEMA_PREFIX, COSTCO_TOPIC, PRODUCT_PHOTO_STYLE, RED_BULL_STORY,
                              ScriptValidationError, VideoScript, _legacy_short, _lock_hook, _red_bull_story)
from src.visuals import (ILLUSTRATION_MODEL, SHORTS_SIZE, _black_matte_box, _flux_image, _illustration_prompt, _pexels_clip,
                         _short_vignette, _story_artwork, _story_frame)
from src.voiceover import WordTiming, story_reveal_frames


@pytest.fixture
def rolex():
    return _scored_legacy_story("How Rolex Makes Billions Selling Fewer Watches")


def _scored_legacy_story(topic):
    script = _legacy_short(topic)
    return _lock_hook(script, reviewed_drafts(topic, script.scenes[0].narration))


def test_storyboard_shots_are_distinct_and_cover_the_narration(rolex):
    assert len(rolex.storyboard) == 8
    assert rolex.storyboard_frames[-1] == 22 * FPS
    assert all(scene.illustration_prompt for scene in rolex.scenes)
    payload = rolex.to_dict()
    payload["storyboard"][1]["illustration_prompt"] = payload["storyboard"][0]["illustration_prompt"]
    with pytest.raises(ScriptValidationError, match="eight distinct"):
        VideoScript.from_dict(payload)


def test_mock_artwork_is_local_and_shot_specific(rolex, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Mock artwork made a Cloudflare request")

    monkeypatch.setattr("src.visuals._flux_image", forbidden)
    images, provenance = _story_artwork(rolex, network=False)
    assert len(images) == 8
    assert len({image.tobytes() for image in images}) == 8
    assert all(row["provider"] == "procedural" and PRODUCT_PHOTO_STYLE in row["illustration_prompt"] for row in provenance)
    assert all("Objects-only studio photograph" in row["illustration_prompt"] for row in provenance)
    assert images[0].size == SHORTS_SIZE


def test_red_bull_cinema_prefix_and_single_subject_at_six_seconds():
    script = _red_bull_story(RED_BULL_STORY, mock=True)
    assert script.storyboard_frames[3] == 6 * FPS
    for shot in script.storyboard:
        prompt = _illustration_prompt(shot.illustration_prompt)
        assert shot.illustration_prompt.startswith(CINEMA_PREFIX)
        assert prompt.startswith(CINEMA_PREFIX) and prompt.endswith(CINEMA_EXCLUSIONS)
        assert prompt.count(CINEMA_PREFIX) == prompt.count(CINEMA_EXCLUSIONS) == 1
    shot = script.storyboard[3].illustration_prompt.casefold()
    assert "single-subject close-up" in shot and "shake hands" not in shot
    assert VideoScript.from_dict(script.to_dict()) == script


def test_live_micro_story_does_not_substitute_procedural_art(monkeypatch, tmp_path):
    def failed_request(*args):
        raise ValueError("no usable image")

    script = _red_bull_story(RED_BULL_STORY, mock=False)
    monkeypatch.setattr("src.visuals.ILLUSTRATION_CACHE", tmp_path)
    monkeypatch.setattr("src.visuals.cloudflare_credentials", lambda: ("fixture", "fixture"))
    monkeypatch.setattr("src.visuals._flux_image", failed_request)
    with pytest.raises(RuntimeError, match="Cinema shot 4 could not be generated"):
        _story_artwork(script, network=True, indices=[3])


def test_cloudflare_endpoint_decodes_base64_artwork(monkeypatch):
    data = io.BytesIO()
    Image.new("RGB", (512, 512), "#308880").save(data, format="PNG")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"result": {"image": base64.b64encode(data.getvalue()).decode()}}

    def post(url, *, headers, json, timeout):
        assert url == ("https://api.cloudflare.com/client/v4/accounts/example/ai/run/"
                       "@cf/black-forest-labs/flux-1-schnell")
        assert headers["Authorization"] == "Bearer example-token"
        assert json == {"prompt": "Draw a watchmaker"}
        return Response()

    monkeypatch.setattr("src.visuals.requests.post", post)
    assert _flux_image("Draw a watchmaker", "example", "example-token").getpixel((10, 10)) == (48, 136, 128)


def test_pexels_uses_full_hd_portrait_and_keeps_attribution(tmp_path, monkeypatch):
    clip_url = "https://videos.pexels.com/video-files/3/portrait.mp4"
    page_url = "https://www.pexels.com/video/stock-3/"
    files = [
        {"file_type": "video/mp4", "width": 720, "height": 1280, "link": "unused"},
        {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "unused"},
        {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": clip_url},
    ]

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"videos": [{"id": 3, "url": page_url, "duration": 4,
                                "user": {"name": "Stock creator"}, "video_files": files}]}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def iter_content(self, size):
            yield b"video fixture"

    calls = []

    def get(url, **kwargs):
        calls.append(url)
        if url.endswith("/search"):
            assert kwargs["params"]["orientation"] == "portrait"
            assert kwargs["headers"] == {"Authorization": "fixture"}
        else:
            assert url == clip_url and kwargs["stream"] is True and "headers" not in kwargs
        return Response()

    monkeypatch.setattr("src.visuals.requests.get", get)
    monkeypatch.setattr("src.visuals.probe_media", lambda path: {"streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "duration": "4.0"}]})
    used = set()
    destination = tmp_path / "clip.mp4"
    chosen = _pexels_clip("soda bubbles", "fixture", destination, 2, used)
    assert chosen["provider"] == "Pexels" and chosen["artist"] == "Stock creator" and chosen["url"] == page_url
    assert destination.read_bytes() == b"video fixture"
    assert _pexels_clip("soda bubbles", "fixture", destination, 2, used) is None
    assert calls.count(clip_url) == 1


def test_cloudflare_art_uses_credentials_and_caches_by_prompt(rolex, monkeypatch, tmp_path):
    calls = []

    def flux(prompt, account, token):
        calls.append(prompt)
        return Image.new("RGB", (512, 512), "#308880")

    monkeypatch.setattr("src.visuals.ILLUSTRATION_CACHE", tmp_path)
    monkeypatch.setattr("src.visuals._flux_image", flux)
    monkeypatch.setenv("CF_ACCOUNT_ID", "example")
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    monkeypatch.setenv("CF_WORKERS_FREE_PLAN", "false")
    _, provenance = _story_artwork(rolex, network=True)
    assert not calls
    assert all(row["provider"] == "procedural" for row in provenance)

    monkeypatch.setenv("CF_API_TOKEN", "example-token")
    _, generated = _story_artwork(rolex, network=True)
    assert len(calls) == 8
    assert all(row["provider"] == ILLUSTRATION_MODEL and not row["cached"] for row in generated)

    _, cached = _story_artwork(rolex, network=True)
    assert len(calls) == 8
    assert cached == [dict(row, cached=True) for row in generated]


def test_rolex_reveals_follow_their_own_spoken_figures(rolex):
    words = [WordTiming("two percent", 3.5, 4, 1), WordTiming("four percent", 8.2, 8.8, 2),
             WordTiming("six percent", 19.0, 19.4, 4)]
    timings = story_reveal_frames(rolex, words)
    assert timings[1:5] == [[(210, 0)], [(492, 0)], [], [(1140, 0)]]
    assert rolex.scenes[1].chart_data["callouts"][0]["amount"] == "−2%"
    assert rolex.scenes[2].chart_data["callouts"][0]["amount"] == "+4%"


def test_starbucks_reveals_match_currency_boundaries():
    latte = _scored_legacy_story("How Much Profit Starbucks Makes on One $7 Iced Latte")
    words = [WordTiming("$7 latte", .15, .9, 0), WordTiming("$3.21", 7.25, 8.2, 2),
             WordTiming("$2.19.", 10.5, 11.8, 2), WordTiming("$1.04", 13.7, 15.1, 3),
             WordTiming("$0.55", 17.5, 18.25, 4)]
    assert story_reveal_frames(latte, words) == [
        [(9, 0)], [], [(435, 0), (630, 1)], [(822, 0)], [(1050, 0)],
    ]


def test_ferrari_hook_cuts_at_1_8_seconds_and_rejects_repeated_title():
    script = _scored_legacy_story("Why Ferrari Refuses to Sell Cars to Celebrities")
    assert script.storyboard_frames[1] == 108
    raw = script.to_dict()
    raw["topic"] = raw["hook"]
    with pytest.raises(ScriptValidationError, match="without repeating the title"):
        VideoScript.from_dict(raw)


def test_ferrari_dollar_hook_character_and_payoff():
    script = _scored_legacy_story("Why Ferrari Refuses to Sell Cars to Celebrities")
    assert script.scenes[0].narration.startswith(script.hook + " ")
    assert "$3.9 million" in script.scenes[0].narration
    assert script.uses_comparison_edit
    assert script.scenes[-1].narration.endswith("every car already had a buyer.")
    assert len(re.split(r"(?<=\.)\s+", script.description)) == 2
    assert all(script.recurring_character in shot.illustration_prompt for shot in script.storyboard)
    assert story_reveal_frames(script, [WordTiming("$3.9", .2, .5, 0)])[0] == [(12, 0)]
    raw = script.to_dict()
    raw["description"] = script.description.replace("$3.9", "$$3.9")
    with pytest.raises(ScriptValidationError, match="two-sentence YouTube description"):
        VideoScript.from_dict(raw)


def test_story_captions_keep_amounts_and_model_names_together():
    line = "All seven hundred ninety nine F eighties had buyers. Demand rose."
    words = [WordTiming(token.rstrip("."), i * .23, i * .23 + .2, 0)
             for i, token in enumerate(line.split())]
    chunks = [" ".join(word.text for word in chunk) for chunk in _story_caption_chunks(words, line, 740)]
    assert chunks == ["All 799 F80s had buyers.", "Demand rose."]


def test_costco_keeps_the_price_and_reveals_the_drink_options():
    script = _scored_legacy_story(COSTCO_TOPIC)
    assert script.uses_comparison_edit
    assert script.storyboard_frames[-1] == 22 * FPS
    assert [scene.chart_data["callouts"][0]["amount"] for scene in script.scenes[:3]] == ["$1.50", "SODA", "WATER"]
    assert script.hook == "Still a buck fifty."


def test_bottom_vignette_leaves_full_bleed_picture_visible():
    mask = _short_vignette()
    assert mask.size == SHORTS_SIZE
    assert mask.getpixel((540, 1200)) == 0
    assert 0 < mask.getpixel((540, 1421)) < 191
    assert mask.getpixel((540, 1919)) == 191
    plate = Image.new("RGB", SHORTS_SIZE, (200, 150, 100))
    result = Image.composite(Image.new("RGB", SHORTS_SIZE), plate, mask)
    assert result.getpixel((0, 1919)) == (50, 38, 25)


def test_generated_letterbox_is_trimmed_before_portrait_crop():
    frame = Image.new("RGB", (520, 840), (2, 4, 6))
    picture = Image.new("RGB", (500, 780), (42, 20, 14))
    frame.paste(picture, (10, 24))
    assert _black_matte_box(frame) == (10, 24, 510, 804)


def test_storyboard_callout_changes_only_the_upper_badge_area(rolex):
    art = Image.new("RGB", SHORTS_SIZE, (140, 100, 80))
    cuts = rolex.storyboard_frames
    layers = (_short_vignette(), Image.new("RGB", SHORTS_SIZE), [], None)
    background = _story_frame(rolex, 0, 30, [art], cuts, [], *layers)
    with_callout = _story_frame(rolex, 0, 30, [art], cuts, [(0, 0)], *layers)
    _, top, _, bottom = ImageChops.difference(background, with_callout).getbbox()
    assert (top + bottom) // 2 == 260
    assert bottom - top < 185
