from datetime import datetime, timezone
import json
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def now():
    return datetime.now(timezone.utc)

class Video(Base):
    __tablename__ = "videos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255), unique=True)
    category: Mapped[str] = mapped_column(String(100), default="GTA 6")
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    codec: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    jobs: Mapped[list["Job"]] = relationship("Job", back_populates="video", cascade="all, delete-orphan")
    clips: Mapped[list["Clip"]] = relationship("Clip", back_populates="video", cascade="all, delete-orphan")

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=True)
    clip_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("clips.id", ondelete="CASCADE"), nullable=True)
    job_type: Mapped[str] = mapped_column(String(50)) # validate, analyze_and_clip, render_short, publish
    status: Mapped[str] = mapped_column(String(40), default="queued") # queued, running, completed, failed, cancelled
    stage: Mapped[str] = mapped_column(String(100), default="Queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    video: Mapped["Video | None"] = relationship("Video", back_populates="jobs")
    clip: Mapped["Clip | None"] = relationship("Clip", back_populates="jobs")

class Clip(Base):
    __tablename__ = "clips"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(Integer, ForeignKey("videos.id", ondelete="CASCADE"))
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    duration_seconds: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float, default=75.0) # 0 - 100
    score_reasons: Mapped[str] = mapped_column(Text, default="[]") # JSON list of reasons
    transcript_segment: Mapped[str] = mapped_column(Text, default="")
    title_candidates: Mapped[str] = mapped_column(Text, default="[]") # JSON list of 3 titles
    selected_title: Mapped[str] = mapped_column(String(255), default="Epic Moment")
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="")
    tier: Mapped[str] = mapped_column(String(30), default="tier1") # tier1, tier2, tier3, series
    series_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("stream_series.id", ondelete="CASCADE"), nullable=True)
    series_part_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    series_set_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    crop_preset: Mapped[str] = mapped_column(String(50), default="center_crop") # center_crop, blur_fill
    burn_subtitles: Mapped[bool] = mapped_column(Boolean, default=True) # True: burn in ASS, False: no subtitles
    status: Mapped[str] = mapped_column(String(40), default="candidate") # candidate, rendering, ready, approved, rejected, published
    rendered_video_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    srt_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ass_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    thumbnail_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    youtube_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    youtube_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    instagram_media_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    instagram_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    instagram_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    instagram_status: Mapped[str | None] = mapped_column(String(40), nullable=True) # None, scheduled, published
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    video: Mapped["Video"] = relationship("Video", back_populates="clips")
    series: Mapped["StreamSeries | None"] = relationship("StreamSeries", back_populates="clips")
    jobs: Mapped[list["Job"]] = relationship("Job", back_populates="clip", cascade="all, delete-orphan")
    publish_logs: Mapped[list["PublishLog"]] = relationship("PublishLog", back_populates="clip", cascade="all, delete-orphan")

class StreamSeries(Base):
    __tablename__ = "stream_series"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    current_cursor: Mapped[float] = mapped_column(Float, default=0.0) # Seconds into stream where next batch starts
    current_set_number: Mapped[int] = mapped_column(Integer, default=1)
    total_clips_generated: Mapped[int] = mapped_column(Integer, default=0)
    clip_min_duration: Mapped[float] = mapped_column(Float, default=50.0)
    clip_max_duration: Mapped[float] = mapped_column(Float, default=180.0)
    batch_size: Mapped[int] = mapped_column(Integer, default=20)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    video: Mapped["Video"] = relationship("Video")
    clips: Mapped[list["Clip"]] = relationship("Clip", back_populates="series", cascade="all, delete-orphan")

class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message: Mapped[str] = mapped_column(String(500))
    level: Mapped[str] = mapped_column(String(20), default="info")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class StudioSetting(Base):
    __tablename__ = "studio_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

class PublishLog(Base):
    __tablename__ = "publish_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    clip_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("clips.id", ondelete="SET NULL"), nullable=True)
    platform: Mapped[str] = mapped_column(String(50), default="youtube")
    title: Mapped[str] = mapped_column(String(255))
    remote_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    clip: Mapped["Clip | None"] = relationship("Clip", back_populates="publish_logs")
