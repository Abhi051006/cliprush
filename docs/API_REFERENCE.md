# ClipRush Studio — REST API Reference Manual

**Base URL:** `http://127.0.0.1:8000`  
**Protocol:** HTTP/1.1  
**Format:** JSON  

---

## 1. System Health & Dashboard

### `GET /api/health`
Returns system acceleration and FFmpeg dependency health.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "ffmpeg_available": true,
  "ffprobe_available": true,
  "cuda_available": true,
  "cuda_devices": 1
}
```

### `GET /api/dashboard`
Returns high-level analytics, queue statuses, and recent activity logs.

**Response `200 OK`:**
```json
{
  "total_videos": 1,
  "total_shorts": 38,
  "pending_approvals": 37,
  "approved_shorts": 1,
  "published_shorts": 0,
  "failed_jobs": 0,
  "active_jobs": 0,
  "recent_activity": [
    {
      "message": "Updated studio settings.",
      "level": "info",
      "created_at": "2026-11-20T16:33:05.123456Z"
    }
  ]
}
```

---

## 2. Videos Endpoints

### `GET /api/videos`
Retrieves list of all imported source video files.

### `POST /api/videos`
Uploads and validates a source video file.

- **Content-Type:** `multipart/form-data`
- **Form Fields:**
  - `file`: Video binary stream (`.mp4`, `.mov`, `.mkv`, etc.)
  - `category`: String (Default: `"GTA 6"`)

### `POST /api/videos/import-url`
Ingests a video directly from a web stream URL (YouTube, Twitch Clips/VODs, Kick, X, TikTok, Vimeo).

- **Content-Type:** `application/json`
- **Payload:**
  ```json
  {
    "url": "https://www.youtube.com/watch?v=...",
    "category": "GTA 6"
  }
  ```
- **Response `201 Created`:**
  ```json
  {
    "id": 2,
    "original_name": "Stream: https://www.youtube.com/watch?v=...",
    "category": "GTA 6",
    "source_url": "https://www.youtube.com/watch?v=...",
    "status": "downloading",
    "progress": 0
  }
  ```

### `GET /api/videos/{video_id}`
Returns details of a specific source video.

### `DELETE /api/videos/{video_id}`
Deletes source video, cascades to its clips and jobs, and unlinks disk files.

### `POST /api/videos/{video_id}/generate-highlights`
Triggers AI analysis, transcription, and 3-Tier highlight extraction.

---

## 3. Shorts & Clips Endpoints

### `GET /api/clips`
List generated Shorts with optional filtering.

- **Query Parameters:**
  - `video_id` (int, optional): Filter by source video ID.
  - `status` (string, optional): `candidate`, `rendering`, `ready`, `approved`, `rejected`, `published`.
  - `tier` (string, optional): `tier1`, `tier2`, `tier3`.

### `GET /api/clips/waiting-summary`
Returns count of unrendered clips waiting for 9:16 rendering.

**Response `200 OK`:**
```json
{
  "total": 38,
  "waiting": 36,
  "rendering": 0,
  "rendered": 2,
  "waiting_clip_ids": [2, 3, 5, 6, 7]
}
```

### `POST /api/clips/render-selected`
Queues 9:16 batch rendering jobs specifically for selected clips.

- **Content-Type:** `application/json`
- **Request Body:**
```json
{
  "clip_ids": [1, 2, 8, 14],
  "burn_subtitles": true
}
```

### `POST /api/clips/render-all`
Queues 9:16 rendering for all unrendered clips.

- **Query Parameters:**
  - `video_id` (int, optional)
  - `tier` (string, optional)
  - `burn_subtitles` (bool, optional)

### `GET /api/clips/{clip_id}`
Returns full metadata, transcript, title options, and media URLs for a clip.

### `PATCH /api/clips/{clip_id}`
Updates editable clip metadata (title, description, tags, subtitle toggle, start/end trim).

- **Request Body:**
```json
{
  "selected_title": "Custom High-CTR Hook",
  "description": "Rich description with dialogue quote",
  "tags": "#Shorts, #GTA6, #Gaming",
  "crop_preset": "center_crop",
  "burn_subtitles": true,
  "start_seconds": 12.5,
  "end_seconds": 45.0
}
```

### `POST /api/clips/{clip_id}/render`
Triggers immediate 9:16 rendering for a single clip.

- **Query Parameters:** `burn_subtitles` (bool, optional)

### `POST /api/clips/{clip_id}/approve`
Explicitly approves a Short for publishing.

### `POST /api/clips/{clip_id}/reject`
Marks a Short as rejected.

### `DELETE /api/clips/{clip_id}`
Deletes clip record and unlinks its 1080x1920 MP4, SRT, ASS, and thumbnail from disk.

### `POST /api/clips/clear-published`
Bulk deletes all published videos from local storage to reclaim disk space.

### `POST /api/clips/open-folder`
Opens the rendered `videos/generated/series` (or `videos/generated`) directory in Windows Explorer (`os.startfile`) for quick drag-and-drop into Meta Business Suite.

**Response `200 OK`:**
```json
{
  "ok": true,
  "path": "C:\\Users\\rushi\\Downloads\\Cliprush\\videos\\generated\\series"
}
```

---

## 4. Media Streaming & Downloads

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/media/originals/{filename}` | `GET` | Stream original wide-screen source video. |
| `/api/media/generated/{filename:path}` | `GET` | Stream 9:16 vertical MP4 video with HTTP 206 Partial Content. |
| `/api/media/thumbnails/{filename}` | `GET` | Stream JPEG thumbnail image. |
| `/api/clips/{clip_id}/download` | `GET` | Download 1080x1920 MP4 video attachment. |
| `/api/clips/{clip_id}/subtitles` | `GET` | Download standard `.srt` subtitles text file. |

---

## 5. Publishing & YouTube Endpoints

### `POST /api/clips/{clip_id}/publish`
Publishes an approved Short directly to YouTube via YouTube Data API v3.

- **Request Body:**
```json
{
  "privacy_status": "unlisted"
}
```
- **Response `200 OK`:**
```json
{
  "status": "published",
  "youtube_id": "dQw4w9WgXcQ",
  "url": "https://www.youtube.com/shorts/dQw4w9WgXcQ"
}
```

### `POST /api/clips/{clip_id}/reschedule`
Updates the scheduled `publishAt` date/time on an already-uploaded private YouTube Short without re-uploading.

### `POST /api/youtube/authorize`
Triggers the local loopback OAuth 2.0 flow, popping open the creator's default browser to authorize the YouTube channel.

---

## 6. Studio Settings Endpoints

### `GET /api/settings`
Retrieves current studio configuration and YouTube/Instagram connection state. Secret tokens are returned masked (`"••••••••••••••••"`).

**Response `200 OK`:**
```json
{
  "whisper_model": "base",
  "compute_device": "auto",
  "default_category": "GTA 6",
  "crop_preset": "center_crop",
  "subtitle_style": "bold_yellow",
  "google_client_id": "441617324617-xxxx.apps.googleusercontent.com",
  "google_refresh_token": "••••••••••••••••",
  "youtube_configured": true,
  "instagram_account_id": "17841463749569574",
  "instagram_access_token": "••••••••••••••••",
  "instagram_default_tags": "#GTA6 #GTA6Gameplay #ViceCity #Gaming #Reels #Shorts #Playthrough",
  "instagram_configured": true
}
```

### `POST /api/settings`
Saves updated studio settings. Any string value starting with `"••••"` is skipped so masked placeholders never overwrite stored secrets.

---

## 7. Serial Stream Splitter Endpoints (29h+ Episodic Engine)

### `GET /api/series`
Lists all registered stream series with timeline progress, total clips generated, and set summaries.

### `POST /api/series`
Creates or retrieves a stream series for a long-form video or stream.

- **Request Body:**
```json
{
  "video_id": 1,
  "title": "GTA 6 29h Full Playthrough (Series)"
}
```

### `GET /api/series/{series_id}`
Returns detailed progress metrics, stream cursor position, % clipped, and set-by-set breakdown.

### `POST /api/series/{series_id}/generate-batch`
Slices the next contiguous 20 clips (Parts 1–20, Parts 21–40, etc.) from the stream cursor.

- **Request Body:**
```json
{
  "batch_size": 20,
  "min_dur": 50.0,
  "max_dur": 180.0,
  "target_clip_seconds": 75.0
}
```

### `GET /api/series/{series_id}/clips`
Retrieves clips for a series, filterable by `set_number` (e.g., `?set_number=1`).

### `POST /api/series/{series_id}/render-set/{set_number}`
Submits all unrendered clips in a specific set (e.g. Set 1) for 9:16 vertical HD rendering with episode part badge (`★ PART {N} ★`).

- **Request Body:**
```json
{
  "burn_subtitles": true
}
```

### `POST /api/series/{series_id}/trim-published`
Performs lossless stream head trimming (`-c copy`) up to the earliest unpublished clip to reclaim gigabytes of disk space safely.

### `POST /api/series/{series_id}/schedule-set/{set_number}`
Uploads and schedules all clips in a series set to YouTube at 2 videos/day (`morning_time` and `evening_time`).

- **Request Body:**
```json
{
  "start_date": "2026-11-24",
  "morning_time": "06:30",
  "evening_time": "19:30",
  "timezone_offset_minutes": -330
}
```
- **Timezone Note:** `timezone_offset_minutes` matches browser `new Date().getTimezoneOffset()` (`-330` for IST UTC+5:30), converting local `06:30` / `19:30` to exact UTC `01:00:00Z` / `14:00:00Z`.

---

## 8. Instagram Reels & Creator Bridge Endpoints

> **⚠️ Incomplete Status:** Direct Meta Graph API publishing/scheduling currently falls back to local **Creator Studio Bridge** mode (`HTTP 400` when Meta cannot fetch `http://127.0.0.1:8000/...` or lacks a Page-linked `instagram_business_account` ID).

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/instagram/status` | `GET` | Returns configuration status, default tags, and live connection test result. |
| `/api/instagram/test-connection` | `POST` | Validates the stored Meta token against `/me` and checks the configured Account ID. |
| `/api/instagram/reels` | `GET` | Lists all clips with Instagram scheduled/published status for the Release Timeline. |
| `/api/instagram/schedule-set/{series_id}/{set_number}` | `POST` | Batch-schedules a series set on the local Instagram Release Calendar (2/day cadence) and attempts Meta Graph API upload. |
| `/api/clips/{clip_id}/instagram-publish` | `POST` | Publishes or schedules a single Reel (`caption`, optional `scheduled_at`). Falls back to Creator Bridge if Graph API returns an error. |
| `/api/clips/{clip_id}/instagram-package` | `GET` | Returns formatted Instagram caption, viral hashtags, video URL, and Meta Reels Composer deep-link. |
