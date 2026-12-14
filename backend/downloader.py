"""
ClipRush URL Stream Downloader
Powered by yt-dlp. Supports YouTube, Twitch, Kick, Twitter, Vimeo, and 1000+ sources.
"""

from collections.abc import Callable
import logging
from pathlib import Path
import re
import shutil
from typing import Any
import yt_dlp

logger = logging.getLogger("cliprush.downloader")

def is_valid_stream_url(url: str) -> bool:
    """Validate that the URL is a supported stream or web video link."""
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    return bool(re.match(r"^https?://[^\s/$.?#].[^\s]*$", url, re.IGNORECASE))

def download_stream(
    url: str,
    output_dir: Path,
    target_filename: str | None = None,
    progress_callback: Callable[[float, str], None] | None = None
) -> dict[str, Any]:
    """
    Download a video or stream from a supported URL (YouTube, Twitch, Kick, etc.)
    using yt-dlp with optimized 1080p maximum format selection.
    """
    if not is_valid_stream_url(url):
        raise ValueError(f"Invalid video URL: '{url}'. Please provide a valid HTTP or HTTPS link.")

    output_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(output_dir / (f"{target_filename}.%(ext)s" if target_filename else "%(id)s.%(ext)s"))

    def _hook(d: dict[str, Any]):
        if not progress_callback:
            return
        status = d.get("status")
        if status == "downloading":
            downloaded = d.get("downloaded_bytes", 0)
            total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
            pct = round((downloaded / total * 100), 1) if total > 0 else 0.0

            speed_bps = d.get("speed") or 0
            if speed_bps > 1024 * 1024:
                speed_str = f"{speed_bps / (1024 * 1024):.1f} MB/s"
            elif speed_bps > 1024:
                speed_str = f"{speed_bps / 1024:.0f} KB/s"
            else:
                speed_str = ""

            eta_sec = d.get("eta")
            eta_str = f"ETA {eta_sec}s" if eta_sec is not None else ""

            details = f" ({speed_str}, {eta_str})".replace("()", "").strip() if speed_str or eta_str else ""
            progress_callback(pct, f"Downloading stream: {pct}%{details}")
        elif status == "finished":
            progress_callback(95.0, "Stream downloaded. Processing & merging video/audio...")

    ydl_opts: dict[str, Any] = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[height<=1080]/best",
        "outtmpl": out_template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "windowsfilenames": True,
        "color": "no_color",
        "live_from_start": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_hook],
    }

    # If node is available on Windows, supply it to yt-dlp to solve modern challenges
    node_exe = shutil.which("node")
    if node_exe:
        ydl_opts["js_runtimes"] = {"node": {"path": node_exe}}

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=True)
        except Exception as exc:
            logger.exception("yt-dlp download failed for %s: %s", url, exc)
            raise RuntimeError(f"Failed to fetch stream from {url}: {exc}") from exc

        if not info:
            raise RuntimeError(f"No video metadata could be retrieved from {url}.")

        # Identify output file path
        actual_path = None
        req_downloads = info.get("requested_downloads")
        if req_downloads and len(req_downloads) > 0:
            actual_path = Path(req_downloads[0].get("filepath", ""))

        if not actual_path or not actual_path.exists():
            # Fallback path checking
            std_name = ydl.prepare_filename(info)
            base_p = Path(std_name)
            mp4_p = base_p.with_suffix(".mp4")
            if mp4_p.exists():
                actual_path = mp4_p
            elif base_p.exists():
                actual_path = base_p
            else:
                # Find any file in output_dir matching the target
                matches = list(output_dir.glob(f"{target_filename or info.get('id')}*.*"))
                if matches:
                    actual_path = matches[0]

        if not actual_path or not actual_path.exists():
            raise FileNotFoundError(f"Downloaded video file could not be located in {output_dir}.")

        return {
            "title": info.get("title") or "Stream Video",
            "duration": float(info.get("duration") or 0.0),
            "uploader": info.get("uploader") or info.get("channel") or "",
            "file_path": actual_path,
            "source_url": url,
            "ext": actual_path.suffix.lstrip(".").lower()
        }
