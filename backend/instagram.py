import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import GENERATED_DIR
from .models import Activity, Clip, PublishLog, StudioSetting

META_GRAPH_VERSION = "v21.0"
IG_GRAPH_VERSION = "v22.0"


def _setting_or_env(db: Session, key: str, env_key: str, default: str | None = None) -> str | None:
    row = db.get(StudioSetting, key)
    if row and row.value:
        return row.value.strip()
    val = os.getenv(env_key)
    return val.strip() if val else default


def get_instagram_settings(db: Session) -> dict[str, str | None]:
    """Retrieve Instagram Graph API and Backblaze B2 credentials from studio_settings or environment."""
    return {
        "account_id": _setting_or_env(db, "instagram_account_id", "CLIPRUSH_INSTAGRAM_ACCOUNT_ID"),
        "access_token": _setting_or_env(db, "instagram_access_token", "CLIPRUSH_INSTAGRAM_ACCESS_TOKEN"),
        "default_tags": _setting_or_env(
            db,
            "instagram_default_tags",
            "CLIPRUSH_INSTAGRAM_DEFAULT_TAGS",
            "#GTA6 #GTA6Gameplay #ViceCity #Gaming #Reels #Shorts #Playthrough #GamingReels",
        ),
        "b2_endpoint": _setting_or_env(db, "b2_endpoint", "CLIPRUSH_B2_ENDPOINT"),
        "b2_key_id": _setting_or_env(db, "b2_key_id", "CLIPRUSH_B2_KEY_ID"),
        "b2_application_key": _setting_or_env(db, "b2_application_key", "CLIPRUSH_B2_APPLICATION_KEY"),
        "b2_bucket_name": _setting_or_env(db, "b2_bucket_name", "CLIPRUSH_B2_BUCKET_NAME"),
        "b2_public_base_url": _setting_or_env(db, "b2_public_base_url", "CLIPRUSH_B2_PUBLIC_BASE_URL"),
    }


def _has_b2_config(settings: dict[str, str | None]) -> bool:
    return bool(
        settings.get("b2_endpoint")
        and settings.get("b2_key_id")
        and settings.get("b2_application_key")
        and settings.get("b2_bucket_name")
    )


def _get_b2_client(settings: dict[str, str | None]):
    import boto3
    from botocore.config import Config

    raw_endpoint = (settings["b2_endpoint"] or "").strip()
    if raw_endpoint.startswith("http://") or raw_endpoint.startswith("https://"):
        endpoint_url = raw_endpoint.rstrip("/")
    else:
        endpoint_url = f"https://{raw_endpoint.rstrip('/')}"

    # Extract region for Backblaze B2 S3 endpoint (e.g. s3.eu-central-003.backblazeb2.com -> eu-central-003)
    region = "us-west-004"
    host = urllib.parse.urlparse(endpoint_url).netloc
    parts = host.split(".")
    if len(parts) >= 3 and parts[0] == "s3":
        region = parts[1]

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings["b2_key_id"],
        aws_secret_access_key=settings["b2_application_key"],
        region_name=region,
        config=Config(signature_version="s3v4"),
    )


def test_b2_connection(db: Session) -> dict[str, Any]:
    """Verify Backblaze B2 bucket access for temporary Instagram Reel hosting."""
    settings = get_instagram_settings(db)
    if not _has_b2_config(settings):
        return {
            "connected": False,
            "message": "Backblaze B2 credentials not configured yet. Add S3 Endpoint, Key ID, Application Key, and Bucket Name in Studio Settings.",
        }
    try:
        client = _get_b2_client(settings)
        bucket = settings["b2_bucket_name"]
        client.head_bucket(Bucket=bucket)
        return {
            "connected": True,
            "bucket": bucket,
            "endpoint": settings["b2_endpoint"],
            "has_public_base_url": bool(settings.get("b2_public_base_url")),
            "message": f"✓ Connected to Backblaze B2 bucket '{bucket}'!",
        }
    except Exception as exc:
        return {
            "connected": False,
            "error": str(exc),
            "message": f"Backblaze B2 connection failed: {exc}",
        }


def _upload_to_b2(settings: dict[str, str | None], local_path, clip_id: int) -> tuple[str, str]:
    """Upload rendered MP4 to Backblaze B2 and return (object_key, public_or_presigned_url)."""
    client = _get_b2_client(settings)
    bucket = settings["b2_bucket_name"]
    object_key = f"cliprush-ig/clip_{clip_id}_{uuid.uuid4().hex[:8]}.mp4"

    client.upload_file(
        str(local_path),
        bucket,
        object_key,
        ExtraArgs={"ContentType": "video/mp4"},
    )

    public_base = (settings.get("b2_public_base_url") or "").rstrip("/")
    if public_base:
        video_url = f"{public_base}/{object_key}"
    else:
        video_url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": object_key},
            ExpiresIn=3600,
        )
    return object_key, video_url


def _delete_from_b2(settings: dict[str, str | None], object_key: str) -> bool:
    """Delete temporary MP4 object from Backblaze B2 after publishing or failure."""
    try:
        client = _get_b2_client(settings)
        client.delete_object(Bucket=settings["b2_bucket_name"], Key=object_key)
        return True
    except Exception:
        return False


def _meta_request(url: str, data: dict[str, str] | None = None, timeout: int = 30) -> dict[str, Any]:
    """Perform a Meta Graph API GET or POST request and surface Meta's exact error message."""
    encoded = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=encoded, headers={"User-Agent": "ClipRush/2.8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as err:
        raw_body = err.read().decode(errors="replace")
        try:
            err_json = json.loads(raw_body).get("error", {})
            msg = err_json.get("message") or raw_body
            code = err_json.get("code")
            subcode = err_json.get("error_subcode")
            detail = f"Meta API Error ({err.code}, code={code}, subcode={subcode}): {msg}"
        except Exception:
            detail = f"Meta API HTTP {err.code}: {raw_body}"
        raise RuntimeError(detail) from err


def _is_instagram_login_token(token: str) -> dict[str, Any] | None:
    """Check if the token is an Instagram User Access Token (Instagram API with Instagram Login — no Facebook Page needed)."""
    try:
        info = _meta_request(
            f"https://graph.instagram.com/{IG_GRAPH_VERSION}/me?fields=id,user_id,username,account_type&access_token={urllib.parse.quote(token)}",
            timeout=10,
        )
        if info.get("id") or info.get("user_id"):
            return info
    except Exception:
        pass
    return None


def test_instagram_connection(db: Session) -> dict[str, Any]:
    """Test connectivity via Instagram Login (graph.instagram.com) or Facebook Login (graph.facebook.com)."""
    settings = get_instagram_settings(db)
    acc_id = settings["account_id"]
    token = settings["access_token"]
    b2_ready = _has_b2_config(settings)

    if not token:
        return {
            "connected": False,
            "mode": "creator_bridge",
            "b2_configured": b2_ready,
            "message": "Instagram API credentials not configured yet. Operating in Creator Studio Bridge mode.",
        }

    # Step 0: Check Instagram API with Instagram Login (no Facebook Page required!)
    ig_login = _is_instagram_login_token(token)
    if ig_login:
        ig_uid = str(ig_login.get("user_id") or ig_login.get("id"))
        uname = ig_login.get("username", ig_uid)
        return {
            "connected": True,
            "mode": "instagram_login",
            "b2_configured": b2_ready,
            "account_id": ig_uid,
            "username": uname,
            "message": (
                f"✓ Connected to @{uname} (ID: {ig_uid}) via Instagram Login (no Facebook Page needed!)"
                + (" + Backblaze B2 ready!" if b2_ready else " (Configure Backblaze B2 in Studio Settings to publish).")
            ),
        }

    if not acc_id:
        return {
            "connected": False,
            "mode": "creator_bridge",
            "b2_configured": b2_ready,
            "message": "Instagram Account ID not configured yet.",
        }

    # Step 1: Validate Facebook User token with Meta user profile
    try:
        user_data = _meta_request(
            f"https://graph.facebook.com/{META_GRAPH_VERSION}/me?fields=id,name&access_token={urllib.parse.quote(token)}",
            timeout=10,
        )
        user_name = user_data.get("name", "Meta User")
    except Exception as me_exc:
        return {
            "connected": False,
            "mode": "creator_bridge",
            "b2_configured": b2_ready,
            "error": str(me_exc),
            "message": f"Token validation failed: {me_exc}",
        }

    # Step 2: Check direct IG Business/Creator Account ID
    try:
        data = _meta_request(
            f"https://graph.facebook.com/{META_GRAPH_VERSION}/{acc_id}?fields=id,username,name,profile_picture_url&access_token={urllib.parse.quote(token)}",
            timeout=10,
        )
        return {
            "connected": True,
            "mode": "graph_api",
            "b2_configured": b2_ready,
            "account_id": data.get("id"),
            "username": data.get("username"),
            "name": data.get("name"),
            "profile_picture_url": data.get("profile_picture_url"),
            "message": (
                f"✓ Connected to @{data.get('username', acc_id)} via Meta Graph API"
                + (" + Backblaze B2 ready!" if b2_ready else " (Configure Backblaze B2 in Studio Settings to publish directly).")
            ),
        }
    except Exception:
        pass

    # Step 3: Try discovering a Facebook Page-linked Instagram Business Account via /me/accounts
    try:
        pages = _meta_request(
            f"https://graph.facebook.com/{META_GRAPH_VERSION}/me/accounts?fields=id,name,instagram_business_account{{id,username,name}}&access_token={urllib.parse.quote(token)}",
            timeout=10,
        )
        for page in pages.get("data", []):
            ig_biz = page.get("instagram_business_account")
            if ig_biz and ig_biz.get("id"):
                return {
                    "connected": True,
                    "mode": "graph_api",
                    "b2_configured": b2_ready,
                    "discovered_account_id": ig_biz["id"],
                    "username": ig_biz.get("username"),
                    "page_name": page.get("name"),
                    "message": f"✓ Found Page-linked Instagram @{ig_biz.get('username')} (ID: {ig_biz['id']}). Update Instagram Account ID in Studio Settings to use it!",
                }
    except Exception:
        pass

    return {
        "connected": False,
        "mode": "creator_bridge",
        "b2_configured": b2_ready,
        "user_name": user_name,
        "account_id": acc_id,
        "message": (
            f"Token valid for '{user_name}', but Account ID {acc_id} is not a Facebook-Page-linked Instagram Business Account ID. "
            "Link your Instagram Professional account to a Facebook Page to enable direct Graph API publishing."
        ),
    }


def format_instagram_caption(clip: Clip, default_tags: str) -> str:
    """Format an optimized Instagram Reels caption with title, description, and hashtags."""
    title = clip.selected_title or f"Short #{clip.id}"
    desc = clip.description or ""

    tags_list = []
    if clip.tags:
        tags_list.extend([f"#{t.strip('# ')}" for t in clip.tags.split(",") if t.strip()])
    if default_tags:
        tags_list.extend([f"#{t.strip('# ')}" for t in default_tags.split() if t.strip()])

    unique_tags = list(dict.fromkeys(tags_list))[:25]
    tags_block = " ".join(unique_tags)

    caption = f"{title}\n\n{desc}\n\n.\n.\n{tags_block}".strip()
    return caption[:2200]


def _poll_ig_container_ready(creation_id: str, token: str, graph_base: str, max_wait_seconds: int = 90) -> None:
    """Poll Meta/Instagram Graph API until the Reels media container finishes processing."""
    deadline = time.monotonic() + max_wait_seconds
    status_url = (
        f"{graph_base}/{creation_id}"
        f"?fields=status_code,status&access_token={urllib.parse.quote(token)}"
    )
    while time.monotonic() < deadline:
        info = _meta_request(status_url, timeout=15)
        code = (info.get("status_code") or "").upper()
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Meta video processing failed ({code}): {info.get('status') or 'Unknown error'}")
        time.sleep(3)
    raise RuntimeError(f"Timed out waiting for Meta to process Reel container {creation_id}.")


def publish_or_schedule_instagram_reel(
    db: Session,
    clip_id: int,
    caption: str | None = None,
    scheduled_at: datetime | str | None = None,
) -> dict[str, Any]:
    """
    Publish an approved Short immediately as an Instagram Reel via Backblaze B2 + Meta Graph API,
    or save a scheduled slot in the local Creator Studio Bridge calendar.
    """
    clip = db.get(Clip, clip_id)
    if not clip:
        raise ValueError("Clip not found.")

    local_path = GENERATED_DIR / clip.rendered_video_name if clip.rendered_video_name else None
    if not (local_path and local_path.exists()):
        raise ValueError(f"Clip #{clip.id} must be rendered before publishing to Instagram.")

    settings = get_instagram_settings(db)
    final_caption = caption or format_instagram_caption(clip, settings["default_tags"] or "")

    # Scheduled mode: Meta IG Graph API does not support native scheduled_publish_time on Reels
    if scheduled_at:
        if isinstance(scheduled_at, str):
            sched_dt = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
        else:
            sched_dt = scheduled_at
        sched_dt = sched_dt.replace(tzinfo=timezone.utc) if sched_dt.tzinfo is None else sched_dt.astimezone(timezone.utc)
        sched_dt_str = sched_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        clip.instagram_status = "scheduled"
        clip.instagram_scheduled_at = sched_dt
        db.add(PublishLog(clip_id=clip.id, platform="instagram", title=clip.selected_title, status="scheduled", remote_url=clip.instagram_url))
        db.add(Activity(message=f"Saved Instagram Reel #{clip.id} to Release Calendar for {sched_dt_str} (Meta Business Suite Bridge).", level="info"))
        db.commit()
        return {
            "status": "scheduled",
            "instagram_media_id": clip.instagram_media_id,
            "instagram_url": clip.instagram_url,
            "meta_business_url": "https://business.facebook.com/latest/reels_composer",
            "scheduled_at": sched_dt_str,
            "caption": final_caption,
            "video_url": f"/api/media/generated/{clip.rendered_video_name}",
            "message": f"Saved Reel to ClipRush Release Calendar for {sched_dt_str}. (Meta API does not support remote Reel scheduling — use Meta Business Suite Composer or Publish Now.)",
        }

    # Immediate Publish Mode via Backblaze B2 -> Instagram/Meta Graph API -> Gradual B2 Cleanup
    acc_id = settings["account_id"]
    token = settings["access_token"]
    if not token:
        raise ValueError("Instagram Access Token is required in Studio Settings before publishing.")
    if not _has_b2_config(settings):
        raise ValueError("Backblaze B2 credentials (S3 Endpoint, Key ID, Application Key, Bucket Name) are required in Studio Settings to host the Reel temporarily for Meta.")

    ig_login = _is_instagram_login_token(token)
    if ig_login:
        graph_base = f"https://graph.instagram.com/{IG_GRAPH_VERSION}"
        target_ig_id = str(ig_login.get("user_id") or ig_login.get("id"))
    else:
        if not acc_id:
            raise ValueError("Instagram Account ID is required in Studio Settings when using a Facebook Graph API token.")
        graph_base = f"https://graph.facebook.com/{META_GRAPH_VERSION}"
        target_ig_id = acc_id

    b2_key = None
    try:
        # 1. Upload local MP4 to Backblaze B2
        b2_key, b2_video_url = _upload_to_b2(settings, local_path, clip.id)

        # 2. Create Reels container pointing to Backblaze B2 URL
        create_res = _meta_request(
            f"{graph_base}/{target_ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": b2_video_url,
                "caption": final_caption,
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=30,
        )
        creation_id = create_res.get("id")
        if not creation_id:
            raise RuntimeError(f"Instagram did not return a media container ID: {create_res}")

        # 3. Poll until Instagram finishes downloading & processing the video from Backblaze B2
        _poll_ig_container_ready(creation_id, token, graph_base, max_wait_seconds=90)

        # 4. Publish the Reel live to Instagram
        pub_res = _meta_request(
            f"{graph_base}/{target_ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=30,
        )
        ig_media_id = pub_res.get("id") or creation_id

        # 5. Fetch real permalink if available
        ig_url = f"https://www.instagram.com/p/{ig_media_id}/"
        try:
            meta_info = _meta_request(
                f"{graph_base}/{ig_media_id}?fields=permalink&access_token={urllib.parse.quote(token)}",
                timeout=10,
            )
            if meta_info.get("permalink"):
                ig_url = meta_info["permalink"]
        except Exception:
            pass

        clip.instagram_status = "published"
        clip.instagram_media_id = ig_media_id
        clip.instagram_url = ig_url
        db.add(PublishLog(clip_id=clip.id, platform="instagram", title=clip.selected_title, status="success", remote_url=ig_url))
        db.add(Activity(message=f"Published Instagram Reel #{clip.id} via Backblaze B2: \"{clip.selected_title}\"", level="success"))
        db.commit()

        return {
            "status": "published",
            "instagram_media_id": ig_media_id,
            "instagram_url": ig_url,
            "b2_cleaned": True,
            "caption": final_caption,
            "video_url": f"/api/media/generated/{clip.rendered_video_name}",
            "message": "🎉 Successfully published Reel directly to Instagram! Temporary Backblaze B2 file cleaned up.",
        }
    except Exception as exc:
        db.add(PublishLog(clip_id=clip.id, platform="instagram", title=clip.selected_title, status="failed", error_message=str(exc)))
        db.add(Activity(message=f"Instagram Reel #{clip.id} publish failed: {exc}", level="error"))
        db.commit()
        raise ValueError(str(exc)) from exc
    finally:
        # Gradual cleanup: always remove the temporary B2 object (local MP4 stays untouched for YouTube)
        if b2_key:
            b2_cleaned = _delete_from_b2(settings, b2_key)
            if b2_cleaned:
                db.add(Activity(message=f"Gradual B2 cleanup: removed temporary '{b2_key}' from Backblaze B2.", level="info"))
                db.commit()


def schedule_instagram_series_set(
    db: Session,
    series_id: int,
    set_number: int,
    start_date: str,
    morning_time: str = "06:30",
    evening_time: str = "19:30",
    timezone_offset_minutes: int | None = None,
) -> dict[str, Any]:
    """Auto-schedule all episodes of a series set on the local Instagram Release Calendar with 2/day cadence."""
    clips = db.scalars(
        select(Clip).where(Clip.series_id == series_id, Clip.series_set_number == set_number).order_by(Clip.series_part_number.asc())
    ).all()
    if not clips:
        raise ValueError(f"No clips found for Set #{set_number}")

    base_date = datetime.strptime(start_date, "%Y-%m-%d").date()
    results = []
    errors = []

    for idx, c in enumerate(clips):
        day_offset = idx // 2
        is_evening = (idx % 2) == 1
        slot_time_str = evening_time if is_evening else morning_time
        slot_date = base_date + timedelta(days=day_offset)

        try:
            h, m = [int(p) for p in slot_time_str.split(":")[:2]]
        except Exception:
            h, m = (19, 0) if is_evening else (9, 0)

        local_dt = datetime(slot_date.year, slot_date.month, slot_date.day, h, m, 0)
        utc_dt = local_dt + timedelta(minutes=timezone_offset_minutes) if timezone_offset_minutes is not None else local_dt
        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
        slot_dt_str = utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        try:
            res = publish_or_schedule_instagram_reel(db, c.id, scheduled_at=utc_dt)
            results.append({
                "clip_id": c.id,
                "part_number": c.series_part_number,
                "status": res["status"],
                "scheduled_at": slot_dt_str,
                "video_url": res["video_url"],
                "caption": res["caption"],
            })
        except Exception as exc:
            errors.append(f"Part #{c.series_part_number}: {exc}")

    import math
    days_count = math.ceil(len(clips) / 2)
    return {
        "ok": len(results) > 0,
        "set_number": set_number,
        "clip_count": len(clips),
        "days_count": days_count,
        "scheduled_count": len(results),
        "scheduled_items": results,
        "errors": errors,
        "message": f"Saved {len(results)}/{len(clips)} Instagram Reels to your ClipRush Release Calendar across {days_count} days.",
    }
