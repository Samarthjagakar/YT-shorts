"""Edge neural narration with exact word boundaries and offline mock audio."""
from __future__ import annotations

import asyncio
import io
import json
import math
import re
import subprocess
import unicodedata
import wave
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from .runtime import FPS, ffmpeg_path, scene_frames
from .scriptwriter import VideoScript

VOICE = "en-US-ChristopherNeural"
VOICES = (VOICE, "en-US-GuyNeural", "en-US-AriaNeural")
NATURAL_RATE = "+0%"
NATURAL_PITCH = "+0Hz"
BREATH_SECONDS = .25
SAMPLE_RATE = 48_000
TICKS_PER_SECOND = 10_000_000
_NUMBER_WORDS = frozenset(("zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety "
    "hundred thousand million billion trillion half quarter percent dollars dollar bucks buck cents cent euros euro "
    "yen first second twice").split())


def numeric_word(text: str) -> bool:
    parts = re.findall(r"[a-z]+", text.casefold())
    return any(char.isdigit() or char in "$€£¥%" for char in text) or bool(parts and all(part in _NUMBER_WORDS for part in parts))


@dataclass(frozen=True)
class WordTiming:
    text: str
    start: float
    end: float
    scene_index: int
    offset_ticks: int | None = None
    duration_ticks: int | None = None


@dataclass(frozen=True)
class SceneTiming:
    start_frame: int
    frames: int
    speech_samples: int
    breath_samples: int


@dataclass(frozen=True)
class Narration:
    voice: str
    words: list[WordTiming]
    scenes: list[SceneTiming]

    def fit_script(self, script: VideoScript) -> VideoScript:
        return replace(script, scenes=[replace(scene, duration_seconds=timing.frames / FPS)
                                      for scene, timing in zip(script.scenes, self.scenes, strict=True)])


def _delivery_text(text: str) -> str:
    # Pass intentional pause punctuation to Edge without adding any tempo processing.
    text = text.replace("…", "...").replace(" — ", ", ")
    return re.sub(r"\s*\.{3,}\s*", "... ", " ".join(text.split())).strip()


async def synthesize_edge(text: str, voice: str) -> tuple[bytes, list[tuple[str, int, int]]]:
    """Request one continuous reading and return its original MP3 and provider events."""
    if voice not in VOICES:
        raise ValueError(f"Unsupported narration voice: {voice}")
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("edge-tts is required for non-mock narration") from exc
    import aiohttp

    for attempt in range(2):
        audio = io.BytesIO()
        boundaries = []
        try:
            stream = edge_tts.Communicate(text, voice, rate=NATURAL_RATE, pitch=NATURAL_PITCH,
                                          boundary="WordBoundary", connect_timeout=10, receive_timeout=20)
            async for chunk in stream.stream():
                if chunk["type"] == "audio":
                    audio.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    boundaries.append((chunk["text"], chunk["offset"], chunk["duration"]))
            if audio.tell() and boundaries:
                return audio.getvalue(), boundaries
        except (aiohttp.ClientError, TimeoutError, edge_tts.exceptions.EdgeTTSException) as exc:
            if attempt:
                raise RuntimeError(f"Edge TTS failed for {voice} ({type(exc).__name__})") from exc
    raise RuntimeError(f"Edge TTS returned no audio or word boundaries for {voice}")


def _spoken_key(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def _align_scenes(lines: list[str], boundaries: list[tuple[str, int, int]]) -> list[list[WordTiming]]:
    """Match contiguous provider events to each line, allowing split contractions and hyphens."""
    events = iter(boundaries)
    matched = []
    for index, line in enumerate(lines):
        remaining = _spoken_key(line)
        words = []
        while remaining:
            event = next(events, None)
            if event is None:
                raise RuntimeError(f"Missing Edge word boundaries for scene {index + 1}")
            text, offset, length = event
            key = _spoken_key(text)
            if not key:
                continue
            if not remaining.startswith(key):
                raise RuntimeError(f"Unexpected Edge word {text!r} in scene {index + 1}")
            remaining = remaining[len(key):]
            words.append(WordTiming(text, offset / TICKS_PER_SECOND,
                                    (offset + length) / TICKS_PER_SECOND, index, offset, length))
        if not words:
            raise RuntimeError(f"No spoken words in scene {index + 1}")
        matched.append(words)
    if any(_spoken_key(text) for text, _, _ in events):
        raise RuntimeError("Unexpected Edge word boundaries after the last scene")
    return matched


def _live_narration(script: VideoScript, mp3_path: Path, voice: str) -> Narration:
    lines = [_delivery_text(scene.narration) for scene in script.scenes]
    delivery = "... ".join([*(line.rstrip(".") for line in lines[:-1]), lines[-1]])
    audio, boundaries = asyncio.run(synthesize_edge(delivery, voice))
    matched = _align_scenes(lines, boundaries)
    words = []
    scene_timings = []
    cursor_frames = 0
    samples_per_frame = SAMPLE_RATE // FPS
    for index, scene_words in enumerate(matched):
        last_word_end = max(word.end for word in scene_words)
        end_frame = math.ceil((last_word_end + BREATH_SECONDS) * FPS - 1e-9)
        if index + 1 < len(matched):
            # Keep the next scene's opening word on its own picture if Edge pauses briefly.
            next_word_start = matched[index + 1][0].start
            end_frame = min(end_frame, math.floor(next_word_start * FPS + 1e-9))
            end_frame = max(end_frame, math.ceil(last_word_end * FPS - 1e-9))
        speech_end = math.ceil(last_word_end * SAMPLE_RATE - 1e-9)
        scene_timings.append(SceneTiming(cursor_frames, end_frame - cursor_frames,
                                        speech_end - cursor_frames * samples_per_frame,
                                        end_frame * samples_per_frame - speech_end))
        words.extend(scene_words)
        cursor_frames = end_frame
    mp3_path.write_bytes(audio)
    return Narration(voice, words, scene_timings)


def _mock_timings(script: VideoScript) -> list[WordTiming]:
    timings: list[WordTiming] = []
    scene_start = 0.0
    for index, scene in enumerate(script.scenes):
        words = re.findall(r"\b[\w$.-]+\b", scene.narration)
        duration = scene_frames(scene.duration_seconds) / FPS
        slot = (duration - BREATH_SECONDS) / (len(words) - .22) if words else 0
        for i, word in enumerate(words):
            start = scene_start + i * slot
            timings.append(WordTiming(word, round(start, 4), round(start + slot * 0.78, 4), index))
        scene_start += duration
    return timings


def _write_mock_wave(script: VideoScript, timings: list[WordTiming], path: Path) -> None:
    """Create a quiet speech-cadence placeholder without network or external assets."""
    rate = 24_000
    total = sum(scene_frames(scene.duration_seconds) for scene in script.scenes) / FPS
    samples = np.zeros(math.ceil(total * rate), dtype=np.float32)
    rng = np.random.default_rng(20261125)
    for i, word in enumerate(timings):
        start, end = int(word.start * rate), min(int(word.end * rate), len(samples))
        if end <= start:
            continue
        t = np.arange(end - start, dtype=np.float32) / rate
        frequency = 120.0 + (i % 7) * 11.0
        envelope = np.sin(np.linspace(0, math.pi, end - start, dtype=np.float32)) ** 2
        tone = (np.sin(2 * math.pi * frequency * t) + 0.25 * np.sin(4 * math.pi * frequency * t))
        samples[start:end] += 0.075 * envelope * tone + 0.004 * envelope * rng.standard_normal(end - start)
    pcm = np.int16(np.clip(samples, -1, 1) * 32767)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(pcm.tobytes())


def synthesize(script: VideoScript, mp3_path: Path, timestamps_path: Path,
               mock: bool = False, voice: str = VOICE, *, minimum_seconds: float = 0) -> Narration:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    if mock:
        timings = _mock_timings(script)
        wav_path = mp3_path.with_suffix(".source.wav")
        _write_mock_wave(script, timings, wav_path)
        subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-i", str(wav_path),
                        "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3_path)], check=True)
        wav_path.unlink(missing_ok=True)
        cursor = 0
        scenes = []
        breath = round(BREATH_SECONDS * SAMPLE_RATE)
        for scene in script.scenes:
            frames = scene_frames(scene.duration_seconds)
            scenes.append(SceneTiming(cursor, frames, frames * (SAMPLE_RATE // FPS) - breath, breath))
            cursor += frames
        result = Narration("procedural-mock", timings, scenes)
    else:
        result = _live_narration(script, mp3_path, voice)
    tail = result.scenes[-1]
    hold = scene_frames(minimum_seconds) - (tail.start_frame + tail.frames)
    if hold > 0:
        # Let the final graphic continue ticking while the bed plays out under it.
        tail = replace(tail, frames=tail.frames + hold,
                       breath_samples=tail.breath_samples + hold * (SAMPLE_RATE // FPS))
        result = replace(result, scenes=[*result.scenes[:-1], tail])
    payload = {"voice": result.voice, "rate": None if mock else NATURAL_RATE,
               "pitch": None if mock else NATURAL_PITCH,
               "sample_rate": SAMPLE_RATE, "fps": FPS,
               "scenes": [{"id": f"scene_{i:02d}", **asdict(timing)} for i, timing in enumerate(result.scenes)],
               "words": [asdict(x) for x in result.words]}
    timestamps_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return result
