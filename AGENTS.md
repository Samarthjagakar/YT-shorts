# AGENTS.md — Automated Faceless YouTube & Shorts Engine

## Project Mission
Build `S:\yt-video-engine`, a 100% local, zero-cost ($0.00 burn) Python automation pipeline that renders broadcast-ready 1080x1920 (60 FPS) YouTube Shorts and 1920x1080 Long-Form MP4 videos featuring programmatic animated data charts, timelines, and word-highlighted captions.

## Core Architecture & File Map
- `main.py`: CLI entrypoint supporting `--mode shorts|long`, `--topic "..."`, `--batch N`, and `--mock`.
- `src/scriptwriter.py`: Calls Cloudflare Workers AI (`@cf/meta/llama-3.1-8b-instruct` via `CF_ACCOUNT_ID` & `CF_API_TOKEN` in `.env`) to output strict JSON scripts (`hook`, `scenes[]` with `narration`, `visual_type`, `chart_data`, `sfx`). Must include deterministic `MOCK_MODE=true` fallback.
- `src/voiceover.py`: Uses `edge-tts` (`en-US-AndrewNeural`) to generate `.mp3` audio and extract exact word-level timestamps (`WordBoundary` events) saved as JSON.
- `src/visuals.py`: Uses `matplotlib`, `Pillow`, and `numpy` at 60 FPS to render dark-mode, high-contrast animated visuals (bar-chart races, line trajectories, KPI comparison cards) synced to exact scene durations, cutting every 2.5–3.5 seconds.
- `src/assembler.py`: Uses FFmpeg subprocesses (preferred over slow MoviePy frame loops) to composite 60 FPS visual clips, burn in karaoke-style word-highlighted captions, mix subtle background audio/SFX, and export H.264 `.mp4` (`yuv420p`, AAC 192kbps).
- `assets/`: Local folder for optional royalty-free background music loops and subtle whoosh/pop SFX (generate synthetic fallback tones via `numpy`/`scipy` if files are missing so the pipeline never crashes).
- `output/`: Generated MP4s, audio, and script JSONs. Reuse one folder per topic for all formats, rerenders, retries, and previews.

## Engineering Rules & Constraints
1. **Zero Paid Dependencies:** Never introduce paid APIs, cloud rendering, or proprietary SDKs.
2. **Windows Compatibility:** Target Windows (`S:\yt-video-engine`). Use `pathlib.Path`, handle FFmpeg paths cleanly, and avoid POSIX-only shell assumptions.
3. **Speed & CPU Efficiency:** Render `matplotlib` frames directly to raw RGB buffers piped into FFmpeg (`-f rawvideo -pix_fmt rgb24`) rather than saving thousands of intermediate PNGs to disk.
4. **Anti-Slop Visual Standards:** Every scene must have smooth motion (eased interpolation), high-contrast typography (minimum 64px font on 1080p vertical), safe-zone margins (keep text away from bottom 25% and right 15% of 1080x1920 Shorts UI), and visual transitions every 2.5–3.5 seconds.
5. **Progress Tracking:** After completing every milestone or phase, update `PROGRESS.md` with completed tasks, verification test results, and the exact next step.

## Verification Standard
Before marking any phase complete, run an end-to-end test command (starting with `--mock`) and verify with `ffprobe` that the output `.mp4` has valid video (`1080x1920`, `60 fps`, `h264`) and audio (`aac`) streams with non-zero duration.

## Hook Scoring and Outlier Titles

- Before finalizing a script, draft three distinct spoken leads, one for each formula family. Use a hidden margin contradiction, a secret rule or scarcity question, and a surprising dollar breakdown. Use an evidence-backed question when the source does not establish the premise.
- Score leads deterministically. Reward concrete dollar figures and curiosity gaps. Penalize title repetition, financial jargon, and leads over ten words. Lock the highest-scoring eligible lead with an estimated read of at most 1.8 seconds. Put supporting context in the remainder of the first beat and keep the original evidence and callouts aligned.
- Save the selected lead and scored alternatives in the manifest. For every Short, include three distinct title drafts under 55 characters in the manifest and upload sheet. Keep the stakes specific and support each claim with the script.
