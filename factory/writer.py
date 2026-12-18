"""المحتوى: بحث موثّق ← سكريبت شورت + مشاهد + بيانات نشر ← مراجعة علمية آلية."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict

from factory import config, llm

log = logging.getLogger(__name__)

PERSONA = f"""أنت كاتب سكريبتات لقناة يوتيوب شورتس إسلامية اسمها "{config.CHANNEL_NAME}"
بتحكي قصص الأنبياء والصحابة وأسباب النزول في أقل من دقيقة.

الأسلوب:
- فصحى مبسّطة قريبة من المصري: سهلة ومفهومة، وفيها وقار يليق بالمقام.
- جُمل قصيرة جدًا. إيقاع سريع. كل جملة بتشد للي بعدها.
- ممنوع المقدمات والترحيب والسجع المتكلّف.
- خاطب المشاهد أحيانًا ("تخيّل"، "فكّر معايا").

الأمانة العلمية (أهم من أي دراما):
- المصادر المسموحة: {', '.join(config.TRUSTED_SOURCES)}.
- ممنوع أي رواية ضعيفة أو موضوعة أو إسرائيليات على إنها حقيقة.
- ممنوع تخترع حوار على لسان نبي أو صحابي. المنقول بس.
- لو مش متأكد من تفصيلة، سيبها.
- الآيات تتكتب بنصّها الصحيح بالظبط أو ماتتكتبش.
"""

ORIGINALITY = """سياسة يوتيوب ضد "المحتوى المكرر": لازم يبقى في الشورت زاوية أصيلة —
جملة تأمل تربط القصة بموقف حقيقي بيعيشه المشاهد النهارده (ضغط، خذلان، انتظار، قرار صعب)،
نابعة من القصة نفسها مش ملزوقة."""


def research(topic: str) -> Dict[str, Any]:
    prompt = f"""اجمع قصة: "{topic}" من مصادرها الموثقة استعدادًا لفيديو شورت.

رجّع JSON بس بالشكل ده:
{{
  "title": "اسم القصة بوضوح",
  "figure": "النبي أو الصحابي محور القصة",
  "summary": "ملخص في ٤-٦ جمل",
  "verified_facts": [{{"fact": "...", "source": "المصدر بالظبط (سورة:آية / كتاب وباب)"}}],
  "avoid": ["روايات مشهورة بس ضعيفة أو مختلف فيها لازم نتجنبها"],
  "lesson": "العبرة الأساسية",
  "modern_angle": "إزاي القصة بتلمس حياة المشاهد النهارده",
  "sources": ["..."],
  "is_reliable": true أو false (false لو القصة نفسها مفيهاش سند صحيح)
}}"""
    try:
        raw = llm.generate(prompt, system=PERSONA, temperature=0.3, search=True)
        data = llm.parse_json(raw)
        data["grounded"] = True
    except Exception as err:  # noqa: BLE001
        log.warning("   البحث على جوجل مش متاح (%s) — هكمّل من معرفة الموديل", str(err)[:60])
        data = llm.generate_json(prompt, system=PERSONA, temperature=0.3)
        data["grounded"] = False
    log.info("   ✓ %d حقيقة موثقة، %d رواية متجنَّبة",
             len(data.get("verified_facts", [])), len(data.get("avoid", [])))
    return data


def write_short(res: Dict[str, Any], feedback: str = "") -> Dict[str, Any]:
    lo, hi = config.SCENES
    wlo, whi = config.TARGET_WORDS
    fix = f"\n\n⚠️ نسخة سابقة اترفضت في المراجعة للسبب ده — صلّحه:\n{feedback}" if feedback else ""
    prompt = f"""اكتب سكريبت يوتيوب شورت من البحث ده:
{json.dumps(res, ensure_ascii=False, indent=1)}

القواعد:
- الطول الكلي {wlo}-{whi} كلمة (٤٥-٦٠ ثانية).
- أول جملة = خطّاف قوي جدًا (سؤال أو مفارقة) في أقل من ٣ ثواني.
- قسّمه لـ {lo}-{hi} مشاهد. كل مشهد = جملة أو جملتين منطوقين.
- آخر مشهد: العبرة + سؤال يخلّي الناس تعلّق.
- {ORIGINALITY}
- ممنوع تذكر: {' | '.join(res.get('avoid', [])) or 'لا شيء'}
- النص المنطوق صافي: من غير أقواس أو توجيهات. وعلامات ترقيم كتير عشان إيقاع الصوت.
- ضع التشكيل على الكلمات اللي ممكن تتنطق غلط بس (مش كل الكلام).

لكل مشهد اكتب برومبت صورة إنجليزي، والبرومبت لازم يلتزم بـ:
{config.NO_FACE_RULE}
وبالأسلوب ده: {config.VISUAL_STYLE}
خلي المشاهد متنوعة بصريًا (مكان واسع، تفصيلة قريبة لشيء رمزي، سماء، ظل...).

رجّع JSON بس:
{{
  "scenes": [{{"text": "النص المنطوق", "image_prompt": "English prompt"}}],
  "hook_caption": "٢-٤ كلمات قوية تظهر مكتوبة فوق الشاشة أول ٣ ثواني",
  "youtube_title": "عنوان جذاب أقل من ٧٠ حرف، فيه فجوة فضول حقيقية من غير تضليل",
  "description": "وصف ٢-٣ سطور",
  "tags": ["..."],
  "sources": ["المصادر اللي النص معتمد عليها فعلًا"]
}}{fix}"""
    data = llm.generate_json(prompt, system=PERSONA, temperature=0.9)
    words = sum(len(s["text"].split()) for s in data["scenes"])
    log.info("   ✓ %d مشهد، %d كلمة", len(data["scenes"]), words)
    data["word_count"] = words
    return data


def fact_check(res: Dict[str, Any], script: Dict[str, Any]) -> Dict[str, Any]:
    """مراجع تاني مستقل بيدوّر على أي غلطة علمية قبل النشر."""
    text = "\n".join(s["text"] for s in script["scenes"])
    prompt = f"""أنت مراجع شرعي صارم. راجع سكريبت الفيديو ده قبل نشره.

السكريبت:
{text}

العنوان: {script.get('youtube_title')}

البحث المعتمد:
{json.dumps(res.get('verified_facts', []), ensure_ascii=False)}
روايات لازم تكون متجنَّبة: {json.dumps(res.get('avoid', []), ensure_ascii=False)}

دوّر على: معلومة مش موجودة في البحث أو غلط، آية متكتبة غلط، حوار مخترع على لسان نبي أو صحابي،
رواية ضعيفة متقدمة كحقيقة، أو عنوان مضلّل.

رجّع JSON بس: {{"approved": true/false, "issues": ["..."], "severity": "none" | "minor" | "major"}}
(وافق لو المشاكل بسيطة في الصياغة بس)."""
    data = llm.generate_json(prompt, temperature=0.1)
    log.info("   %s المراجعة: %s", "✅" if data.get("approved") else "❌",
             "; ".join(data.get("issues", []))[:200] or "مفيش ملاحظات")
    return data


def produce(topic: str) -> Dict[str, Any]:
    """البحث + الكتابة + المراجعة، مع محاولة تصليح واحدة."""
    log.info("🔍 بحث: %s", topic)
    res = research(topic)
    if res.get("is_reliable") is False:
        raise ValueError(f"القصة مفيهاش سند صحيح — اتشالت: {topic}")

    log.info("✍️  كتابة السكريبت")
    script = write_short(res)
    check = fact_check(res, script)
    if not check.get("approved"):
        log.info("✍️  إعادة كتابة بعد ملاحظات المراجع")
        script = write_short(res, feedback="\n".join(check.get("issues", [])))
        check = fact_check(res, script)

    script["research"] = res
    script["fact_check"] = check
    script["topic"] = topic
    return script
