"""OAuth and resumable uploads for YouTube Data API v3."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from typing import Callable
from urllib.parse import urlsplit

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from httplib2 import HttpLib2Error
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCOPES = [f"https://www.googleapis.com/auth/youtube.{scope}" for scope in ("upload", "readonly")]
CHUNK_SIZE = 8 * 1024 * 1024
DESCRIPTION_LIMIT = 5000
THUMBNAIL_LIMIT = 50 * 1024 * 1024
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


class UploadError(RuntimeError):
    pass


def studio_url(video_id: str) -> str:
    if not VIDEO_ID.fullmatch(video_id):
        raise ValueError("Invalid YouTube video ID")
    return f"https://studio.youtube.com/video/{video_id}/edit"


def save_local_json(path: Path, value: dict) -> None:
    """Atomically save a receipt or credential cache without logging its contents."""
    with NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", delete=False,
                            mode="w", encoding="utf-8") as stream:
        stage = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        except BaseException:
            stream.close()
            stage.unlink(missing_ok=True)
            raise
    try:
        stage.replace(path)
    finally:
        stage.unlink(missing_ok=True)


def authenticate(*, interactive: bool = False, root: Path = ROOT) -> Credentials:
    token = root / "token.json"
    credentials = None
    if token.is_file():
        try:
            credentials = Credentials.from_authorized_user_file(str(token))
            if not credentials.has_scopes(SCOPES):
                credentials = None
            elif not credentials.valid and credentials.refresh_token:
                credentials.refresh(Request())
                save_local_json(token, json.loads(credentials.to_json()))
        except (ValueError, RefreshError):
            credentials = None
        except TransportError as exc:
            raise UploadError("Could not refresh the YouTube OAuth token. Check the connection and retry.") from exc
    if credentials and credentials.valid and credentials.refresh_token:
        return credentials
    if not interactive:
        raise UploadError("YouTube OAuth is required. Run python -m src.youtube_uploader --auth-only.")
    secrets = root / "client_secrets.json"
    if not secrets.is_file():
        raise UploadError("Place a Google Desktop OAuth client file at client_secrets.json and enable YouTube Data API v3.")
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES)
    credentials = flow.run_local_server(port=0, timeout_seconds=180, prompt="consent")
    if not credentials.has_scopes(SCOPES) or not credentials.refresh_token:
        raise UploadError("Google did not grant upload and read access with a refresh token.")
    save_local_json(token, json.loads(credentials.to_json()))
    return credentials


def youtube_service(credentials: Credentials | None = None):
    return build("youtube", "v3", credentials=credentials or authenticate(), cache_discovery=False)


def upload_payload(title: str, description: str, tags: list[str],
                   privacy_status: str = "private", category_id: str = "28", *, synthetic_media: bool = False) -> dict:
    title = title.strip()
    if (not 1 <= len(title) <= 100 or any(char in title for char in "<>\r\n")
            or re.search(r"#\w", title)):
        raise ValueError("Title must be 1–100 characters on one line, with no hashtags or angle brackets.")
    if len(description.encode("utf-8")) > DESCRIPTION_LIMIT or "<" in description or ">" in description:
        raise ValueError("Description must fit 5,000 UTF-8 bytes and contain no angle brackets.")
    if isinstance(tags, str) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
        raise ValueError("Tags must be a list of non-empty strings.")
    tags = list(dict.fromkeys(tag.strip() for tag in tags))
    tag_length = sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + max(0, len(tags) - 1)
    if tag_length > 500:
        raise ValueError("Tags exceed YouTube's 500-character limit.")
    if privacy_status not in {"private", "unlisted", "public"} or not re.fullmatch(r"[0-9]+", category_id):
        raise ValueError("Invalid YouTube privacy status or category ID.")
    status = {"privacyStatus": privacy_status}
    if synthetic_media:
        status["containsSyntheticMedia"] = True
    return {"snippet": {"title": title, "description": description, "tags": tags, "categoryId": category_id},
            "status": status}


def _thumbnail_type(path: Path, category_id: str) -> str:
    limit = 2 * 1024 * 1024 if category_id == "30" else THUMBNAIL_LIMIT
    if not 4 <= path.stat().st_size <= limit:
        raise ValueError("Thumbnail exceeds the YouTube file-size limit.")
    with Image.open(path) as image:
        mime = {"JPEG": "image/jpeg", "PNG": "image/png"}.get(image.format)
        image.verify()
    if not mime:
        raise ValueError("Thumbnail must be a JPEG or PNG.")
    return mime


def _session_url(uri: str) -> str:
    url = urlsplit(uri)
    if (url.scheme != "https" or url.username is not None or url.hostname not in
            {"youtube.googleapis.com", "www.googleapis.com", "upload.youtube.com"}
            or not url.path.startswith("/upload/")):
        raise UploadError("YouTube returned an unexpected resumable upload address.")
    return uri


def api_error(error: HttpError) -> str:
    reason = ""
    try:
        errors = json.loads(error.content).get("error", {}).get("errors", [])
        reason = errors[0].get("reason", "") if errors else ""
    except (TypeError, ValueError, AttributeError):
        pass
    suffix = f" ({reason})" if isinstance(reason, str) and re.fullmatch(r"[A-Za-z0-9_]+", reason) else ""
    return f"YouTube returned HTTP {error.resp.status}{suffix}."


def _insert(service, video: Path, body: dict, state: dict, checkpoint: Callable[[], None]) -> str:
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=CHUNK_SIZE, resumable=True)
    try:
        request = service.videos().insert(part="snippet,status", body=body, media_body=media)
        size = media.size()
        if state.get("session_uri"):
            request.resumable_uri = _session_url(state["session_uri"])
            response, content = request.http.request(request.resumable_uri, method="PUT",
                headers={"Content-Length": "0", "Content-Range": f"bytes */{size}"})
            if response.status in {200, 201}:
                return json.loads(content)["id"]
            if response.status == 404:
                raise UploadError("The upload session expired. Check Studio for an existing draft before clearing its local receipt.")
            if response.status != 308:
                raise UploadError(f"YouTube could not query the saved upload session (HTTP {response.status}).")
            uploaded = response.get("range", "")
            request.resumable_progress = int(uploaded.rsplit("-", 1)[1]) + 1 if uploaded else 0
        else:
            # Persist the session before sending media. A restart can query even the final chunk.
            headers = {**request.headers, "X-Upload-Content-Type": media.mimetype(),
                       "X-Upload-Content-Length": str(size), "content-length": str(request.body_size)}
            response, content = request.http.request(request.uri, request.method, body=request.body, headers=headers)
            if response.status not in {200, 201} or not response.get("location"):
                raise HttpError(response, content)
            request.resumable_uri = _session_url(response["location"])
            state["session_uri"] = request.resumable_uri
            checkpoint()
        result = None
        while result is None:
            status, result = request.next_chunk(num_retries=4)
            if status:
                print(f"Uploading {video.name} · {status.progress():.0%}", flush=True)
        return result["id"]
    finally:
        media.stream().close()


def _wait_for_processing(service, video_id: str, timeout: int) -> None:
    deadline = monotonic() + timeout
    print(f"Waiting for YouTube processing before setting the thumbnail for {video_id}.", flush=True)
    while True:
        items = service.videos().list(part="processingDetails", id=video_id).execute(num_retries=4).get("items", [])
        status = items[0].get("processingDetails", {}).get("processingStatus") if items else None
        if status == "succeeded":
            return
        if status in {"failed", "terminated"}:
            raise UploadError(f"YouTube processing {status} for {studio_url(video_id)}")
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise UploadError(f"Thumbnail is pending YouTube processing. Resume this draft at {studio_url(video_id)}")
        sleep(min(20, remaining))


def upload_video(video_path, title, description, tags, thumbnail_path=None, privacy_status="private", category_id="28",
                 *, dry_run=False, service=None, state=None, checkpoint=None, processing_timeout=900,
                 attach_thumbnail=True, synthetic_media=False) -> str | None:
    """Validate or upload a draft. Record the video ID before requesting its thumbnail."""
    video = Path(video_path)
    if not video.is_file() or video.suffix.casefold() != ".mp4" or not video.stat().st_size:
        raise ValueError(f"An existing, non-empty MP4 is required: {video}")
    body = upload_payload(title, description, tags, privacy_status, category_id, synthetic_media=synthetic_media)
    thumbnail = Path(thumbnail_path) if thumbnail_path else None
    mime = _thumbnail_type(thumbnail, category_id) if thumbnail else None
    if dry_run:
        print(f"Dry run · {privacy_status} · {video.name} · {body['snippet']['title']} · "
              f"{len(description.encode('utf-8'))} description bytes · {len(body['snippet']['tags'])} tags"
              f"{f' · thumbnail {thumbnail.name}' if thumbnail else ''}", flush=True)
        return None
    state = state if state is not None else {}
    checkpoint = checkpoint or (lambda: None)
    try:
        service = service if service is not None else youtube_service()
        if state.get("video_id"):
            video_id = state["video_id"]
            if not attach_thumbnail:
                print(f"Using saved YouTube draft · {studio_url(video_id)}", flush=True)
        else:
            signature = [video.stat().st_size, video.stat().st_mtime_ns]
            if state.get("file_signature", signature) != signature:
                raise UploadError("The MP4 changed during a resumable upload. Keep the original file to resume.")
            state["file_signature"] = signature
            video_id = _insert(service, video, body, state, checkpoint)
            studio_url(video_id)
            state.update(video_id=video_id, thumbnail_status="pending" if thumbnail else "not_requested")
            state.pop("session_uri", None)
            checkpoint()
            print(f"YouTube draft uploaded ({privacy_status}) · {studio_url(video_id)}", flush=True)
        if thumbnail and attach_thumbnail and state.get("thumbnail_status") != "attached":
            _wait_for_processing(service, video_id, processing_timeout)
            image = MediaFileUpload(str(thumbnail), mimetype=mime, resumable=False)
            try:
                service.thumbnails().set(videoId=video_id, media_body=image).execute(num_retries=4)
            finally:
                image.stream().close()
            state["thumbnail_status"] = "attached"
            checkpoint()
            print(f"Custom thumbnail attached · {studio_url(video_id)}", flush=True)
        return video_id
    except HttpError as exc:
        raise UploadError(api_error(exc)) from None
    except (HttpLib2Error, TransportError, RefreshError) as exc:
        raise UploadError(f"YouTube connection or authorization failed ({type(exc).__name__}).") from None


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload an MP4 to YouTube as a private draft")
    parser.add_argument("video", type=Path, nargs="?")
    parser.add_argument("--title")
    descriptions = parser.add_mutually_exclusive_group()
    descriptions.add_argument("--description", default="")
    descriptions.add_argument("--description-file", type=Path)
    parser.add_argument("--tags", default="", help="Comma-separated tags")
    parser.add_argument("--thumbnail", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--dry-run", action="store_true")
    options.add_argument("--auth-only", action="store_true")
    args = parser.parse_args()
    if args.auth_only and any((args.video, args.title, args.description, args.description_file, args.tags, args.thumbnail)):
        parser.error("--auth-only runs independently of upload options")
    if not args.auth_only and (args.video is None or args.title is None):
        parser.error("provide a video and --title")
    try:
        if args.auth_only:
            service = youtube_service(authenticate(interactive=True))
            try:
                channels = service.channels().list(part="id", mine=True).execute(num_retries=2).get("items", [])
            finally:
                service.close()
            if not channels:
                raise UploadError("OAuth succeeded, but the signed-in account has no accessible YouTube channel.")
            print("YouTube authorization is ready. Credentials are cached in token.json.")
            return
        description = (args.description_file.read_text(encoding="utf-8-sig")
                       if args.description_file else args.description)
        tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
        upload_video(args.video, args.title, description, tags, args.thumbnail, dry_run=args.dry_run)
    except HttpError as exc:
        raise SystemExit(api_error(exc)) from None
    except (UploadError, OSError, ValueError, TransportError, RefreshError) as exc:
        raise SystemExit(f"YouTube: {exc}") from None


if __name__ == "__main__":
    main()
