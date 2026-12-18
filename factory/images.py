"""توليد صور المشاهد مجانًا — Gemini أولًا، وPollinations (مجاني بدون مفتاح) كبديل."""
from __future__ import annotations

import io
import os
import logging
import random
import time
import urllib.parse
from pathlib import Path
from typing import List

import requests
from PIL import Image

from factory import config, llm

log = logging.getLogger(__name__)
_dead: set = set()   # مزودين فشلوا في التشغيلة دي — مانضيّعش وقت عليهم تاني


def _compose(img: Image.Image, tw: int, th: int) -> Image.Image:
    """صورة مربعة في إطار طولي: الصورة نفسها مكبّرة في النص، ونسخة مموّهة منها ورا
    بتملى فوق وتحت، والحواف بتدوب في بعض. أحسن من مطّ المربع فيبوظ."""
    from PIL import ImageFilter, ImageEnhance
    r = max(tw / img.width, th / img.height)
    bg = img.resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - tw) // 2, (bg.height - th) // 2, (bg.width - tw) // 2 + tw, (bg.height - th) // 2 + th))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(45))).enhance(0.55)
    side = int(tw * 1.25)                                  # المربع أعرض من الإطار شوية
    fg = img.resize((side, side), Image.LANCZOS).crop(((side - tw) // 2, 0, (side - tw) // 2 + tw, side))
    mask = Image.new("L", fg.size, 255)
    feather = int(side * 0.12)
    px = mask.load()
    for y in range(fg.height):
        a = min(1.0, y / feather, (fg.height - 1 - y) / feather)
        for x in range(fg.width):
            px[x, y] = int(255 * max(a, 0))
    bg.paste(fg, (0, (th - fg.height) // 2), mask)
    return bg


def _fit(img: Image.Image, out: Path) -> Path:
    """يقص الصورة لـ 9:16 بالظبط ويحفظها بحجم أكبر شوية عشان حركة الكاميرا."""
    img = img.convert("RGB")
    tw, th = config.W * 3 // 2, config.H * 3 // 2   # هامش للزووم من غير بكسلة
    if img.width / img.height > 0.8:                 # مربعة أو عرضية → تركيب طولي
        _compose(img, tw, th).save(out, "JPEG", quality=92)
        return out
    ratio = max(tw / img.width, th / img.height)
    img = img.resize((int(img.width * ratio + 1), int(img.height * ratio + 1)), Image.LANCZOS)
    left, top = (img.width - tw) // 2, (img.height - th) // 2
    img.crop((left, top, left + tw, top + th)).save(out, "JPEG", quality=92)
    return out


def _full_prompt(prompt: str) -> str:
    return f"{prompt}. {config.VISUAL_STYLE} {config.NO_FACE_RULE} Avoid: {config.NEGATIVE}."


def _gemini(prompt: str) -> Image.Image:
    from google.genai import types
    last = None
    for model in config.IMAGE_MODELS:
        try:
            resp = llm.client().models.generate_content(
                model=model, contents=_full_prompt(prompt),
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio="9:16"),
                ),
            )
            for part in resp.candidates[0].content.parts:
                data = getattr(getattr(part, "inline_data", None), "data", None)
                if data:
                    return Image.open(io.BytesIO(data))
            raise RuntimeError("503 مفيش صورة في الرد")
        except Exception as err:  # noqa: BLE001
            last = err
            if not llm.is_switchable(err):
                raise
    raise RuntimeError(f"Gemini images: {last}")


def _pollinations(prompt: str) -> Image.Image:
    text = _full_prompt(prompt)[:1500]
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(text) +
           f"?width=1080&height=1920&model=flux&nologo=true&private=true&seed={random.randint(1, 10**9)}")
    last = None
    for attempt in range(6):
        try:
            r = requests.get(url, timeout=180)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                img = Image.open(io.BytesIO(r.content))
                # المجاني بيحط علامة مائية صغيرة تحت — بنقص آخر 7% من الصورة
                return img.crop((0, 0, img.width, int(img.height * 0.93)))
            last = RuntimeError(f"HTTP {r.status_code}: {r.text[:120]}")
        except requests.RequestException as err:
            last = err
        time.sleep(min(15 * (attempt + 1), 60))   # المجاني عليه حد للسرعة وساعات بيتزحم
    raise RuntimeError(f"Pollinations: {last}")


def _cloudflare(prompt: str) -> Image.Image:
    """Cloudflare Workers AI — رصيد مجاني يومي (اختياري: محتاج حساب مجاني)."""
    import base64
    acc, tok = os.getenv("CLOUDFLARE_ACCOUNT_ID"), os.getenv("CLOUDFLARE_API_TOKEN")
    if not (acc and tok):
        raise RuntimeError("مش متظبط")
    r = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell",
        headers={"Authorization": f"Bearer {tok}"},
        json={"prompt": _full_prompt(prompt)[:2000], "steps": 8}, timeout=120)
    r.raise_for_status()
    return Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"])))


PROVIDERS = {"gemini": _gemini, "cloudflare": _cloudflare, "pollinations": _pollinations}


def generate(prompts: List[str], out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, prompt in enumerate(prompts, 1):
        out = out_dir / f"scene_{i:02d}.jpg"
        if out.exists():
            paths.append(out)
            continue
        errors = []
        allowed = config.STRICT_IMAGE_PROVIDERS if config.STRICT_QUALITY else config.IMAGE_PROVIDERS
        for name in [p for p in config.IMAGE_PROVIDERS if p in allowed]:
            if name in _dead or name not in PROVIDERS:
                continue
            try:
                _fit(PROVIDERS[name](prompt), out)
                log.info("   🖼️  مشهد %d/%d (%s)", i, len(prompts), name)
                break
            except Exception as err:  # noqa: BLE001
                errors.append(f"{name}: {str(err)[:100]}")
                log.warning("   %s فشل في الصور — هستخدم البديل", name)
                if name != "pollinations":      # الحصة خلصت → مانرجعلوش النهارده
                    _dead.add(name)
        else:
            if len(paths) >= 3 and not config.STRICT_QUALITY:
                # أحسن من إن الفيديو كله يقع: نعيد استخدام صورة سابقة بحركة كاميرا مختلفة
                log.warning("   مشهد %d: كل المزودين فشلوا — هعيد استخدام صورة سابقة", i)
                paths.append(paths[-2])
                continue
            raise RuntimeError("كل مزودي الصور فشلوا: " + " | ".join(errors))
        paths.append(out)
    return paths
