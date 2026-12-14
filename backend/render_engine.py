import logging
import os
import random
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .config import DATA_DIR, GENERATED_DIR, ROOT, THUMBNAILS_DIR

logger = logging.getLogger("cliprush.render_engine")

def get_ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("FFmpeg is not available on PATH.")
    return binary

def format_timestamp_srt(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"

def format_timestamp_ass(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"

def generate_srt(segments_or_words: list[dict[str, Any]], clip_start: float, clip_end: float, out_path: Path) -> Path:
    """Generate punchy 2-4 word chunked SRT subtitles normalized to clip start."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = _extract_word_chunks(segments_or_words, clip_start, clip_end)
    lines = []
    for idx, chunk in enumerate(chunks, 1):
        s_time = format_timestamp_srt(chunk["start"])
        e_time = format_timestamp_srt(chunk["end"])
        text = chunk["text"].upper()
        lines.append(f"{idx}\n{s_time} --> {e_time}\n{text}\n")
    
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path

def generate_ass(
    segments_or_words: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    out_path: Path,
    style_preset: str = "bold_yellow",
    part_badge: str | None = None
) -> Path:
    """
    Generate viral 9:16 Shorts stylized ASS subtitles with bold font,
    high-contrast outline, and lower-third position with optional Part Badge.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = _extract_word_chunks(segments_or_words, clip_start, clip_end)

    # Style definitions
    # PrimaryColour: &HAABBGGRR (Alpha, Blue, Green, Red)
    if style_preset == "neon_cyan":
        primary = "&H00FFFF00" # Cyan
        outline = "&H00000000" # Black
    elif style_preset == "classic_white":
        primary = "&H00FFFFFF" # White
        outline = "&H00000000"
    else: # bold_yellow
        primary = "&H0000E5FF" # Vibrant Gold / Yellow
        outline = "&H00000000"

    header = f"""[Script Info]
Title: ClipRush Shorts Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ShortsViral,Arial,64,{primary},&H000000FF,{outline},&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,60,60,420,1
Style: PartBadge,Arial,52,&H0000E5FF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,8,40,40,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    if part_badge:
        total_clip_sec = max(1.0, clip_end - clip_start)
        badge_end = format_timestamp_ass(total_clip_sec)
        events.append(f"Dialogue: 1,0:00:00.00,{badge_end},PartBadge,,0,0,0,,★ {part_badge.upper()} ★")

    for chunk in chunks:
        s_time = format_timestamp_ass(chunk["start"])
        e_time = format_timestamp_ass(chunk["end"])
        text = chunk["text"].upper()
        events.append(f"Dialogue: 0,{s_time},{e_time},ShortsViral,,0,0,0,,{text}")

    content = header + "\n".join(events) + "\n"
    out_path.write_text(content, encoding="utf-8")
    return out_path

def extract_clip_subtitles_precise(
    source_video_path: Path,
    start_seconds: float,
    duration_seconds: float
) -> list[dict[str, Any]]:
    """
    Extract high-precision word-level timestamps directly from the clip audio slice.
    This guarantees 100% audio-visual synchronization without subtitle lag.
    """
    from .ai_engine import run_whisper_transcription
    ffmpeg_bin = get_ffmpeg()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_wav = DATA_DIR / f"temp_sync_{int(time.time()*1000)}_{random.randint(100, 999)}.wav"

    try:
        cmd = [
            ffmpeg_bin, "-y",
            "-ss", str(start_seconds),
            "-t", str(duration_seconds),
            "-i", str(source_video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(temp_wav)
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not temp_wav.exists():
            return []

        transcription = run_whisper_transcription(temp_wav, model_size="base", device_pref="auto")
        words = []
        for s in transcription.get("segments", []):
            for w in s.get("words", []):
                words.append({
                    "word": w["word"].strip(),
                    "start": round(w["start"], 2),
                    "end": round(w["end"], 2)
                })
        return words
    except Exception as exc:
        logger.warning("Precise subtitle extraction fallback due to: %s", exc)
        return []
    finally:
        temp_wav.unlink(missing_ok=True)

def _extract_word_chunks(
    segments_or_words: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    words_per_chunk: int = 3
) -> list[dict[str, Any]]:
    all_words = []
    dur_total = max(0.5, clip_end - clip_start)

    for item in segments_or_words:
        if "word" in item and "start" in item and "end" in item:
            # Direct word item from precise audio transcription
            w_start = item["start"]
            w_end = item["end"]
            # If timestamps are already relative to clip 0.0 (w_start < dur_total + 1.0 and clip_start > 0):
            if w_end <= dur_total + 2.0 and (w_start < clip_start or clip_start == 0.0):
                rel_s = max(0.0, min(dur_total, w_start))
                rel_e = max(rel_s + 0.1, min(dur_total, w_end))
            else:
                rel_s = max(0.0, min(dur_total, w_start - clip_start))
                rel_e = max(rel_s + 0.1, min(dur_total, w_end - clip_start if w_end > clip_start else w_end))
            all_words.append({
                "word": item["word"],
                "start": rel_s,
                "end": rel_e
            })
        elif "words" in item and item["words"]:
            for w in item["words"]:
                if clip_start <= w["start"] <= clip_end:
                    all_words.append({
                        "word": w["word"],
                        "start": max(0.0, w["start"] - clip_start),
                        "end": max(0.0, min(dur_total, w["end"] - clip_start if w["end"] > clip_start else w["end"]))
                    })
        elif "start" in item and "end" in item and "text" in item:
            # Segment level fallback
            if item["end"] >= clip_start and item["start"] <= clip_end:
                seg_words = item["text"].split()
                if seg_words:
                    s = max(0.0, item["start"] - clip_start)
                    e = max(s + 0.2, min(dur_total, item["end"] - clip_start if item["end"] > clip_start else item["end"]))
                    dur = max(0.1, (e - s) / len(seg_words))
                    for i, sw in enumerate(seg_words):
                        all_words.append({
                            "word": sw,
                            "start": s + (i * dur),
                            "end": s + ((i + 1) * dur)
                        })

    if not all_words:
        return []

    # Group into punchy 2-4 word chunks with synchronized timing
    chunks = []
    for i in range(0, len(all_words), words_per_chunk):
        group = all_words[i:i + words_per_chunk]
        s_t = max(0.0, round(group[0]["start"] - 0.05, 2)) # 50ms early onset eliminates lag
        e_t = round(group[-1]["end"] + 0.15, 2) # 150ms hold gives comfortable reading time
        e_t = max(s_t + 0.5, min(dur_total, e_t))
        chunks.append({
            "text": " ".join(w["word"] for w in group),
            "start": s_t,
            "end": e_t
        })
    return chunks

def render_vertical_short(
    source_video_path: Path,
    start_seconds: float,
    end_seconds: float,
    out_video_path: Path,
    ass_subtitle_path: Path | None = None,
    crop_preset: str = "adaptive_tracking"
) -> Path:
    """
    Render 1080x1920 vertical 9:16 Shorts MP4 with pristine audio and optional
    burned-in stylized subtitles.
    Supports:
    - 'adaptive_tracking': AI character-focused framing (Style 1 Fullscreen Crop by default,
      auto-switching to Style 3 Stacked Split-Screen when both characters are far apart).
    - 'center_crop': Static center 9:16 crop.
    - 'blur_fill': Blurred background with original 16:9 foreground.
    """
    ffmpeg_bin = get_ffmpeg()
    out_video_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.5, end_seconds - start_seconds)

    # Convert paths to relative to current directory for safe FFmpeg filter parsing on Windows
    try:
        rel_sub_path = str(ass_subtitle_path.relative_to(ROOT)).replace("\\", "/") if ass_subtitle_path else None
    except Exception:
        rel_sub_path = str(ass_subtitle_path).replace("\\", "/") if ass_subtitle_path else None

    # Construct video filter complex
    if crop_preset in ("adaptive_tracking", "character_focus", "auto"):
        try:
            from .character_tracker import analyze_clip_framing
            framing = analyze_clip_framing(source_video_path, start_seconds, duration)
        except Exception as exc:
            logger.warning("Character tracking failed, falling back to center crop: %s", exc)
            framing = {"framing_mode": "smart_crop", "crop_x_norm": 0.5}

        if framing.get("framing_mode") == "stacked_split":
            # Style 3: Stacked Split-Screen (Character 1 Top, Character 2 Bottom)
            norm1 = framing.get("char1_x_norm", 0.3)
            norm2 = framing.get("char2_x_norm", 0.7)
            base_filter = (
                f"[0:v]crop=w=min(iw\\,ih*9/8):h=ih:x=max(0\\,min(iw-ih*9/8\\,iw*{norm1:.4f}-ih*9/16)):y=0,scale=1080:960[top];"
                f"[0:v]crop=w=min(iw\\,ih*9/8):h=ih:x=max(0\\,min(iw-ih*9/8\\,iw*{norm2:.4f}-ih*9/16)):y=0,scale=1080:960[bot];"
                f"[top][bot]vstack[v0]"
            )
            last_out = "[v0]"
        else:
            # Style 1: Full-Screen Smart Crop centered dynamically on the active character
            norm_x = framing.get("crop_x_norm", 0.5)
            base_filter = (
                f"[0:v]crop=w=ih*9/16:h=ih:x=max(0\\,min(iw-ih*9/16\\,iw*{norm_x:.4f}-ih*9/32)):y=0,scale=1080:1920[v0]"
            )
            last_out = "[v0]"
    elif crop_preset == "center_crop":
        base_filter = "[0:v]scale=-2:1920,crop=1080:1920[v0]"
        last_out = "[v0]"
    else: # blur_fill
        base_filter = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
            "[0:v]scale=1080:-2[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2[v0]"
        )
        last_out = "[v0]"

    filter_complex = base_filter
    if rel_sub_path and Path(rel_sub_path).exists():
        escaped_sub = str(rel_sub_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        filter_complex += f";{last_out}ass='{escaped_sub}'[vfinal]"
        map_out = "[vfinal]"
    else:
        map_out = last_out

    cmd = [
        ffmpeg_bin, "-y",
        "-ss", str(start_seconds),
        "-t", str(duration),
        "-i", str(source_video_path),
        "-filter_complex", filter_complex,
        "-map", map_out,
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_video_path)
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        # If subtitle filter caused an issue, retry without burning subtitles
        if rel_sub_path:
            cmd_fallback = [
                ffmpeg_bin, "-y",
                "-ss", str(start_seconds),
                "-t", str(duration),
                "-i", str(source_video_path),
                "-filter_complex", base_filter,
                "-map", last_out,
                "-map", "0:a?",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "20",
                "-c:a", "aac",
                "-b:a", "192k",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_video_path)
            ]
            res2 = subprocess.run(cmd_fallback, capture_output=True, text=True)
            if res2.returncode != 0:
                raise RuntimeError(f"Rendering failed: {res2.stderr}")
        else:
            raise RuntimeError(f"Rendering failed: {res.stderr}")

    return out_video_path

def extract_thumbnail(video_path: Path, timestamp: float, out_thumbnail_path: Path) -> Path:
    """Extract a crisp JPEG thumbnail frame at the specified second."""
    ffmpeg_bin = get_ffmpeg()
    out_thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin, "-y",
        "-ss", str(timestamp),
        "-i", str(video_path),
        "-vframes", "1",
        "-q:v", "2",
        str(out_thumbnail_path)
    ]
    subprocess.run(cmd, capture_output=True, text=True)
    return out_thumbnail_path
