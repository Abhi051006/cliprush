import json
import math
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

# Disable symlink warnings on Windows
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

# Monkey-patch PyAV for compatibility with newer versions where metadata_errors was removed
try:
    import av
    _orig_av_open = av.open
    def _safe_av_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return _orig_av_open(*args, **kwargs)
    av.open = _safe_av_open
except Exception:
    pass

from .config import MODELS_DIR, ROOT

def get_ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("FFmpeg is not available on PATH.")
    return binary

def get_ffprobe() -> str:
    binary = shutil.which("ffprobe")
    if not binary:
        raise RuntimeError("FFprobe is not available on PATH.")
    return binary

def extract_audio_wav(video_path: Path, output_wav_path: Path) -> Path:
    """Extract mono 16kHz 16-bit PCM WAV for fastest and cleanest Whisper inference."""
    ffmpeg_bin = get_ffmpeg()
    output_wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin, "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        str(output_wav_path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Audio extraction failed: {res.stderr}")
    return output_wav_path

def analyze_audio_energy(audio_or_video_path: Path, duration: float, chunk_size: float = 1.0) -> list[float]:
    """
    Compute RMS audio energy envelope across 1-second buckets using FFmpeg astats.
    Returns normalized energy scores (0.0 to 1.0) for each second.
    """
    ffmpeg_bin = get_ffmpeg()
    cmd = [
        ffmpeg_bin, "-y",
        "-i", str(audio_or_video_path),
        "-vn",
        "-af", "asetnsamples=n=16000,astats=metadata=1:reset=1",
        "-f", "null", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        rms_levels = []
        for line in proc.stderr.splitlines():
            if "RMS level dB" in line or "RMS peak dB" in line:
                m = re.search(r"[-+]?[0-9]*\.?[0-9]+", line)
                if m:
                    val = float(m.group(0))
                    norm = max(0.0, min(1.0, (val + 60.0) / 60.0))
                    rms_levels.append(norm)
        if not rms_levels:
            bucket_count = max(1, int(duration))
            return [0.5] * bucket_count
        return rms_levels
    except Exception:
        bucket_count = max(1, int(duration))
        return [0.5] * bucket_count

def detect_scene_cuts(video_path: Path, threshold: float = 0.35) -> list[float]:
    """
    Detect visual scene change timestamps using FFmpeg select filter sampled at 2 fps.
    """
    ffmpeg_bin = get_ffmpeg()
    cmd = [
        ffmpeg_bin, "-i", str(video_path),
        "-filter:v", f"fps=2,select='gt(scene,{threshold})',metadata=print:file=-",
        "-f", "null", "-"
    ]
    cuts = [0.0]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        for line in proc.stderr.splitlines() + proc.stdout.splitlines():
            if "pts_time:" in line:
                m = re.search(r"pts_time:([0-9.]+)", line)
                if m:
                    cuts.append(round(float(m.group(1)), 2))
    except Exception:
        pass
    return sorted(list(set(cuts)))

_transcription_semaphore = threading.Semaphore(2)
_whisper_cache: dict[str, Any] = {}
_whisper_lock = threading.Lock()

def _can_use_cuda_cublas() -> bool:
    """
    Check if CUDA and cuBLAS library are actually available on this system.
    Prevents Windows DLL loader locks / hangs when cublas64_12.dll is missing.
    """
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() == 0:
            return False
        if os.name == "nt":
            import ctypes
            handle = ctypes.windll.kernel32.LoadLibraryW("cublas64_12.dll")
            if not handle:
                return False
        return True
    except Exception:
        return False

def get_whisper_model(model_size: str = "base", device_pref: str = "auto") -> tuple[Any, str, str]:
    """
    Return a cached, thread-safe WhisperModel instance with verified device and compute type.
    """
    from faster_whisper import WhisperModel

    can_cuda = (device_pref in ("cuda", "auto")) and _can_use_cuda_cublas()
    target_device = "cuda" if can_cuda else "cpu"
    target_compute = "float16" if can_cuda else "int8"
    cache_key = f"{model_size}_{target_device}_{target_compute}"

    with _whisper_lock:
        if cache_key not in _whisper_cache:
            try:
                _whisper_cache[cache_key] = WhisperModel(
                    model_size,
                    device=target_device,
                    compute_type=target_compute,
                    download_root=str(MODELS_DIR)
                )
            except Exception as e:
                if target_device != "cpu":
                    fallback_key = f"{model_size}_cpu_int8"
                    if fallback_key not in _whisper_cache:
                        _whisper_cache[fallback_key] = WhisperModel(
                            model_size,
                            device="cpu",
                            compute_type="int8",
                            download_root=str(MODELS_DIR)
                        )
                    return _whisper_cache[fallback_key], "cpu", "int8"
                raise e
        return _whisper_cache[cache_key], target_device, target_compute

def _run_transcription_pass(model: Any, audio_path: Path):
    with _transcription_semaphore:
        segments_gen, info = model.transcribe(
            str(audio_path),
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400)
        )
        segments_list = []
        full_text_parts = []
        for s in segments_gen:
            full_text_parts.append(s.text.strip())
            words_data = []
            if s.words:
                for w in s.words:
                    words_data.append({
                        "word": w.word.strip(),
                        "start": round(w.start, 2),
                        "end": round(w.end, 2),
                        "probability": round(w.probability, 2)
                    })
            segments_list.append({
                "id": s.id,
                "start": round(s.start, 2),
                "end": round(s.end, 2),
                "text": s.text.strip(),
                "words": words_data
            })
        return segments_list, full_text_parts, info

def run_whisper_transcription(audio_path: Path, model_size: str = "base", device_pref: str = "auto") -> dict[str, Any]:
    """
    Transcribe speech using faster-whisper with word timestamps.
    Automatically leverages CUDA if available on RTX 3050 with verified cuBLAS, falling back to CPU int8.
    """
    model, device_used, compute_used = get_whisper_model(model_size=model_size, device_pref=device_pref)
    segments_list, full_text_parts, info = _run_transcription_pass(model, audio_path)

    return {
        "language": info.language,
        "language_probability": round(info.language_probability, 2),
        "duration": round(info.duration, 2),
        "full_text": " ".join(full_text_parts),
        "segments": segments_list,
        "device_used": device_used,
        "compute_type": compute_used
    }

def generate_titles_and_metadata(
    category: str,
    transcript_snippet: str,
    tier_label: str = "Top Highlight",
    clip_index: int = 1
) -> tuple[list[str], str, list[str]]:
    """
    Generate 3 distinct, high-CTR viral Shorts titles derived directly from
    spoken dialogue in the transcript, an engaging SEO description, and
    dynamically extracted trending hashtags.
    """
    clean_cat = category.strip() or "Gaming"
    text = (transcript_snippet or "").strip()

    # Clean and split into sentences / conversational phrases
    raw_sentences = re.split(r"[.!?\n]+", text)
    sentences = [s.strip(" \"',") for s in raw_sentences if len(s.strip()) > 8]

    # Extract punchiest quote from dialogue
    quote = ""
    if sentences:
        suitable = [s for s in sentences if 10 <= len(s) <= 65]
        quote = suitable[0] if suitable else sentences[0][:60]
    
    if quote:
        quote = quote.strip(" .,!?:;\"'")
        quote = quote[0].upper() + quote[1:] if len(quote) > 1 else quote.upper()

    # Extract keywords from dialogue
    stop_words = {
        "this", "that", "there", "their", "they", "them", "what", "with", "have", "from",
        "about", "will", "would", "could", "should", "your", "going", "just", "like", "know",
        "look", "again", "really", "right", "into", "some", "here", "then", "when", "gameplay",
        "full", "footage", "video", "clip"
    }
    raw_words = re.findall(r"[A-Za-z]{4,}", text.lower())
    content_words = [w.capitalize() for w in raw_words if w not in stop_words]

    # Generate 3 distinct title candidates
    title_options = []

    if quote and len(quote) >= 8:
        # Title 1: Direct dialogue quote
        title_options.append(f'"{quote}" 😱')
        # Title 2: Conversational intrigue
        short_words = quote.split()
        short_quote = " ".join(short_words[:min(4, len(short_words))])
        title_options.append(f"When They Said '{short_quote}'... 💀")
        # Title 3: Category moment
        title_options.append(f"{clean_cat}: \"{quote}\" 🔥")
    else:
        # Fallback to high-action unique gameplay hooks
        action_hooks = [
            f"The Most Intense Escape in {clean_cat}! 🚨",
            f"Nobody Expected This in {clean_cat} 🤯",
            f"Surviving 5-Star Wanted Level in Vice City! 🚔",
            f"Fastest Getaway in {clean_cat} 4K! 🏎️💨",
            f"Wait For The Ending... ({clean_cat}) 👀",
            f"Insane 4K 60FPS Mission Gameplay | {clean_cat} ⚡",
            f"Can You Survive This Mission? ({clean_cat}) 💀",
            f"Rockstar Outdid Themselves Here! ({clean_cat}) 🔥",
            f"Vice City High-Speed Pursuit in {clean_cat}! 💨",
            f"Unbelievable Heist Scene in {clean_cat} 💎"
        ]
        pick1 = action_hooks[(clip_index * 2) % len(action_hooks)]
        pick2 = action_hooks[(clip_index * 2 + 1) % len(action_hooks)]
        pick3 = f"{clean_cat} Part #{clip_index} - Insane Moment! 💥"
        title_options = [pick1, pick2, pick3]

    # Deduplicate and enforce length under 95 chars
    title_options = [t[:95] for t in list(dict.fromkeys(title_options))]
    while len(title_options) < 3:
        title_options.append(f"Epic {clean_cat} Highlight #{clip_index + len(title_options)} 🔥")

    # Dynamic trending tags
    category_slug = "".join(ch for ch in clean_cat if ch.isalnum())
    is_gta = "gta" in category_slug.lower()
    base_tags = [
        "#Shorts",
        f"#{category_slug}",
        "#GTAVI" if is_gta else "#Gaming",
        "#ViceCity" if is_gta else "#Gameplay",
        "#TrendingShorts",
        "#ViralShorts",
        "#RockstarGames" if is_gta else "#GamingClips"
    ]

    # Add dynamic dialogue keyword tags
    keyword_tags = [f"#{w}" for w in list(dict.fromkeys(content_words))[:3] if len(w) > 3]
    tags = list(dict.fromkeys(base_tags + keyword_tags))

    # Engaging SEO description
    selected_title = title_options[0]
    description = (
        f"{selected_title}\n\n"
        f"💬 Key Dialogue:\n\"{text[:220]}{'...' if len(text) > 220 else ''}\"\n\n"
        f"🎮 Captured from {clean_cat} in full 4K 60FPS vertical format.\n"
        f"Drop a LIKE and SUBSCRIBE for daily {clean_cat} Shorts!\n\n"
        f"{' '.join(tags[:8])}"
    )

    return title_options, description, tags

def _has_overlap(s: float, e: float, occupied_ranges: list[tuple[float, float]], tolerance: float = 0.0) -> bool:
    for os_t, oe_t in occupied_ranges:
        if max(s, os_t) < min(e, oe_t) - tolerance:
            return True
    return False

def slice_gap_into_shorts(gap_start: float, gap_end: float, min_dur: float = 45.0, max_dur: float = 58.5) -> list[tuple[float, float]]:
    """Partition a continuous footage gap into 45s-58.5s non-overlapping Shorts."""
    gap_len = gap_end - gap_start
    if gap_len < min_dur:
        return []
    slices = []
    cur = gap_start
    while cur + min_dur <= gap_end:
        remaining = gap_end - cur
        if remaining <= max_dur:
            slices.append((round(cur, 2), round(gap_end, 2)))
            break
        elif remaining < min_dur * 2:
            target_slice = min(max_dur, max(min_dur, remaining / 2 if remaining / 2 >= min_dur else 52.0))
            slices.append((round(cur, 2), round(cur + target_slice, 2)))
            break
        else:
            slices.append((round(cur, 2), round(cur + 52.0, 2)))
            cur += 52.0
    return slices

def find_three_tier_highlight_candidates(
    video_duration: float,
    segments: list[dict[str, Any]],
    energy_envelope: list[float],
    scene_cuts: list[float],
    category: str = "GTA 6",
    tier1_target: int = 8,
    tier2_target: int = 20,
    min_dur: float = 45.0,
    max_dur: float = 59.0
) -> dict[str, list[dict[str, Any]]]:
    """
    3-Tier Multi-Batch Highlight and Footage Partitioning:
    - Tier 1: 5-10 highest-scoring best highlights (45s to 59s)
    - Tier 2: 20 distinct secondary highlights (45s to 59s, zero overlap with Tier 1)
    - Tier 3: All remaining footage sliced into 45s-59s non-overlapping Shorts (100% coverage)
    """
    occupied_ranges: list[tuple[float, float]] = []

    # Short videos (< 45s fallback)
    if video_duration < min_dur:
        titles, desc, tags = generate_titles_and_metadata(category, "Complete footage highlight", "Best Highlight")
        return {
            "tier1": [{
                "start_seconds": 0.0,
                "end_seconds": round(video_duration, 2),
                "duration_seconds": round(video_duration, 2),
                "score": 90.0,
                "score_reasons": ["Complete source footage preserved"],
                "transcript_segment": "Full source video",
                "title_candidates": titles,
                "selected_title": titles[0],
                "description": desc,
                "tags": ", ".join(tags),
                "tier": "tier1"
            }],
            "tier2": [],
            "tier3": []
        }

    # Step 1: Generate candidate scored windows of compliant length (45.0s to 59.0s)
    candidate_pool = []
    step_size = 10.0 # Step through timeline
    t = 0.0

    while t + min_dur <= video_duration:
        start_t = t
        end_t = min(video_duration, t + 52.0) # Target sweet spot ~52 seconds
        dur = end_t - start_t
        if min_dur <= dur <= max_dur:
            # Match transcript segment text in window
            text_in_win = " ".join(
                s["text"] for s in segments
                if (s["end"] >= start_t and s["start"] <= end_t)
            ) or f"{category} Gameplay Action Sequence"

            score, reasons = _score_window(start_t, end_t, text_in_win, energy_envelope, scene_cuts, video_duration)
            candidate_pool.append({
                "start_seconds": round(start_t, 2),
                "end_seconds": round(end_t, 2),
                "duration_seconds": round(dur, 2),
                "score": round(score, 1),
                "score_reasons": reasons,
                "transcript_segment": text_in_win
            })
        t += step_size

    # Sort all candidates by highest engagement score first
    candidate_pool.sort(key=lambda x: x["score"], reverse=True)

    # Step 2: Select Tier 1 (Best Highlights: 5 to 10 clips, target 8)
    tier1_clips = []
    for cand in candidate_pool:
        s, e = cand["start_seconds"], cand["end_seconds"]
        if not _has_overlap(s, e, occupied_ranges):
            titles, desc, tags = generate_titles_and_metadata(
                category, cand["transcript_segment"], "1st Highlight (Best)", clip_index=len(tier1_clips) + 1
            )
            cand["title_candidates"] = titles
            cand["selected_title"] = titles[0]
            cand["description"] = desc
            cand["tags"] = ", ".join(tags)
            cand["tier"] = "tier1"
            tier1_clips.append(cand)
            occupied_ranges.append((s, e))
            if len(tier1_clips) >= tier1_target:
                break

    # Step 3: Select Tier 2 (Secondary Highlights: 20 clips, strictly non-overlapping)
    tier2_clips = []
    for cand in candidate_pool:
        s, e = cand["start_seconds"], cand["end_seconds"]
        if not _has_overlap(s, e, occupied_ranges):
            titles, desc, tags = generate_titles_and_metadata(
                category, cand["transcript_segment"], "2nd Highlight", clip_index=len(tier2_clips) + 1
            )
            cand["title_candidates"] = titles
            cand["selected_title"] = titles[0]
            cand["description"] = desc
            cand["tags"] = ", ".join(tags)
            cand["tier"] = "tier2"
            tier2_clips.append(cand)
            occupied_ranges.append((s, e))
            if len(tier2_clips) >= tier2_target:
                break

    # Step 4: Partition all remaining footage into Tier 3 (Full Footage Coverage)
    occupied_ranges.sort(key=lambda x: x[0])
    tier3_clips = []
    cur_pos = 0.0

    gaps = []
    for os_t, oe_t in occupied_ranges:
        if os_t - cur_pos >= min_dur:
            gaps.append((cur_pos, os_t))
        cur_pos = max(cur_pos, oe_t)
    if video_duration - cur_pos >= min_dur:
        gaps.append((cur_pos, video_duration))

    part_num = 1
    for g_start, g_end in gaps:
        slices = slice_gap_into_shorts(g_start, g_end, min_dur=min_dur, max_dur=max_dur)
        for s_t, e_t in slices:
            dur = round(e_t - s_t, 2)
            text_in_win = " ".join(
                s["text"] for s in segments
                if (s["end"] >= s_t and s["start"] <= e_t)
            ) or f"{category} Full Footage Part #{part_num}"

            score, reasons = _score_window(s_t, e_t, text_in_win, energy_envelope, scene_cuts, video_duration)
            titles, desc, tags = generate_titles_and_metadata(
                category, text_in_win, f"Full Footage Part #{part_num}", clip_index=part_num
            )

            tier3_clips.append({
                "start_seconds": s_t,
                "end_seconds": e_t,
                "duration_seconds": dur,
                "score": round(score, 1),
                "score_reasons": reasons + [f"Tier 3 Full Footage Part #{part_num}"],
                "transcript_segment": text_in_win,
                "title_candidates": titles,
                "selected_title": titles[0],
                "description": desc,
                "tags": ", ".join(tags),
                "tier": "tier3"
            })
            part_num += 1

    return {
        "tier1": tier1_clips,
        "tier2": tier2_clips,
        "tier3": tier3_clips
    }

def find_highlight_candidates(
    video_duration: float,
    segments: list[dict[str, Any]],
    energy_envelope: list[float],
    scene_cuts: list[float],
    category: str = "GTA 6",
    target_count: int = 4
) -> list[dict[str, Any]]:
    """Backwards-compatible highlight extractor returning top Tier 1 clips."""
    res = find_three_tier_highlight_candidates(
        video_duration=video_duration,
        segments=segments,
        energy_envelope=energy_envelope,
        scene_cuts=scene_cuts,
        category=category,
        tier1_target=target_count
    )
    return res["tier1"]

def _score_window(
    start: float, end: float, text: str,
    energy_envelope: list[float], scene_cuts: list[float], total_dur: float
) -> tuple[float, list[str]]:
    score = 60.0
    reasons = []

    dur = end - start
    if 48.0 <= dur <= 58.0:
        score += 15.0
        reasons.append("Optimal Shorts duration (48-58s) for maximum engagement")
    else:
        score += 8.0
        reasons.append(f"Compliant Shorts duration ({round(dur, 1)}s)")

    s_idx = max(0, int(start))
    e_idx = min(len(energy_envelope), int(end) + 1)
    if e_idx > s_idx:
        window_energy = energy_envelope[s_idx:e_idx]
        avg_energy = sum(window_energy) / len(window_energy)
        peak_energy = max(window_energy)
        if avg_energy > 0.50:
            score += 12.0
            reasons.append(f"High vocal and audio intensity ({int(avg_energy * 100)}% avg)")
        if peak_energy > 0.70:
            score += 8.0
            reasons.append("Dynamic audio excitement peak detected")

    word_count = len(text.split())
    wpm = (word_count / max(1.0, dur)) * 60.0
    if 100 <= wpm <= 190:
        score += 10.0
        reasons.append(f"Engaging conversational cadence ({int(wpm)} WPM)")

    closest_cut_dist = min([abs(start - c) for c in scene_cuts] + [99.0])
    if closest_cut_dist < 2.5:
        score += 5.0
        reasons.append("Clean visual cut near boundary")

    return min(99.0, max(60.0, score)), reasons
