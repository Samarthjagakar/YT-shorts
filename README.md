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

Finished videos and their metadata go to `output/` in one folder per topic, with room for both Shorts and long-form exports. Use `--force` to replace a verified render after its replacement passes verification. Mock runs reuse the topic's preview folder. Uploaded versions and in-progress uploads retain their original files. Use `--keep-intermediates` to retain clips and assembly inputs. The upload sheet is a local publishing draft.

## Daily YouTube drafts

Enable YouTube Data API v3 in your Google Cloud project. Create a Desktop OAuth client and save its downloaded JSON as `client_secrets.json` in the project directory. Run the one-time sign-in as the account that owns the YouTube channel.

```powershell
.\.venv\Scripts\python.exe -m src.youtube_uploader --auth-only
.\.venv\Scripts\python.exe run_daily.py --dry-run
.\.venv\Scripts\python.exe run_daily.py --dry-run --mock
.\.venv\Scripts\python.exe run_daily.py
```

The first dry run previews the next queue entry. The mock dry run also renders and validates the pair under `output/verification/phase17/output/`. Both run without YouTube credentials or API calls.

Each live invocation processes one topic from `topics_long_queue.txt`. It verifies an eight-minute-or-longer landscape documentary and a roughly 22-second trailer, uploads both as Private, and attaches their 1280×720 thumbnails after YouTube finishes processing. The episode description includes its chapters and the trailer description links to the episode. The CSV and dashboard show each returned video ID, Studio edit link, and thumbnail status.

The runner keeps upload receipts under `output/.youtube_uploads/` and uses them to resume an interrupted upload or thumbnail attachment. Run the same command again to resume. The project keeps both OAuth JSON files and upload receipts local. [Google OAuth setup](https://developers.google.com/youtube/data/guides/uploading_a_video) · [YouTube thumbnail API](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set)
