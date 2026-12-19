"""Edge neural narration with exact word boundaries and offline mock audio."""
from __future__ import annotations

import asyncio
import io
import json
import math
import os
import re
import subprocess
import unicodedata
import wave
from bisect import bisect_right
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from .consumer_pack import MAX_SECONDS, MIN_SECONDS, TARGET_SECONDS
from .runtime import FPS, ffmpeg_path, scene_frames
from .scriptwriter import DOCUMENTARY_CUT, DOCUMENTARY_MIN_SECONDS, SHORT_CUTS, VideoScript

VOICE = "en-US-ChristopherNeural"
STORY_VOICE = "en-US-BrianMultilingualNeural"
MICRO_VOICE = "en-US-AndrewNeural"
VOICES = (VOICE, STORY_VOICE, MICRO_VOICE, "en-US-GuyNeural", "en-US-AriaNeural")
NATURAL_RATE = "+0%"
NATURAL_PITCH = "+0Hz"
BREATH_SECONDS = .25
SAMPLE_RATE = 48_000
TICKS_PER_SECOND = 10_000_000
SHORT_RATE = "+12%"
SHORT_SILENCE_DB = -45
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


def story_reveal_frames(script: VideoScript, words: list[WordTiming] | None) -> list[list[tuple[int, int]]]:
    """Map each illustration callout and its sound to the first spoken word of its cue."""
    cursor = 0
    reveals = []
    for index, scene in enumerate(script.scenes):
        narrated = [(token.casefold(), word.start) for word in words or [] if word.scene_index == index
                    for token in re.findall(r"\$[\d,.]+|[^\W_]+", word.text)]
        tokens = [token.rstrip(".,") for token, _ in narrated]
        scheduled = {cut.callout: cut.seconds for cut in SHORT_CUTS[index] if cut.pop}
        scene_events = []
        count = scene_frames(scene.duration_seconds)
        for slot, callout in enumerate(scene.chart_data["callouts"]):
            cue = re.findall(r"\$[\d,.]+|[^\W_]+", callout.get("cue", callout["amount"]).casefold())
            matches = (at for at in range(len(tokens)) if tokens[at:at + len(cue)] == cue)
            match = next(matches, None)
            if match is None and "cue" in callout:
                continue
            frame = (round(narrated[match][1] * FPS) if match is not None
                     else cursor + scene_frames(scheduled.get(slot, 0)))
            scene_events.append((max(cursor, min(cursor + count - 1, frame)), slot))
        reveals.append(sorted(scene_events))
        cursor += count
    return reveals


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
    rate: str = NATURAL_RATE
    beat_pitches: tuple[str, ...] = ()

    def fit_script(self, script: VideoScript) -> VideoScript:
        return replace(script, scenes=[replace(scene, duration_seconds=timing.frames / FPS)
                                      for scene, timing in zip(script.scenes, self.scenes, strict=True)])


def _delivery_text(text: str) -> str:
    # Pass intentional pause punctuation to Edge without adding any tempo processing.
    text = text.replace("…", "...").replace(" — ", ", ")
    return re.sub(r"\s*\.{3,}\s*", "... ", " ".join(text.split())).strip()


async def synthesize_edge(text: str, voice: str, *, rate: str = NATURAL_RATE,
                          pitch: str = NATURAL_PITCH) -> tuple[bytes, list[tuple[str, int, int]]]:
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
            stream = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch,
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


def _documentary_cuts(matched: list[list[WordTiming]], seconds: float) -> tuple[list[WordTiming], list[SceneTiming]]:
    """Keep visual cuts within 6–8 seconds and preserve the continuous recording."""
    words = [word for scene in matched for word in scene]
    total = scene_frames(seconds)
    voiced = np.zeros(total + 1, dtype=bool)
    for word in words:
        voiced[math.floor(word.start * FPS) + 1:math.ceil(word.end * FPS)] = True
    cuts = [0]
    for index, scene in enumerate(matched[:-1], 1):
        remaining = len(matched) - index
        start = max(cuts[-1] + 6 * FPS, total - remaining * 8 * FPS)
        end = min(cuts[-1] + 8 * FPS, total - remaining * 6 * FPS)
        target = math.ceil((scene[-1].end + BREATH_SECONDS) * FPS)
        target = min(target, math.floor(matched[index][0].start * FPS))
        available = np.flatnonzero(~voiced[start:end + 1]) + start
        cuts.append(int(min(available, key=lambda frame: abs(frame - target))) if len(available)
                    else min(end, max(start, target)))
    cuts.append(total)
    words = [replace(word, scene_index=bisect_right(cuts, word.start * FPS + 1e-7) - 1) for word in words]
    spoken_ends = dict.fromkeys(range(len(matched)), 0)
    for word in words:
        spoken_ends[word.scene_index] = max(spoken_ends[word.scene_index], math.ceil(word.end * SAMPLE_RATE))
    samples_per_frame = SAMPLE_RATE // FPS
    timings = []
    for index, (start, end) in enumerate(zip(cuts, cuts[1:])):
        frames = end - start
        spoken = min(end * samples_per_frame, max(start * samples_per_frame, spoken_ends[index]))
        timings.append(SceneTiming(start, frames, spoken - start * samples_per_frame, end * samples_per_frame - spoken))
    return words, timings


def _live_narration(script: VideoScript, mp3_path: Path, voice: str) -> Narration:
    lines = [_delivery_text(scene.narration) for scene in script.scenes]
    delivery = "... ".join([*(line.rstrip(".") for line in lines[:-1]), lines[-1]])
    short = script.scenes[0].visual_type == "consumer_price"
    documentary = bool(script.chapters)
    target = len(lines) * DOCUMENTARY_CUT if documentary else TARGET_SECONDS
    minimum = max(DOCUMENTARY_MIN_SECONDS, 6 * len(lines))
    percent = 8 if short else 0
    attempts = set()
    while percent not in attempts:
        attempts.add(percent)
        rate = f"{percent:+d}%"
        audio, boundaries = asyncio.run(synthesize_edge(delivery, voice, rate=rate))
        matched = _align_scenes(lines, boundaries)
        seconds = math.ceil((matched[-1][-1].end + BREATH_SECONDS) * FPS - 1e-9) / FPS
        if documentary:
            if minimum <= seconds <= min(target + 12, 8 * len(lines)):
                break
        elif not short or 21.0 <= seconds <= 23.5 or (
                len(attempts) >= 3 and MIN_SECONDS < seconds < MAX_SECONDS):
            break
        percent = min(32, max(-35 if documentary else -20, round((100 + percent) * seconds / target - 100)))
        if len(attempts) >= 5:
            break
    if short and not MIN_SECONDS < seconds < MAX_SECONDS:
        raise RuntimeError(f"Narration ran {seconds:.2f}s outside the 20–24s window at {rate}")
    if documentary:
        if not minimum <= seconds <= 8 * len(lines):
            raise RuntimeError(f"Documentary narration ran {seconds:.2f}s outside the target runtime at {rate}")
        words, scene_timings = _documentary_cuts(matched, seconds)
        mp3_path.write_bytes(audio)
        return Narration(voice, words, scene_timings, rate)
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
    return Narration(voice, words, scene_timings, rate)


async def _short_recordings(script: VideoScript, voice: str, pitches: tuple[str, ...]):
    return await asyncio.gather(*(synthesize_edge(scene.narration, voice, rate=SHORT_RATE, pitch=pitch)
                                  for scene, pitch in zip(script.scenes, pitches, strict=True)))


def _kokoro_recordings(script: VideoScript, directory: Path):
    from kokoro import KModel, KPipeline
    from misaki.espeak import EspeakFallback
    from spacy.util import is_package

    if not is_package("en_core_web_sm"):
        raise RuntimeError("Kokoro requires the locally installed English spaCy model")
    # Misaki otherwise tries to fetch its neural pronunciation fallback on startup.
    EspeakFallback(british=False)

    model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(directory / "config.json"),
                   model=str(directory / "kokoro-v1_0.pth")).eval()
    pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", model=model, device="cpu")
    voice = str(directory / "voices" / "am_michael.pt")
    recordings = []
    for scene in script.scenes:
        boundaries, chunks = [], []
        offset = 0.0
        for part in pipeline(scene.narration, voice=voice, speed=1.12):
            audio = part.audio.numpy()
            for token in part.tokens or []:
                if token.start_ts is not None and token.end_ts is not None:
                    boundaries.append((token.text, round((offset + token.start_ts) * TICKS_PER_SECOND),
                                       round((token.end_ts - token.start_ts) * TICKS_PER_SECOND)))
            chunks.append(audio)
            offset += len(audio) / 24_000
        pcm = np.int16(np.clip(np.concatenate(chunks), -1, 1) * 32767)
        wav = io.BytesIO()
        with wave.open(wav, "wb") as output:
            output.setparams((1, 2, 24_000, 0, "NONE", "not compressed"))
            output.writeframes(pcm.tobytes())
        _align_scenes([scene.narration], boundaries)
        recordings.append((wav.getvalue(), boundaries))
    return recordings


def _decode_pcm(audio: bytes) -> np.ndarray:
    data = subprocess.run([ffmpeg_path(), "-v", "error", "-i", "pipe:0",
                           "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "s16le", "pipe:1"],
                          input=audio, stdout=subprocess.PIPE, check=True).stdout
    return np.frombuffer(data, dtype="<i2")


def _active_windows(pcm: np.ndarray, window: int) -> np.ndarray:
    # Use a 5 ms peak window so the gate leaves short consonants intact.
    padded = np.pad(pcm.astype(np.int32), (0, -len(pcm) % window))
    return np.flatnonzero(np.max(np.abs(padded.reshape(-1, window)), axis=1)
                          > 32768 * 10 ** (SHORT_SILENCE_DB / 20))


def _active_audio(pcm: np.ndarray) -> tuple[int, int]:
    window = SAMPLE_RATE // 200
    active = _active_windows(pcm, window)
    if not len(active):
        raise RuntimeError("Edge TTS returned a silent Short beat")
    return int(active[0]) * window, min(len(pcm), (int(active[-1]) + 1) * window)


def _shorten_pauses(pcm: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int]]]:
    window = SAMPLE_RATE // 200
    active = _active_windows(pcm, window)
    gaps = np.flatnonzero(np.diff(active) > 17)
    removed = [((int(active[index]) + 5) * window, (int(active[index + 1]) - 4) * window)
               for index in gaps]
    if not removed:
        return pcm, removed
    starts = [0, *(end for _, end in removed)]
    ends = [*(start for start, _ in removed), len(pcm)]
    return np.concatenate([pcm[start:end] for start, end in zip(starts, ends, strict=True)]), removed


def _fit_short_audio(pcm: np.ndarray, samples: int) -> np.ndarray:
    tempo = len(pcm) / samples
    passes = max(1, math.ceil(abs(math.log2(tempo))))
    filters = ",".join([f"atempo={tempo ** (1 / passes):.8f}"] * passes)
    result = subprocess.run(
        [ffmpeg_path(), "-v", "error", "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1",
         "-i", "pipe:0", "-af", filters, "-f", "s16le", "pipe:1"],
        input=pcm.tobytes(), stdout=subprocess.PIPE, check=True)
    fitted = np.frombuffer(result.stdout, dtype="<i2")
    start, end = _active_audio(fitted)
    fitted = fitted[start:end]
    if abs(len(fitted) - samples) > SAMPLE_RATE // 10:
        raise RuntimeError("The Short beat tempo fit drifted by more than 100 ms")
    # atempo works in windows. Correct its small remainder without dropping the end of a word.
    fitted = np.interp(np.linspace(0, len(fitted) - 1, samples),
                       np.arange(len(fitted)), fitted).astype("<i2")
    fade = np.linspace(0, 1, SAMPLE_RATE // 400)
    fitted[:len(fade)] = fitted[:len(fade)] * fade
    fitted[-len(fade):] = fitted[-len(fade):] * fade[::-1]
    return fitted


def _encode_mp3(wav: Path, mp3: Path) -> None:
    subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-i", str(wav),
                    "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3)], check=True)


def _live_short_narration(script: VideoScript, mp3_path: Path, voice: str) -> Narration:
    pitches = tuple("+5Hz" if script.is_micro_story and ("?" in scene.narration or index == 3) else NATURAL_PITCH
                    for index, scene in enumerate(script.scenes))
    recordings = None
    if script.is_micro_story and voice == MICRO_VOICE:
        directory = Path(os.getenv("KOKORO_MODEL_DIR") or Path(__file__).resolve().parents[1] / "assets" / "kokoro")
        if all((directory / file).is_file() for file in ("config.json", "kokoro-v1_0.pth", "voices/am_michael.pt")):
            try:
                recordings = _kokoro_recordings(script, directory)
                voice = "Kokoro-82M/am_michael"
                pitches = ()
            except (ImportError, OSError, RuntimeError, ValueError, AttributeError, AssertionError) as exc:
                print(f"  Kokoro unavailable ({type(exc).__name__}); using {voice}", flush=True)
    if recordings is None:
        recordings = asyncio.run(_short_recordings(script, voice, pitches))
    words, timings = [], []
    cursor = 0
    wav_path = mp3_path.with_suffix(".source.wav")
    try:
        with wave.open(str(wav_path), "wb") as output:
            output.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for index, (scene, (audio, boundaries)) in enumerate(zip(script.scenes, recordings, strict=True)):
                matched, = _align_scenes([scene.narration], boundaries)
                pcm = _decode_pcm(audio)
                start, end = _active_audio(pcm)
                trimmed, removed = _shorten_pauses(pcm[start:end])
                frames = scene_frames(scene.duration_seconds)
                samples = frames * (SAMPLE_RATE // FPS)
                fitted = _fit_short_audio(trimmed, samples)
                output.writeframes(fitted.tobytes())
                _, speech_end = _active_audio(fitted)
                timings.append(SceneTiming(cursor, frames, speech_end, samples - speech_end))
                def offset(seconds: float) -> float:
                    sample = min(end - start, max(0, seconds * SAMPLE_RATE - start))
                    skipped = sum(max(0, min(sample, tail) - head) for head, tail in removed)
                    return cursor / FPS + (sample - skipped) / len(trimmed) * scene.duration_seconds

                words.extend(replace(word, start=offset(word.start), end=offset(word.end), scene_index=index)
                             for word in matched)
                cursor += frames
        _encode_mp3(wav_path, mp3_path)
    finally:
        wav_path.unlink(missing_ok=True)
    return Narration(voice, words, timings, SHORT_RATE, pitches if script.is_micro_story else ())


def _continuous_short_narration(script: VideoScript, mp3_path: Path, voice: str) -> Narration:
    lines = [scene.narration for scene in script.scenes]
    text = " ".join(line if line.endswith((".", "!", "?")) or index == len(lines) - 1 else line + "."
                    for index, line in enumerate(lines))
    frame_count = script.storyboard_frames[-1]
    step = SAMPLE_RATE // FPS
    lead = 3 * step
    tail = 12 * step
    samples = frame_count * step - lead - tail
    rate = NATURAL_RATE
    audio, boundaries = asyncio.run(synthesize_edge(text, voice, rate=rate))
    pcm = _decode_pcm(audio)
    start, end = _active_audio(pcm)
    tempo = (end - start) / samples
    if not .90 <= tempo <= 1.12:
        rate = f"{max(-25, min(25, round((tempo - 1) * 100))):+d}%"
        audio, boundaries = asyncio.run(synthesize_edge(text, voice, rate=rate))
        pcm = _decode_pcm(audio)
        start, end = _active_audio(pcm)

    def offset(seconds: float) -> float:
        return (lead + np.clip(seconds * SAMPLE_RATE - start, 0, end - start)
                * samples / (end - start)) / SAMPLE_RATE

    matched = [[replace(word, start=offset(word.start), end=offset(word.end)) for word in scene]
               for scene in _align_scenes(lines, boundaries)]
    cuts = [0, *(round((left[-1].end + right[0].start) * FPS / 2)
                 for left, right in zip(matched, matched[1:])), frame_count]
    words, timings = [], []
    for i, scene in enumerate(matched):
        first, last = cuts[i:i+2]
        words.extend(replace(word, start=max(first / FPS, word.start), end=min(last / FPS, word.end))
                     for word in scene)
        spoken = min(last * step, round(scene[-1].end * SAMPLE_RATE)) - first * step
        timings.append(SceneTiming(first, last - first, spoken, (last - first) * step - spoken))

    wav_path = mp3_path.with_suffix(".source.wav")
    try:
        fitted = _fit_short_audio(pcm[start:end], samples)
        with wave.open(str(wav_path), "wb") as output:
            output.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            output.writeframes(np.pad(fitted, (lead, tail)).tobytes())
        _encode_mp3(wav_path, mp3_path)
    finally:
        wav_path.unlink(missing_ok=True)
    return Narration(voice, words, timings, rate)


def _mock_timings(script: VideoScript) -> list[WordTiming]:
    timings: list[WordTiming] = []
    scene_start = 0.0
    for index, scene in enumerate(script.scenes):
        words = ([word.strip(".,!?") for word in scene.narration.split()] if script.is_retention_short
                 else re.findall(r"\b[\w$.-]+\b", scene.narration))
        duration = scene_frames(scene.duration_seconds) / FPS
        if script.is_retention_short:
            slot, spoken_fraction = duration / len(words), .98
        else:
            slot, spoken_fraction = (duration - BREATH_SECONDS) / (len(words) - .22), .78
        for i, word in enumerate(words):
            start = scene_start + i * slot
            timings.append(WordTiming(word, round(start, 4), round(start + slot * spoken_fraction, 4), index))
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
        try:
            _encode_mp3(wav_path, mp3_path)
        finally:
            wav_path.unlink(missing_ok=True)
        cursor = 0
        scenes = []
        last_spoken = {word.scene_index: word.end for word in timings}
        for scene in script.scenes:
            frames = scene_frames(scene.duration_seconds)
            breath = (round(((cursor + frames) / FPS - last_spoken[len(scenes)]) * SAMPLE_RATE)
                      if script.is_retention_short else round(BREATH_SECONDS * SAMPLE_RATE))
            scenes.append(SceneTiming(cursor, frames, frames * (SAMPLE_RATE // FPS) - breath, breath))
            cursor += frames
        result = Narration("procedural-mock", timings, scenes)
    elif script.is_micro_story:
        result = _live_short_narration(script, mp3_path, voice)
    elif script.storyboard:
        result = _continuous_short_narration(script, mp3_path, voice)
    elif script.is_retention_short:
        result = _live_short_narration(script, mp3_path, voice)
    else:
        result = _live_narration(script, mp3_path, voice)
    tail = result.scenes[-1]
    hold = scene_frames(minimum_seconds) - (tail.start_frame + tail.frames)
    if hold > 0 and not script.is_retention_short:
        # Let the final graphic continue ticking while the bed plays out under it.
        tail = replace(tail, frames=tail.frames + hold,
                       breath_samples=tail.breath_samples + hold * (SAMPLE_RATE // FPS))
        result = replace(result, scenes=[*result.scenes[:-1], tail])
    payload = {"voice": result.voice, "rate": None if mock else result.rate,
               "pitch": None if mock else NATURAL_PITCH,
               "sample_rate": SAMPLE_RATE, "fps": FPS,
               "scenes": [{"id": f"scene_{i:02d}", **asdict(timing)} for i, timing in enumerate(result.scenes)],
               "words": [asdict(x) for x in result.words]}
    if script.is_micro_story and not mock:
        payload["delivery"] = "four-beat"
        payload["pitch"] = None
        if result.beat_pitches:
            payload["beat_pitches"] = result.beat_pitches
    elif script.storyboard and not mock:
        payload["delivery"] = "continuous"
    timestamps_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return result
