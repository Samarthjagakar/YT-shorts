import re
import wave
from itertools import accumulate, pairwise

import numpy as np
import pytest

from src.assembler import _caption_chunks, synthesize_sfx, write_karaoke_ass
from src.runtime import FPS, scene_frames
from src.scriptwriter import SHORT_WORD, ScriptValidationError, VideoScript, generate_script
from src.visuals import SHORTS_SIZE, plan_render, render_frame
from src.voiceover import SAMPLE_RATE, _active_audio, _fit_short_audio, _mock_timings, _shorten_pauses


TOPIC = "How Much Profit Starbucks Makes on One $7 Iced Latte"


@pytest.fixture
def short():
    return generate_script(TOPIC, mock=True)


@pytest.mark.parametrize("topic", [TOPIC, "How Rolex Makes Billions Selling Fewer Watches", "Other topic"])
def test_mock_shorts_follow_the_same_five_beat_contract(topic):
    script = generate_script(topic, mock=True)
    assert script.is_retention_short
    assert VideoScript.from_dict(script.to_dict()) == script
    assert list(accumulate(scene.duration_seconds for scene in script.scenes)) == [1.8, 6, 12, 17, 22]
    assert 52 <= sum(len(SHORT_WORD.findall(scene.narration)) for scene in script.scenes) <= 62


@pytest.mark.parametrize(("index", "replacement", "message"), [
    (1, "Wait for it.", "52–62"),
    (2, "Store operations take $3.25 off the top. Product and distribution take another $2.19.", "exact dollar"),
    (4, "That's just $0.55 in operating income, under eight percent of the sale. Follow us",
     "unfinished connector"),
])
def test_invalid_short_scripts_are_rejected(short, index, replacement, message):
    raw = short.to_dict()
    raw["scenes"][index]["narration"] = replacement
    with pytest.raises(ScriptValidationError, match=message):
        VideoScript.from_dict(raw)


def test_interrupts_badge_and_loop_share_the_video_timeline(short):
    brands, shots, plan = plan_render(short)
    duration = sum(scene_frames(scene.duration_seconds) for scene in short.scenes)
    assert max(end - start for start, end in pairwise([*plan["pattern_interrupt_frames"], duration])) <= 2.5 * FPS
    assert plan["follow_badge"] == {"handle": "@MetricFlowHQ", "start_frame": 1170, "frames": FPS}
    assert len(plan["number_punch_frames"]) == 5
    opening = render_frame(short.scenes[0], SHORTS_SIZE, 0, brands=brands, look=shots[0].look)
    ending = render_frame(short.scenes[-1], SHORTS_SIZE, 1, brands=brands, look=shots[-1].look)
    assert opening.tobytes() == ending.tobytes()


def test_caption_chunks_are_two_to_three_words_at_74_percent(short, tmp_path):
    words = _mock_timings(short)
    for index in range(len(short.scenes)):
        chunks = _caption_chunks([word for word in words if word.scene_index == index], 740, price_short=True)
        assert all(2 <= len(chunk) <= 3 for chunk in chunks)
    path = tmp_path / "captions.ass"
    write_karaoke_ass(words, path, "shorts", price_short=True)
    captions = path.read_text(encoding="utf-8-sig")
    assert re.search(r"Dialogue: 1,.*\\pos\(491,1421\)", captions)
    assert r"{\c&H00D7FF&}" in captions


def test_ui_sounds_follow_each_visual_cut(short, tmp_path):
    path = tmp_path / "sfx.wav"
    synthesize_sfx(short, path)
    with wave.open(str(path), "rb") as effect:
        rate = effect.getframerate()
        pcm = np.frombuffer(effect.readframes(effect.getnframes()), dtype="<i2").astype(float)
    assert len(pcm) == 22 * rate
    assert short.storyboard_frames[1] == 108
    assert not np.count_nonzero(pcm[round(.05 * rate):round(.12 * rate)])
    for frame in short.storyboard_frames[:-1]:
        start = frame * rate // FPS
        assert np.count_nonzero(pcm[start:start + rate // 10]) > 0
    assert 20 * np.log10(np.max(np.abs(pcm[:rate // 5])) / 32767) == pytest.approx(-16, abs=.01)


def test_trim_and_tempo_fit_keep_speech_at_both_ends():
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    signal = (8000 * np.sin(2 * np.pi * 170 * t)).astype("<i2")
    pcm = np.pad(signal, (4800, 9600), constant_values=30)
    start, end = _active_audio(pcm)
    assert (start, end) == (4800, 52800)
    fitted = _fit_short_audio(pcm[start:end], 60_000)
    assert len(fitted) == 60_000
    beginning, ending = _active_audio(fitted)
    assert max(beginning, len(fitted) - ending) <= SAMPLE_RATE // 50


def test_short_timing_removes_long_authored_pauses_and_keeps_short_word_gaps():
    pcm = np.concatenate([np.full(4800, 500), np.zeros(4800), np.full(4800, 500),
                          np.zeros(480), np.full(4800, 500)]).astype("<i2")
    trimmed, spans = _shorten_pauses(pcm)
    assert spans == [(5760, 8640)]
    assert len(trimmed) == len(pcm) - 2880
    assert np.count_nonzero(trimmed) == np.count_nonzero(pcm)
