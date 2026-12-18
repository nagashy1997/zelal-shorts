"""طابور المواضيع والسجل: إيه اتعمل، وإيه الجاي، ومن غير تكرار أبدًا."""
from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Any, Dict, List

from factory import config, llm

log = logging.getLogger(__name__)


def _load(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _save(path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def history() -> List[Dict[str, Any]]:
    return _load(config.HISTORY_FILE, [])


def record(entry: Dict[str, Any]) -> None:
    h = history()
    entry.setdefault("date", dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"))
    h.append(entry)
    _save(config.HISTORY_FILE, h)


def update(video_id: str, **fields: Any) -> None:
    h = history()
    for e in h:
        if e.get("video_id") == video_id:
            e.update(fields)
    _save(config.HISTORY_FILE, h)


def _refill(queue: List[str], done: List[str]) -> List[str]:
    prompt = f"""اقترح ٢٠ موضوع لفيديوهات شورت (أقل من دقيقة) لقناة قصص إسلامية.
كل موضوع = عنوان قصة حقيقية لها سند صحيح من القرآن أو السنة أو السيرة، فيه فجوة فضول
(مثال: "الصحابي الذي غسّلته الملائكة"، "الدعاء الذي قاله يونس في بطن الحوت").
نوّع بين: الأنبياء، الصحابة، الصحابيات، أسباب النزول، مواقف من السيرة.

ممنوع تكرار أو تشابه مع دول:
{json.dumps(done[-150:] + queue, ensure_ascii=False)}

رجّع JSON بس: ["موضوع ١", "موضوع ٢", ...]"""
    new = llm.generate_json(prompt, temperature=1.0)
    seen = set(done) | set(queue)
    added = [t.strip() for t in new if isinstance(t, str) and t.strip() not in seen]
    log.info("💡 اتضاف %d موضوع جديد للطابور", len(added))
    return queue + added


def next_topic() -> str:
    queue: List[str] = _load(config.TOPICS_FILE, [])
    done = [e["topic"] for e in history()]
    queue = [t for t in queue if t not in done]
    if len(queue) < 10:
        try:
            queue = _refill(queue, done)
        except Exception as err:  # noqa: BLE001
            log.warning("ماقدرتش أولّد مواضيع جديدة: %s", err)
    if not queue:
        raise RuntimeError("طابور المواضيع فاضي")
    _save(config.TOPICS_FILE, queue)
    return queue[0]


def next_bank(skip: List[str] = ()) -> Any:
    """أول سكريبت جاهز في البنك لسه مااتعملش. بيرجّع None لو البنك خلص."""
    used = {e.get("bank_id") for e in history() if e.get("bank_id")}
    for p in sorted(config.BANK_DIR.glob("*.json")):
        if p.stem not in used and p.stem not in skip:
            return p
    return None


def taken_slots() -> List[str]:
    return [e["publish_at"] for e in history() if e.get("publish_at") and e.get("status") != "cancelled"]


def drop(topic: str) -> None:
    """يشيل موضوع من الطابور (لو اتعمل أو اترفض)."""
    queue = [t for t in _load(config.TOPICS_FILE, []) if t != topic]
    _save(config.TOPICS_FILE, queue)
