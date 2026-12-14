# ClipRush Studio — Local-First AI Shorts Production Studio

ClipRush is a complete, local-first production studio that transforms long-form videos into high-retention 9:16 Shorts for YouTube Shorts, TikTok, and Instagram Reels.

All AI speech transcription, highlight detection, audio energy profiling, subtitle generation, and 9:16 vertical rendering run **100% locally** on your machine with optional NVIDIA GPU acceleration (CUDA on RTX 3050).

---

## 📚 Complete Product Documentation

- **[Product Requirements Document (PRD)](file:///c:/Users/rushi/Downloads/Cliprush/docs/PRD.md)**: Product vision, user personas, feature requirements matrix, and release criteria.
- **[System Architecture & Technical Design (TDD)](file:///c:/Users/rushi/Downloads/Cliprush/docs/ARCHITECTURE.md)**: Subsystem decomposition, AI pipeline dataflow, and SQLite ERD.
- **[REST API Reference Manual](file:///c:/Users/rushi/Downloads/Cliprush/docs/API_REFERENCE.md)**: Endpoints, request schemas, response codes, and query filters.
- **[Creator Operating Manual & User Guide](file:///c:/Users/rushi/Downloads/Cliprush/docs/USER_MANUAL.md)**: End-to-end user guide across all 7 tabs, multi-selection, and publishing.
- **[Security, Privacy & Operational Governance](file:///c:/Users/rushi/Downloads/Cliprush/docs/SECURITY_AND_OPERATIONS.md)**: Local-first air-gap model, OAuth 2.0 loopback security, and disk rotation.
- **[Future Upgrades & Implementation Plan](file:///c:/Users/rushi/Downloads/Cliprush/docs/FUTURE_UPGRADES.md)**: Planned Smart Publishing Calendar, Suggest Next Empty Date, and Outlook Calendar sync.

---

## Key Features

1. **Local Intake, Stream Ingestion & Media Validation**:
   - Direct Stream Ingestion via `yt-dlp`: Paste any YouTube video/stream, Twitch VOD/clip, or Kick URL for automatic 1080p download.
   - Local drag-and-drop video uploads (MP4, MOV, MKV, WebM up to 10 GB).
   - Atomic video processing with SHA-256 deduplication and validation.
   - Comprehensive stream inspection via FFprobe (resolution, FPS, duration, codecs, audio presence).
   - Rights confirmation protection.

2. **AI Speech Transcription & Moment Detection**:
   - Local **Faster-Whisper** integration (word-level timestamps, voice activity detection).
   - High-speed inference using CUDA `float16` on NVIDIA GeForce RTX GPUs with graceful CPU `int8` fallback.
   - Offline model caching in `models/whisper/`.

3. **Multi-Modal Highlight Discovery & Scoring Engine**:
   - Audio energy & loudness envelope analysis (detects excitement peaks, laughter, voice elevation, dynamic action).
   - Scene change & visual transition detection using FFmpeg.
   - Natural speech cadence and hook analysis: selects 15s to 60s clips that start and end on natural conversational boundaries.
   - Explainable scoring logic (0–100% engagement score with plain-English rationales).
   - Generates 3 catchy, high-CTR titles, an SEO description, and category-tailored hashtags (e.g. for GTA 6, Gaming, Podcasts).

4. **9:16 Vertical Video & Subtitle Rendering Engine**:
   - **Blurred Background Fill (`blur_fill`)**: Scales and heavily blurs the wide video to fill the 1080x1920 canvas while centering the sharp source footage.
   - **Smart Center Crop (`center_crop`)**: Vertical crop focused on the center action.
   - **Viral ASS Subtitles**: Bold yellow/white stylized subtitles with thick black outlines positioned at the lower-third, timed in punchy 2-4 word chunks for maximum viewer retention.
   - **Synchronized SRT Subtitles**: Generates companion standard `.srt` subtitle files.
   - **Pristine Audio Preservation**: High-bitrate audio with perfect synchronization.
   - **High-Res Thumbnail Capture**: Automatically extracts a crisp thumbnail frame at the peak engagement moment.

5. **Human-in-the-Loop Approval Centre**:
   - Strict release gate: No Short can enter the publishing or export queue without explicit human review and approval.
   - Interactive Editor: Playback 9:16 vertical video, switch or customize titles, adjust description and tags, trim start/end timestamps, and re-render.

6. **Dual-Platform Distribution & Publishing (YouTube + Instagram)**:
   - **YouTube Distributor**:
     - 1-Click download of finished 1080x1920 MP4 files and SRT subtitles.
     - 1-Click copy of Title, Description, and Tags to clipboard.
     - YouTube Data API v3 integration with OAuth 2.0 loopback credentials, Cloud Scheduler (with browser timezone-to-UTC conversion), and live rescheduling.
   - **Instagram Distributor**:
     - Dedicated **Export & Publish** and **Reels Scheduler** tabs with 1-click caption + viral hashtag formatting, **Open Videos Folder** shortcut, and **Creator Studio Bridge** (Meta Business Suite integration).
     - ⚠️ **Incomplete / Pending**: Direct automated Instagram Graph API publishing/scheduling is not yet operational (currently falls back to Creator Studio Bridge mode due to localhost `video_url` reachability, Page ID linking, and short-lived token limits — see [PRD.md](file:///c:/Users/rushi/Downloads/Cliprush/docs/PRD.md) & [USER_MANUAL.md](file:///c:/Users/rushi/Downloads/Cliprush/docs/USER_MANUAL.md)).

---

## Requirements

- **Operating System**: Windows 10/11 (64-bit)
- **Python**: 3.13+
- **FFmpeg & FFprobe**: 7+ (automatically detected on PATH)
- **GPU (Optional)**: NVIDIA GPU with CUDA support (e.g. GeForce RTX 3050 Laptop GPU) or multi-core CPU.

---

## Quick Start

### 1. Launch with One Click (Game-Style Executable)
Just double-click **`ClipRush.exe`** in the ClipRush folder (or create a Desktop shortcut).

It automatically initializes the local AI engine, verifies GPU acceleration, boots the server daemon, and launches your browser directly to:
**[http://127.0.0.1:8000](http://127.0.0.1:8000)**

*(Alternatively, you can also launch via `run.bat` or the command line below).*

### 2. Manual Command Line
```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

---

## Production Workflow

```
[1. Upload Source Video]
          │
          ▼
[2. Stream Validation (FFprobe)]
          │
          ▼
[3. Click "✨ Generate Shorts"]
          │
          ├─► Audio Extraction (16kHz WAV)
          ├─► Whisper Speech-to-Text & Word Timestamps
          ├─► Loudness Envelope & Scene Cut Detection
          └─► Highlight Scoring (15-60s) + 3 High-CTR Titles
          │
          ▼
[4. 9:16 Vertical Render (Blurred Background + Viral Subtitles)]
          │
          ▼
[5. Review in Approval Centre / Editor]
          │
          ├─► [Approve]
          ▼
[6. Export & Publish]
          ├─► Download 1080x1920 MP4 & SRT
          ├─► Copy Title / Description / Tags
          └─► Publish to YouTube Shorts
```

---

## Running Automated Tests

Run the full test suite anytime with:
```powershell
python -m pytest -v
```

---

## Directory Structure

```
Cliprush/
├── backend/
│   ├── ai_engine.py         # Whisper STT, audio envelope, scene detection, moment scoring
│   ├── config.py            # Local directories, upload limits, hardware defaults
│   ├── database.py          # SQLite engine, session factory, and schema migrations
│   ├── instagram.py         # Instagram Reels captioning, Graph API client & Creator Bridge
│   ├── job_queue.py         # Durable SQLite-backed job queue and background worker
│   ├── main.py              # FastAPI REST endpoints and media streaming
│   ├── models.py            # SQLAlchemy models (Video, Clip, Job, StreamSeries, PublishLog, Activity, StudioSetting)
│   ├── publishing.py        # Approval release gate, YouTube OAuth, cloud scheduler & upload manager
│   ├── render_engine.py     # 9:16 vertical video compositor & stylized ASS/SRT subtitle generator
│   └── services.py          # Video upload handling, atomic file writes, SHA-256 deduplication
├── frontend/
│   ├── app.js               # Reactive single-page application controller
│   ├── index.html           # Creator Studio UI (Dashboard, Library, Queue, Shorts, Approvals, Settings)
│   └── styles.css           # Modern dark-mode production studio styles
├── data/                    # SQLite database (cliprush.db)
├── videos/
│   ├── originals/           # Source footage
│   ├── generated/           # 1080x1920 MP4 Shorts, ASS and SRT files
│   └── thumbnails/          # High-resolution JPEG thumbnail frames
├── models/whisper/          # Local offline Faster-Whisper model cache
├── tests/                   # Automated pytest suite
├── requirements.txt         # Python dependencies
└── run.bat                  # One-click Windows launch launcher
```
