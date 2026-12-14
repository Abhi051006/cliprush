import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from .config import GENERATED_DIR, PUBLISHED_DIR, ROOT
from .models import Activity, Clip, PublishLog, StudioSetting

class YouTubeUploadLimitExceeded(RuntimeError):
    """Raised when YouTube Data API quota or daily upload limit has been reached on the channel."""
    pass

def now():
    return datetime.now(timezone.utc)

def verify_approval_gate(clip: Clip) -> None:
    """Strict release gate: only explicitly approved clips can be published."""
    if clip.status not in {"approved", "published"}:
        raise ValueError(
            f"Clip #{clip.id} cannot be published because its status is '{clip.status}'. "
            "ClipRush requires human approval in the Approval Centre before any video enters the publishing queue."
        )

def export_clip_bundle(db: Session, clip_id: int) -> dict[str, Any]:
    """Prepare a complete local export bundle (video, subtitles, metadata)."""
    clip = db.get(Clip, clip_id)
    if not clip:
        raise ValueError("Clip not found.")

    verify_approval_gate(clip)

    video_file = GENERATED_DIR / (clip.rendered_video_name or "")
    srt_file = GENERATED_DIR / (clip.srt_name or "")

    metadata = {
        "id": clip.id,
        "title": clip.selected_title,
        "description": clip.description,
        "tags": [t.strip() for t in clip.tags.split(",") if t.strip()],
        "duration_seconds": clip.duration_seconds,
        "aspect_ratio": "9:16",
        "resolution": "1080x1920",
        "video_path": str(video_file) if video_file.exists() else None,
        "srt_path": str(srt_file) if srt_file.exists() else None,
        "approved_by": clip.approved_by,
        "approved_at": clip.approved_at.isoformat() if clip.approved_at else None
    }

    # Record log
    log = PublishLog(
        clip_id=clip.id,
        platform="export",
        title=clip.selected_title,
        status="success",
        remote_url=None
    )
    db.add(log)
    clip.status = "published"
    db.commit()

    db.add(Activity(message=f"Exported bundle for Short #{clip.id}: \"{clip.selected_title}\"", level="success"))
    db.commit()

    return metadata

def publish_to_youtube(
    db: Session,
    clip_id: int,
    privacy_status: str = "public",
    scheduled_at: datetime | str | None = None,
    client_id: str | None = None,
    client_secret: str | None = None,
    refresh_token: str | None = None
) -> dict[str, Any]:
    """
    Publish or schedule an approved clip to YouTube Shorts using Google YouTube Data API v3.
    Supports instant public publishing or cloud scheduled publishing (publishAt).
    """
    clip = db.get(Clip, clip_id)
    if not clip:
        raise ValueError("Clip not found.")

    verify_approval_gate(clip)

    c_id = client_id or os.getenv("CLIPRUSH_GOOGLE_CLIENT_ID")
    c_sec = client_secret or os.getenv("CLIPRUSH_GOOGLE_CLIENT_SECRET")
    r_tok = refresh_token or os.getenv("CLIPRUSH_GOOGLE_REFRESH_TOKEN")

    if not c_id:
        s = db.get(StudioSetting, "google_client_id") or db.get(StudioSetting, "youtube_client_id")
        if s and s.value:
            c_id = s.value
    if not c_sec:
        s = db.get(StudioSetting, "google_client_secret") or db.get(StudioSetting, "youtube_client_secret")
        if s and s.value:
            c_sec = s.value
    if not r_tok:
        s = db.get(StudioSetting, "google_refresh_token") or db.get(StudioSetting, "youtube_refresh_token")
        if s and s.value:
            r_tok = s.value

    if not (c_id and c_sec and r_tok):
        raise ValueError(
            "YouTube API credentials not configured. Please supply Google Client ID, "
            "Client Secret, and Refresh Token in Settings or environment variables before publishing."
        )

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        None,
        refresh_token=r_tok,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=c_id,
        client_secret=c_sec
    )

    youtube = build("youtube", "v3", credentials=creds)

    video_path = GENERATED_DIR / (clip.rendered_video_name or "")
    if not video_path.exists():
        raise FileNotFoundError(f"Rendered video file not found: {video_path}")

    # Parse scheduled_at if provided
    sched_dt = None
    publish_at_iso = None
    if scheduled_at:
        if isinstance(scheduled_at, str):
            sched_dt = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
        else:
            sched_dt = scheduled_at
        # Ensure UTC timezone
        if sched_dt.tzinfo is None:
            sched_dt = sched_dt.replace(tzinfo=timezone.utc)
        else:
            sched_dt = sched_dt.astimezone(timezone.utc)
        publish_at_iso = sched_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    body_status = {
        "selfDeclaredMadeForKids": False
    }
    if publish_at_iso:
        # YouTube requires privacyStatus = 'private' when publishAt is set
        body_status["privacyStatus"] = "private"
        body_status["publishAt"] = publish_at_iso
    else:
        body_status["privacyStatus"] = privacy_status

    body = {
        "snippet": {
            "title": clip.selected_title[:100],
            "description": f"{clip.description}\n\n#Shorts",
            "tags": [t.strip("# ") for t in clip.tags.split(",") if t.strip()] + ["Shorts"],
            "categoryId": "20" # Gaming category
        },
        "status": body_status
    }

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    try:
        response = request.execute()
    except Exception as exc:
        err_text = str(exc)
        if "uploadLimitExceeded" in err_text or "exceeded the number of videos" in err_text or "quotaExceeded" in err_text:
            raise YouTubeUploadLimitExceeded(
                "YouTube daily upload limit reached for this channel. YouTube restricts new or unverified channels to a daily upload quota (~5-10 videos/day)."
            ) from exc
        raise

    yt_id = response.get("id")
    yt_url = f"https://www.youtube.com/shorts/{yt_id}"
    studio_url = f"https://studio.youtube.com/video/{yt_id}/edit"

    # Delete local rendered video and subtitle files immediately to free up local disk space
    if clip.rendered_video_name:
        current_video_file = GENERATED_DIR / clip.rendered_video_name
        current_video_file.unlink(missing_ok=True)
        (PUBLISHED_DIR / current_video_file.name).unlink(missing_ok=True)
        clip.rendered_video_name = None

    if clip.srt_name:
        current_srt = GENERATED_DIR / clip.srt_name
        current_srt.unlink(missing_ok=True)
        (PUBLISHED_DIR / current_srt.name).unlink(missing_ok=True)
        clip.srt_name = None

    if clip.ass_name:
        current_ass = GENERATED_DIR / clip.ass_name
        current_ass.unlink(missing_ok=True)
        (PUBLISHED_DIR / current_ass.name).unlink(missing_ok=True)
        clip.ass_name = None

    new_status = "scheduled" if publish_at_iso else "published"
    clip.status = new_status
    clip.scheduled_at = sched_dt
    clip.youtube_id = yt_id
    clip.youtube_url = yt_url

    log = PublishLog(
        clip_id=clip.id,
        platform="youtube",
        title=clip.selected_title,
        status="success",
        remote_url=yt_url
    )
    db.add(log)
    db.commit()

    action_text = f"Scheduled Short #{clip.id} for {publish_at_iso}" if publish_at_iso else f"Published Short #{clip.id} to YouTube as {privacy_status}"
    db.add(Activity(message=f"{action_text}: {yt_url} (local file cleaned up)", level="success"))
    db.commit()

    return {
        "status": new_status,
        "youtube_id": yt_id,
        "url": yt_url,
        "studio_url": studio_url,
        "scheduled_at": publish_at_iso
    }

def reschedule_youtube_video(
    db: Session,
    clip_id: int,
    new_scheduled_at: datetime | str
) -> dict[str, Any]:
    """
    Update the scheduled publication time of an already-scheduled YouTube Short via YouTube Data API v3.
    """
    clip = db.get(Clip, clip_id)
    if not clip or not clip.youtube_id:
        raise ValueError("Clip not found or not yet uploaded to YouTube.")

    if isinstance(new_scheduled_at, str):
        sched_dt = datetime.fromisoformat(new_scheduled_at.replace("Z", "+00:00"))
    else:
        sched_dt = new_scheduled_at

    if sched_dt.tzinfo is None:
        sched_dt = sched_dt.replace(tzinfo=timezone.utc)
    else:
        sched_dt = sched_dt.astimezone(timezone.utc)

    new_iso = sched_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    c_id = os.getenv("CLIPRUSH_GOOGLE_CLIENT_ID") or getattr(db.get(StudioSetting, "google_client_id"), "value", None)
    c_sec = os.getenv("CLIPRUSH_GOOGLE_CLIENT_SECRET") or getattr(db.get(StudioSetting, "google_client_secret"), "value", None)
    r_tok = os.getenv("CLIPRUSH_GOOGLE_REFRESH_TOKEN") or getattr(db.get(StudioSetting, "google_refresh_token"), "value", None)

    if not (c_id and c_sec and r_tok):
        raise ValueError("YouTube API credentials missing.")

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        None,
        refresh_token=r_tok,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=c_id,
        client_secret=c_sec
    )

    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "id": clip.youtube_id,
        "status": {
            "privacyStatus": "private",
            "publishAt": new_iso
        }
    }
    youtube.videos().update(part="status", body=body).execute()

    clip.status = "scheduled"
    clip.scheduled_at = sched_dt
    db.commit()

    studio_url = f"https://studio.youtube.com/video/{clip.youtube_id}/edit"
    db.add(Activity(message=f"Rescheduled Short #{clip.id} on YouTube to {new_iso}: {clip.youtube_url}", level="success"))
    db.commit()

    return {
        "status": "scheduled",
        "youtube_id": clip.youtube_id,
        "url": clip.youtube_url,
        "studio_url": studio_url,
        "scheduled_at": new_iso
    }
