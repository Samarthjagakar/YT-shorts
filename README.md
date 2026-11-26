# YT-shorts

Python pipeline for rendering data-driven YouTube Shorts and landscape videos. It combines motion graphics, word-by-word captions, and an audio mix, then verifies the finished MP4 with FFprobe.

## Setup

Install Python, FFmpeg, and FFprobe. Put the FFmpeg tools on your PATH or set `FFMPEG_BINARY` and `FFPROBE_BINARY` to their executable paths.

```powershell
python -m pip install -r requirements.txt
python main.py --mode shorts --topic "Nvidia vs Apple" --mock
```

For live narration and script generation, copy `.env.example` to `.env`, set `MOCK_MODE=false`, and fill in your Cloudflare Workers AI credentials. Live narration uses Edge TTS. The renderer fetches and caches logos as needed.

```powershell
python main.py --batch 7 --topics-file topics_week1.txt
```

Finished videos and their metadata go to `output/`. Use `--force` to rerender a verified topic or `--keep-intermediates` to retain clips and assembly inputs. The upload sheet is a local publishing draft.
