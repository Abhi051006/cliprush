from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ORIGINALS_DIR = ROOT / "videos" / "originals"
GENERATED_DIR = ROOT / "videos" / "generated"
THUMBNAILS_DIR = ROOT / "videos" / "thumbnails"
LOGS_DIR = ROOT / "logs"
MODELS_DIR = ROOT / "models" / "whisper"

TIER1_DIR = GENERATED_DIR / "tier1_best"
TIER2_DIR = GENERATED_DIR / "tier2_secondary"
TIER3_DIR = GENERATED_DIR / "tier3_remaining"
SERIES_DIR = GENERATED_DIR / "series"
PUBLISHED_DIR = GENERATED_DIR / "published"

for directory in (
    DATA_DIR, ORIGINALS_DIR, GENERATED_DIR, THUMBNAILS_DIR, LOGS_DIR, MODELS_DIR,
    TIER1_DIR, TIER2_DIR, TIER3_DIR, SERIES_DIR, PUBLISHED_DIR
):
    directory.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("CLIPRUSH_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'cliprush.db').as_posix()}")
MAX_UPLOAD_BYTES = int(os.getenv("CLIPRUSH_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024 * 1024)))
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}

# Settings defaults
DEFAULT_WHISPER_MODEL = os.getenv("CLIPRUSH_WHISPER_MODEL", "base")
DEFAULT_DEVICE = os.getenv("CLIPRUSH_DEVICE", "auto")
DEFAULT_CATEGORY = "GTA 6"
DEFAULT_CROP_PRESET = "adaptive_tracking" # Smart AI Character Auto-Framing (Style 1 Fullscreen + Style 3 Split)
MIN_CLIP_DURATION = 45.0 # At least 45 seconds
MAX_CLIP_DURATION = 59.0 # At most 59 seconds
