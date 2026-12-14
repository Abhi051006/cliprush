import atexit
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
from pathlib import Path
import threading
import time
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from .ai_engine import (
    analyze_audio_energy,
    detect_scene_cuts,
    extract_audio_wav,
    find_three_tier_highlight_candidates,
    run_whisper_transcription
)
from .config import DATA_DIR, GENERATED_DIR, ORIGINALS_DIR, SERIES_DIR, THUMBNAILS_DIR, TIER1_DIR, TIER2_DIR, TIER3_DIR
from .database import SessionLocal
from .models import Activity, Clip, Job, StreamSeries, Video
from .render_engine import extract_clip_subtitles_precise, extract_thumbnail, generate_ass, generate_srt, render_vertical_short
from .series_engine import get_series_generated_dir
from .services import parse_probe, ffprobe

logger = logging.getLogger("cliprush.worker")
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cliprush_worker")
_queue_paused: bool = False
_queue_pause_event = threading.Event()
_queue_pause_event.set()


def shutdown_worker_pool() -> None:
    """Shut down background worker threads cleanly on app/test exit."""
    _executor.shutdown(wait=False, cancel_futures=True)


atexit.register(shutdown_worker_pool)

def is_queue_paused() -> bool:
    return _queue_paused

def pause_queue(db: Session | None = None) -> bool:
    global _queue_paused
    _queue_paused = True
    _queue_pause_event.clear()
    logger.info("Processing queue paused.")
    if db:
        queued_jobs = db.scalars(select(Job).where(Job.status == "queued")).all()
        for j in queued_jobs:
            j.status = "paused"
            j.stage = "Paused"
        db.commit()
    return True

def resume_queue(db: Session | None = None) -> bool:
    global _queue_paused
    _queue_paused = False
    _queue_pause_event.set()
    logger.info("Processing queue resumed.")
    if db:
        paused_jobs = db.scalars(select(Job).where(Job.status == "paused")).all()
        for j in paused_jobs:
            j.status = "queued"
            j.stage = "Queued"
            _executor.submit(_process_job, j.id)
        db.commit()
    return False

def pause_single_job(db: Session, job_id: int) -> bool:
    job = db.get(Job, job_id)
    if not job or job.status in ("completed", "cancelled", "failed"):
        return False
    job.status = "paused"
    job.stage = "Paused by Creator"
    db.commit()
    return True

def resume_single_job(db: Session, job_id: int) -> bool:
    job = db.get(Job, job_id)
    if not job or job.status != "paused":
        return False
    job.status = "queued"
    job.stage = "Queued"
    db.commit()
    _executor.submit(_process_job, job.id)
    return True

def cancel_single_job(db: Session, job_id: int) -> bool:
    job = db.get(Job, job_id)
    if not job or job.status in ("completed", "cancelled"):
        return False
    job.status = "cancelled"
    job.stage = "Cancelled by Creator"
    if job.clip_id:
        clip = db.get(Clip, job.clip_id)
        if clip and clip.status == "rendering":
            clip.status = "candidate"
    db.commit()
    return True

def record_activity(db: Session, message: str, level: str = "info") -> None:
    db.add(Activity(message=message, level=level))
    db.commit()

def update_job_progress(db: Session, job_id: int, stage: str, progress: int) -> None:
    job = db.get(Job, job_id)
    if job:
        job.stage = stage
        job.progress = min(100, max(0, progress))
        db.commit()

def enqueue_job(job_type: str, video_id: int | None = None, clip_id: int | None = None) -> Job:
    """Create and queue a persistent job."""
    db = SessionLocal()
    try:
        init_status = "paused" if is_queue_paused() else "queued"
        init_stage = "Paused" if is_queue_paused() else "Queued"
        job = Job(video_id=video_id, clip_id=clip_id, job_type=job_type, status=init_status, stage=init_stage, progress=0)
        db.add(job)
        db.commit()
        db.refresh(job)
        _executor.submit(_process_job, job.id)
        return job
    finally:
        db.close()

def recover_orphaned_jobs():
    """Reset any jobs that were left running or queued across server restarts."""
    db = SessionLocal()
    try:
        active_jobs = db.scalars(select(Job).where(Job.status.in_(["running", "queued"]))).all()
        active_clips = set()
        for j in active_jobs:
            if j.clip_id and j.clip_id in active_clips:
                j.status = "cancelled"
                j.stage = "Cancelled (Duplicate)"
                continue
            if j.clip_id:
                active_clips.add(j.clip_id)

            # Prevent auto-resuming massive multi-hour Whisper jobs that block all workers
            if j.job_type == "analyze_and_clip" and j.video_id:
                v = db.get(Video, j.video_id)
                if v and v.duration_seconds and v.duration_seconds > 7200:
                    j.status = "cancelled"
                    j.stage = "Cancelled (Use Serial Splitter for long streams)"
                    continue

            j.status = "queued"
            j.stage = "Queued"
            _executor.submit(_process_job, j.id)
        db.commit()
    finally:
        db.close()

def _process_job(job_id: int):
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if not job or job.status == "cancelled":
            return

        # If queue is paused, wait until resumed (or check periodically if cancelled)
        while is_queue_paused():
            job = db.get(Job, job_id)
            if not job or job.status == "cancelled":
                return
            if job.status != "paused":
                job.status = "paused"
                job.stage = "Paused"
                db.commit()
            if _queue_pause_event.wait(timeout=1.0):
                break

        # Check if this specific job was paused
        while True:
            job = db.get(Job, job_id)
            if not job or job.status == "cancelled":
                return
            if job.status == "paused":
                time.sleep(1.0)
                continue
            break

        job.status = "running"
        job.progress = 5
        db.commit()

        if job.job_type == "validate":
            _handle_validate(db, job)
        elif job.job_type == "download_url":
            _handle_download_url(db, job)
        elif job.job_type == "analyze_and_clip":
            _handle_analyze_and_clip(db, job)
        elif job.job_type == "render_short":
            _handle_render_short(db, job)
        else:
            raise ValueError(f"Unknown job type: {job.job_type}")

        job.status = "completed"
        job.progress = 100
        job.stage = "Done"
        db.commit()
    except Exception as exc:
        logger.exception("Job %d failed: %s", job_id, exc)
        try:
            job = db.get(Job, job_id)
            if job:
                job.status = "failed"
                job.stage = "Failed"
                job.error_message = str(exc)
                if job.clip_id:
                    clip = db.get(Clip, job.clip_id)
                    if clip and clip.status == "rendering":
                        clip.status = "candidate"
                db.commit()
                record_activity(db, f"Job #{job_id} ({job.job_type}) failed: {exc}", "error")
        except Exception:
            # Job or related record was deleted mid-execution (e.g. user removed video)
            pass
    finally:
        db.close()

def _handle_validate(db: Session, job: Job):
    video = db.get(Video, job.video_id)
    if not video:
        raise ValueError("Video not found.")
    
    update_job_progress(db, job.id, "Inspecting media streams with FFprobe", 20)
    info = parse_probe(ffprobe(ORIGINALS_DIR / video.stored_name))
    if not info.get("duration_seconds"):
        raise RuntimeError("Video duration could not be determined.")

    for k, v in info.items():
        if k != "has_audio":
            setattr(video, k, v)
    video.status = "ready"
    video.progress = 100
    db.commit()
    record_activity(db, f"Validated {video.original_name} — duration {round(info['duration_seconds'], 1)}s.", "success")

def _handle_download_url(db: Session, job: Job):
    from .downloader import download_stream
    vid_id = job.video_id
    video = db.get(Video, vid_id) if vid_id else None
    if not video or not video.source_url:
        raise ValueError("Video or stream URL not found.")

    update_job_progress(db, job.id, "Connecting to stream provider (yt-dlp)...", 5)
    video.status = "downloading"
    video.progress = 5
    db.commit()

    temp_target = f".dl_{video.id}_{uuid.uuid4().hex[:8]}"

    def _progress(pct: float, stage_msg: str):
        scaled = int(5 + (pct / 100.0) * 75)
        update_job_progress(db, job.id, stage_msg, scaled)
        v = db.get(Video, vid_id)
        if v:
            v.progress = scaled
            db.commit()

    dl_path = None
    try:
        res = download_stream(
            url=video.source_url,
            output_dir=ORIGINALS_DIR,
            target_filename=temp_target,
            progress_callback=_progress
        )
        dl_path = Path(res["file_path"])

        # Compute SHA-256 deduplication
        update_job_progress(db, job.id, "Computing SHA-256 deduplication hash...", 82)
        hasher = hashlib.sha256()
        with dl_path.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                hasher.update(chunk)
        sha = hasher.hexdigest()

        # Check for duplicate video
        duplicate = db.scalar(select(Video).where(Video.sha256 == sha, Video.id != video.id))
        if duplicate:
            dl_path.unlink(missing_ok=True)
            raise ValueError(f"Duplicate content detected: Video #{duplicate.id} ('{duplicate.original_name}') already has this exact content.")

        # Rename to permanent stored_name
        final_stored_name = f"{uuid.uuid4().hex}.{res['ext']}"
        dl_path.replace(ORIGINALS_DIR / final_stored_name)

        # Inspect media streams with FFprobe
        update_job_progress(db, job.id, "Inspecting media streams with FFprobe...", 90)
        info = parse_probe(ffprobe(ORIGINALS_DIR / final_stored_name))
        if not info.get("duration_seconds"):
            raise RuntimeError("Stream duration could not be determined.")

        video.original_name = res["title"]
        video.stored_name = final_stored_name
        video.size_bytes = (ORIGINALS_DIR / final_stored_name).stat().st_size
        video.sha256 = sha
        for k, v in info.items():
            if k != "has_audio":
                setattr(video, k, v)
        video.status = "ready"
        video.progress = 100
        video.error_message = None
        db.commit()

        record_activity(db, f"Downloaded & ingested \"{video.original_name}\" ({res['uploader']}) — {round(info['duration_seconds'], 1)}s. Ready for clipping!", "success")

    except Exception as exc:
        if dl_path and dl_path.exists():
            dl_path.unlink(missing_ok=True)
        try:
            v = db.get(Video, vid_id)
            if v:
                v.status = "failed"
                v.progress = 100
                v.error_message = str(exc)
                db.commit()
                record_activity(db, f"Stream download failed for {v.source_url}: {exc}", "error")
        except Exception:
            pass
        raise

def _handle_analyze_and_clip(db: Session, job: Job):
    video = db.get(Video, job.video_id)
    if not video:
        raise ValueError("Video not found.")

    src_path = ORIGINALS_DIR / video.stored_name
    wav_path = DATA_DIR / f"{video.stored_name}.wav"

    try:
        # Step 1: Extract Audio
        update_job_progress(db, job.id, "Extracting audio for speech analysis", 15)
        extract_audio_wav(src_path, wav_path)

        # Step 2: Transcribe Speech
        update_job_progress(db, job.id, "Transcribing speech with Whisper AI (RTX GPU/CPU)", 35)
        transcription = run_whisper_transcription(wav_path, model_size="base", device_pref="auto")

        # Step 3: Analyze audio energy & scene cuts
        update_job_progress(db, job.id, "Analyzing audio intensity & scene boundaries", 60)
        energy_envelope = analyze_audio_energy(wav_path, video.duration_seconds or 60.0)
        scene_cuts = detect_scene_cuts(src_path)

        # Step 4: 3-Tier Multi-Batch Partitioning (45s to 59s per Short, Zero Overlap)
        update_job_progress(db, job.id, "Generating 3-Tier highlight and full coverage Shorts", 80)
        tiers = find_three_tier_highlight_candidates(
            video_duration=video.duration_seconds or 60.0,
            segments=transcription["segments"],
            energy_envelope=energy_envelope,
            scene_cuts=scene_cuts,
            category=video.category,
            tier1_target=8,
            tier2_target=20,
            min_dur=45.0,
            max_dur=59.0
        )

        # Step 5: Save candidate clips into database
        update_job_progress(db, job.id, "Registering generated Shorts across 3 tiers", 90)
        created_clips = []
        for tier_key in ("tier1", "tier2", "tier3"):
            for cand in tiers[tier_key]:
                clip = Clip(
                    video_id=video.id,
                    start_seconds=cand["start_seconds"],
                    end_seconds=cand["end_seconds"],
                    duration_seconds=cand["duration_seconds"],
                    score=cand["score"],
                    score_reasons=json.dumps(cand["score_reasons"]),
                    transcript_segment=cand["transcript_segment"],
                    title_candidates=json.dumps(cand["title_candidates"]),
                    selected_title=cand["selected_title"],
                    description=cand["description"],
                    tags=cand["tags"],
                    tier=tier_key,
                    crop_preset="center_crop", # Full 9:16 vertical crop without blur bars
                    status="candidate"
                )
                db.add(clip)
                db.flush()
                created_clips.append(clip)

        db.commit()
        record_activity(
            db,
            f"Generated {len(created_clips)} Shorts ({len(tiers['tier1'])} Tier 1 Best, {len(tiers['tier2'])} Tier 2, {len(tiers['tier3'])} Tier 3 Full Coverage) for {video.original_name}.",
            "success"
        )

        # Automatically enqueue renders for the top Tier 1 clips so creator can immediately preview them
        tier1_in_db = [c for c in created_clips if c.tier == "tier1"]
        for t1_clip in tier1_in_db[:3]:
            enqueue_job("render_short", video_id=video.id, clip_id=t1_clip.id)

    finally:
        wav_path.unlink(missing_ok=True)

def _handle_render_short(db: Session, job: Job):
    clip = db.get(Clip, job.clip_id)
    if not clip:
        raise ValueError("Clip not found.")
    video = db.get(Video, clip.video_id)
    if not video:
        raise ValueError("Source video not found.")

    clip.status = "rendering"
    db.commit()

    tier = clip.tier or "tier1"
    if tier == "tier2":
        target_dir = TIER2_DIR
        sub_folder = "tier2_secondary"
    elif tier == "tier3":
        target_dir = TIER3_DIR
        sub_folder = "tier3_remaining"
    elif tier == "series":
        series = db.get(StreamSeries, clip.series_id) if clip.series_id else None
        if series:
            target_dir, sub_folder = get_series_generated_dir(series)
        else:
            target_dir = SERIES_DIR
            sub_folder = "series"
    else:
        target_dir = TIER1_DIR
        sub_folder = "tier1_best"

    target_dir.mkdir(parents=True, exist_ok=True)

    src_path = ORIGINALS_DIR / video.stored_name
    base_name = f"clip_{clip.id}_{video.stored_name.split('.')[0]}"
    srt_path = target_dir / f"{base_name}.srt"
    ass_path = target_dir / f"{base_name}.ass"
    out_mp4_path = target_dir / f"{base_name}.mp4"
    thumb_path = THUMBNAILS_DIR / f"{base_name}.jpg"

    # Check whether subtitles should be burned in
    burn_subs = getattr(clip, "burn_subtitles", True)
    if burn_subs is None:
        burn_subs = True

    # Step 1: Subtitle generation
    if burn_subs:
        update_job_progress(db, job.id, "Extracting synchronized audio speech timestamps", 20)
        precise_words = extract_clip_subtitles_precise(src_path, clip.start_seconds, clip.duration_seconds)
        if not precise_words:
            precise_words = [{"text": clip.transcript_segment, "start": clip.start_seconds, "end": clip.end_seconds}]
        
        update_job_progress(db, job.id, "Generating viral 9:16 stylized subtitles", 35)
        generate_srt(precise_words, clip.start_seconds, clip.end_seconds, srt_path)
        part_badge = f"PART {clip.series_part_number}" if clip.series_part_number else None
        generate_ass(precise_words, clip.start_seconds, clip.end_seconds, ass_path, style_preset="bold_yellow", part_badge=part_badge)
        ass_to_burn = ass_path
    else:
        update_job_progress(db, job.id, "Rendering without burned-in subtitles", 25)
        if clip.transcript_segment:
            generate_srt([{"text": clip.transcript_segment, "start": clip.start_seconds, "end": clip.end_seconds}], clip.start_seconds, clip.end_seconds, srt_path)
        ass_to_burn = None

    # Step 2: Render 9:16 vertical video (Center crop, full screen fill)
    sub_info = "with subtitles" if burn_subs else "clean (no subtitles)"
    update_job_progress(db, job.id, f"Rendering 9:16 vertical Short ({sub_folder}, {sub_info})", 55)
    render_vertical_short(
        source_video_path=src_path,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        out_video_path=out_mp4_path,
        ass_subtitle_path=ass_to_burn,
        crop_preset=clip.crop_preset or "center_crop"
    )

    # Step 3: Extract thumbnail
    update_job_progress(db, job.id, "Extracting high-resolution thumbnail", 85)
    thumb_time = clip.start_seconds + min(2.0, clip.duration_seconds / 2)
    extract_thumbnail(src_path, thumb_time, thumb_path)

    # Step 4: Update clip record
    clip.rendered_video_name = f"{sub_folder}/{base_name}.mp4"
    clip.srt_name = f"{sub_folder}/{base_name}.srt"
    clip.ass_name = f"{sub_folder}/{base_name}.ass"
    clip.thumbnail_name = f"{base_name}.jpg"
    if clip.status != "approved":
        clip.status = "ready"
    db.commit()

    record_activity(db, f"Rendered 9:16 Short #{clip.id} into {sub_folder}/: \"{clip.selected_title}\"", "success")
