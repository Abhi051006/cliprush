"""
ClipRush Serial Stream Splitter & Batch Slicing Engine
Designed for multi-hour and 29-hour long streams.
Slices continuous sequential batches (Set 1: Parts 1–20, Set 2: Parts 21–40, etc.)
with zero overlap, customizable clip durations (50s to 180s), and automated disk cleanup.
"""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import ORIGINALS_DIR, SERIES_DIR
from .models import Activity, Clip, StreamSeries, Video

logger = logging.getLogger("cliprush.series")

def now():
    return datetime.now(timezone.utc)

def format_hms(seconds: float) -> str:
    """Format seconds into HH:MM:SS or MM:SS."""
    s = int(round(seconds))
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"

def sanitize_series_folder_name(title: str | None, series_id: int | None = None) -> str:
    """Return a safe Windows/POSIX folder name for a stream series."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (title or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        return f"series_{series_id}" if series_id is not None else "unnamed_series"
    return cleaned[:100].rstrip(" .")


def get_series_generated_dir(series: StreamSeries) -> tuple[Path, str]:
    """Return (absolute Path, relative sub_folder string) inside videos/generated/series/<series_name>."""
    folder_name = sanitize_series_folder_name(series.title, series.id)
    target_dir = SERIES_DIR / folder_name
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir, f"series/{folder_name}"


def create_or_get_series(db: Session, video_id: int, title: str | None = None) -> StreamSeries:
    """Find existing stream series for video or register a new one."""
    series = db.scalar(select(StreamSeries).where(StreamSeries.video_id == video_id))
    if series:
        get_series_generated_dir(series)
        return series

    video = db.get(Video, video_id)
    if not video:
        raise ValueError(f"Video #{video_id} not found.")

    name = title or f"{Path(video.original_name).stem} (Series)"
    series = StreamSeries(
        video_id=video.id,
        title=name,
        current_cursor=0.0,
        current_set_number=1,
        total_clips_generated=0,
        clip_min_duration=50.0,
        clip_max_duration=180.0,
        batch_size=20
    )
    db.add(series)
    db.commit()
    db.refresh(series)
    get_series_generated_dir(series)
    db.add(Activity(message=f"Created Serial Stream Series: '{series.title}' for Video #{video.id}.", level="info"))
    db.commit()
    return series

def generate_series_batch(
    db: Session,
    series_id: int,
    batch_size: int = 20,
    min_dur: float = 50.0,
    max_dur: float = 180.0,
    target_clip_seconds: float = 75.0
) -> list[Clip]:
    """
    Generate the next contiguous batch of clips (e.g. Set 1: 1–20, Set 2: 21–40).
    Every clip is contiguous with 0% overlap, between min_dur and max_dur.
    """
    series = db.get(StreamSeries, series_id)
    if not series:
        raise ValueError(f"Series #{series_id} not found.")

    video = series.video
    if not video:
        raise ValueError("Associated source video not found.")

    total_duration = video.duration_seconds or 104400.0
    start_cursor = series.current_cursor

    if start_cursor >= total_duration:
        raise ValueError(
            f"Stream is already 100% sliced to the end! (Cursor: {format_hms(start_cursor)} / {format_hms(total_duration)})"
        )

    # Clamp target duration between min_dur and max_dur
    eff_target = max(min_dur, min(max_dur, target_clip_seconds))
    set_num = series.current_set_number
    start_part = series.total_clips_generated + 1

    created_clips = []
    curr = start_cursor

    for i in range(batch_size):
        if curr >= total_duration:
            break

        remaining = total_duration - curr
        if remaining < min_dur:
            # If remaining fragment is too small, merge into previous clip if possible or clip final part
            if created_clips:
                created_clips[-1].end_seconds = round(total_duration, 2)
                created_clips[-1].duration_seconds = round(created_clips[-1].end_seconds - created_clips[-1].start_seconds, 2)
                curr = total_duration
                break
            else:
                clip_start = curr
                clip_end = total_duration
                curr = total_duration
        else:
            clip_start = curr
            dur = eff_target
            # If the fragment left after this clip would be smaller than min_dur, absorb it
            if remaining - dur < min_dur:
                dur = min(max_dur, remaining)

            clip_end = min(total_duration, curr + dur)
            curr = clip_end

        actual_dur = round(clip_end - clip_start, 2)
        part_no = start_part + i

        part_titles = [
            f"Part {part_no} | {series.title}",
            f"Part {part_no}: Exploring The Open World",
            f"GTA 6 Playthrough Episode {part_no}"
        ]

        desc = (
            f"Watch Part {part_no} of our continuous full playthrough series!\n"
            f"Uploading 2 parts daily. Subscribe to follow the journey.\n"
            f"#Shorts #GTA6 #Part{part_no} #Gaming"
        )

        clip = Clip(
            video_id=video.id,
            series_id=series.id,
            series_part_number=part_no,
            series_set_number=set_num,
            start_seconds=round(clip_start, 2),
            end_seconds=round(clip_end, 2),
            duration_seconds=actual_dur,
            score=88.0,
            score_reasons=json.dumps([
                f"Continuous Stream Series: Set #{set_num} (Part #{part_no})",
                f"Timeline: {format_hms(clip_start)} to {format_hms(clip_end)}",
                f"Compliant Short Duration: {actual_dur}s (50s–180s compliant)"
            ]),
            transcript_segment=f"Part #{part_no} ({format_hms(clip_start)} - {format_hms(clip_end)})",
            title_candidates=json.dumps(part_titles),
            selected_title=part_titles[0],
            description=desc,
            tags=f"GTA 6, GTA 6 Gameplay, Part {part_no}, Shorts, Vice City, Full Playthrough",
            tier="series",
            crop_preset="adaptive_tracking",
            burn_subtitles=True,
            status="candidate"
        )
        db.add(clip)
        created_clips.append(clip)

    if not created_clips:
        raise ValueError("No clips could be generated from the remaining stream.")

    series.current_cursor = round(curr, 2)
    series.total_clips_generated += len(created_clips)
    series.current_set_number += 1
    db.commit()

    parts_range = f"Parts {created_clips[0].series_part_number}–{created_clips[-1].series_part_number}"
    db.add(Activity(
        message=f"Generated Set #{set_num} ({parts_range}, {len(created_clips)} clips) for '{series.title}'. Stream cursor: {format_hms(series.current_cursor)}.",
        level="success"
    ))
    db.commit()

    return created_clips

def serialize_series(db: Session, series: StreamSeries) -> dict[str, Any]:
    """Serialize stream series with set statistics and progress metrics."""
    video = series.video
    total_dur = (video.duration_seconds if video else 0.0) or 1.0
    covered_pct = min(100.0, round((series.current_cursor / total_dur) * 100, 2))

    # Query all clips for this series
    clips = db.scalars(
        select(Clip).where(Clip.series_id == series.id).order_by(Clip.series_part_number.asc())
    ).all()

    # Group by set
    sets_dict: dict[int, list[Clip]] = {}
    for c in clips:
        s_num = c.series_set_number or 1
        sets_dict.setdefault(s_num, []).append(c)

    sets_summary = []
    for s_num in sorted(sets_dict.keys()):
        s_clips = sets_dict[s_num]
        p_nums = [c.series_part_number for c in s_clips if c.series_part_number is not None]
        min_p = min(p_nums) if p_nums else 0
        max_p = max(p_nums) if p_nums else 0
        published_count = sum(1 for c in s_clips if c.status == "published")
        scheduled_count = sum(1 for c in s_clips if c.status == "scheduled")
        approved_count = sum(1 for c in s_clips if c.status == "approved")
        ready_count = sum(1 for c in s_clips if c.status == "ready")

        sets_summary.append({
            "set_number": s_num,
            "parts_label": f"Parts {min_p}–{max_p}",
            "total_clips": len(s_clips),
            "published_count": published_count,
            "scheduled_count": scheduled_count,
            "approved_count": approved_count,
            "ready_count": ready_count,
            "candidate_count": len(s_clips) - published_count - scheduled_count - approved_count - ready_count,
            "start_time": format_hms(s_clips[0].start_seconds),
            "end_time": format_hms(s_clips[-1].end_seconds),
            "clip_ids": [c.id for c in s_clips]
        })

    latest_set = max(sets_dict.keys()) if sets_dict else 1
    active_set_clips = sets_dict.get(latest_set, [])

    return {
        "id": series.id,
        "video_id": series.video_id,
        "video_name": video.original_name if video else "Unknown Video",
        "video_size_mb": round((video.size_bytes or 0) / (1024 * 1024), 1) if video else 0,
        "title": series.title,
        "total_duration_seconds": total_dur,
        "total_duration_hms": format_hms(total_dur),
        "current_cursor_seconds": series.current_cursor,
        "current_cursor_hms": format_hms(series.current_cursor),
        "covered_percent": covered_pct,
        "current_set_number": series.current_set_number,
        "total_clips_generated": series.total_clips_generated,
        "batch_size": series.batch_size,
        "sets_summary": sets_summary,
        "active_set_number": latest_set,
        "active_set_count": len(active_set_clips),
        "created_at": series.created_at.isoformat() if series.created_at else None
    }

def trim_published_stream_head(db: Session, series_id: int) -> dict[str, Any]:
    """
    Safely delete the already-published stream content up to the earliest unpublished clip
    to reclaim disk space without modifying or corrupting future unclipped footage.
    """
    series = db.get(StreamSeries, series_id)
    if not series or not series.video:
        raise ValueError("Series or video not found.")

    video = series.video
    src_file = ORIGINALS_DIR / video.stored_name
    if not src_file.exists():
        raise FileNotFoundError("Source video file not found.")

    # Find all clips in this series
    clips = db.scalars(
        select(Clip).where(Clip.series_id == series.id).order_by(Clip.start_seconds.asc())
    ).all()

    # Find earliest un-uploaded clip start (not published or scheduled to YouTube)
    unpublished_clip = next((c for c in clips if c.status not in ("published", "scheduled")), None)
    if not unpublished_clip:
        # If all generated clips are published, we can trim up to series.current_cursor
        trim_up_to = series.current_cursor
    else:
        trim_up_to = unpublished_clip.start_seconds

    if trim_up_to < 60.0:
        return {
            "trimmed": False,
            "message": f"Only {format_hms(trim_up_to)} has been published so far. Trimming starts once at least 1 minute is fully published."
        }

    old_size = src_file.stat().st_size
    temp_file = ORIGINALS_DIR / f".trim_{video.id}_{int(trim_up_to)}.mp4"

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg not available.")

    # Stream copy cut (super-fast, lossless, no re-encoding)
    cmd = [
        ffmpeg_bin, "-y",
        "-ss", str(trim_up_to),
        "-i", str(src_file),
        "-c", "copy",
        str(temp_file)
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not temp_file.exists():
        temp_file.unlink(missing_ok=True)
        raise RuntimeError(f"Stream trim failed: {res.stderr}")

    new_size = temp_file.stat().st_size
    reclaimed_mb = round((old_size - new_size) / (1024 * 1024), 1)

    # Replace original file with trimmed master
    temp_file.replace(src_file)

    # Adjust start/end timestamps of all subsequent clips and the series cursor
    for c in clips:
        c.start_seconds = max(0.0, round(c.start_seconds - trim_up_to, 2))
        c.end_seconds = max(0.0, round(c.end_seconds - trim_up_to, 2))

    series.current_cursor = max(0.0, round(series.current_cursor - trim_up_to, 2))
    video.duration_seconds = max(0.0, round((video.duration_seconds or 0.0) - trim_up_to, 2))
    video.size_bytes = new_size
    db.commit()

    msg = f"Reclaimed {reclaimed_mb} MB disk space! Trimmed {format_hms(trim_up_to)} of published stream footage."
    db.add(Activity(message=msg, level="success"))
    db.commit()

    return {
        "trimmed": True,
        "reclaimed_mb": reclaimed_mb,
        "new_stream_size_mb": round(new_size / (1024 * 1024), 1),
        "message": msg
    }
