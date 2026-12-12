import base64
import io

import pytest
from PIL import Image

from src.runtime import FPS
from src.scriptwriter import ILLUSTRATION_STYLE, ScriptValidationError, VideoScript, generate_script
from src.visuals import ILLUSTRATION_MODEL, SHORTS_SIZE, _flux_image, _short_vignette, _story_artwork
from src.voiceover import WordTiming, story_reveal_frames


@pytest.fixture
def rolex():
    return generate_script("How Rolex Makes Billions Selling Fewer Watches", mock=True)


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
    assert all(row["provider"] == "procedural" and ILLUSTRATION_STYLE in row["illustration_prompt"] for row in provenance)
    assert images[0].size == SHORTS_SIZE


def test_cloudflare_endpoint_decodes_base64_artwork(monkeypatch):
    data = io.BytesIO()
    Image.new("RGB", (512, 512), "#308880").save(data, format="PNG")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"result": {"image": base64.b64encode(data.getvalue()).decode()}}

    def post(url, *, headers, files, timeout):
        assert url.endswith("/accounts/example/ai/run/" + ILLUSTRATION_MODEL)
        assert headers["Authorization"] == "Bearer example-token"
        assert files == {"width": (None, "576"), "height": (None, "1024"),
                         "prompt": (None, "Draw a watchmaker")}
        return Response()

    monkeypatch.setattr("src.visuals.requests.post", post)
    assert _flux_image("Draw a watchmaker", "example", "example-token").getpixel((10, 10)) == (48, 136, 128)


def test_cloudflare_art_is_gated_and_cached_by_prompt(rolex, monkeypatch, tmp_path):
    calls = []

    def flux(prompt, account, token):
        calls.append(prompt)
        return Image.new("RGB", (512, 512), "#308880")

    monkeypatch.setattr("src.visuals.ILLUSTRATION_CACHE", tmp_path)
    monkeypatch.setattr("src.visuals._flux_image", flux)
    monkeypatch.setenv("CF_ACCOUNT_ID", "example")
    monkeypatch.setenv("CF_API_TOKEN", "example-token")
    monkeypatch.setenv("CF_WORKERS_FREE_PLAN", "false")
    _, provenance = _story_artwork(rolex, network=True)
    assert not calls
    assert all(row["provider"] == "procedural" for row in provenance)

    monkeypatch.setenv("CF_WORKERS_FREE_PLAN", "true")
    _, generated = _story_artwork(rolex, network=True)
    assert len(calls) == 8
    assert all(row["provider"] == ILLUSTRATION_MODEL for row in generated)

    monkeypatch.setenv("CF_WORKERS_FREE_PLAN", "false")
    _, cached = _story_artwork(rolex, network=True)
    assert len(calls) == 8
    assert cached == generated


def test_rolex_reveals_follow_their_own_spoken_figures(rolex):
    words = [WordTiming("two", 12.5, 12.7, 3), WordTiming("percent", 12.7, 13, 3),
             WordTiming("four percent", 16.2, 16.8, 3)]
    timings = story_reveal_frames(rolex, words)
    assert timings[3] == [(750, 0), (972, 1)]
    assert timings[2] == []
    assert rolex.scenes[3].chart_data["callouts"][0]["amount"] == "−2%"
    assert rolex.scenes[3].chart_data["callouts"][1]["amount"] == "+4%"


def test_starbucks_reveals_match_currency_boundaries():
    latte = generate_script("How Much Profit Starbucks Makes on One $7 Iced Latte", mock=True)
    words = [WordTiming("$7 latte", .15, .9, 0), WordTiming("$3.21", 7.25, 8.2, 2),
             WordTiming("$2.19.", 10.5, 11.8, 2), WordTiming("$1.04", 13.7, 15.1, 3),
             WordTiming("$0.55", 17.5, 18.25, 4)]
    assert story_reveal_frames(latte, words) == [
        [(9, 0)], [], [(435, 0), (630, 1)], [(822, 0)], [(1050, 0)],
    ]


def test_ferrari_hook_cuts_at_1_8_seconds_and_rejects_repeated_title():
    script = generate_script("Why Ferrari Refuses to Sell Cars to Celebrities", mock=True)
    assert script.storyboard_frames[1] == 108
    raw = script.to_dict()
    raw["topic"] = raw["hook"]
    with pytest.raises(ScriptValidationError, match="without repeating the title"):
        VideoScript.from_dict(raw)


def test_bottom_vignette_leaves_full_bleed_picture_visible():
    mask = _short_vignette()
    assert mask.size == SHORTS_SIZE
    assert mask.getpixel((540, 1150)) == 0
    assert 0 < mask.getpixel((540, 1421)) < 191
    assert mask.getpixel((540, 1919)) == 191
    plate = Image.new("RGB", SHORTS_SIZE, (200, 150, 100))
    result = Image.composite(Image.new("RGB", SHORTS_SIZE), plate, mask)
    assert result.getpixel((0, 1919)) == (50, 38, 25)
