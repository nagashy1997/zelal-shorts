"""الخط الكامل: موضوع ← بحث وسكريبت ← صور ← صوت ← مونتاج ← يوتيوب ← تليجرام."""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from factory import config, images, render, telegram, topics, voice, writer

log = logging.getLogger(__name__)


def _slug(text: str) -> str:
    return re.sub(r"[^\w]+", "-", text, flags=re.U).strip("-")[:50]


def _title(script: Dict[str, Any]) -> str:
    t = script.get("youtube_title") or script["research"].get("title", "")
    return t if len(t) > 88 else f"{t} #shorts"


def _description(script: Dict[str, Any]) -> str:
    sources = script.get("sources") or script["research"].get("sources", [])
    return script.get("description", "").strip() + "\n" + config.DESCRIPTION_FOOTER.format(
        sources="\n".join(f"• {s}" for s in sources) or "• القرآن الكريم",
        channel=config.CHANNEL_NAME)


def next_slots(n: int) -> List[dt.datetime]:
    """أقرب n مواعيد نشر فاضية (بتوقيت القاهرة)، بعد ساعتين على الأقل من دلوقتي."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(config.TIMEZONE)
    now = dt.datetime.now(tz)
    earliest = now + dt.timedelta(hours=config.MIN_LEAD_HOURS)
    taken = set(topics.taken_slots())
    out: List[dt.datetime] = []
    day = now.date()
    while len(out) < n:
        for hm in config.SLOTS:
            h, m = map(int, hm.split(":"))
            t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=tz)
            iso = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            if t >= earliest and iso not in taken and len(out) < n:
                out.append(t)
        day += dt.timedelta(days=1)
    return out


def _load_bank(path: Path) -> Dict[str, Any]:
    script = json.loads(path.read_text(encoding="utf-8"))
    script.setdefault("research", {"title": script.get("topic", ""), "sources": script.get("sources", [])})
    script.setdefault("fact_check", {"approved": True, "by": "bank"})
    script["bank_id"] = path.stem
    return script


def make_video(topic: str, bank: Optional[Path] = None) -> Dict[str, Any]:
    tag = bank.stem if bank else f"{dt.date.today():%Y%m%d}"
    work = config.OUTPUT_DIR / f"{tag}-{_slug(topic)}"
    work.mkdir(parents=True, exist_ok=True)
    saved = work / "script.json"
    if saved.exists():                         # تشغيلة سابقة وقعت في النص → نكمّل منها
        script = json.loads(saved.read_text(encoding="utf-8"))
        log.info("↩️  بكمّل بالسكريبت المحفوظ")
    elif bank:
        script = _load_bank(bank)
        log.info("📚 سكريبت جاهز من البنك: %s", bank.stem)
    else:
        script = writer.produce(topic)
    saved.write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")

    scenes = script["scenes"]
    texts = [s["text"] for s in scenes]
    log.info("🖼️  صور %d مشهد", len(scenes))
    imgs = images.generate([s["image_prompt"] for s in scenes], work / "images")
    log.info("🎙️  السرد")
    voices = voice.narrate(texts, work / "voice")
    hook = script.get("hook_caption") or ""
    video = render.render(imgs, voices, texts, work / "short.mp4", hook=hook)
    return {"script": script, "video": video, "work": work}


def _pick(skip: List[str]) -> Dict[str, Any]:
    """يعمل فيديو واحد: من البنك لو فيه، وإلا الـ AI يكتب."""
    bank = topics.next_bank(skip)
    if bank:
        topic = json.loads(bank.read_text(encoding="utf-8")).get("topic", bank.stem)
        log.info("━━━ %s (بنك %s)", topic, bank.stem)
        return {"topic": topic, "bank": bank, **make_video(topic, bank)}
    for _ in range(3):                         # لو القصة مالهاش سند صحيح نجرّب اللي بعدها
        topic = topics.next_topic()
        log.info("━━━ %s (AI)", topic)
        try:
            return {"topic": topic, "bank": None, **make_video(topic)}
        except ValueError as err:              # القصة اترفضت علميًا
            log.warning(str(err))
            topics.drop(topic)
            topics.record({"topic": topic, "status": "rejected", "reason": str(err)})
    raise RuntimeError("٣ مواضيع ورا بعض اترفضوا")


def publish(result: Dict[str, Any], slot: Optional[dt.datetime], upload: bool) -> Dict[str, Any]:
    script, video, topic, bank = result["script"], result["video"], result["topic"], result["bank"]
    check = script.get("fact_check", {})
    title, desc = _title(script), _description(script)
    tags = list(dict.fromkeys(config.BASE_TAGS + script.get("tags", [])))
    secs = voice.duration(video)

    mode = config.PUBLISH_MODE
    if not check.get("approved"):
        mode = "approve"                       # المراجع الآلي اعترض → مايتنشرش إلا بموافقتك

    entry: Dict[str, Any] = {"topic": topic, "title": title, "seconds": round(secs, 1),
                             "fact_check": check.get("approved"), "mode": mode}
    if bank:
        entry["bank_id"] = bank.stem
    vid = None
    if upload:
        from factory import youtube
        up = youtube.upload(video, title, desc, tags, mode, publish_at=slot)
        vid = up["id"]
        entry.update(video_id=vid, publish_at=up["publish_at"],
                     status="scheduled" if up["publish_at"] else ("public" if mode == "auto" else "held"))
        topics.record(entry)
        if not bank:
            topics.drop(topic)
    else:
        log.info("🧪 تجربة محلية — مااتسجلش")

    if not upload:
        when = "🧪 تجربة محلية — مااترفعش على يوتيوب."
    elif mode == "approve":
        when = "⏸️ مستني موافقتك — مش هيتنشر غير لما تدوس ✅."
    elif slot:
        when = f"⏰ هيتنشر لوحده يوم {slot:%d/%m} الساعة {slot:%H:%M}، إلا لو دوست إلغاء."
    else:
        when = "✅ اتنشر علني."
    warn = ""
    if not check.get("approved"):
        warn = "\n\n⚠️ <b>المراجع الآلي عنده ملاحظات:</b>\n" + html.escape(
            "\n".join("• " + i for i in check.get("issues", []))[:500])
    caption = (f"🎬 <b>{html.escape(title)}</b>\n⏱ {secs:.0f} ثانية\n\n{when}"
               + (f"\nhttps://youtube.com/shorts/{vid}" if vid else "") + warn)
    telegram.send_video(video, caption, vid if (vid and entry.get("status") != "public") else None)
    log.info("🏁 خلصنا: %s", video)
    return entry


def daily(upload: bool = True, count: Optional[int] = None) -> List[Dict[str, Any]]:
    """يعمل فيديوهات النهارده ويجدولهم على مواعيد النشر."""
    count = count or config.PER_DAY
    slots = next_slots(count) if config.PUBLISH_MODE != "approve" else [None] * count
    done, skip, errors = [], [], []
    for slot in slots:
        try:
            result = _pick(skip)
            if result["bank"]:
                skip.append(result["bank"].stem)
            done.append(publish(result, slot, upload))
        except Exception as err:  # noqa: BLE001
            # فيديو واحد وقع مايوقفش الباقيين
            log.exception("فيديو فشل")
            errors.append(str(err)[:200])
            telegram.send(f"⚠️ فيديو اتأجل لبكرة:\n<code>{html.escape(str(err)[:300])}</code>")
            if "اتأجل" in str(err):
                break                          # الحصة خلصت → باقي فيديوهات النهارده هتتأجل برضه
    if errors and not done:
        raise RuntimeError("كل فيديوهات النهارده فشلت: " + " | ".join(errors))
    left = sum(1 for p in config.BANK_DIR.glob("*.json")) - len(
        {e.get("bank_id") for e in topics.history() if e.get("bank_id")})
    if upload and 0 < left <= 9:
        telegram.send(f"📚 فاضل {left} سكريبت بس في البنك — بعدها Gemini هيكتب لوحده.")
    return done


def handle_button(action: str, video_id: str) -> str:
    from factory import youtube
    if action == "publish":
        youtube.set_privacy(video_id, "public")
        topics.update(video_id, status="public")
        return "✅ اتنشر دلوقتي"
    if action == "cancel":
        youtube.set_privacy(video_id, "private")
        topics.update(video_id, status="cancelled")
        return "❌ اتلغى — الفيديو فاضل خاص على قناتك"
    return "زرار مش معروف"


def poll() -> int:
    n = telegram.poll(handle_button)
    log.info("تليجرام: %d ضغطة", n)
    return n


def report() -> None:
    """تقرير أسبوعي بأرقام آخر الفيديوهات."""
    from factory import youtube
    recent = [e for e in topics.history() if e.get("video_id")][-14:]
    if not recent:
        return
    st = youtube.stats([e["video_id"] for e in recent])
    lines = [f"📊 <b>تقرير {config.CHANNEL_NAME}</b>"]
    for e in sorted(recent, key=lambda e: -st.get(e["video_id"], {}).get("view", 0)):
        s = st.get(e["video_id"], {})
        lines.append(f"👁 {s.get('view', 0):,} · 👍 {s.get('like', 0)} — {html.escape(e['title'][:45])}")
    telegram.send("\n".join(lines))
