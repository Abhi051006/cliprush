import json
import sys
from pathlib import Path

# Add project root to sys.path so backend modules can be imported
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from google_auth_oauthlib.flow import InstalledAppFlow
from backend.database import SessionLocal
from backend.models import StudioSetting

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly"
]

def main():
    db = SessionLocal()
    client_id = None
    client_secret = None
    json_path = None

    # Check if argument is a JSON file or if one was downloaded into Downloads or project root
    if len(sys.argv) == 2 and sys.argv[1].endswith(".json") and Path(sys.argv[1]).exists():
        json_path = Path(sys.argv[1])
    else:
        candidates = (
            list(Path(".").glob("client_secret*.json"))
            + list(Path.home().glob("Downloads/client_secret*.json"))
        )
        if candidates:
            json_path = candidates[0]

    if json_path and json_path.exists():
        print(f"Loading OAuth config from: {json_path}")
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            cfg = data.get("installed") or data.get("web") or {}
            client_id = cfg.get("client_id")
            client_secret = cfg.get("client_secret")

        flow = InstalledAppFlow.from_client_secrets_file(str(json_path), SCOPES)
    else:
        if len(sys.argv) >= 3:
            client_id = sys.argv[1].strip()
            client_secret = sys.argv[2].strip()
        else:
            s_id = db.get(StudioSetting, "google_client_id") or db.get(StudioSetting, "youtube_client_id")
            s_sec = db.get(StudioSetting, "google_client_secret") or db.get(StudioSetting, "youtube_client_secret")
            if s_id and s_sec:
                client_id = s_id.value
                client_secret = s_sec.value

        if not client_id or not client_secret:
            print("Usage: python scripts/auth_youtube.py <CLIENT_ID> <CLIENT_SECRET>")
            print("Or place client_secret_*.json in project directory or Downloads.")
            db.close()
            sys.exit(1)

        client_config = {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost", "http://127.0.0.1"]
            }
        }
        flow = InstalledAppFlow.from_client_config(client_config, SCOPES)

    print("\nOpening browser for Google Authorization...")
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

    print("\n==========================================")
    print("SUCCESS! YouTube Account Authorized!")
    print(f"Refresh Token: {creds.refresh_token}")
    print("==========================================\n")

    for k, v in [
        ("google_client_id", client_id),
        ("google_client_secret", client_secret),
        ("google_refresh_token", creds.refresh_token or ""),
        ("youtube_client_id", client_id),
        ("youtube_client_secret", client_secret),
        ("youtube_refresh_token", creds.refresh_token or ""),
    ]:
        s = db.get(StudioSetting, k)
        if not s:
            s = StudioSetting(key=k, value=v or "")
            db.add(s)
        else:
            s.value = v or ""

    db.commit()
    db.close()
    print("Saved directly into ClipRush Studio Settings!")

if __name__ == "__main__":
    main()
