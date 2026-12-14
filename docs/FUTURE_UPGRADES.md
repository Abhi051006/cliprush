# ClipRush Studio — Future Upgrades & Implementation Plan

**Status:** Planned (Deferred for Future Implementation)  
**Target Account:** YouTube Cloud Scheduler + Outlook Calendar (`cliprush.gta6gta5@outlook.com`)  

---

## 1. Smart Publishing Calendar & Outlook Sync

### Goal
Prevent accidental double-booking or wasted content days when scheduling new series sets (for example, when Shorts are already scheduled through the 30th and a new set is generated). Keep manual date/time selection as the primary workflow, while adding an intelligent **date-suggestion side feature** and automatic calendar recording on confirmation.

---

### Core Behavioral Rules
1. **Manual Date & Time Selection Stays Primary:**
   - The existing date/time pickers and **Upload & Auto-Schedule Set** flow remain the default main controls.
2. **"✨ Suggest Next Empty Date" (Side Feature — Suggest Only):**
   - Clicking **✨ Suggest Next Empty Date** checks all occupied dates/slots in ClipRush's calendar (and Outlook Calendar if connected).
   - It finds the **next adjacent empty date** immediately after the last scheduled video with **zero gaps** (e.g., if videos are scheduled through `2026-11-30`, it suggests `2026-12-01` at `06:30` and `19:30`).
   - **Strict Confirmation Rule:** It **only suggests** and previews the dates — it never uploads or schedules anything automatically until the user reviews and taps **Confirm / Upload & Auto-Schedule Set**.
3. **Overlap / Collision Warning:**
   - If the user manually picks a start date that already has scheduled Shorts, display a clear **⚠️ Date Overlap Warning** showing which parts already occupy that date.
4. **Automatic Calendar Recording on Confirm:**
   - The moment the user taps **Confirm** and ClipRush uploads & schedules the videos to YouTube Cloud, those exact release dates/times and episode titles are **automatically noted down** in the calendar (ClipRush local calendar + Outlook Calendar if connected) so the next scheduling run sees them immediately.

---

## 2. Implementation Upgrade Plan

### Phase 1: Backend Smart Slot Finder & Calendar Store
- **New Module:** `backend/calendar_engine.py`
  - `get_occupied_slots(db, tz_offset_minutes)`: Queries `clips` where `status in ("scheduled", "published")` and `scheduled_at IS NOT NULL`, plus Outlook Calendar events if Microsoft Graph is connected.
  - `suggest_next_available_start(db, clip_count, morning_time, evening_time, tz_offset_minutes)`: Finds the earliest contiguous start date after the latest occupied date (or fills empty 2/day slots if desired) with zero overlap, returning `{ suggested_start_date, last_occupied_date, occupied_dates_count, reason }`.
  - `check_date_conflicts(db, start_date, clip_count, morning_time, evening_time, tz_offset_minutes)`: Returns any overlapping `(date, slot, existing_clip_title)` entries.
- **New Endpoints in `backend/main.py`:**
  - `GET /api/scheduler/suggest-next-slot` — Returns the suggested adjacent start date and conflict-free preview.
  - `GET /api/scheduler/calendar-summary` — Returns occupied dates and slot counts for the UI calendar strip.
- **Hook into Confirm Flow (`schedule_series_set_endpoint` & `publish_to_youtube`):**
  - On successful YouTube upload/schedule confirmation, automatically record the scheduled date/time in ClipRush's calendar state and push calendar events to Outlook (if connected).

### Phase 2: Frontend UI (YouTube Cloud Scheduler & Batch Modal)
- **Files:** `frontend/index.html`, `frontend/app.js`
- **Controls Added (Side Feature):**
  - Add a **✨ Suggest Next Empty Date** button right beside the **Starting Date** input in both `#tab-scheduler` and `#batchScheduleModal`.
  - Add a subtle status banner below the date picker:
    - When suggested: `✨ Suggested 01 Dec 2026 (adjacent to your last scheduled Short on 30 Nov 2026). Tap Confirm below to schedule.`
    - When manual date overlaps: `⚠️ 2 Shorts already scheduled on this date — adjust date or click Suggest Next Empty Date.`
  - Add a compact **Occupied Dates Strip** showing booked days vs. open days at a glance.

### Phase 3: Outlook Calendar Integration (`cliprush.gta6gta5@outlook.com`)
- **Option A — Instant `.ics` Calendar Export (Zero Setup):**
  - `GET /api/scheduler/export.ics` generates a standard iCalendar (`.ics`) feed of all scheduled YouTube Shorts.
  - **📅 Export to Outlook (.ics)** button in `#tab-scheduler` downloads the file to open directly in Outlook.
- **Option B — Live Two-Way Microsoft Graph API Sync:**
  - **Studio Settings (`#tab-settings`):** Add Microsoft OAuth fields (`microsoft_client_id`, `microsoft_refresh_token` masked as `••••••••••••••••`, **🔑 Connect Outlook Calendar** button).
  - **OAuth Flow:** Loopback/Device-Code OAuth2 with scopes `Calendars.ReadWrite` and `offline_access`.
  - **Read Busy Dates:** Query `GET https://graph.microsoft.com/v1.0/me/calendarView` before suggesting dates so manual Outlook events are also respected.
  - **Auto-Write Events on Confirm:** When the user taps **Confirm** and videos schedule to YouTube, call `POST https://graph.microsoft.com/v1.0/me/events` for each Short (`Subject: "▶ YouTube Short: Part X"`, `Start/End`, `TimeZone`).

---

## 3. Verification Checklist (When Implemented)
- [ ] With clips scheduled through Nov 30, clicking **✨ Suggest Next Empty Date** populates `2026-12-01` without triggering any upload.
- [ ] Selecting a booked date manually displays the overlap warning without blocking manual override.
- [ ] Tapping **Confirm** schedules videos on YouTube Cloud and records all new dates in the local calendar + Outlook Calendar (`cliprush.gta6gta5@outlook.com`).
- [ ] Calling **✨ Suggest Next Empty Date** a second time immediately advances past the newly scheduled dates with zero gaps.
