"""FFmpeg assembly, ASS karaoke captions, and procedural transition SFX."""
from __future__ import annotations

import json
import math
import re
import subprocess
import wave
from collections.abc import Callable
from dataclasses import replace
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .runtime import FPS, atomic_mp4, chapter_timestamp, ffmetadata_text, ffmpeg_path, probe_media, scene_frames
from .scriptwriter import SHORT_CUTS, SHORT_HOOK_SECONDS, VideoScript
from .story_edits import REVEALS, editorial_lead, reveal_frame
from .typography import fit_text_to_box
from .voiceover import WordTiming, numeric_word, story_reveal_frames

FINAL_LOUDNESS = "loudnorm=I=-14:TP=-1.5:LRA=7"
BED_LOUDNESS = "loudnorm=I=-28:TP=-9:LRA=7"
STORY_BED_LOUDNESS = "loudnorm=I=-24:TP=-9:LRA=7"
# Use the high-precision SWR engine included in the bundled Windows FFmpeg.
RESAMPLE_48K = "aresample=48000:resampler=swr:filter_size=64:tsf=dblp:async=1"


def _ass_time(seconds: float) -> str:
    centis = max(0, round(seconds * 100))
    hours, centis = divmod(centis, 360_000)
    minutes, centis = divmod(centis, 6_000)
    whole, centis = divmod(centis, 100)
    return f"{hours}:{minutes:02d}:{whole:02d}.{centis:02d}"


def _caption_tokens(words: list[WordTiming], phrases: bool):
    for word in words:
        display = word.text if phrases else word.text.upper()
        tokens = display.translate(str.maketrans("\\{}", "＼｛｝")).split()
        for index, token in enumerate(tokens):
            span = (word.end - word.start) / len(tokens)
            yield replace(word, text=token, start=word.start + span * index,
                          end=word.start + span * (index + 1))


def _caption_chunks(words: list[WordTiming], width: int, phrases: bool = False, *, price_short: bool = False):
    if price_short:
        tokens = list(_caption_tokens(words, False))
        offset = 0
        while offset < len(tokens):
            remaining = len(tokens) - offset
            count = 2 if remaining == 4 else min(3, remaining)
            yield tokens[offset:offset + count]
            offset += count
        return
    chunk = []
    limit = 6 if phrases else 3
    for word in words:
        display = word.text if phrases else word.text.upper()
        tokens = display.translate(str.maketrans("\\{}", "＼｛｝")).split()
        for offset in range(0, len(tokens), limit):
            end = min(offset + limit, len(tokens))
            segment = replace(word, text=" ".join(tokens[offset:end]),
                              start=word.start + (word.end - word.start) * offset / len(tokens),
                              end=word.start + (word.end - word.start) * end / len(tokens))
            proposed = " ".join(item.text for item in [*chunk, segment])
            if chunk and (len(proposed.split()) > limit
                          or fit_text_to_box(proposed, width, 146 if phrases else 96,
                                             76, 2 if phrases else 1).size < 64
                          or phrases and (segment.start - chunk[-1].end > .28
                                          or chunk[-1].text.endswith((".", "?", "!", ",")))):
                yield chunk
                chunk = []
            chunk.append(segment)
    if chunk:
        yield chunk


def _round_pill(width: int, height: int) -> str:
    radius = min(height // 2, width // 2)
    c = round(radius * .55)
    w, h, r = width, height, radius
    return (f"m {r} 0 l {w-r} 0 b {w-r+c} 0 {w} {r-c} {w} {r} "
            f"l {w} {h-r} b {w} {h-r+c} {w-r+c} {h} {w-r} {h} "
            f"l {r} {h} b {r-c} {h} 0 {h-r+c} 0 {h-r} "
            f"l 0 {r} b 0 {r-c} {r-c} 0 {r} 0")


def _story_caption_chunks(words: list[WordTiming], line: str, width: int):
    tokens = list(_caption_tokens(words, True))
    stops = {}
    previous = 0
    for mark in re.finditer(r"(?<!\d)[.!?,]|[.,](?!\d)", line):
        position = sum(char.isalnum() for char in line[:mark.start()])
        stops[position] = mark.group()
    for index, token in enumerate(tokens):
        previous += sum(char.isalnum() for char in token.text)
        if previous in stops and not token.text.endswith((".", "!", "?", ",")):
            tokens[index] = replace(token, text=token.text + stops[previous])
    aliases = (
        (("seven", "hundred", "ninety", "nine"), "799"),
        (("f", "eighties"), "F80s"), (("f", "eighty"), "F80"),
        (("twenty", "twenty-five"), "2025"),
    )
    for phrase, display in aliases:
        for index in range(len(tokens) - len(phrase), -1, -1):
            segment = tokens[index:index+len(phrase)]
            if tuple(word.text.casefold().rstrip(".!?,") for word in segment) == phrase:
                suffix = segment[-1].text[-1] if segment[-1].text.endswith((".", "!", "?", ",")) else ""
                tokens[index:index+len(phrase)] = [replace(segment[0], text=display + suffix, end=segment[-1].end)]
    phrases = []
    group = []
    for token in tokens:
        if group and token.start - group[-1].end > .28:
            phrases.append(group)
            group = []
        group.append(token)
        if token.text.endswith((".", "!", "?", ",")):
            phrases.append(group)
            group = []
    if group:
        phrases.append(group)
    weak_endings = {"a", "an", "and", "at", "by", "for", "in", "of", "per", "that", "the", "to", "with"}
    for phrase in phrases:
        while phrase:
            limit = min(5, len(phrase))
            options = [n for n in range(1, limit + 1)
                       if fit_text_to_box(" ".join(t.text for t in phrase[:n]), width, 132, 70, 2).size >= 64]
            if limit == len(phrase) and limit in options:
                yield phrase
                break
            count = max(options or [1], key=lambda n: (
                n >= 2 and len(phrase) - n != 1,
                phrase[n-1].text.casefold() not in weak_endings,
                n,
            ))
            yield phrase[:count]
            phrase = phrase[count:]


def write_karaoke_ass(words: list[WordTiming], path: Path, mode: str, *, phrases: bool = False,
                      price_short: bool = False, animated: bool = False,
                      storyboard_lines: list[str] | None = None,
                      power_words: frozenset[str] | None = None) -> None:
    width, height = ((1080, 1920) if mode == "shorts" else (1920, 1080))
    left, right = round(width * .06), round(width * (.85 if mode == "shorts" else .94))
    center_x, center_y = (left + right) // 2, round(height * (.74 if mode == "shorts" else .68))
    if storyboard_lines is not None and power_words is None:
        center_y = 1358
    text_width = min(740, right - left - 92)
    wrap = phrases or price_short
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,76,&H00FFFFFF,&H0000D7FF,&H00101420,&HA0000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for index, scene_words in groupby(words, key=lambda word: word.scene_index):
        scene_tokens = list(scene_words)
        chunks = (list(_story_caption_chunks(scene_tokens, storyboard_lines[index], text_width))
                  if storyboard_lines is not None else
                  list(_caption_chunks(scene_tokens, text_width, phrases, price_short=price_short)))
        for group_index, group in enumerate(chunks):
            plain = " ".join(word.text for word in group)
            layout = (fit_text_to_box(plain, text_width, 132, 70, 2) if storyboard_lines is not None else
                      fit_text_to_box(plain, text_width, 146 if wrap else 96, 76, 2 if wrap else 1))
            pill_w, pill_h = layout.width + 76, max(94, layout.height + 40)
            pill = (fr"{{\an7\pos({center_x-pill_w//2},{center_y-pill_h//2})\bord0\shad0"
                    fr"\1c&H18100D&\1a&H19&\p1}}{_round_pill(pill_w, pill_h)}")
            group_end = group[-1].end
            if group_index + 1 < len(chunks):
                group_end = min(group_end, chunks[group_index + 1][0].start)
            if storyboard_lines is None and _ass_time(group_end) > _ass_time(group[0].start):
                events.append(f"Dialogue: 0,{_ass_time(group[0].start)},{_ass_time(group_end)},Caption,,0,0,0,,{pill}")
            if phrases:
                if _ass_time(group_end) <= _ass_time(group[0].start):
                    continue
                lines = []
                for words_in_line in layout.lines:
                    tokens = [r"{\c&H00D7FF&}"+token+r"{\c&HFFFFFF&}" if numeric_word(token)
                              or token.casefold().strip(".,?!") in {"estimate","leftover","profit","marketing"}
                              else token for token in words_in_line.split()]
                    lines.append(" ".join(tokens))
                line = fr"{{\an5\pos({center_x},{center_y})\fs{layout.size}}}" + r"\N".join(lines)
                events.append(f"Dialogue: 1,{_ass_time(group[0].start)},{_ass_time(group_end)},Caption,,0,0,0,,{line}")
                continue
            for i, word in enumerate(group):
                accent = "00D7FF"
                if power_words is not None and (numeric_word(word.text)
                                               or word.text.casefold().strip(".,?!") in power_words):
                    accent = "00D7FF" if numeric_word(word.text) else "FFFF55"
                tokens = [fr"{{\c&H{accent}&}}" + part.text + r"{\c&HFFFFFF&}" if i == j else part.text
                          for j, part in enumerate(group)]
                end = min(group_end, group[i + 1].start) if i + 1 < len(group) else group_end
                if _ass_time(end) > _ass_time(word.start):
                    lines, offset = [], 0
                    for row in layout.lines:
                        count = len(row.split())
                        lines.append(" ".join(tokens[offset:offset + count]))
                        offset += count
                    if storyboard_lines is not None:
                        animation = r"\bord4\shad1"
                    else:
                        animation = r"\bord4\shad2\fscx98\fscy98\t(0,85,\fscx100\fscy100)" if animated else ""
                    line = fr"{{\an5\pos({center_x},{center_y})\fs{layout.size}{animation}}}" + r"\N".join(lines)
                    events.append(f"Dialogue: 1,{_ass_time(word.start)},{_ass_time(end)},Caption,,0,0,0,,{line}")
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")


def _ui_sound(kind: str, rng: np.random.Generator, rate: int) -> np.ndarray:
    if kind == "riser":
        t = np.arange(round(1.8 * rate), dtype=np.float32) / rate
        sweep = np.sin(2 * math.pi * (78 * t + 110 * t**2))
        fade = np.minimum(t / .06, 1) * np.clip((1.8 - t) / .1, 0, 1)
        return (sweep + .24 * rng.standard_normal(len(t))) * (t / 1.8) ** 2 * fade
    if kind == "ding":
        t = np.arange(round(.22 * rate), dtype=np.float32) / rate
        return (np.sin(2 * math.pi * 880 * t) + .28 * np.sin(2 * math.pi * 1320 * t)) * np.exp(-20 * t)
    if kind == "hook":
        t = np.arange(round(.05 * rate), dtype=np.float32) / rate
        envelope = np.minimum(t / .004, 1) * np.clip((.05 - t) / .033, 0, 1) ** 2
        return (np.sin(2 * math.pi * (95 - 480 * t) * t)
                + .20 * np.sin(2 * math.pi * 540 * t) * np.exp(-100 * t)) * envelope
    count = round((.34 if kind == "whoosh" else .15) * rate)
    t = np.arange(count, dtype=np.float32) / rate
    if kind == "pop":
        return np.sin(2 * math.pi * (240 + 900 * t) * t) * np.exp(-24 * t)
    envelope = np.sin(np.linspace(0, math.pi, count, dtype=np.float32)) ** 2
    return np.convolve(rng.standard_normal(count).astype(np.float32) * envelope,
                       np.ones(12, dtype=np.float32) / 12, mode="same")


def synthesize_sfx(script: VideoScript, path: Path, words: list[WordTiming] | None = None) -> None:
    rate = 48_000
    frames = sum(scene_frames(scene.duration_seconds) for scene in script.scenes)
    audio = np.zeros(frames * (rate // FPS), dtype=np.float32)
    rng = np.random.default_rng(8241)
    def layer(signal, start, gain):
        end = min(start + len(signal), len(audio))
        if end > start:
            audio[start:end] += gain * signal[:end-start]

    if script.is_micro_story:
        cuts = script.storyboard_frames[:-1]
        events = {frame: ("pop", "whoosh", "ding")[index % 3] for index, frame in enumerate(cuts)}
        events.update((frame, "ding") for beat in story_reveal_frames(script, words) for frame, _ in beat)
        riser = _ui_sound("riser", rng, rate)
        layer(riser / np.max(np.abs(riser)), 0, 10 ** (-16 / 20))
        for frame, kind in sorted(events.items()):
            signal = _ui_sound(kind, rng, rate)
            layer(signal / np.max(np.abs(signal)), frame * (rate // FPS), 10 ** (-16 / 20))
    elif script.storyboard:
        shots = script.storyboard_frames[:-1]
        reveals = story_reveal_frames(script, words)
        if script.uses_latte_edit or script.uses_comparison_edit:
            shots = shots[:1]
            reveals = reveals[1:]
        amounts = [frame for beat in reveals for frame, _ in beat]
        for frame in sorted(set(shots) | set(amounts)):
            pop = _ui_sound("pop", rng, rate)
            if frame == 0 and script.storyboard_frames[1] == scene_frames(SHORT_HOOK_SECONDS):
                signal = _ui_sound("hook", rng, rate)
            elif frame in shots:
                whoosh = _ui_sound("whoosh", rng, rate)
                whoosh[:len(pop)] += .58 * pop
                signal = whoosh
            else:
                signal = pop
            layer(signal / np.max(np.abs(signal)), frame * (rate // FPS), 10 ** (-16 / 20))
    else:
        _legacy_sfx(script, words, rng, rate, layer)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(np.int16(np.clip(audio, -1, 1) * 32767).tobytes())


def _legacy_sfx(script: VideoScript, words: list[WordTiming] | None, rng: np.random.Generator, rate: int, layer) -> None:
    cursor = 0
    timeline = {}
    lead = editorial_lead(script.topic)
    for word in words or []:
        if numeric_word(word.text):
            timeline.setdefault(word.scene_index, []).append(round(word.start * rate))
    for index, scene in enumerate(script.scenes):
        start = cursor * (rate // FPS)
        cursor += scene_frames(scene.duration_seconds)
        if script.is_price_short:
            for cut in SHORT_CUTS[index]:
                cut_start = start + round(cut.seconds * rate)
                if cut_start:
                    whoosh = _ui_sound("whoosh", rng, rate)
                    layer(whoosh / np.max(np.abs(whoosh)), cut_start, 10 ** (-18 / 20))
                if cut.pop:
                    pop = _ui_sound("pop", rng, rate)
                    layer(pop / np.max(np.abs(pop)), cut_start, 10 ** (-18 / 20))
            continue
        if lead and index != REVEALS[lead][0]:
            continue
        if not lead and scene.visual_type in {"live_counter", "wealth_race", "bar_race"}:
            t = np.arange(1056) / rate
            tick = np.sin(2*np.pi*2340*t) * (1-np.exp(-1100*t)) * np.exp(-178*t)
            for onset in range(start+1800, cursor*(rate//FPS)-400, 8640):
                layer(tick,onset,.043)
        if lead or scene.visual_type == "scale_shock" or (scene.visual_type == "finale" and index):
            onset = next(iter(timeline.get(index, ())), start+round(.16*rate))
            if lead:
                onset = reveal_frame(words or [], start//(rate//FPS), scene.duration_seconds, lead)*(rate//FPS)
            t = np.arange(14400)/rate
            sub = np.sin(2*np.pi*(62*t-29*t*t))*np.exp(-12*t)*(1-np.exp(-150*t))
            thud = np.sin(2*np.pi*(154*t-145*t*t))*np.exp(-47*t)*(1-np.exp(-300*t))
            layer(.72*sub+.28*thud,onset,.23)
        if lead:
            continue
        if scene.sfx == "none":
            continue
        layer(_ui_sound(scene.sfx, rng, rate), start, .12)
def _loudness_stats(inputs: list[Path], graph: str) -> dict:
    cmd = [ffmpeg_path(), "-hide_banner", "-nostats"]
    for source in inputs:
        cmd.extend(("-i", str(source.resolve())))
    measure = subprocess.run([*cmd, "-filter_complex", graph, "-map", "[a]", "-f", "null", "-"],
                             check=True, capture_output=True, text=True)
    return json.loads(measure.stderr[measure.stderr.rfind("{"):measure.stderr.rfind("}") + 1])


def measure_loudness(path: Path, target: str = FINAL_LOUDNESS) -> tuple[float, float]:
    stats = _loudness_stats([path], f"[0:a]{target}:print_format=json[a]")
    return float(stats["input_i"]), float(stats["input_tp"])


def _second_pass(target: str, stats: dict) -> str:
    return (f"{target}:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
            f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
            f":offset={stats['target_offset']}:linear=true")


def _level_stem(source: Path, output: Path, target: str, prefilter: str = "") -> None:
    prefilter += "aformat=channel_layouts=stereo,"
    stats = _loudness_stats([source], f"[0:a]{prefilter}{target}:print_format=json[a]")
    subprocess.run([ffmpeg_path(), "-y", "-v", "error", "-i", str(source),
                    "-af", f"{prefilter}{_second_pass(target, stats)},{RESAMPLE_48K}",
                    "-c:a", "pcm_s24le", str(output)], check=True)


def synthesize_ambient(duration: float, path: Path, *, story: bool = False) -> None:
    """Produce a continuous synth bed as a measured stereo stem."""
    rate = 48_000
    t = np.arange(round(duration * rate), dtype=np.float32) / rate
    pulse = .70 + .30 * (.5 + .5 * np.sin(2 * np.pi * .72 * t)) ** 2
    tone = (np.sin(2 * np.pi * 73.42 * t) + .40 * np.sin(2 * np.pi * 110 * t + .3)
            + .28 * np.sin(2 * np.pi * 146.83 * t + .8) + .10 * np.sin(2 * np.pi * 220 * t))
    if story:
        beat = (t * 1.8) % 1
        pulse = .53 + .47 * np.exp(-6 * beat) * (1 - np.exp(-70 * beat))
        tone += .24 * np.sin(2 * np.pi * 42 * t) * np.exp(-8 * beat) * (1 - np.exp(-55 * beat))
    fade = np.minimum(1, np.minimum(t / .12, (duration - t) / .35))
    pcm = np.int16(np.clip(.1 * pulse * tone * fade, -1, 1) * 32767)
    with TemporaryDirectory(prefix="ambient-", dir=path.parent) as tmp:
        raw = Path(tmp) / "source.wav"
        with wave.open(str(raw), "wb") as sample:
            sample.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            sample.writeframes(pcm.tobytes())
        _level_stem(raw, path, STORY_BED_LOUDNESS if story else BED_LOUDNESS, "lowpass=f=210,")


def _master_audio(narration: Path, sfx: Path, bed: Path, duration: float, path: Path, *,
                  sfx_gain: float = .35) -> dict:
    voice_filter = (f"{RESAMPLE_48K},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"atrim=end_sample={round(duration * 48_000)}")
    voice_stats = _loudness_stats([narration], f"[0:a]{voice_filter},{FINAL_LOUDNESS}:print_format=json[a]")
    voice_lufs = float(voice_stats["input_i"])
    if not math.isfinite(voice_lufs):
        raise RuntimeError("Narration is too quiet to master")
    # Set the voice-to-bed balance with a constant gain, leaving dynamics to the final master.
    mix = (f"[0:a]{voice_filter},volume={-14 - voice_lufs:.2f}dB,apad,asplit[voice][key];"
           "[2:a][key]sidechaincompress=threshold=0.055:ratio=3.2:attack=14:release=280[bed];"
           f"[1:a]volume={sfx_gain}[fx];[voice][fx][bed]amix=inputs=3:duration=first:normalize=0,"
           f"atrim=end_sample={round(duration * 48_000)}")
    inputs = [narration, sfx, bed]
    stats = _loudness_stats(inputs, f"{mix},{FINAL_LOUDNESS}:print_format=json[a]")
    # Measure the encoded AAC because codec reconstruction can raise the true peak.
    input_options = [part for source in inputs for part in ("-i", str(source.resolve()))]
    loudness_target, peak_limit = -14.0, -1.65
    for _ in range(5):
        target = f"loudnorm=I={loudness_target:.2f}:TP={peak_limit:.2f}:LRA=7"
        graph = f"{mix},{_second_pass(target, stats)},{RESAMPLE_48K}[a]"
        subprocess.run([ffmpeg_path(), "-y", "-v", "error", *input_options, "-filter_complex", graph,
                        "-map", "[a]", "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "192k",
                        str(path)], check=True)
        lufs, peak = measure_loudness(path)
        if abs(lufs + 14) <= .5 and peak <= -1.5:
            return stats
        if abs(lufs + 14) > .5:
            loudness_target = min(-12.0, max(-16.0, loudness_target - 14 - lufs))
        if peak > -1.5:
            peak_limit -= peak + 1.6
    raise RuntimeError(f"AAC master outside loudness targets: {lufs} LUFS, {peak} dBTP")


def assemble(script: VideoScript, clips: list[Path], narration: Path, words: list[WordTiming],
             output: Path, mode: str = "shorts", *,
             verify_output: Callable[[Path], None] | None = None,
             keep_intermediates: bool = False) -> Path:
    work = output.parent
    work.mkdir(parents=True, exist_ok=True)
    concat_list, joined = work / "clips.txt", work / "visuals_joined.mp4"
    captions, sfx = work / "captions.ass", work / "procedural_sfx.wav"
    lines = []
    segments = script.storyboard if script.is_micro_story else script.scenes
    for clip, scene in zip(clips, segments, strict=True):
        escaped = clip.resolve().as_posix().replace("'", "'\\''")
        lines.extend([f"file '{escaped}'", f"duration {scene_frames(scene.duration_seconds) / FPS:.6f}"])
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    power_words = None
    if script.is_micro_story:
        power_words = frozenset(token for scene in script.scenes for value in (
            scene.chart_data["title"], *(callout["cue"] for callout in scene.chart_data["callouts"]))
                                for token in re.findall(r"[^\W_]+", value.casefold()) if len(token) >= 4)
    write_karaoke_ass(words, captions, mode, phrases=not script.is_retention_short and bool(editorial_lead(script.topic)),
                      price_short=script.is_retention_short,
                      storyboard_lines=[scene.narration for scene in script.scenes] if script.storyboard else None,
                      power_words=power_words)
    synthesize_sfx(script, sfx, words)
    with atomic_mp4(joined) as staging:
        subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart",
                        str(staging)], check=True)
    duration = sum(scene_frames(scene.duration_seconds) for scene in script.scenes) / FPS
    bed = work / "ambient_bed.wav"
    synthesize_ambient(duration, bed, story=bool(script.storyboard))
    with TemporaryDirectory(prefix="mix-", dir=work) as tmp:
        master = Path(tmp) / "master.m4a"
        stats = _master_audio(narration, sfx, bed, duration, master, sfx_gain=1 if script.is_retention_short else .35)
        (work / "loudness_input.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
        chapter_input, chapter_map, chapter_lines = [], [], []
        if script.chapters:
            marker = Path(tmp) / "chapters.ffmeta"
            metadata = [";FFMETADATA1"]
            for title, start, end in script.chapter_frames:
                chapter_lines.append(f"{chapter_timestamp(start // FPS)} {title}")
                metadata.extend(("[CHAPTER]", f"TIMEBASE=1/{FPS}", f"START={start}", f"END={end}",
                                 f"title={ffmetadata_text(title)}"))
            marker.write_text("\n".join(metadata) + "\n", encoding="utf-8")
            chapter_input = ["-f", "ffmetadata", "-i", str(marker.resolve())]
            chapter_map = ["-map_chapters", "2"]
        # Stage beside the final output so Windows inherits the run folder's ACL.
        with atomic_mp4(output) as staging:
            command = [ffmpeg_path(), "-y", "-loglevel", "error", "-i", str(joined.resolve()),
                       "-i", str(master.resolve()), *chapter_input, "-vf", "ass=captions.ass",
                       "-map", "0:v", "-map", "1:a", "-t", f"{duration:.6f}",
                       *chapter_map,
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.2",
                       "-preset", "veryfast", "-threads", "8", "-crf", "18", "-r", str(FPS), "-fps_mode", "cfr",
                       "-c:a", "copy",
                       "-movflags", "+faststart", str(staging.resolve())]
            subprocess.run(command, cwd=work, check=True)
            if verify_output is not None:
                verify_output(staging)
            else:
                media = probe_media(staging)
                if ({stream["codec_type"] for stream in media["streams"] if stream["codec_type"] != "data"} != {"audio", "video"}
                        or float(media["format"].get("duration", 0)) <= 0):
                    raise RuntimeError("Final MP4 failed video/audio verification")
        if chapter_lines:
            (work / "chapters.txt").write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
    if not keep_intermediates:
        prefix = "shot" if script.is_micro_story else "scene"
        owned_clips = {work / f"{prefix}_{i:02d}.mp4" for i in range(len(segments))}
        temporary_audio = (bed,) if script.is_retention_short or script.scenes[0].visual_type == "consumer_price" else ()
        for path in (*[clip for clip in clips if clip in owned_clips], joined, sfx, concat_list, *temporary_audio):
            path.unlink(missing_ok=True)
    return output
