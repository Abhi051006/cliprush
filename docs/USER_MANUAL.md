# ClipRush Studio — Creator Operating Manual & User Guide

---

## 1. System Requirements & Setup

### Minimum Hardware:
- **Processor:** Intel Core i5 (8th Gen+) or AMD Ryzen 5
- **RAM:** 8 GB (16 GB recommended)
- **GPU (Optional):** NVIDIA GeForce GTX 1650 or RTX 3050+ (CUDA acceleration)
- **Disk:** NVMe SSD recommended for smooth 1080x1920 video scrubbing

### Software:
- Windows 10/11 (64-bit)
- Python 3.13+
- FFmpeg & FFprobe 7.0+ on system PATH

---

## 2. Launching ClipRush Studio

### Option A: 1-Click Game-Style Executable (Recommended)
Simply double-click **`ClipRush.exe`** in the project folder!
- It boots the server daemon.
- It detects your GPU and Python environment.
- It automatically opens your default browser directly to **`http://127.0.0.1:8000`**.

### Option B: Terminal Command Line
```powershell
cd C:\Users\rushi\Downloads\Cliprush
```

### Step 2: Start the Local Studio Server
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Step 3: Open Creator Studio in Your Browser
Navigate to **`http://127.0.0.1:8000`** in Chrome, Edge, or Brave.

---

## 3. End-to-End Production Walkthrough

```mermaid
flowchart LR
    A["1. Import Video"] --> B["2. AI Analysis & Tiers"]
    B --> C["3. Review & Multi-Select"]
    C --> D["4. 9:16 Render"]
    D --> E["5. Approval Gate"]
    E --> F["6. 1-Click YouTube Publish"]
```

### Tab 1: Creator Dashboard
- Displays real-time studio KPIs: Total Source Videos, Total Generated Shorts, Pending Approvals, Published Shorts, and Engine Status (`FFmpeg Ready • RTX GPU (CUDA)`).

### Tab 2: Import Videos
You have two fast ways to ingest footage:
* **Option 1: Direct Stream URL (YouTube, Twitch, Kick)**:
  1. Click **🔗 Ingest from URL** (or switch to Direct Stream URL mode on the Dashboard).
  2. Paste any YouTube video/stream URL, Twitch VOD/clip URL, or Kick broadcast link.
  3. Select your content category (e.g., **GTA 6**, Gaming, Podcast) and click **📥 Ingest Stream**.
  4. ClipRush downloads the stream at up to 1080p, automatically merges audio/video, generates a SHA-256 deduplication fingerprint, and queues it for instant AI clipping!
* **Option 2: Local File Upload**:
  1. Drag and drop your long-form video into the upload zone or click **Browse Files** (MP4, MOV, MKV, WebM up to 10 GB).
  2. Select your content category, check rights confirmation, and upload.
4. Once verified by FFprobe, click the purple **`✨ Generate Shorts`** button.

### Tab: ✂️ Serial Stream Splitter (20 Clips / Batch)
*Designed specifically for massive 29-hour gaming streams (e.g. GTA 6 playthroughs) and mega VODs.*
- **Episodic Sequential Slicing:**
  - Slices the source stream into sequential sets of **20 clips** (e.g. **Set 1: Parts 1–20**, **Set 2: Parts 21–40**, **Set 3: Parts 41–60**, etc.).
  - 0% overlap between consecutive clips with contiguous timestamps ($t_0 \to t_1 \to t_2$).
  - Clip durations: between **50s and 180s** (fully compliant with YouTube Shorts 3-minute policy).
- **Stylized Episode Watermark (`★ PART {N} ★`):**
  - Renders an episodic badge at the top-center of each 9:16 vertical Short so viewers immediately know which episode they are watching.
- **Cadence & Upload Strategy:**
  - Designed for a cadence of **2 videos per day**: 1 set of 20 clips provides **10 days of automated content**.
  - Slicing a 29-hour stream produces ~70 sets (~1,400 shorts), powering nearly 2 years of daily content from a single master stream.
- **Zero-Storage-Waste Auto-Cleanup:**
  - When a series clip is published to YouTube, the rendered 9:16 vertical video and subtitle files are automatically wiped from local disk.
- **Lossless Stream Head Trimming (`🧹 Trim Published Stream`):**
  - Click **`🧹 Trim Published Stream (Reclaim Disk)`** to cut the already-published stream footage from the master stream file using fast, lossless FFmpeg stream-copy (`-c copy`), safely reclaiming gigabytes of disk space without re-encoding or corrupting future footage.

### Tab 3: Active Processing Queue
- Watch the live multi-stage pipeline:
  1. Audio Extraction (16kHz WAV)
  2. Faster-Whisper Speech Recognition & Word Timestamps
  3. Loudness Envelope & Scene Cut Detection
  4. 3-Tier Multi-Modal Scoring & Title Generation

### Tab 4: Generated 9:16 Shorts
- **Filter by Tier:**
  - 🌟 **Tier 1 (Best Highlights):** 5–10 peak engagement moments.
  - ⚡ **Tier 2 (Secondary Highlights):** Up to 20 secondary clips.
  - 🎬 **Tier 3 (Footage Coverage):** 100% remaining footage coverage (45s–59s, 0% overlap).
- **Interactive Multi-Selection:**
  - Check the box located **directly beside the `% highlight` badge** (`🔥 85%`) on any Short you wish to render.
  - Click **`☑ Select All`** to select all visible clips in the current filter.
- **Subtitles Setting:**
  - Click **`🔤 Subtitles: ON/OFF`** in the top action bar to toggle between bold viral subtitles or clean unburned video.
- **Batch Rendering:**
  - Click **`🚀 Render All Selected (<count>)`** in the header, or click the render button on any selected card.

### Tab 5: Approval Centre
- Strict quality release gate:
  - Play back the rendered 1080x1920 video.
  - Review engagement score breakdown and rationales.
  - Click **`✎ Edit Details`** to tweak titles, trim start/end timestamps, or re-render.
  - Click **`✓ Approve & Make Ready for Publish`** to send the clip to the distribution queue.
  - Click **`✗ Reject`** to discard.

### Tab 6: Export, Publish & Cloud Scheduler Studio
- **Local Downloads:**
  - Click **`⤓ MP4 (1080x1920)`** to download the vertical video.
  - Click **`⤓ SRT`** to download standard subtitle captions.
  - Click **`📋 Copy Info`** to copy the formatted Title, Description, and Tags to your clipboard.
- **1-Click Direct YouTube Publishing:**
  - Click **`▶ Publish to YouTube`** to upload immediately as `public`, `unlisted`, or `private`.
- **In-App Cloud Scheduler & Rescheduler:**
  - Click **`⏰ Schedule`** to set the exact date and time for YouTube to automatically publish your Short.
  - **1-Click Presets:** Choose "Tomorrow 10:00 AM", "Tomorrow 06:00 PM", or "Day After 10:00 AM".
  - **100% Cloud-First (PC Can Be Turned Off):** The video uploads immediately to Google's cloud servers with `publishAt` in private mode. You can shut down your PC and ClipRush server completely—YouTube automatically releases the video to the public at the exact scheduled moment.
  - **Live Rescheduling:** Click **`✏️ Reschedule`** on any scheduled clip to pick a new release time without re-uploading.
  - **YouTube Studio Direct Access:** Click **`🛠 Studio`** to open the video directly in YouTube Studio's web editor (`https://studio.youtube.com/video/<ID>/edit`).
- **Batch Auto-Scheduler (2 Videos / Day for 10 Days):**
  - In **▶ YouTube Distributor → 📅 Cloud Scheduler** (or **Serial Splitter (20/Set)**), click **`📅 Auto-Schedule Set (2/Day)`**.
  - Pick a start date, morning upload time (default `06:30`), and evening upload time (default `19:30`).
  - ClipRush automatically sends your browser's timezone offset (e.g. `-330` for IST) so local `06:30` and `19:30` convert accurately to UTC (`01:00Z` and `14:00Z`), ensuring YouTube Studio displays your exact local release times.
  - ClipRush spaces all parts evenly, uploads them to YouTube in private scheduled mode, and clears the local rendered files to save disk!

### 📸 Instagram Distributor (Collapsible Sidebar Dropdown)
- **⤓ Export & Publish (`Instagram Export & Publish Studio`):**
  - Lists all approved 9:16 vertical clips with their Instagram status.
  - Click **`⬇ MP4`** to download a clip, **`📋 Copy Caption`** to copy the title + viral hashtags (`#GTA6 #Gaming #Reels`), or **`📂 Open Videos Folder`** to open `videos/generated/series/` directly in Windows Explorer.
  - Click **`🚀 Open Meta Reels Composer`** to open `business.facebook.com/latest/reels_composer` for scheduling directly on Meta's cloud.
- **🗓️ Reels Scheduler (`Instagram Reels Scheduler`):**
  - Provides a 2/day batch scheduler, single-Reel caption editor, and **Instagram Reels Release Timeline & Calendar**.

### ⚠️ Incomplete / Pending Feature: Direct Automated Instagram Upload
- **What is not working yet:** Clicking **`📸 Publish Reel`** or **`⏰ Schedule`** in ClipRush's Instagram Distributor **does not yet upload or schedule the video directly on your Instagram account / Meta Business Suite**.
- **Why:**
  1. Meta's Graph API currently tries to download the video from `http://127.0.0.1:8000/...`, which Meta's cloud servers cannot reach on a local PC (returning `HTTP 400: Bad Request` and falling back to Creator Bridge mode).
  2. Meta requires an `instagram_business_account` ID linked to a **Facebook Page** (not a Personal Profile with Professional Mode) and a **Long-Lived Token** (Graph API Explorer tokens expire or invalidate on logout).
- **Workaround until completed:** Use **`📂 Open Videos Folder`** + **`📋 Copy Caption`** + **`🚀 Open Meta Reels Composer`** in **📸 Instagram Distributor → ⤓ Export & Publish** to schedule directly in Meta Business Suite.
- **Disk Space Management:**
  - Beside each video, click **`🗑 Delete`** to delete unwanted approved or published videos from local disk.
  - Click **`🧹 Clear All Published Videos (<count>)`** in the header to purge all published local videos in one click while keeping your live YouTube Shorts untouched.

### Hybrid Adaptive Character Auto-Framing Engine (Style 1 & Style 3)
- **Face Detection & Recognition:** Powered by OpenCV YuNet (`face_detection_yunet.onnx`) and SFace (`face_recognition_sface.onnx`) with multi-angle reference photos of key characters (Lucia & Jason in GTA 6).
- **Style 1 (Full-Screen Smart Crop):** When a single character is speaking or active, the camera dynamically pans and centers on the character's bounding box in 1080x1920.
- **Style 3 (Dynamic Stacked Split-Screen):** When both characters are separated far apart across the 16:9 frame (>30% screen width), the engine automatically switches to a top/bottom split (Character 1 Top, Character 2 Bottom at 1080x960 each), ensuring both characters are visible without awkward panning.

### Tab 7: Studio Settings
- Choose your **Faster-Whisper Model Size** (`base` recommended for RTX 3050).
- Toggle **Hardware Acceleration** (`Auto-Detect CUDA` vs `CPU`).
- Connect your YouTube channel with 1 click via **`🔑 Connect YouTube Account`**.
