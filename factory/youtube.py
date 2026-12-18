"""الرفع على يوتيوب والتحكم في حالة النشر (علني / مجدول / خاص)."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any, Dict, List

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from factory import config

log = logging.getLogger(__name__)
SCOPES = ["https://www.googleapis.com/auth/youtube"]


def authorize() -> None:
    """مرة واحدة على الماك: بيفتح المتصفح، ويطبع التوكن اللي هيتحط في GitHub Secrets."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    if not config.CLIENT_SECRET_FILE.exists():
        raise SystemExit(f"حط client_secret.json (OAuth Desktop app) هنا: {config.CLIENT_SECRET_FILE}")
    flow = InstalledAppFlow.from_client_secrets_file(str(config.CLIENT_SECRET_FILE), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    config.YOUTUBE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    config.YOUTUBE_TOKEN_FILE.chmod(0o600)
    print(f"\n✅ التوكن اتحفظ في {config.YOUTUBE_TOKEN_FILE}")
    print("انسخ محتوى الملف ده كله وحطه في GitHub Secret اسمه YOUTUBE_TOKEN_JSON")


def _creds() -> Credentials:
    if config.YOUTUBE_TOKEN_JSON:
        info = json.loads(config.YOUTUBE_TOKEN_JSON)
    elif config.YOUTUBE_TOKEN_FILE.exists():
        info = json.loads(config.YOUTUBE_TOKEN_FILE.read_text(encoding="utf-8"))
    else:
        raise RuntimeError("مفيش توكن يوتيوب — شغّل: python run.py auth")
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _yt():
    return build("youtube", "v3", credentials=_creds(), cache_discovery=False)


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def upload(video: Path, title: str, description: str, tags: List[str], mode: str,
           publish_at: "dt.datetime | None" = None) -> Dict[str, Any]:
    status: Dict[str, Any] = {
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,      # إفصاح يوتيوب الإجباري لمحتوى الـ AI
    }
    if mode == "approve":
        status["privacyStatus"] = "private"
        publish_at = None
    elif publish_at is not None:                 # معاد محدد في جدول النشر
        status["privacyStatus"] = "private"
        status["publishAt"] = _iso(publish_at)
    elif mode == "veto":
        status["privacyStatus"] = "private"
        publish_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=config.VETO_HOURS)
        status["publishAt"] = _iso(publish_at)
    else:
        status["privacyStatus"] = "public"
        publish_at = None

    body = {
        "snippet": {
            "title": title[:100], "description": description[:5000], "tags": tags[:30],
            "categoryId": "27", "defaultLanguage": "ar", "defaultAudioLanguage": "ar",
        },
        "status": status,
    }
    req = _yt().videos().insert(part="snippet,status", body=body,
                                media_body=MediaFileUpload(str(video), resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    log.info("⬆️  اترفع: https://youtube.com/shorts/%s (%s)", vid, mode)
    return {"id": vid, "publish_at": _iso(publish_at) if publish_at else None,
            "privacy": status["privacyStatus"]}


def set_privacy(video_id: str, privacy: str) -> None:
    """public = انشر دلوقتي، private = الغي الجدولة وخليه خاص."""
    _yt().videos().update(part="status", body={
        "id": video_id,
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }).execute()
    log.info("🔁 %s ← %s", video_id, privacy)


def stats(ids: List[str]) -> Dict[str, Dict[str, int]]:
    out: Dict[str, Dict[str, int]] = {}
    for i in range(0, len(ids), 50):
        res = _yt().videos().list(part="statistics", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            s = v.get("statistics", {})
            out[v["id"]] = {k: int(s.get(k + "Count", 0)) for k in ("view", "like", "comment")}
    return out
