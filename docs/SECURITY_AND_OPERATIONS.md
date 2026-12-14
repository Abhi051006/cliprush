# ClipRush Studio — Security, Privacy & Operational Governance

**Version:** 2.0.0  
**Target:** Local-First Privacy & Operational Safety  

---

## 1. Zero-Cloud Privacy Model

Unlike cloud-based editing platforms, ClipRush is built on a **Strict Local-First Guarantee**:
- **Source Footage & Renders:** Unprocessed source videos, rendered 9:16 Shorts, and audio extracts never leave the local machine.
- **AI Inference:** Speech-to-text transcription (Faster-Whisper), loudness profiling, and scene detection run entirely in local memory via CTranslate2 and FFmpeg.
- **Database Storage:** All metadata, titles, transcripts, and logs reside in an encrypted/local SQLite database file at `data/cliprush.db`.

---

## 2. Google OAuth 2.0 & YouTube API Security

### Desktop Application Flow (RFC 8252 compliant)
- ClipRush utilizes Google's official **Desktop Client** authorization flow with a local loopback server (`http://localhost:<port>`).
- Client ID and Client Secret are stored strictly in local SQLite (`studio_settings` table).
- The acquired **Refresh Token** (`1//...`) is stored locally and used exclusively to authenticate background upload requests to `https://www.googleapis.com/upload/youtube/v3/videos`.
- Scope is strictly constrained to YouTube uploads and channel read:
  - `https://www.googleapis.com/auth/youtube.upload`
  - `https://www.googleapis.com/auth/youtube.readonly`

---

## 3. Meta / Instagram Graph API Credentials & Masking

- **Masked Retrieval & Safe Updates:** `GET /api/settings` returns `"••••••••••••••••"` for both `google_refresh_token` and `instagram_access_token` when configured, preventing raw secret exposure in the browser UI. `POST /api/settings` ignores values starting with `"••••"` so saving other preferences never overwrites stored tokens.
- **Known Token & Upload Constraints (Incomplete):**
  - Short-lived User Access Tokens from Meta Graph API Explorer expire quickly or invalidate upon Facebook session changes (`OAuthException` code `190`, subcode `467`).
  - Direct Graph API publishing from `127.0.0.1` is incomplete until binary resumable uploads (`rupload.facebook.com`) and a Facebook Page-linked `instagram_business_account` ID are implemented.

---

## 4. Storage Rotation & Disk Governance

Short-form video rendering produces heavy disk usage (approx. 50–150 MB per rendered 1080x1920 Short). ClipRush enforces strict directory isolation and automated cleanup mechanisms:

| Directory | Purpose | Retention Policy |
| :--- | :--- | :--- |
| `videos/originals/` | Raw ingested footage | Persists until explicitly deleted by creator. |
| `videos/generated/tier1_best/` | Top 5–10 viral highlights | Active candidate storage. |
| `videos/generated/tier2_secondary/` | Up to 20 secondary clips | Active candidate storage. |
| `videos/generated/tier3_remaining/` | 100% sequential footage coverage | Active candidate storage. |
| `videos/generated/published/` | Shorts uploaded to YouTube | Isolated for quick purging. |

### Storage Clearance Actions:
1. **Per-Short Deletion:** Individual **`🗑 Delete`** button on each row in **Export & Publish** safely unlinks the rendered MP4, SRT, and ASS files from disk.
2. **Bulk Published Purge:** The **`🧹 Clear All Published Videos`** endpoint sweeps `videos/generated/published/`, unlinks all files, and removes published DB records, instantly reclaiming disk space.

---

## 5. Disaster Recovery & Orphan Job Handling

- If the server or PC abruptly powers off during a 9:16 render, the background queue lifecycle automatically runs `recover_orphaned_jobs()` on boot.
- Any job stuck in `running` status is automatically transitioned to `failed` with an informative error message, preventing queue deadlock and allowing the creator to re-render with one click.
