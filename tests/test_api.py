import pytest
from pathlib import Path
from backend.ai_engine import find_highlight_candidates, generate_titles_and_metadata
from backend.database import Base, SessionLocal, engine, init_db
from backend.main import dashboard, health, get_waiting_clips_summary, render_all_clips, render_selected_clips, RenderSelectedPayload
from backend.models import Clip, Video, Job
from backend.publishing import verify_approval_gate
from backend.render_engine import format_timestamp_ass, format_timestamp_srt, generate_ass, generate_srt, _extract_word_chunks
from backend.services import parse_probe

def test_health_reports_engine_and_cuda_state():
    h = health()
    assert h["status"] == "ok"
    assert "ffmpeg_available" in h
    assert "ffprobe_available" in h
    assert "cuda_available" in h

def test_dashboard_metrics():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        data = dashboard(db)
        assert "total_videos" in data
        assert "total_shorts" in data
        assert "pending_approvals" in data
    finally:
        db.close()

def test_probe_parser_reads_video_properties():
    info = parse_probe({
        "format": {"duration": "35.5"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "30000/1001"},
            {"codec_type": "audio"}
        ]
    })
    assert info["width"] == 1920
    assert info["fps"] > 29.9
    assert info["has_audio"] is True

def test_highlight_scoring_finds_distinct_candidates():
    segments = [
        {"start": 0.0, "end": 6.0, "text": "Welcome to GTA 6, today we are testing the secret police escape."},
        {"start": 6.5, "end": 18.0, "text": "Look at this car turning at 150 miles per hour, absolutely insane driving!"},
        {"start": 18.5, "end": 35.0, "text": "We completely lost the five star wanted level right before the bridge!"}
    ]
    energy = [0.4] * 10 + [0.85] * 15 + [0.5] * 10
    cuts = [0.0, 6.2, 18.4]
    candidates = find_highlight_candidates(
        video_duration=35.0,
        segments=segments,
        energy_envelope=energy,
        scene_cuts=cuts,
        category="GTA 6",
        target_count=2
    )
    assert len(candidates) >= 1
    assert candidates[0]["duration_seconds"] >= 15.0
    assert candidates[0]["score"] >= 60.0
    assert len(candidates[0]["title_candidates"]) == 3

def test_subtitle_formatters():
    assert format_timestamp_srt(65.5) == "00:01:05,500"
    assert format_timestamp_ass(65.5) == "0:01:05.50"

def test_subtitle_file_generation(tmp_path):
    words_data = [
        {"text": "INSANE GTA 6 MOMENT", "start": 0.0, "end": 4.0}
    ]
    srt_file = tmp_path / "test.srt"
    ass_file = tmp_path / "test.ass"
    generate_srt(words_data, 0.0, 4.0, srt_file)
    generate_ass(words_data, 0.0, 4.0, ass_file, style_preset="bold_yellow")

    assert srt_file.exists()
    content = srt_file.read_text(encoding="utf-8")
    assert "INSANE GTA 6" in content
    assert "MOMENT" in content
    assert ass_file.exists()
    assert "[Script Info]" in ass_file.read_text(encoding="utf-8")

def test_approval_gate_enforcement():
    unapproved_clip = Clip(id=999, video_id=1, start_seconds=0, end_seconds=20, duration_seconds=20, status="candidate")
    with pytest.raises(ValueError, match="cannot be published because its status is 'candidate'"):
        verify_approval_gate(unapproved_clip)

    approved_clip = Clip(id=1000, video_id=1, start_seconds=0, end_seconds=20, duration_seconds=20, status="approved")
    # Should not raise
    verify_approval_gate(approved_clip)

def test_waiting_clips_summary():
    init_db()
    db = SessionLocal()
    try:
        summary = get_waiting_clips_summary(db=db)
        assert "total" in summary
        assert "waiting" in summary
        assert "rendering" in summary
        assert "rendered" in summary
        assert isinstance(summary["waiting_clip_ids"], list)
    finally:
        db.close()

def test_extract_word_chunks_precise_words():
    words = [
        {"word": "LOU,", "start": 1.2, "end": 1.74},
        {"word": "YOU", "start": 1.88, "end": 1.96},
        {"word": "STARING", "start": 1.96, "end": 2.28},
        {"word": "AT", "start": 2.28, "end": 2.58},
        {"word": "THAT", "start": 2.58, "end": 2.80},
        {"word": "WINDOW", "start": 2.80, "end": 3.10}
    ]
    chunks = _extract_word_chunks(words, 0.0, 52.0, words_per_chunk=3)
    assert len(chunks) == 2
    assert "LOU," in chunks[0]["text"]
    assert "STARING" in chunks[0]["text"]
    assert chunks[0]["start"] <= 1.2
    assert chunks[0]["end"] >= 2.28
    assert "WINDOW" in chunks[1]["text"]

def test_render_selected_endpoint():
    init_db()
    db = SessionLocal()
    try:
        # Fetch or create a test candidate clip
        c = db.query(Clip).filter(Clip.status == "candidate", Clip.rendered_video_name.is_(None)).first()
        if not c:
            v = db.query(Video).first()
            if not v:
                v = Video(original_name="test_v.mp4", stored_name="test_v.mp4", sha256="test_sha_render", size_bytes=100)
                db.add(v)
                db.commit()
            c = Clip(video_id=v.id, start_seconds=0, end_seconds=10, duration_seconds=10, status="candidate")
            db.add(c)
            db.commit()
            db.refresh(c)

        res = render_selected_clips(RenderSelectedPayload(clip_ids=[c.id], burn_subtitles=False), db=db)
        assert res["ok"] is True
        assert res["count"] >= 1
    finally:
        db.close()

def test_stream_url_validation():
    from backend.downloader import is_valid_stream_url
    assert is_valid_stream_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is True
    assert is_valid_stream_url("https://twitch.tv/videos/123456789") is True
    assert is_valid_stream_url("https://kick.com/streamer/clip/abc") is True
    assert is_valid_stream_url("not_a_valid_url") is False
    assert is_valid_stream_url("") is False
    assert is_valid_stream_url(None) is False

def test_url_import_endpoint_and_deduplication(monkeypatch):
    from fastapi import HTTPException
    from backend.main import import_video_url, UrlImportPayload
    init_db()
    db = SessionLocal()
    test_url = "https://www.youtube.com/watch?v=TEST_INGEST_URL_12345"

    # Mock enqueue_job to prevent background downloading of fake test URL during unit test
    monkeypatch.setattr("backend.main.enqueue_job", lambda *args, **kwargs: None)

    try:
        # 1. Invalid URL should raise HTTPException(422)
        with pytest.raises(HTTPException) as exc_info:
            import_video_url(UrlImportPayload(url="invalid_url", category="GTA 6"), db=db)
        assert exc_info.value.status_code == 422

        # 2. Valid URL imports successfully
        res = import_video_url(UrlImportPayload(url=test_url, category="GTA 6"), db=db)
        assert res["status"] == "downloading"
        assert res["source_url"] == test_url
        assert res["category"] == "GTA 6"
        vid_id = res["id"]

        # 3. Duplicate active URL should raise HTTPException(422)
        with pytest.raises(HTTPException) as exc_info:
            import_video_url(UrlImportPayload(url=test_url, category="GTA 6"), db=db)
        assert exc_info.value.status_code == 422
        assert "already imported" in str(exc_info.value.detail)

        # Clean up test video
        v = db.get(Video, vid_id)
        if v:
            db.delete(v)
            db.commit()
    finally:
        db.close()

def test_serial_splitter_batch_generation():
    from backend.series_engine import create_or_get_series, generate_series_batch, serialize_series
    from backend.models import Video, StreamSeries, Clip
    init_db()
    db = SessionLocal()
    try:
        # Create a mock 29-hour video (104400 seconds)
        video = Video(
            original_name="test_29hr_stream.mp4",
            stored_name="test_29hr_stream.mp4",
            sha256="hash_29hr_stream_test",
            size_bytes=104400000,
            duration_seconds=104400.0,
            status="ready",
            category="GTA 6"
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        # 1. Create series
        series = create_or_get_series(db, video.id, title="GTA 6 29h Playthrough")
        assert series.id is not None
        assert series.current_cursor == 0.0
        assert series.current_set_number == 1
        assert series.total_clips_generated == 0

        # 2. Generate Set 1 (Parts 1-20)
        batch1 = generate_series_batch(db, series.id, batch_size=20, min_dur=50.0, max_dur=180.0, target_clip_seconds=75.0)
        assert len(batch1) == 20
        assert series.current_set_number == 2
        assert series.total_clips_generated == 20
        assert batch1[0].series_part_number == 1
        assert batch1[-1].series_part_number == 20

        # Check contiguous bounds (0% overlap, no gaps)
        for i in range(len(batch1)):
            c = batch1[i]
            assert c.series_set_number == 1
            assert 50.0 <= c.duration_seconds <= 180.0
            if i > 0:
                assert round(batch1[i-1].end_seconds, 2) == round(c.start_seconds, 2)

        # 3. Generate Set 2 (Parts 21-40)
        batch2 = generate_series_batch(db, series.id, batch_size=20, min_dur=50.0, max_dur=180.0, target_clip_seconds=75.0)
        assert len(batch2) == 20
        assert series.current_set_number == 3
        assert series.total_clips_generated == 40
        assert batch2[0].series_part_number == 21
        assert batch2[-1].series_part_number == 40
        assert round(batch1[-1].end_seconds, 2) == round(batch2[0].start_seconds, 2)

        # 4. Serialize series and check stats
        summary = serialize_series(db, series)
        assert summary["total_clips_generated"] == 40
        assert len(summary["sets_summary"]) == 2
        assert summary["sets_summary"][0]["parts_label"] == "Parts 1–20"
        assert summary["sets_summary"][1]["parts_label"] == "Parts 21–40"

        # Cleanup
        db.query(Clip).filter(Clip.video_id == video.id).delete()
        db.delete(series)
        db.delete(video)
        db.commit()
    finally:
        db.close()

def test_serial_splitter_api_endpoints():
    from backend.main import (
        list_all_series, create_series_endpoint, get_series_endpoint,
        generate_series_batch_endpoint, list_series_clips_endpoint,
        CreateSeriesPayload, GenerateSeriesBatchPayload
    )
    from backend.models import Video, StreamSeries, Clip
    init_db()
    db = SessionLocal()
    try:
        video = Video(
            original_name="test_api_stream.mp4",
            stored_name="test_api_stream.mp4",
            sha256="hash_api_stream_test",
            size_bytes=7200000,
            duration_seconds=7200.0,
            status="ready",
            category="GTA 6"
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        # 1. Create series endpoint
        res_create = create_series_endpoint(CreateSeriesPayload(video_id=video.id, title="Test Stream Series"), db=db)
        series_id = res_create["id"]
        assert res_create["title"] == "Test Stream Series"
        assert res_create["current_set_number"] == 1

        # 2. Get series endpoint
        res_get = get_series_endpoint(series_id, db=db)
        assert res_get["id"] == series_id
        assert res_get["total_clips_generated"] == 0

        # 3. Generate batch endpoint (generate 5 clips)
        res_batch = generate_series_batch_endpoint(
            series_id,
            GenerateSeriesBatchPayload(batch_size=5, min_dur=50.0, max_dur=120.0, target_clip_seconds=60.0),
            db=db
        )
        assert res_batch["ok"] is True
        assert res_batch["clips_count"] == 5
        assert res_batch["parts_range"] == "Parts 1–5"

        # 4. List clips endpoint
        clips = list_series_clips_endpoint(series_id, set_number=1, db=db)
        assert len(clips) == 5
        assert clips[0]["series_part_number"] == 1

        # Cleanup
        db.query(Clip).filter(Clip.video_id == video.id).delete()
        s = db.get(StreamSeries, series_id)
        if s:
            db.delete(s)
        db.delete(video)
        db.commit()
    finally:
        db.close()

def test_character_tracking_and_adaptive_framing():
    from backend.character_tracker import init_tracker, analyze_clip_framing
    init_tracker()
    # Test on an existing video in originals if present
    from backend.models import Video
    db = SessionLocal()
    try:
        video = db.query(Video).filter(Video.status == "ready").first()
        if video and (Path("videos/originals") / video.stored_name).exists():
            v_path = Path("videos/originals") / video.stored_name
            res = analyze_clip_framing(v_path, start_sec=120.0, duration_sec=5.0, num_samples=3)
            assert "framing_mode" in res
            assert res["framing_mode"] in ("smart_crop", "stacked_split")
            if res["framing_mode"] == "smart_crop":
                assert 0.0 <= res["crop_x_norm"] <= 1.0
            else:
                assert 0.0 <= res["char1_x_norm"] <= 1.0
                assert 0.0 <= res["char2_x_norm"] <= 1.0
    finally:
        db.close()

def test_youtube_scheduling_and_rescheduling(monkeypatch):
    from backend.main import PublishPayload, ReschedulePayload, ScheduleSeriesSetPayload
    from backend.models import Clip, Video
    from datetime import datetime, timezone
    init_db()
    db = SessionLocal()
    try:
        video = Video(
            original_name="test_sched_stream.mp4",
            stored_name="test_sched_stream.mp4",
            sha256="hash_sched_test_123",
            size_bytes=1000,
            duration_seconds=120.0,
            status="ready",
            category="GTA 6"
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        clip = Clip(
            video_id=video.id,
            start_seconds=0.0,
            end_seconds=50.0,
            duration_seconds=50.0,
            selected_title="Scheduled Short Part 1",
            status="approved",
            rendered_video_name="dummy.mp4"
        )
        db.add(clip)
        db.commit()
        db.refresh(clip)

        # 1. Payload validation
        sched_time = "2026-11-25T10:00:00Z"
        p_load = PublishPayload(privacy_status="private", scheduled_at=sched_time)
        assert p_load.scheduled_at == sched_time

        r_load = ReschedulePayload(scheduled_at="2026-11-25T18:00:00Z")
        assert r_load.scheduled_at == "2026-11-25T18:00:00Z"

        batch_load = ScheduleSeriesSetPayload(start_date="2026-11-25", morning_time="10:00", evening_time="18:00")
        assert batch_load.start_date == "2026-11-25"

        # 2. Test clip model scheduled_at assignment
        dt = datetime.fromisoformat(sched_time.replace("Z", "+00:00"))
        clip.status = "scheduled"
        clip.scheduled_at = dt
        clip.youtube_id = "test_yt_id_123"
        clip.youtube_url = "https://www.youtube.com/shorts/test_yt_id_123"
        db.commit()

        assert clip.status == "scheduled"
        assert clip.youtube_id == "test_yt_id_123"
        assert clip.scheduled_at.replace(tzinfo=None) == dt.replace(tzinfo=None)

        # 3. Test rescheduling assignment
        new_dt = datetime.fromisoformat("2026-11-26T18:00:00+00:00")
        clip.scheduled_at = new_dt
        db.commit()
        assert clip.scheduled_at.replace(tzinfo=None) == new_dt.replace(tzinfo=None)

        # Cleanup
        db.delete(clip)
        db.delete(video)
        db.commit()
    finally:
        db.close()

def test_clear_queue_endpoint():
    import uuid
    from backend.main import clear_queue_endpoint
    from backend.models import Job, Clip, Video
    init_db()
    db = SessionLocal()
    try:
        uid = uuid.uuid4().hex
        v = Video(
            original_name=f"test_cq_{uid}.mp4",
            stored_name=f"test_cq_{uid}.mp4",
            sha256=f"hash_cq_{uid}",
            size_bytes=1000,
            duration_seconds=60.0,
            status="ready"
        )
        db.add(v)
        db.commit()
        db.refresh(v)

        c = Clip(video_id=v.id, start_seconds=0, end_seconds=10, duration_seconds=10, status="rendering")
        db.add(c)
        db.commit()
        db.refresh(c)

        j = Job(video_id=v.id, clip_id=c.id, job_type="render_short", status="running", stage="Rendering test", progress=30)
        db.add(j)
        db.commit()

        res = clear_queue_endpoint(db=db)
        assert res["ok"] is True
        assert res["cancelled_count"] >= 1

        db.refresh(j)
        assert j.status == "cancelled"
        db.refresh(c)
        assert c.status == "candidate"

        db.delete(j)
        db.delete(c)
        db.delete(v)
        db.commit()
    finally:
        db.close()

def test_queue_pause_and_resume_endpoints():
    import uuid
    from backend.main import (
        get_queue_status,
        pause_queue_endpoint,
        resume_queue_endpoint,
        pause_job_endpoint,
        resume_job_endpoint,
        cancel_job_endpoint
    )
    from backend.job_queue import is_queue_paused
    db = SessionLocal()
    try:
        uid = uuid.uuid4().hex[:8]
        v = Video(
            original_name=f"test_qp_{uid}.mp4",
            stored_name=f"test_qp_{uid}.mp4",
            sha256=f"hash_qp_{uid}",
            size_bytes=1000,
            duration_seconds=60.0,
            status="ready"
        )
        db.add(v)
        db.commit()
        db.refresh(v)

        j = Job(video_id=v.id, job_type="render_short", status="queued", stage="Queued", progress=0)
        db.add(j)
        db.commit()
        db.refresh(j)

        # Test pausing queue
        pause_res = pause_queue_endpoint(db=db)
        assert pause_res["ok"] is True
        assert pause_res["paused"] is True
        assert is_queue_paused() is True

        status_res = get_queue_status(db=db)
        assert status_res["paused"] is True

        # Test single job resume while queue paused
        j_res = resume_job_endpoint(j.id, db=db)
        assert j_res["ok"] is True

        # Test single job pause
        p_res = pause_job_endpoint(j.id, db=db)
        assert p_res["ok"] is True
        db.refresh(j)
        assert j.status == "paused"

        # Test resuming queue
        res_res = resume_queue_endpoint(db=db)
        assert res_res["ok"] is True
        assert res_res["paused"] is False
        assert is_queue_paused() is False

        # Test single job cancel
        can_res = cancel_job_endpoint(j.id, db=db)
        assert can_res["ok"] is True
        db.refresh(j)
        assert j.status == "cancelled"

        # Test batch pause / resume / cancel endpoints
        from backend.main import (
            batch_pause_jobs_endpoint,
            batch_resume_jobs_endpoint,
            batch_cancel_jobs_endpoint,
            BatchJobActionRequest
        )
        j2 = Job(video_id=v.id, job_type="render_short", status="queued", stage="Queued", progress=0)
        db.add(j2)
        db.commit()
        db.refresh(j2)

        bp_res = batch_pause_jobs_endpoint(BatchJobActionRequest(job_ids=[j2.id]), db=db)
        assert bp_res["ok"] is True
        assert bp_res["paused_count"] == 1
        db.refresh(j2)
        assert j2.status == "paused"

        br_res = batch_resume_jobs_endpoint(BatchJobActionRequest(job_ids=[j2.id]), db=db)
        assert br_res["ok"] is True
        assert br_res["resumed_count"] == 1
        db.refresh(j2)
        assert j2.status == "queued"

        bc_res = batch_cancel_jobs_endpoint(BatchJobActionRequest(job_ids=[j2.id]), db=db)
        assert bc_res["ok"] is True
        assert bc_res["cancelled_count"] == 1
        db.refresh(j2)
        assert j2.status == "cancelled"

        db.delete(j2)
        db.delete(j)
        db.delete(v)
        db.commit()
    finally:
        db.close()

def test_whisper_cublas_check_and_cpu_fallback():
    from backend.ai_engine import _can_use_cuda_cublas, get_whisper_model
    can_cuda = _can_use_cuda_cublas()
    assert isinstance(can_cuda, bool)
    model, device, compute = get_whisper_model("base")
    assert model is not None
    assert device in ("cuda", "cpu")
    assert compute in ("float16", "int8")
