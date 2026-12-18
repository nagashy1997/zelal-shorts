"""تليجرام: إشعارات + زرارين (انشر دلوقتي / إلغاء) من غير ما يكون في بوت شغال 24 ساعة.

GitHub Actions بيسأل تليجرام كل شوية: "حد داس على زرار؟" ويتصرف.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Callable, Dict, List, Optional

import requests

from factory import config

log = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)


def _api(method: str, files: Optional[dict] = None, **data) -> dict:
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{method}"
    for k, v in list(data.items()):
        if isinstance(v, (dict, list)):
            data[k] = json.dumps(v, ensure_ascii=False)
    r = requests.post(url, data=data, files=files, timeout=300)
    body = r.json()
    if not body.get("ok"):
        raise RuntimeError(f"Telegram {method}: {body.get('description')}")
    return body["result"]


def send(text: str) -> None:
    if not enabled():
        log.info("[تليجرام مش متظبط] %s", text)
        return
    try:
        _api("sendMessage", chat_id=config.TELEGRAM_CHAT_ID, text=text[:4000],
             parse_mode="HTML", disable_web_page_preview=True)
    except Exception as err:  # noqa: BLE001
        log.warning("تليجرام: %s", err)


def buttons(video_id: str) -> dict:
    return {"inline_keyboard": [[
        {"text": "✅ انشر دلوقتي", "callback_data": f"publish:{video_id}"},
        {"text": "❌ إلغاء النشر", "callback_data": f"cancel:{video_id}"},
    ]]}


def send_video(path: Path, caption: str, video_id: Optional[str]) -> None:
    if not enabled():
        log.info("[تليجرام مش متظبط] %s", caption)
        return
    extra = {"reply_markup": buttons(video_id)} if video_id else {}
    try:
        with open(path, "rb") as f:
            _api("sendVideo", files={"video": f}, chat_id=config.TELEGRAM_CHAT_ID,
                 caption=caption[:1000], parse_mode="HTML", supports_streaming="true", **extra)
    except Exception as err:  # noqa: BLE001
        log.warning("الفيديو مااتبعتش (%s) — هبعت رسالة بس", err)
        send(caption)


def _state() -> dict:
    if config.TG_STATE_FILE.exists():
        return json.loads(config.TG_STATE_FILE.read_text(encoding="utf-8"))
    return {"offset": 0}


def poll(handler: Callable[[str, str], str]) -> int:
    """يقرأ ضغطات الزراير الجديدة وينفّذها. handler(action, video_id) → نص الرد."""
    if not enabled():
        return 0
    st = _state()
    updates: List[Dict] = _api("getUpdates", offset=st["offset"], timeout=0,
                               allowed_updates=["callback_query"])
    done = 0
    for u in updates:
        st["offset"] = u["update_id"] + 1
        cb = u.get("callback_query")
        if not cb:
            continue
        # أمان: الزراير بتشتغل من حسابك إنت بس
        if str(cb["from"]["id"]) != str(config.TELEGRAM_CHAT_ID):
            continue
        action, _, vid = cb.get("data", "").partition(":")
        try:
            reply = handler(action, vid)
        except Exception as err:  # noqa: BLE001
            reply = f"⚠️ حصلت مشكلة: {str(err)[:150]}"
        try:
            _api("answerCallbackQuery", callback_query_id=cb["id"], text=reply[:190])
            msg = cb.get("message", {})
            _api("editMessageReplyMarkup", chat_id=msg["chat"]["id"],
                 message_id=msg["message_id"], reply_markup={"inline_keyboard": []})
        except Exception:  # noqa: BLE001
            pass   # الضغطة اتنفذت فعلًا — الرد ده تجميلي
        send(reply)
        done += 1
    config.TG_STATE_FILE.write_text(json.dumps(st), encoding="utf-8")
    return done
