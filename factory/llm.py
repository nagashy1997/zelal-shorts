"""Gemini (المفتاح المجاني من AI Studio) مع تبديل تلقائي بين الموديلات.

بنبدّل للموديل اللي بعده في حالتين بس: الحصة خلصت (429) أو الموديل مزحوم (503)
أو الموديل مش موجود (404). أي خطأ تاني بيترمي فورًا عشان مانخبّيش مشكلة حقيقية.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, List, Optional

from google import genai
from google.genai import types

from factory import config

log = logging.getLogger(__name__)
_client: Optional[genai.Client] = None


def client() -> genai.Client:
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY مش موجود (في .env أو GitHub Secrets)")
        # v1beta: الصوت (speechConfig) والبحث مش موجودين في v1 — النسخ الجديدة من المكتبة بقت بتستخدم v1
        _client = genai.Client(api_key=config.GEMINI_API_KEY,
                               http_options=types.HttpOptions(api_version="v1beta"))
    return _client


def is_switchable(err: Exception) -> bool:
    s = str(err)
    return any(k in s for k in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE",
                                "overloaded", "404", "NOT_FOUND", "500", "INTERNAL"))


def _text(resp: Any) -> str:
    try:
        parts = resp.candidates[0].content.parts or []
    except (AttributeError, IndexError, TypeError):
        return ""
    return "".join(p.text for p in parts if getattr(p, "text", None)).strip()


def generate(prompt: str, *, system: str = "", temperature: float = 0.8,
             json_mode: bool = False, search: bool = False,
             models: Optional[List[str]] = None) -> str:
    cfg: dict = {"temperature": temperature}
    if system:
        cfg["system_instruction"] = system
    if json_mode:
        cfg["response_mime_type"] = "application/json"
    if search:
        cfg["tools"] = [types.Tool(google_search=types.GoogleSearch())]

    last: Optional[Exception] = None
    for model in models or config.TEXT_MODELS:
        for attempt in range(2):
            try:
                resp = client().models.generate_content(
                    model=model, contents=prompt, config=types.GenerateContentConfig(**cfg))
                text = _text(resp)
                if not text:
                    raise RuntimeError("503 رد فاضي")
                log.debug("✓ %s", model)
                return text
            except Exception as err:  # noqa: BLE001
                last = err
                if not is_switchable(err):
                    raise
                if "503" in str(err) and attempt == 0:
                    time.sleep(8)          # زحمة مؤقتة — نستنى ونعيد مرة
                    continue
                log.warning("   %s مش متاح (%s) — بجرّب اللي بعده", model, str(err)[:70])
                break
    raise RuntimeError(f"كل موديلات النص فشلت: {last}")


def generate_json(prompt: str, **kw: Any) -> Any:
    raw = generate(prompt, json_mode=not kw.get("search"), **kw)
    return parse_json(raw)


def parse_json(raw: str) -> Any:
    fence = re.search(r"```(?:json)?\s*(.+?)```", raw, re.S)
    if fence:
        raw = fence.group(1)
    start = min([i for i in (raw.find("{"), raw.find("[")) if i >= 0], default=0)
    end = max(raw.rfind("}"), raw.rfind("]"))
    return json.loads(raw[start:end + 1])
