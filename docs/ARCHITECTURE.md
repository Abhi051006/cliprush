# ClipRush Studio — System Architecture & Technical Design Document (TDD)

**Version:** 2.0.0  
**Target:** Production Architecture  
**Runtime:** Python 3.13 / FastAPI / SQLite / Faster-Whisper / FFmpeg  

---

## 1. High-Level System Architecture

ClipRush is architected as an asynchronous, local-first web workstation consisting of four distinct architectural tiers:

1. **Client Presentation Tier:** Reactive Single-Page Application (HTML5 / Modern Vanilla CSS3 / Async JavaScript ES6+).
2. **REST API & Media Serving Tier:** High-concurrency asynchronous ASGI server powered by FastAPI and Uvicorn.
3. **Durable Job Queue & Processing Tier:** SQLite-backed job queue running asynchronous background workers with progress tracking and orphan-recovery lifecycle.
4. **Local AI & Media Processing Core:** Faster-Whisper (CTranslate2) inference engine, FFmpeg/FFprobe compositing pipelines, and Substation Alpha (`.ass`) caption layout engines.

```mermaid
flowchart TD
    subgraph UI ["Client Presentation Layer (Browser)"]
        SPA["ClipRush Creator Studio SPA (index.html, app.js, styles.css)"]
    end

    subgraph API ["FastAPI ASGI Application Core (127.0.0.1:8000)"]
        Routes["REST Endpoints (/api/videos, /api/clips, /api/jobs, /api/settings)"]
        MediaServer["Stream Server (Originals, Generated 9:16, Subtitles)"]
    end

    subgraph Data ["Data Persistence Layer"]
        DB[("SQLite Database (data/cliprush.db)")]
        DiskStorage["NVMe Storage (videos/originals, videos/generated, videos/thumbnails)"]
    end

    subgraph Engine ["Asynchronous Engine Layer"]
        Queue["Durable SQLite Job Queue (job_queue.py)"]
        Worker["Background Queue Worker Thread"]
    end

    subgraph AI ["Local AI & Video Processing Core"]
        Whisper["Faster-Whisper (CUDA float16 / CPU int8)"]
        AudioAnalyzer["RMS Audio Energy Envelope Analyzer"]
        SceneDetector["FFmpeg Visual Scene Cut Detector"]
        Compositor["FFmpeg 9:16 Video Compositor & ASS Subtitle Burner"]
    end

    subgraph Cloud ["External Publishing Gateways"]
        GoogleOAuth["Google Cloud OAuth 2.0 (InstalledAppFlow)"]
        YouTubeAPI["YouTube Data API v3 (Resumable Uploads + Cloud publishAt)"]
        MetaAPI["Meta Graph API v19.0 & Creator Studio Bridge (Incomplete Binary Upload)"]
    end

    SPA <-->|HTTP REST / Streaming| Routes
    Routes <--> DB
    Routes <--> DiskStorage
    Routes -->|Enqueue Jobs| Queue
    Queue --> Worker
    Worker -->|Inference| Whisper
    Worker -->|Audio RMS| AudioAnalyzer
    Worker -->|Scene Cuts| SceneDetector
    Worker -->|Render 1080x1920| Compositor
    Worker <--> DB
    Worker --> DiskStorage
    Routes <-->|OAuth Tokens| GoogleOAuth
    Routes -->|Publish & Schedule Shorts| YouTubeAPI
    Routes -.->|Creator Bridge / Deferred Graph API| MetaAPI
```

---

## 2. Subsystem Decomposition

### 2.1. Media Intake & Validation Pipeline
- **Implementation:** `backend/services.py`
- **Responsibilities:**
  - Streams chunked multipart uploads directly to a `.part` temporary file on NVMe disk.
  - Generates an in-flight SHA-256 hash. If duplicate is detected in `videos` table, the file is unlinked immediately.
  - Executes non-blocking `ffprobe -v quiet -print_format json -show_format -show_streams` to parse container details (width, height, frame rate, duration, audio channels).
  - Atomically moves valid `.part` files into `videos/originals/<sha256>_<filename>`.

### 2.2. AI Speech Transcription & Audio Energy Profiler
- **Implementation:** `backend/ai_engine.py`
- **Workflow:**
  1. **Audio Extraction:** FFmpeg extracts 16kHz mono 16-bit PCM WAV from source video.
  2. **Faster-Whisper Inference:** Executes speech-to-text with `word_timestamps=True`.
     - Automatically selects CUDA (`float16`) if NVIDIA GPU is present; falls back to CPU (`int8`).
     - Models cached locally at `models/whisper/`.
  3. **Loudness Envelope:** Computes Root-Mean-Square (RMS) amplitude over 100ms rolling windows to detect excitement spikes, cheering, shouting, or laughter.
  4. **Scene Transitions:** FFmpeg `select='gt(scene,0.3)'` extracts visual cut timestamps.

### 2.3. Multi-Modal 3-Tier Clipping Engine
- **Implementation:** `backend/ai_engine.py` (`find_three_tier_highlight_candidates`)
- **Tier 1 (Viral Highlights):** Top 5–10 moments with highest composite score ($S = 0.50 \cdot E + 0.35 \cdot V + 0.15 \cdot S_{cut}$), starting with hooks and ending on conversational pauses.
- **Tier 2 (Secondary Highlights):** Top 20 secondary segments.
- **Tier 3 (100% Footage Coverage):** Sequential coverage algorithm scanning unclipped segments, splitting them strictly between 45.0s and 59.0s with 0% overlap.
- **Title & Metadata Generator:**
  - Analyzes dialogue transcript snippets.
  - Generates direct quote hook (`#"Lou, you staring at that window again" 😱`), reaction hook, and action hook.
  - Assembles SEO description with quotes and generates dynamic hashtags (`#Shorts`, `#GTA6`, `#RockstarGames`).

### 2.4. 9:16 Video Compositor & Frame-Accurate Subtitling
- **Implementation:** `backend/render_engine.py`
- **Compositing Modes:**
  - `center_crop`: Crops source video horizontally to $1080 \times 1920$ center aspect ratio.
  - `blur_fill`: Complex filtergraph scaling background to 1080x1920 with `boxblur=luma_radius=25`, overlaying centered sharp 16:9 source footage.
- **Frame-Accurate Subtitles:**
  - `extract_clip_subtitles_precise()`: Slices audio for the specific clip window and runs Whisper word-level alignment.
  - Generates Advanced SubStation Alpha (`.ass`) with font size 20, bold yellow fill (`&H0000FFFF&`), thick black border (`&H00000000&`), and bottom-center alignment (`Alignment=2`).
  - Word onset has snappy `-50ms` lead-in; offset holds for `+150ms` for human reading comfort.
  - If `burn_subtitles=False`, renders clean video with 0 burned captions and generates standalone `.srt`.

### 2.5. YouTube Publishing, Timezone-Aware Scheduling & Storage Rotation
- **Implementation:** `backend/publishing.py`, `backend/main.py`
- **Workflow:**
  1. Checks human approval gate (`clip.status in {'approved', 'published', 'scheduled'}`).
  2. Builds authenticated `googleapiclient.discovery.build("youtube", "v3", credentials=creds)` using saved refresh token from SQLite `StudioSetting`.
  3. Uploads 1080x1920 video with resumable chunks, category ID `20` (Gaming), `#Shorts` tags, and privacy status.
  4. **Timezone-Aware Batch Scheduling:** `schedule_series_set_endpoint` accepts `timezone_offset_minutes` from the browser (`new Date().getTimezoneOffset()`, e.g., `-330` for IST) and computes exact UTC `publishAt` timestamps (`utc_dt = local_dt + timedelta(minutes=timezone_offset_minutes)`).
  5. On upload success:
     - Moves local file to `videos/generated/published/` (or cleans up series files to save disk space).
     - Logs YouTube URL in `publish_logs`.
     - Sets `clip.status = 'published'` or `'scheduled'`.

### 2.6. Instagram Reels Distributor & Creator Bridge (Partially Complete)
- **Implementation:** `backend/instagram.py`
- **Current Capabilities:**
  - Stores Instagram credentials (`instagram_account_id`, `instagram_access_token`, `instagram_default_tags`) in `studio_settings`.
  - Formats Reels captions and deduplicates up to 25 hashtags (`format_instagram_caption`).
  - Organizes single and 2/day batch schedules in SQLite (`instagram_scheduled_at`, `instagram_status`, `instagram_media_id`, `instagram_url`).
  - Validates Meta user tokens against `graph.facebook.com/v19.0/me`.
- **Known Incomplete Behavior:**
  - `publish_or_schedule_instagram_reel()` currently sends `video_url = http://127.0.0.1:8000/api/media/generated/...` to `/{acc_id}/media`. Because Meta's cloud servers cannot reach `127.0.0.1` and `17841463749569574` is an Accounts Center profile ID without a linked Facebook Page, Meta returns `HTTP 400 Bad Request` and ClipRush silently falls back to Creator Studio Bridge mode. Direct binary upload via `rupload.facebook.com` is pending.

---

## 3. Database Schema (Entity-Relationship Model)

```mermaid
erDiagram
    VIDEOS ||--o{ CLIPS : "contains"
    VIDEOS ||--o{ JOBS : "generates"
    CLIPS ||--o{ JOBS : "renders"
    CLIPS ||--o{ PUBLISH_LOGS : "publishes"

    VIDEOS {
        int id PK
        string original_name
        string stored_name
        string sha256_hash
        float duration_seconds
        int width
        int height
        float fps
        string category
        string status
        datetime created_at
    }

    CLIPS {
        int id PK
        int video_id FK
        float start_seconds
        float end_seconds
        float duration_seconds
        float score
        text score_reasons
        text transcript_segment
        text title_candidates
        string selected_title
        text description
        string tags
        string tier
        string crop_preset
        boolean burn_subtitles
        string status
        string rendered_video_name
        string srt_name
        string ass_name
        string thumbnail_name
        int series_id
        int series_part_number
        int series_set_number
        datetime scheduled_at
        string youtube_id
        string youtube_url
        string instagram_media_id
        string instagram_url
        datetime instagram_scheduled_at
        string instagram_status
        string approved_by
        datetime approved_at
        datetime created_at
    }

    JOBS {
        int id PK
        int video_id FK
        int clip_id FK
        string job_type
        string status
        string stage
        int progress
        text error_message
        datetime created_at
        datetime updated_at
    }

    PUBLISH_LOGS {
        int id PK
        int clip_id FK
        string platform
        string title
        string remote_url
        string status
        text error_message
        datetime created_at
    }

    STUDIO_SETTINGS {
        string key PK
        text value
        datetime updated_at
    }

    ACTIVITIES {
        int id PK
        string message
        string level
        datetime created_at
    }
```
