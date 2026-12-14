import hashlib
import json
import shutil
import subprocess
import uuid
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, ORIGINALS_DIR
from .models import Activity, Video

def record_activity(db: Session, message: str, level: str = "info") -> None:
    db.add(Activity(message=message, level=level))
    db.commit()

def ffprobe(path: Path) -> dict:
    binary = shutil.which("ffprobe")
    if not binary:
        raise RuntimeError("FFprobe is not available on PATH. Install FFmpeg and restart ClipRush.")
    try:
        result = subprocess.run(
            [binary, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", str(path)],
            capture_output=True, text=True, timeout=90, check=True
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("FFprobe timed out while inspecting this file.") from exc
    except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        detail = getattr(exc, "stderr", "") or "The file is not a readable video."
        raise RuntimeError(detail.strip()) from exc

def parse_probe(payload: dict) -> dict:
    streams = payload.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        raise RuntimeError("No video stream was found in this file.")
    rate = video.get("r_frame_rate", "0/1")
    try:
        num, den = rate.split("/")
        fps = round(float(num) / float(den), 3) if float(den) else 0
    except (ValueError, ZeroDivisionError):
        fps = 0
    return {
        "duration_seconds": round(float(payload.get("format", {}).get("duration", 0)), 3),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": fps,
        "codec": video.get("codec_name"),
        "has_audio": bool(audio)
    }

def validate_video(db: Session, video_id: int) -> None:
    video = db.get(Video, video_id)
    if not video:
        return
    video.status, video.progress, video.error_message = "validating", 15, None
    db.commit()
    try:
        info = parse_probe(ffprobe(ORIGINALS_DIR / video.stored_name))
        if not info["duration_seconds"]:
            raise RuntimeError("Video duration could not be determined.")
        for key, value in info.items():
            if key != "has_audio":
                setattr(video, key, value)
        video.status, video.progress = "ready", 100
        db.commit()
        record_activity(db, f"Validated {video.original_name} — ready for clipping.")
    except RuntimeError as exc:
        video.status, video.progress, video.error_message = "failed", 100, str(exc)
        db.commit()
        record_activity(db, f"Validation failed for {video.original_name}: {exc}", "error")

def save_upload(db: Session, file, category: str) -> Video:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type. Use: {', '.join(sorted(ALLOWED_EXTENSIONS))}.")
    temp_path = ORIGINALS_DIR / f".{uuid.uuid4().hex}.uploading"
    digest = hashlib.sha256()
    size = 0
    try:
        with temp_path.open("wb") as output:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise ValueError(f"File exceeds the {MAX_UPLOAD_BYTES // (1024**3)} GB upload limit.")
                digest.update(chunk)
                output.write(chunk)
        sha = digest.hexdigest()
        existing = db.scalar(select(Video).where(Video.sha256 == sha))
        if existing:
            raise ValueError(f"This video was already added as #{existing.id}: {existing.original_name}.")
        stored_name = f"{uuid.uuid4().hex}{suffix}"
        temp_path.replace(ORIGINALS_DIR / stored_name)
        video = Video(
            original_name=Path(file.filename).name,
            stored_name=stored_name,
            category=category or "GTA 6",
            size_bytes=size,
            sha256=sha
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        record_activity(db, f"Uploaded {video.original_name}; queued for validation.")
        return video
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

def save_url_import(db: Session, url: str, category: str = "GTA 6") -> Video:
    from .downloader import is_valid_stream_url
    clean_url = url.strip()
    if not is_valid_stream_url(clean_url):
        raise ValueError(f"Invalid stream URL '{url}'. Please enter a valid HTTP/HTTPS link (e.g. YouTube, Twitch, Kick).")

    existing = db.scalar(select(Video).where(Video.source_url == clean_url, Video.status.notin_(["failed"])))
    if existing:
        raise ValueError(f"This stream URL was already imported as Video #{existing.id}: {existing.original_name}.")

    stored_name = f".downloading_{uuid.uuid4().hex}.mp4"
    video = Video(
        original_name=f"Stream: {clean_url[:60]}",
        stored_name=stored_name,
        category=category or "GTA 6",
        source_url=clean_url,
        status="downloading",
        progress=0,
        size_bytes=0,
        sha256=f"pending_{uuid.uuid4().hex}"
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    record_activity(db, f"Started URL stream ingestion from {clean_url}")
    return video

