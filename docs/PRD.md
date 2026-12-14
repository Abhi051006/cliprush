# ClipRush Studio — Product Requirements Document (PRD)

**Document Version:** 2.0.0  
**Status:** Approved & Implemented  
**Author:** ClipRush Core Engineering & Product Architecture Team  
**Target Release:** Production v1.0  

---

## 1. Executive Summary & Vision

**ClipRush** is an enterprise-grade, local-first artificial intelligence workstation and automated production studio designed for content creators, gaming streamers, podcasters, and social media media publishers. 

The application autonomously digests long-form video footage (up to 10GB per file) and converts it into high-retention, publication-ready **9:16 vertical video Shorts** tailored for YouTube Shorts, TikTok, and Instagram Reels. 

Unlike SaaS alternatives that upload massive raw files to costly third-party cloud servers, ClipRush runs **100% locally** on the creator's machine, leveraging GPU acceleration (NVIDIA CUDA / PyTorch / CTranslate2) and FFmpeg without subscription fees, privacy leaks, or external API consumption costs.

---

## 2. Problem Statement & Market Opportunity

| Challenge in Traditional Workflow | ClipRush Solution |
| :--- | :--- |
| **High Latency & Bandwidth Costs:** Uploading 1–4 hour 4K gameplay files to cloud clipping services takes hours and eats gigabytes of bandwidth. | **Zero Cloud Ingestion:** Intake, speech transcription, scene detection, and video encoding occur entirely on the local NVMe drive and local GPU. |
| **Hallucinatory / Arbitrary AI Cuts:** Existing clipping tools cut sentences in half or create awkward 10-second snippets without conversational context. | **Conversational Cadence Alignment:** Whisper word-level timestamps combined with natural sentence boundary detection ensure clips start on a hook and end on a natural conversational conclusion. |
| **Subtitles Drifting Out of Sync:** Subtitles lagging by 5–15 seconds destroy short-form retention. | **Millisecond-Accurate Word Sync:** Direct 16kHz audio slice alignment using Faster-Whisper with word-level timestamps (`-50ms` lead-in, `+150ms` hold). |
| **Zero Control Over Output Distribution:** Cloud tools either cut too few clips or flood creators with unusable overlapping junk. | **Strict 3-Tier Multi-Modal Coverage:** Tier 1 (5–10 viral highlights), Tier 2 (20 secondary highlights), Tier 3 (100% remaining footage coverage, strictly 45s–59s duration, 0% overlap). |
| **Accidental or Unauthorized Publishing:** Cloud automation tools sometimes publish drafts or unreviewed footage directly. | **Strict Human-in-the-Loop Approval Gate:** Cryptographically verified release gate where only explicitly approved clips can enter publishing. |

---

## 3. User Personas

### Persona A: The Gameplay Streamer (e.g., GTA 6 / FPS Gamer)
- **Pain Point:** Records 3-hour streaming sessions every evening; lacks time to manually scrub timelines, find clutches, crop to 9:16, add captions, and export.
- **Needs:** 1-click batch conversion that extracts all funny dialogue moments, car chases, and story highlights, creates engaging titles with quotes, burns bold yellow captions, and lets them publish to YouTube Shorts with 1 click.

### Persona B: The Podcast & Interview Producer
- **Pain Point:** Needs full coverage of a 60-minute discussion cut into sequential 45–59s chapters without missing any spoken dialogue.
- **Needs:** Tier 3 remaining footage coverage with 0% overlap, ensuring every minute of conversation is converted into an individual Short.

### Persona C: The Privacy-Conscious Creator / Studio Agency
- **Pain Point:** Cannot upload unreleased or NDA footage to cloud servers.
- **Needs:** A 100% local air-gapped system that stores all video files, metadata, and database records on local NVMe disk.

---

## 4. Functional Specifications & Feature Requirements

### 4.1. Media Intake & Validation Subsystem
- **FR-1.1:** Support file uploads up to 10GB in `.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`, and `.m4v` formats.
- **FR-1.2:** Compute SHA-256 fingerprint on intake to detect and reject redundant uploads.
- **FR-1.3:** Execute automated stream validation via FFprobe (confirming resolution, frame rate, duration, audio channel layouts).
- **FR-1.4:** Provide rights confirmation agreement on the upload UI.

### 4.2. Local AI Speech & Multi-Modal Analysis
- **FR-2.1:** Transcribe 16kHz audio using local **Faster-Whisper** with model sizes (`tiny`, `base`, `small`, `medium`, `large-v3`).
- **FR-2.2:** Support Auto-Detection of NVIDIA CUDA GPU acceleration (`float16`) with graceful CPU fallback (`int8`).
- **FR-2.3:** Calculate Root-Mean-Square (RMS) audio energy envelope to quantify loudness peaks and vocal excitement.
- **FR-2.4:** Compute visual scene change transitions using FFmpeg scene filter heuristics.
- **FR-2.5:** Score highlight segments on a 0–100% scale based on energy, vocal density, and visual pacing, returning explainable human-readable rationales.

### 4.3. 3-Tier Clipping Engine
- **FR-3.1 (Tier 1 - Best Highlights):** Identify top 5–10 viral moments with peak energy and dialogue hooks.
- **FR-3.2 (Tier 2 - Secondary Highlights):** Identify up to 20 secondary engaging clips.
- **FR-3.3 (Tier 3 - Full Footage Coverage):** Segment 100% of the remaining video footage into sequential clips strictly between 45.0s and 59.0s in length with 0.0% overlap.
- **FR-3.4:** Ensure each tier exports into isolated disk directories (`videos/generated/tier1_best/`, `videos/generated/tier2_secondary/`, `videos/generated/tier3_remaining/`).

### 4.4. Viral Title & Metadata Engine
- **FR-4.1:** Extract memorable quotes directly from the transcript snippet.
- **FR-4.2:** Generate 3 CTR-optimized title candidates per clip (Direct Quote Hook, Reaction Hook, Action Hook).
- **FR-4.3:** Generate rich SEO descriptions quoting spoken dialogue with call-to-actions.
- **FR-4.4:** Generate dynamic, category-relevant hashtags (`#Shorts`, `#GTA6`, `#ViceCity`, keywords).

### 4.5. 9:16 Video Compositing & Stylized Captions
- **FR-4.1:** Output strictly 1080x1920 (9:16 aspect ratio) at 30/60 FPS using H.264 video and AAC audio.
- **FR-4.2 (Crop Presets):**
  - `center_crop`: Smart 9:16 center crop filling the entire canvas.
  - `blur_fill`: Heavily blurred background canvas with sharp wide video centered.
- **FR-4.3 (Subtitles):**
  - Synchronized Advanced SubStation Alpha (`.ass`) rendering with bold yellow/white lettering and thick black outlines.
  - Word timing with `-50ms` snappy lead-in and `+150ms` hold for natural reading.
  - Global & per-clip subtitle toggle (allowing clean rendering with 0 burned-in captions).
  - Companion `.srt` subtitle file generation for all rendered clips.

### 4.6. Human-in-the-Loop Release Gate & Interactive Editor
- **FR-5.1:** Strict state machine: `candidate` ➔ `ready` ➔ `approved` / `rejected` ➔ `published`.
- **FR-5.2:** Block unapproved clips from entering the publishing or export queue.
- **FR-5.3:** Interactive modal editor: real-time 9:16 video playback, title switching, transcript editing, description editing, and re-rendering.

### 4.7. Export, Cloud Scheduling & Dual-Platform Publishing
- **FR-6.1:** 1-Click download of 1080x1920 MP4 video and companion `.srt` files, plus 1-click **Open Videos Folder** in Windows Explorer.
- **FR-6.2:** Google OAuth 2.0 Desktop authorization via local loopback server (`http://localhost`).
- **FR-6.3:** 1-Click publishing and timezone-aware Cloud Scheduling of approved Shorts to YouTube (`unlisted`, `public`, `private` with `publishAt` UTC conversion from `timezone_offset_minutes`), plus live rescheduling.
- **FR-6.4:** Automatic file relocation: Once published, move video and subtitles from tier folders to `videos/generated/published/` on disk to maintain clean local storage.
- **FR-6.5:** Local storage clearance: Provide individual delete buttons and 1-click `Clear All Published Videos` button to wipe local disk files while preserving live YouTube videos.
- **FR-6.6 (Instagram Distributor — Partial / Creator Bridge Active):**
  - Separate **Instagram Export & Publish** and **Instagram Reels Scheduler** views in a collapsible sidebar dropdown.
  - Auto-format Instagram captions & viral hashtags (`#GTA6`, `#Gaming`, `#Reels`), 2/day batch calendar scheduling, and 1-click Meta Business Suite Reels Composer deep-linking.

---

## 5. Known Incomplete Features & Pending Work

| Feature | Current Status | Root Cause / Blocker | Required Next Steps |
| :--- | :--- | :--- | :--- |
| **Direct Automated Instagram Reels Publishing & Scheduling (Meta Graph API)** | **Incomplete** *(Falls back to Creator Bridge mode)* | 1. `backend/instagram.py` sends `video_url = http://127.0.0.1:8000/...`, which Meta's cloud servers cannot reach.<br>2. Meta requires an `instagram_business_account` ID linked to a **Facebook Page** (`me/accounts` is empty for a Personal Profile).<br>3. Graph API Explorer tokens are short-lived and invalidate on session change (`Error 190`).<br>4. Silent fallback shows *"Instagram Reel prepared!"* even when Meta returns `HTTP 400`. | 1. Switch `backend/instagram.py` to Meta's binary **Resumable Upload (`rupload.facebook.com`)**.<br>2. Link Instagram to a Facebook Page to fetch the true `instagram_business_account` ID.<br>3. Exchange for a 60-day Long-Lived Token.<br>4. Surface explicit Graph API failure warnings in the UI instead of silent success messages. |

---

## 6. Non-Functional Requirements

- **Performance:** 9:16 render time for a 50s clip must be under 30s on NVIDIA RTX GPU.
- **Datarace & Concurrency Safety:** SQLite multi-threading with WAL mode and threadpool offloading.
- **Reliability:** Background job queue with automated orphan job recovery upon server restarts.
- **Portability:** Self-contained Windows virtual environment executable without administrative privilege requirements.
