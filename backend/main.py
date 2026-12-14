from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .config import GENERATED_DIR, ORIGINALS_DIR, ROOT, THUMBNAILS_DIR
from .database import Base, SessionLocal, engine, get_db, init_db
from .job_queue import (
    enqueue_job,
    recover_orphaned_jobs,
    is_queue_paused,
    pause_queue,
    resume_queue,
    pause_single_job,
    resume_single_job,
    cancel_single_job,
    shutdown_worker_pool
)
from .models import Activity, Clip, Job, PublishLog, StreamSeries, StudioSetting, Video
from .publishing import (
    YouTubeUploadLimitExceeded,
    export_clip_bundle,
    publish_to_youtube,
    reschedule_youtube_video,
    verify_approval_gate,
)
from .instagram import (
    get_instagram_settings,
    test_instagram_connection,
    test_b2_connection,
    publish_or_schedule_instagram_reel,
    schedule_instagram_series_set,
    format_instagram_caption
)
from .series_engine import create_or_get_series, generate_series_batch, serialize_series, trim_published_stream_head
from .services import save_upload, save_url_import

def now():
    return datetime.now(timezone.utc)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    recover_orphaned_jobs()
    try:
        yield
    finally:
        shutdown_worker_pool()

app = FastAPI(title="ClipRush Studio", version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=ROOT / "frontend"), name="assets")

@app.get("/")
def home():
    return FileResponse(ROOT / "frontend" / "index.html")

# Serialization helpers
def serialize_video(v: Video):
    return {
        "id": v.id,
        "original_name": v.original_name,
        "stored_name": v.stored_name,
        "category": v.category,
        "source_url": v.source_url,
        "status": v.status,
        "progress": v.progress,
        "size_bytes": v.size_bytes,
        "duration_seconds": v.duration_seconds,
        "width": v.width,
        "height": v.height,
        "fps": v.fps,
        "codec": v.codec,
        "error_message": v.error_message,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "clip_count": len(v.clips) if v.clips else 0
    }

def serialize_clip(c: Clip):
    reasons = []
    titles = []
    try:
        reasons = json.loads(c.score_reasons) if c.score_reasons else []
    except Exception:
        pass
    try:
        titles = json.loads(c.title_candidates) if c.title_candidates else []
    except Exception:
        pass

    yt_url = None
    logs = getattr(c, "publish_logs", None)
    if logs:
        for pl in logs:
            if pl.status == "success" and pl.remote_url:
                yt_url = pl.remote_url
                break

    return {
        "id": c.id,
        "video_id": c.video_id,
        "source_video_name": c.video.original_name if c.video else "Unknown",
        "start_seconds": c.start_seconds,
        "end_seconds": c.end_seconds,
        "duration_seconds": c.duration_seconds,
        "score": c.score,
        "score_reasons": reasons,
        "transcript_segment": c.transcript_segment,
        "title_candidates": titles,
        "selected_title": c.selected_title,
        "description": c.description,
        "tags": c.tags,
        "tier": c.tier or "tier1",
        "series_id": c.series_id,
        "series_part_number": c.series_part_number,
        "series_set_number": c.series_set_number,
        "crop_preset": c.crop_preset,
        "burn_subtitles": bool(getattr(c, "burn_subtitles", True) is not False),
        "status": c.status,
        "scheduled_at": c.scheduled_at.isoformat() if getattr(c, "scheduled_at", None) else None,
        "youtube_id": getattr(c, "youtube_id", None),
        "youtube_url": getattr(c, "youtube_url", None) or yt_url,
        "studio_url": f"https://studio.youtube.com/video/{c.youtube_id}/edit" if getattr(c, "youtube_id", None) else None,
        "rendered_video_name": c.rendered_video_name,
        "has_rendered_video": bool(c.rendered_video_name and (GENERATED_DIR / c.rendered_video_name).exists()),
        "rendered_video_url": f"/api/media/generated/{c.rendered_video_name}" if c.rendered_video_name else None,
        "thumbnail_url": f"/api/media/thumbnails/{c.thumbnail_name}" if c.thumbnail_name else None,
        "has_subtitles": bool(c.srt_name and (GENERATED_DIR / c.srt_name).exists()),
        "approved_by": c.approved_by,
        "approved_at": c.approved_at.isoformat() if c.approved_at else None,
        "created_at": c.created_at.isoformat() if c.created_at else None
    }

def serialize_job(j: Job):
    return {
        "id": j.id,
        "video_id": j.video_id,
        "clip_id": j.clip_id,
        "job_type": j.job_type,
        "status": j.status,
        "stage": j.stage,
        "progress": j.progress,
        "error_message": j.error_message,
        "created_at": j.created_at.isoformat() if j.created_at else None,
        "updated_at": j.updated_at.isoformat() if j.updated_at else None
    }

# Health & Dashboard
@app.get("/api/health")
def health():
    import ctranslate2
    return {
        "status": "ok",
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "ffprobe_available": bool(shutil.which("ffprobe")),
        "cuda_available": ctranslate2.get_cuda_device_count() > 0,
        "cuda_devices": ctranslate2.get_cuda_device_count()
    }

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    total_videos = db.scalar(select(func.count()).select_from(Video)) or 0
    total_shorts = db.scalar(select(func.count()).select_from(Clip)) or 0
    pending_approvals = db.scalar(select(func.count()).select_from(Clip).where(Clip.status.in_(["candidate", "ready"]))) or 0
    approved_shorts = db.scalar(select(func.count()).select_from(Clip).where(Clip.status == "approved")) or 0
    published_shorts = db.scalar(select(func.count()).select_from(Clip).where(Clip.status == "published")) or 0
    failed_jobs = db.scalar(select(func.count()).select_from(Job).where(Job.status == "failed")) or 0
    active_jobs = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"]))) or 0

    recent_acts = db.scalars(select(Activity).order_by(Activity.created_at.desc()).limit(10)).all()

    return {
        "total_videos": total_videos,
        "total_shorts": total_shorts,
        "pending_approvals": pending_approvals,
        "approved_shorts": approved_shorts,
        "published_shorts": published_shorts,
        "failed_jobs": failed_jobs,
        "active_jobs": active_jobs,
        "recent_activity": [{"message": x.message, "level": x.level, "created_at": x.created_at.isoformat()} for x in recent_acts]
    }

# Videos Endpoints
@app.get("/api/videos")
def list_videos(db: Session = Depends(get_db)):
    videos = db.scalars(select(Video).order_by(Video.created_at.desc())).all()
    return [serialize_video(v) for v in videos]

@app.post("/api/videos", status_code=201)
def upload_video(file: UploadFile = File(...), category: str = "GTA 6", db: Session = Depends(get_db)):
    try:
        video = save_upload(db, file, category)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    enqueue_job("validate", video_id=video.id)
    return serialize_video(video)

class UrlImportPayload(BaseModel):
    url: str
    category: str = "GTA 6"

@app.post("/api/videos/import-url", status_code=201)
def import_video_url(payload: UrlImportPayload, db: Session = Depends(get_db)):
    try:
        video = save_url_import(db, payload.url, payload.category)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    enqueue_job("download_url", video_id=video.id)
    return serialize_video(video)

@app.get("/api/videos/{video_id}")
def get_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    return serialize_video(video)

@app.post("/api/videos/{video_id}/retry")
def retry_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    video.status, video.progress, video.error_message = "queued", 0, None
    db.commit()
    job_type = "download_url" if video.source_url else "validate"
    enqueue_job(job_type, video_id=video_id)
    return {"ok": True}

@app.post("/api/videos/{video_id}/analyze")
def analyze_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    if video.status != "ready":
        raise HTTPException(400, "Video must be validated before generating shorts.")
    if video.duration_seconds and video.duration_seconds > 7200:
        hrs = round(video.duration_seconds / 3600, 1)
        raise HTTPException(
            400,
            f"This video is {hrs} hours long. For ultra-long streams (> 2 hours), please open the '✂️ Serial Splitter (20/Set)' tab for fast, continuous episodic slicing!"
        )
    
    job = enqueue_job("analyze_and_clip", video_id=video.id)
    return {"ok": True, "job_id": job.id, "message": "AI clipping and transcription job started."}

@app.delete("/api/videos/{video_id}", status_code=204)
def delete_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    (ORIGINALS_DIR / video.stored_name).unlink(missing_ok=True)
    db.delete(video)
    db.commit()

# Jobs Endpoints
@app.get("/api/jobs")
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.scalars(select(Job).order_by(Job.created_at.desc()).limit(25)).all()
    return [serialize_job(j) for j in jobs]

@app.post("/api/jobs/clear")
@app.post("/api/queue/clear")
def clear_queue_endpoint(db: Session = Depends(get_db)):
    """Cancel all queued and running background jobs and reset stuck clip statuses."""
    active_jobs = db.scalars(select(Job).where(Job.status.in_(["queued", "running"]))).all()
    cancelled_count = 0
    for j in active_jobs:
        j.status = "cancelled"
        j.stage = "Cancelled by Creator"
        cancelled_count += 1
    
    # Reset clips stuck in 'rendering' back to 'candidate' if no rendered video file exists
    rendering_clips = db.scalars(select(Clip).where(Clip.status == "rendering")).all()
    for c in rendering_clips:
        if not c.rendered_video_name or not (GENERATED_DIR / c.rendered_video_name).exists():
            c.status = "candidate"
        else:
            c.status = "ready"
            
    db.commit()
    db.add(Activity(message=f"Cleared {cancelled_count} active job(s) from Processing Queue.", level="info"))
    db.commit()
    return {"ok": True, "cancelled_count": cancelled_count, "message": f"Successfully cleared {cancelled_count} job(s) from the processing queue."}

@app.get("/api/queue/status")
def get_queue_status(db: Session = Depends(get_db)):
    active_count = db.scalar(select(func.count(Job.id)).where(Job.status == "running")) or 0
    queued_count = db.scalar(select(func.count(Job.id)).where(Job.status == "queued")) or 0
    paused_count = db.scalar(select(func.count(Job.id)).where(Job.status == "paused")) or 0
    return {
        "paused": is_queue_paused(),
        "running_count": active_count,
        "queued_count": queued_count,
        "paused_count": paused_count
    }

@app.post("/api/queue/pause")
def pause_queue_endpoint(db: Session = Depends(get_db)):
    pause_queue(db)
    db.add(Activity(message="Paused background Processing Queue.", level="info"))
    db.commit()
    return {"ok": True, "paused": True, "message": "Queue paused. Currently running jobs will finish, and queued jobs will wait."}

@app.post("/api/queue/resume")
def resume_queue_endpoint(db: Session = Depends(get_db)):
    resume_queue(db)
    db.add(Activity(message="Resumed background Processing Queue.", level="info"))
    db.commit()
    return {"ok": True, "paused": False, "message": "Queue resumed. Processing pending jobs."}

@app.post("/api/jobs/{job_id}/pause")
def pause_job_endpoint(job_id: int, db: Session = Depends(get_db)):
    success = pause_single_job(db, job_id)
    if not success:
        raise HTTPException(400, "Job could not be paused.")
    return {"ok": True, "message": f"Job #{job_id} paused."}

@app.post("/api/jobs/{job_id}/resume")
def resume_job_endpoint(job_id: int, db: Session = Depends(get_db)):
    success = resume_single_job(db, job_id)
    if not success:
        raise HTTPException(400, "Job is not paused or cannot be resumed.")
    return {"ok": True, "message": f"Job #{job_id} resumed."}

@app.post("/api/jobs/{job_id}/cancel")
def cancel_job_endpoint(job_id: int, db: Session = Depends(get_db)):
    success = cancel_single_job(db, job_id)
    if not success:
        raise HTTPException(400, "Job could not be cancelled.")
    return {"ok": True, "message": f"Job #{job_id} cancelled."}

class BatchJobActionRequest(BaseModel):
    job_ids: list[int]

@app.post("/api/jobs/batch-pause")
def batch_pause_jobs_endpoint(req: BatchJobActionRequest, db: Session = Depends(get_db)):
    paused = 0
    for jid in req.job_ids:
        if pause_single_job(db, jid):
            paused += 1
    return {"ok": True, "paused_count": paused, "message": f"Paused {paused} selected job(s)."}

@app.post("/api/jobs/batch-resume")
def batch_resume_jobs_endpoint(req: BatchJobActionRequest, db: Session = Depends(get_db)):
    resumed = 0
    for jid in req.job_ids:
        if resume_single_job(db, jid):
            resumed += 1
    return {"ok": True, "resumed_count": resumed, "message": f"Resumed {resumed} selected job(s)."}

@app.post("/api/jobs/batch-cancel")
def batch_cancel_jobs_endpoint(req: BatchJobActionRequest, db: Session = Depends(get_db)):
    cancelled = 0
    for jid in req.job_ids:
        if cancel_single_job(db, jid):
            cancelled += 1
    return {"ok": True, "cancelled_count": cancelled, "message": f"Cancelled {cancelled} selected job(s)."}

@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return serialize_job(job)

# Clips Endpoints
@app.get("/api/clips")
def list_clips(video_id: int | None = None, status: str | None = None, tier: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Clip).order_by(Clip.score.desc(), Clip.created_at.desc())
    if video_id:
        stmt = stmt.where(Clip.video_id == video_id)
    if status:
        stmt = stmt.where(Clip.status == status)
    if tier:
        stmt = stmt.where(Clip.tier == tier)
    clips = db.scalars(stmt).all()
    return [serialize_clip(c) for c in clips]

@app.get("/api/clips/waiting-summary")
def get_waiting_clips_summary(
    video_id: int | None = None,
    tier: str | None = None,
    db: Session = Depends(get_db)
):
    stmt = select(Clip)
    if video_id:
        stmt = stmt.where(Clip.video_id == video_id)
    if tier:
        stmt = stmt.where(Clip.tier == tier)
    all_clips = db.scalars(stmt).all()

    active_render_clip_ids = set(
        db.scalars(
            select(Job.clip_id).where(
                Job.job_type == "render_short",
                Job.status.in_(["queued", "running"])
            )
        ).all()
    )

    waiting_clips = [
        c for c in all_clips
        if (not c.rendered_video_name or not (GENERATED_DIR / c.rendered_video_name).exists())
        and c.id not in active_render_clip_ids
    ]
    rendering_clips = [
        c for c in all_clips
        if c.id in active_render_clip_ids
    ]
    rendered_clips = [
        c for c in all_clips
        if c.rendered_video_name and (GENERATED_DIR / c.rendered_video_name).exists()
    ]

    return {
        "total": len(all_clips),
        "waiting": len(waiting_clips),
        "rendering": len(rendering_clips),
        "rendered": len(rendered_clips),
        "waiting_clip_ids": [c.id for c in waiting_clips]
    }

@app.post("/api/clips/render-all")
def render_all_clips(
    video_id: int | None = None,
    tier: str | None = None,
    burn_subtitles: bool | None = None,
    db: Session = Depends(get_db)
):
    stmt = select(Clip)
    if video_id:
        stmt = stmt.where(Clip.video_id == video_id)
    if tier:
        stmt = stmt.where(Clip.tier == tier)
    all_clips = db.scalars(stmt).all()

    active_render_clip_ids = set(
        db.scalars(
            select(Job.clip_id).where(
                Job.job_type == "render_short",
                Job.status.in_(["queued", "running"])
            )
        ).all()
    )

    waiting_clips = [
        c for c in all_clips
        if (not c.rendered_video_name or not (GENERATED_DIR / c.rendered_video_name).exists())
        and c.id not in active_render_clip_ids
    ]

    if not waiting_clips:
        return {
            "ok": True,
            "count": 0,
            "message": "All clips in this scope are already rendered or currently rendering!"
        }

    queued_count = 0
    for clip in waiting_clips:
        if burn_subtitles is not None:
            clip.burn_subtitles = burn_subtitles
        enqueue_job("render_short", video_id=clip.video_id, clip_id=clip.id)
        queued_count += 1

    sub_label = "with subtitles" if (burn_subtitles is not False) else "without subtitles"
    db.add(Activity(
        message=f"Batch queued {queued_count} waiting Short(s) for 9:16 vertical render ({sub_label}).",
        level="info"
    ))
    db.commit()

    return {
        "ok": True,
        "count": queued_count,
        "message": f"Successfully queued {queued_count} waiting Short(s) for 9:16 vertical render ({sub_label})!"
    }

class RenderSelectedPayload(BaseModel):
    clip_ids: list[int]
    burn_subtitles: bool | None = None

@app.post("/api/clips/render-selected")
def render_selected_clips(payload: RenderSelectedPayload, db: Session = Depends(get_db)):
    if not payload.clip_ids:
        raise HTTPException(400, "No clip IDs provided.")
    
    clips = db.scalars(select(Clip).where(Clip.id.in_(payload.clip_ids))).all()
    if not clips:
        raise HTTPException(404, "None of the selected clips were found.")

    active_jobs = db.scalars(
        select(Job).where(
            Job.job_type == "render_short",
            Job.clip_id.in_(payload.clip_ids),
            Job.status.in_(["queued", "running"])
        )
    ).all()
    active_clip_ids = {j.clip_id for j in active_jobs}

    queued_count = 0
    for clip in clips:
        if payload.burn_subtitles is not None:
            clip.burn_subtitles = payload.burn_subtitles
        is_rendered = bool(clip.rendered_video_name and (GENERATED_DIR / clip.rendered_video_name).exists())
        if clip.id in active_clip_ids and is_rendered:
            continue
        if clip.id in active_clip_ids and not is_rendered:
            stale = db.scalars(select(Job).where(Job.clip_id == clip.id, Job.status.in_(["queued", "running"]))).all()
            for sj in stale:
                sj.status = "cancelled"
        clip.status = "rendering"
        enqueue_job("render_short", video_id=clip.video_id, clip_id=clip.id)
        queued_count += 1

    db.commit()
    sub_label = "with subtitles" if (payload.burn_subtitles is not False) else "without subtitles"
    db.add(Activity(
        message=f"Batch queued {queued_count} selected Short(s) for 9:16 rendering ({sub_label}).",
        level="info"
    ))
    db.commit()

    return {
        "ok": True,
        "count": queued_count,
        "message": f"Successfully queued {queued_count} selected Short(s) for 9:16 rendering ({sub_label})!"
    }

@app.get("/api/clips/{clip_id}")
def get_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    return serialize_clip(clip)

class ClipUpdatePayload(BaseModel):
    selected_title: str | None = None
    description: str | None = None
    tags: str | None = None
    crop_preset: str | None = None
    burn_subtitles: bool | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None

@app.patch("/api/clips/{clip_id}")
def update_clip(clip_id: int, payload: ClipUpdatePayload, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    
    if payload.selected_title is not None:
        clip.selected_title = payload.selected_title.strip()
    if payload.description is not None:
        clip.description = payload.description.strip()
    if payload.tags is not None:
        clip.tags = payload.tags.strip()
    if payload.crop_preset is not None:
        clip.crop_preset = payload.crop_preset
    if payload.burn_subtitles is not None:
        clip.burn_subtitles = payload.burn_subtitles
    if payload.start_seconds is not None:
        clip.start_seconds = payload.start_seconds
    if payload.end_seconds is not None:
        clip.end_seconds = payload.end_seconds
        clip.duration_seconds = max(0.5, clip.end_seconds - clip.start_seconds)

    db.commit()
    return serialize_clip(clip)

@app.post("/api/clips/{clip_id}/render")
def render_clip(clip_id: int, burn_subtitles: bool | None = None, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    if burn_subtitles is not None:
        clip.burn_subtitles = burn_subtitles
        db.commit()

    active_job = db.scalar(
        select(Job).where(
            Job.job_type == "render_short",
            Job.clip_id == clip.id,
            Job.status.in_(["queued", "running"])
        )
    )
    if active_job:
        return {"ok": True, "job_id": active_job.id, "message": f"Render already in progress (stage: {active_job.stage})..."}

    job = enqueue_job("render_short", video_id=clip.video_id, clip_id=clip.id)
    sub_text = "with subtitles" if (clip.burn_subtitles is not False) else "without subtitles"
    return {"ok": True, "job_id": job.id, "message": f"Rendering 9:16 vertical video ({sub_text})..."}

@app.post("/api/clips/{clip_id}/approve")
def approve_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    clip.status = "approved"
    clip.approved_by = "Administrator"
    clip.approved_at = now()
    db.commit()
    db.add(Activity(message=f"Approved Short #{clip.id}: \"{clip.selected_title}\" for publication.", level="success"))
    db.commit()
    return serialize_clip(clip)

@app.post("/api/clips/{clip_id}/reject")
def reject_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    clip.status = "rejected"
    db.commit()
    db.add(Activity(message=f"Rejected Short #{clip.id}: \"{clip.selected_title}\"", level="warning"))
    db.commit()
    return serialize_clip(clip)

@app.delete("/api/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    if clip.rendered_video_name:
        (GENERATED_DIR / clip.rendered_video_name).unlink(missing_ok=True)
    if clip.srt_name:
        (GENERATED_DIR / clip.srt_name).unlink(missing_ok=True)
    if clip.ass_name:
        (GENERATED_DIR / clip.ass_name).unlink(missing_ok=True)
    if clip.thumbnail_name:
        (THUMBNAILS_DIR / clip.thumbnail_name).unlink(missing_ok=True)
    db.delete(clip)
    db.commit()

@app.post("/api/clips/clear-published")
def clear_published_clips(db: Session = Depends(get_db)):
    published_clips = db.scalars(select(Clip).where(Clip.status == "published")).all()
    count = 0
    for clip in published_clips:
        if clip.rendered_video_name:
            (GENERATED_DIR / clip.rendered_video_name).unlink(missing_ok=True)
        if clip.srt_name:
            (GENERATED_DIR / clip.srt_name).unlink(missing_ok=True)
        if clip.ass_name:
            (GENERATED_DIR / clip.ass_name).unlink(missing_ok=True)
        if clip.thumbnail_name:
            (THUMBNAILS_DIR / clip.thumbnail_name).unlink(missing_ok=True)
        db.delete(clip)
        count += 1
    db.commit()
    db.add(Activity(message=f"Cleared {count} published video(s) from local storage.", level="info"))
    db.commit()
    return {"ok": True, "deleted_count": count}

@app.post("/api/clips/open-folder")
def open_rendered_folder():
    folder = GENERATED_DIR / "series"
    if not folder.exists():
        folder = GENERATED_DIR
    if os.name == 'nt':
        os.startfile(str(folder))
    return {"ok": True, "path": str(folder)}

# Media Serving & Downloads
@app.get("/api/media/originals/{filename}")
def stream_original(filename: str):
    p = ORIGINALS_DIR / filename
    if not p.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(p, media_type="video/mp4")

@app.get("/api/media/generated/{filename:path}")
def stream_generated(filename: str):
    p = GENERATED_DIR / filename
    if not p.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(p, media_type="video/mp4")

@app.get("/api/media/thumbnails/{filename}")
def stream_thumbnail(filename: str):
    p = THUMBNAILS_DIR / filename
    if not p.exists():
        raise HTTPException(404, "Thumbnail not found")
    return FileResponse(p, media_type="image/jpeg")

@app.get("/api/clips/{clip_id}/download")
def download_clip(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip or not clip.rendered_video_name:
        raise HTTPException(404, "Rendered video not found")
    p = GENERATED_DIR / clip.rendered_video_name
    if not p.exists():
        raise HTTPException(404, "Video file does not exist on disk")
    clean_title = "".join(c for c in clip.selected_title if c.isalnum() or c in (" ", "-", "_")).strip() or f"short_{clip.id}"
    return FileResponse(p, media_type="video/mp4", filename=f"{clean_title}.mp4")

@app.get("/api/clips/{clip_id}/subtitles")
def download_subtitles(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip or not clip.srt_name:
        raise HTTPException(404, "Subtitles not found")
    p = GENERATED_DIR / clip.srt_name
    if not p.exists():
        raise HTTPException(404, "Subtitles file does not exist on disk")
    clean_title = "".join(c for c in clip.selected_title if c.isalnum() or c in (" ", "-", "_")).strip() or f"short_{clip.id}"
    return FileResponse(p, media_type="text/plain", filename=f"{clean_title}.srt")

# Publishing & Exports
@app.post("/api/clips/{clip_id}/export")
def export_clip(clip_id: int, db: Session = Depends(get_db)):
    try:
        bundle = export_clip_bundle(db, clip_id)
        return {"ok": True, "bundle": bundle}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

class PublishPayload(BaseModel):
    privacy_status: str = "public"
    scheduled_at: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    refresh_token: str | None = None

class ReschedulePayload(BaseModel):
    scheduled_at: str

@app.post("/api/clips/{clip_id}/publish")
def publish_clip(clip_id: int, payload: PublishPayload, db: Session = Depends(get_db)):
    try:
        res = publish_to_youtube(
            db=db,
            clip_id=clip_id,
            privacy_status=payload.privacy_status,
            scheduled_at=payload.scheduled_at,
            client_id=payload.client_id,
            client_secret=payload.client_secret,
            refresh_token=payload.refresh_token
        )
        return res
    except YouTubeUploadLimitExceeded as exc:
        clip = db.get(Clip, clip_id)
        if clip:
            clip.status = "scheduled"
            if payload.scheduled_at:
                try:
                    clip.scheduled_at = datetime.fromisoformat(payload.scheduled_at.replace("Z", "+00:00"))
                except Exception:
                    pass
            db.commit()
            db.add(Activity(
                message=f"YouTube daily limit reached for Short #{clip.id}. Scheduled locally on ClipRush Calendar with file preserved.",
                level="warning"
            ))
            db.commit()
        return {
            "status": "scheduled",
            "upload_limit_hit": True,
            "message": "YouTube daily upload limit reached on your channel (~5-10 videos/day limit on standard accounts). Short is scheduled on your ClipRush Release Calendar with local file preserved.",
            "studio_url": "https://studio.youtube.com",
            "scheduled_at": payload.scheduled_at
        }
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"YouTube upload error: {exc}") from exc

@app.post("/api/clips/{clip_id}/reschedule")
def reschedule_clip_endpoint(clip_id: int, payload: ReschedulePayload, db: Session = Depends(get_db)):
    try:
        res = reschedule_youtube_video(
            db=db,
            clip_id=clip_id,
            new_scheduled_at=payload.scheduled_at
        )
        return res
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"YouTube reschedule error: {exc}") from exc

# Settings Endpoints
@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    settings_rows = db.scalars(select(StudioSetting)).all()
    settings_dict = {s.key: s.value for s in settings_rows}
    r_tok = settings_dict.get("google_refresh_token") or settings_dict.get("youtube_refresh_token") or os.getenv("CLIPRUSH_GOOGLE_REFRESH_TOKEN", "")
    has_yt = bool(
        (os.getenv("CLIPRUSH_GOOGLE_CLIENT_ID") or settings_dict.get("google_client_id") or settings_dict.get("youtube_client_id"))
        and r_tok
    )
    ig_acc = settings_dict.get("instagram_account_id") or os.getenv("CLIPRUSH_INSTAGRAM_ACCOUNT_ID", "")
    ig_tok = settings_dict.get("instagram_access_token") or os.getenv("CLIPRUSH_INSTAGRAM_ACCESS_TOKEN", "")
    has_ig = bool(ig_acc and ig_tok)
    b2_ep = settings_dict.get("b2_endpoint") or os.getenv("CLIPRUSH_B2_ENDPOINT", "")
    b2_key = settings_dict.get("b2_key_id") or os.getenv("CLIPRUSH_B2_KEY_ID", "")
    b2_sec = settings_dict.get("b2_application_key") or os.getenv("CLIPRUSH_B2_APPLICATION_KEY", "")
    b2_bkt = settings_dict.get("b2_bucket_name") or os.getenv("CLIPRUSH_B2_BUCKET_NAME", "")
    b2_pub = settings_dict.get("b2_public_base_url") or os.getenv("CLIPRUSH_B2_PUBLIC_BASE_URL", "")
    return {
        "whisper_model": settings_dict.get("whisper_model", "base"),
        "compute_device": settings_dict.get("compute_device", "auto"),
        "default_category": settings_dict.get("default_category", "GTA 6"),
        "crop_preset": settings_dict.get("crop_preset", "blur_fill"),
        "subtitle_style": settings_dict.get("subtitle_style", "bold_yellow"),
        "google_client_id": settings_dict.get("google_client_id") or settings_dict.get("youtube_client_id") or os.getenv("CLIPRUSH_GOOGLE_CLIENT_ID", ""),
        "google_refresh_token": "••••••••••••••••" if r_tok else "",
        "youtube_configured": has_yt,
        "instagram_account_id": ig_acc,
        "instagram_access_token": "••••••••••••••••" if ig_tok else "",
        "instagram_default_tags": settings_dict.get("instagram_default_tags", "#GTA6 #GTA6Gameplay #ViceCity #Gaming #Reels #Shorts #Playthrough"),
        "instagram_configured": has_ig,
        "b2_endpoint": b2_ep,
        "b2_key_id": b2_key,
        "b2_application_key": "••••••••••••••••" if b2_sec else "",
        "b2_bucket_name": b2_bkt,
        "b2_public_base_url": b2_pub,
        "b2_configured": bool(b2_ep and b2_key and b2_sec and b2_bkt)
    }

@app.post("/api/youtube/authorize")
def trigger_youtube_auth():
    script_path = ROOT / "scripts" / "auth_youtube.py"
    if not script_path.exists():
        raise HTTPException(404, "auth_youtube.py not found")
    subprocess.Popen([sys.executable, str(script_path)])
    return {"ok": True, "message": "Google authorization launched in your browser!"}

class SettingsUpdatePayload(BaseModel):
    whisper_model: str | None = None
    compute_device: str | None = None
    default_category: str | None = None
    crop_preset: str | None = None
    subtitle_style: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_refresh_token: str | None = None
    instagram_account_id: str | None = None
    instagram_access_token: str | None = None
    instagram_default_tags: str | None = None
    b2_endpoint: str | None = None
    b2_key_id: str | None = None
    b2_application_key: str | None = None
    b2_bucket_name: str | None = None
    b2_public_base_url: str | None = None

@app.post("/api/settings")
def save_settings(payload: SettingsUpdatePayload, db: Session = Depends(get_db)):
    for key, val in payload.model_dump().items():
        if val is not None:
            if isinstance(val, str) and val.startswith("••••"):
                continue
            setting = db.get(StudioSetting, key)
            if not setting:
                setting = StudioSetting(key=key, value=val)
                db.add(setting)
            else:
                setting.value = val
    db.commit()
    db.add(Activity(message="Updated studio settings.", level="info"))
    db.commit()
    return {"ok": True}

# Stream Series / Serial Splitter Endpoints
class CreateSeriesPayload(BaseModel):
    video_id: int
    title: str | None = None
    batch_size: int = 20
    clip_min_duration: float = 50.0
    clip_max_duration: float = 180.0

class GenerateSeriesBatchPayload(BaseModel):
    batch_size: int = 20
    min_dur: float = 50.0
    max_dur: float = 180.0
    target_clip_seconds: float = 75.0

class RenderSeriesSetPayload(BaseModel):
    burn_subtitles: bool = True

@app.get("/api/series")
def list_all_series(db: Session = Depends(get_db)):
    series_list = db.scalars(select(StreamSeries).order_by(StreamSeries.created_at.desc())).all()
    return [serialize_series(db, s) for s in series_list]

@app.post("/api/series", status_code=201)
def create_series_endpoint(payload: CreateSeriesPayload, db: Session = Depends(get_db)):
    try:
        s = create_or_get_series(db, payload.video_id, payload.title)
        return serialize_series(db, s)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.get("/api/series/{series_id}")
def get_series_endpoint(series_id: int, db: Session = Depends(get_db)):
    s = db.get(StreamSeries, series_id)
    if not s:
        raise HTTPException(404, "Stream series not found")
    return serialize_series(db, s)

@app.post("/api/series/{series_id}/generate-batch", status_code=201)
def generate_series_batch_endpoint(
    series_id: int,
    payload: GenerateSeriesBatchPayload = GenerateSeriesBatchPayload(),
    db: Session = Depends(get_db)
):
    try:
        clips = generate_series_batch(
            db=db,
            series_id=series_id,
            batch_size=payload.batch_size,
            min_dur=payload.min_dur,
            max_dur=payload.max_dur,
            target_clip_seconds=payload.target_clip_seconds
        )
        return {
            "ok": True,
            "clips_count": len(clips),
            "parts_range": f"Parts {clips[0].series_part_number}–{clips[-1].series_part_number}",
            "set_number": clips[0].series_set_number,
            "clips": [serialize_clip(c) for c in clips]
        }
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.get("/api/series/{series_id}/clips")
def list_series_clips_endpoint(
    series_id: int,
    set_number: int | None = None,
    db: Session = Depends(get_db)
):
    stmt = select(Clip).where(Clip.series_id == series_id).order_by(Clip.series_part_number.asc())
    if set_number:
        stmt = stmt.where(Clip.series_set_number == set_number)
    clips = db.scalars(stmt).all()
    return [serialize_clip(c) for c in clips]

@app.post("/api/series/{series_id}/render-set/{set_number}")
def render_series_set_endpoint(
    series_id: int,
    set_number: int,
    payload: RenderSeriesSetPayload = RenderSeriesSetPayload(),
    db: Session = Depends(get_db)
):
    clips = db.scalars(
        select(Clip).where(Clip.series_id == series_id, Clip.series_set_number == set_number)
    ).all()
    if not clips:
        raise HTTPException(404, f"No clips found for Set #{set_number}")

    active_jobs = db.scalars(
        select(Job.clip_id).where(Job.clip_id.isnot(None), Job.status.in_(["queued", "running"]))
    ).all()
    active_clip_ids = set(active_jobs)

    submitted = 0
    for c in clips:
        is_rendered = bool(c.rendered_video_name and (GENERATED_DIR / c.rendered_video_name).exists())
        if not is_rendered:
            if c.id in active_clip_ids:
                stale_jobs = db.scalars(
                    select(Job).where(Job.clip_id == c.id, Job.status.in_(["queued", "running"]))
                ).all()
                for sj in stale_jobs:
                    sj.status = "cancelled"
            c.burn_subtitles = payload.burn_subtitles
            c.status = "rendering"
            enqueue_job("render_short", video_id=c.video_id, clip_id=c.id)
            submitted += 1
    db.commit()
    return {
        "ok": True,
        "set_number": set_number,
        "total_clips": len(clips),
        "submitted_for_render": submitted
    }

@app.post("/api/series/{series_id}/trim-published")
def trim_published_stream_endpoint(series_id: int, db: Session = Depends(get_db)):
    try:
        res = trim_published_stream_head(db, series_id)
        return res
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc

class ScheduleSeriesSetPayload(BaseModel):
    start_date: str
    morning_time: str = "06:30"
    evening_time: str = "19:30"
    timezone_offset_minutes: int | None = None

@app.post("/api/series/{series_id}/schedule-set/{set_number}")
def schedule_series_set_endpoint(
    series_id: int,
    set_number: int,
    payload: ScheduleSeriesSetPayload,
    db: Session = Depends(get_db)
):
    from datetime import timedelta
    clips = db.scalars(
        select(Clip).where(Clip.series_id == series_id, Clip.series_set_number == set_number).order_by(Clip.series_part_number.asc())
    ).all()
    if not clips:
        raise HTTPException(404, f"No clips found for Set #{set_number}")

    try:
        base_date = datetime.strptime(payload.start_date, "%Y-%m-%d").date()
    except Exception as exc:
        raise HTTPException(400, f"Invalid start_date format, expected YYYY-MM-DD: {exc}") from exc

    results = []
    errors = []
    upload_limit_hit = False

    for idx, c in enumerate(clips):
        day_offset = idx // 2
        is_evening = (idx % 2) == 1
        slot_time_str = payload.evening_time if is_evening else payload.morning_time
        slot_date = base_date + timedelta(days=day_offset)

        try:
            h, m = [int(p) for p in slot_time_str.split(":")[:2]]
        except Exception:
            h, m = (19, 0) if is_evening else (9, 0)

        local_dt = datetime(slot_date.year, slot_date.month, slot_date.day, h, m, 0)

        # Correct for client browser timezone (e.g. -330 for IST UTC+5:30)
        if payload.timezone_offset_minutes is not None:
            utc_dt = local_dt + timedelta(minutes=payload.timezone_offset_minutes)
        else:
            utc_dt = local_dt

        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
        slot_dt_str = utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        slot_dt = utc_dt

        if c.status == "scheduled" and c.youtube_id:
            try:
                res = reschedule_youtube_video(db, c.id, slot_dt_str)
                results.append({"clip_id": c.id, "part_number": c.series_part_number, "status": "rescheduled", "scheduled_at": slot_dt_str, "studio_url": res.get("studio_url")})
            except Exception as exc:
                errors.append(f"Part #{c.series_part_number}: {exc}")
        elif (c.status in ("ready", "approved") or c.rendered_video_name):
            c.status = "approved"
            db.commit()

            if upload_limit_hit:
                # Quota was already hit on an earlier clip in this batch; preserve local schedule and file
                c.scheduled_at = slot_dt
                c.status = "scheduled"
                db.commit()
                results.append({
                    "clip_id": c.id,
                    "part_number": c.series_part_number,
                    "status": "local_scheduled",
                    "scheduled_at": slot_dt_str,
                    "studio_url": "https://studio.youtube.com",
                    "note": "Local schedule set (YouTube quota limit reached; file preserved on disk)"
                })
                continue

            try:
                res = publish_to_youtube(db, c.id, scheduled_at=slot_dt_str)
                results.append({
                    "clip_id": c.id,
                    "part_number": c.series_part_number,
                    "status": "scheduled",
                    "scheduled_at": slot_dt_str,
                    "studio_url": res.get("studio_url")
                })
            except YouTubeUploadLimitExceeded:
                upload_limit_hit = True
                c.scheduled_at = slot_dt
                c.status = "scheduled"
                db.commit()
                results.append({
                    "clip_id": c.id,
                    "part_number": c.series_part_number,
                    "status": "local_scheduled",
                    "scheduled_at": slot_dt_str,
                    "studio_url": "https://studio.youtube.com",
                    "note": "Local schedule set (YouTube quota limit reached; file preserved on disk)"
                })
            except Exception as exc:
                errors.append(f"Part #{c.series_part_number}: {exc}")
        else:
            errors.append(f"Part #{c.series_part_number} is '{c.status}' (render first).")

    import math
    days_count = math.ceil(len(clips) / 2)
    return {
        "ok": len(results) > 0,
        "set_number": set_number,
        "clip_count": len(clips),
        "days_count": days_count,
        "scheduled_count": len(results),
        "upload_limit_hit": upload_limit_hit,
        "message": (
            f"Set #{set_number} ({len(results)}/{len(clips)} parts) scheduled! (YouTube daily upload limit reached on your channel; remaining clips are scheduled on your local Release Calendar with rendered files ready to upload)"
            if upload_limit_hit else
            f"Successfully scheduled all {len(results)} parts across {days_count} days on YouTube Cloud!"
        ),
        "scheduled_items": results,
        "errors": errors
    }

# ==========================================
# INSTAGRAM REELS ENDPOINTS
# ==========================================
class InstagramPublishPayload(BaseModel):
    caption: str | None = None
    scheduled_at: str | None = None

@app.get("/api/instagram/status")
def get_instagram_status_endpoint(db: Session = Depends(get_db)):
    settings = get_instagram_settings(db)
    conn = test_instagram_connection(db)
    return {
        "configured": bool(settings.get("account_id") and settings.get("access_token")),
        "account_id": settings.get("account_id"),
        "default_tags": settings.get("default_tags"),
        "connection": conn
    }

@app.post("/api/instagram/test-connection")
def test_instagram_connection_endpoint(db: Session = Depends(get_db)):
    return test_instagram_connection(db)

@app.post("/api/instagram/test-b2")
def test_b2_connection_endpoint(db: Session = Depends(get_db)):
    return test_b2_connection(db)

@app.get("/api/instagram/reels")
def get_instagram_reels_endpoint(db: Session = Depends(get_db)):
    clips = db.scalars(
        select(Clip).where(
            Clip.instagram_status.in_(["scheduled", "published"]) | (Clip.instagram_scheduled_at.isnot(None))
        ).order_by(Clip.instagram_scheduled_at.asc())
    ).all()
    results = []
    settings = get_instagram_settings(db)
    for c in clips:
        results.append({
            "id": c.id,
            "title": c.selected_title,
            "duration_seconds": c.duration_seconds,
            "series_part_number": c.series_part_number,
            "series_set_number": c.series_set_number,
            "status": c.instagram_status or "scheduled",
            "scheduled_at": c.instagram_scheduled_at.isoformat() if c.instagram_scheduled_at else None,
            "instagram_media_id": c.instagram_media_id,
            "instagram_url": c.instagram_url,
            "thumbnail_name": c.thumbnail_name,
            "caption": format_instagram_caption(c, settings.get("default_tags") or ""),
            "has_rendered_video": bool(c.rendered_video_name and (GENERATED_DIR / c.rendered_video_name).exists()),
            "video_url": f"/api/media/generated/{c.rendered_video_name}" if c.rendered_video_name else None
        })
    return results

@app.post("/api/instagram/schedule-set/{series_id}/{set_number}")
def schedule_instagram_set_endpoint(
    series_id: int,
    set_number: int,
    payload: ScheduleSeriesSetPayload,
    db: Session = Depends(get_db)
):
    try:
        res = schedule_instagram_series_set(
            db=db,
            series_id=series_id,
            set_number=set_number,
            start_date=payload.start_date,
            morning_time=payload.morning_time,
            evening_time=payload.evening_time,
            timezone_offset_minutes=payload.timezone_offset_minutes
        )
        return res
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Instagram scheduling failed: {exc}") from exc

@app.post("/api/clips/{clip_id}/instagram-publish")
def publish_single_instagram_reel_endpoint(
    clip_id: int,
    payload: InstagramPublishPayload,
    db: Session = Depends(get_db)
):
    try:
        res = publish_or_schedule_instagram_reel(
            db=db,
            clip_id=clip_id,
            caption=payload.caption,
            scheduled_at=payload.scheduled_at
        )
        return res
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Instagram publish failed: {exc}") from exc

@app.get("/api/clips/{clip_id}/instagram-package")
def export_instagram_package_endpoint(clip_id: int, db: Session = Depends(get_db)):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(404, "Clip not found")
    settings = get_instagram_settings(db)
    caption = format_instagram_caption(clip, settings.get("default_tags") or "")
    return {
        "clip_id": clip.id,
        "title": clip.selected_title,
        "caption": caption,
        "tags": settings.get("default_tags"),
        "aspect_ratio": "9:16 (1080x1920 HD)",
        "duration_seconds": clip.duration_seconds,
        "video_url": f"/api/media/generated/{clip.rendered_video_name}" if clip.rendered_video_name else None,
        "meta_business_url": "https://business.facebook.com/latest/reels_composer"
    }
