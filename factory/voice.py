"""السرد الصوتي — ملف لكل مشهد، عشان توقيت المشاهد والترجمة يبقى مظبوط بالملّي.

Gemini TTS نطقه العربي أصح، وedge-tts مجاني بالكامل كبديل. لو Gemini وقع في نص
الشغل بنعيد كل المشاهد بـ edge عشان الصوت مايتغيرش في نص الفيديو.
"""
from __future__ import annotations

import asyncio
import logging
import re
import subprocess
import time
import wave
from pathlib import Path
from typing import List

from factory import config, llm

log = logging.getLogger(__name__)


def clean(text: str) -> str:
    text = re.sub(r"[\[\(].*?[\]\)]", "", text)
    text = re.sub(r"[*#_~\"«»]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def duration(path: Path) -> float:
    out = subprocess.run(
        [config.FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def _prompt(text: str) -> str:
    """صيغة Director's Notes: الموديل بينفّذ التوجيهات من غير ما يقراها بصوت عالي."""
    if not config.TTS_STYLE:
        return text
    return f"### DIRECTOR'S NOTES\n{config.TTS_STYLE}\n\n### TRANSCRIPT\n{text}"


def _silences(path: Path) -> List[tuple]:
    out = subprocess.run([config.FFMPEG, "-hide_banner", "-i", str(path), "-af",
                          "silencedetect=n=-38dB:d=0.22", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    return list(zip(starts, ends))


def _split(full: Path, texts: List[str], out_dir: Path) -> List[Path]:
    """يقسّم ملف السرد الكامل لمشاهد عند الوقفات الأقرب لحدود كل مشهد."""
    total = duration(full)
    sil = _silences(full)
    # أول وآخر سكوت مش حدود مشاهد
    lead = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    tail = sil[-1][0] if sil and sil[-1][1] > total - 0.1 else total
    inner = [(a, b) for a, b in sil if a > lead + 0.3 and b < tail - 0.3]
    chars = [len(t) + 6 for t in texts]
    span = tail - lead
    cuts, prev = [], lead
    for k in range(1, len(texts)):
        expect = lead + span * sum(chars[:k]) / sum(chars)
        options = [(abs((a + b) / 2 - expect), (a + b) / 2) for a, b in inner if (a + b) / 2 > prev + 0.6]
        # لازم يفضل وقفات كفاية للمشاهد الجاية
        best = min(options)[1] if options and min(options)[0] < 3.0 else expect
        cuts.append(best)
        prev = best
    bounds = [lead] + cuts + [tail]
    raws = []
    for i in range(len(texts)):
        p = out_dir / f"raw_{i + 1:02d}.wav"
        subprocess.run([config.FFMPEG, "-y", "-loglevel", "error", "-i", str(full),
                        "-ss", f"{bounds[i]:.3f}", "-to", f"{bounds[i + 1]:.3f}", str(p)], check=True)
        raws.append(p)
    log.info("   ✂️  اتقسم لـ %d مشهد (%d وقفة متاحة)", len(texts), len(inner))
    return raws


def _gemini_one(text: str, out: Path, skip: int = 0) -> None:
    from google.genai import types
    last = None
    for model in config.TTS_MODELS[skip:] or config.TTS_MODELS[-1:]:
        for attempt in range(3):
            try:
                resp = llm.client().models.generate_content(
                    model=model, contents=_prompt(text),
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=config.TTS_GEMINI_VOICE))),
                    ))
                pcm = resp.candidates[0].content.parts[0].inline_data.data
                with wave.open(str(out), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(24000)
                    w.writeframes(pcm)
                return
            except Exception as err:  # noqa: BLE001
                last = err
                if not llm.is_switchable(err):
                    raise
                # حد الدقيقة في المجاني صغير — نستنى ونعيد قبل ما نغيّر الموديل
                if "429" in str(err) and "PerDay" not in str(err) and attempt < 2:
                    time.sleep(25)
                    continue
                break
    raise RuntimeError(f"Gemini TTS: {last}")


def _edge_all(texts: List[str], out_dir: Path) -> List[Path]:
    import edge_tts

    async def run(v: str) -> List[Path]:
        paths = []
        for i, t in enumerate(texts, 1):
            p = out_dir / f"raw_{i:02d}.mp3"
            await edge_tts.Communicate(t, v, rate=config.TTS_EDGE_RATE).save(str(p))
            paths.append(p)
        return paths

    # الصوت الواحد ساعات بيقع من ناحية مايكروسوفت — نجرّب البدائل بنفس الترتيب
    last = None
    for v in dict.fromkeys([config.TTS_EDGE_VOICE, "ar-EG-ShakirNeural", "ar-SA-HamedNeural"]):
        for attempt in range(2):
            try:
                paths = asyncio.run(run(v))
                log.info("   صوت edge: %s", v)
                return paths
            except Exception as err:  # noqa: BLE001
                last = err
                time.sleep(3)
    raise RuntimeError(f"edge-tts: {last}")


def _polish(src: Path, dst: Path) -> None:
    """يشيل السكوت من الأول والآخر ويسرّع خفيف، ويسيب نفَس صغير بين المشاهد."""
    trim = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse")
    filt = f"{trim},atempo={config.TTS_TEMPO},apad=pad_dur=0.25"
    subprocess.run([config.FFMPEG, "-y", "-loglevel", "error", "-i", str(src), "-af", filt,
                    "-ar", "44100", "-ac", "1", str(dst)], check=True)


# كلمات بتظهر لو الموديل قرا التوجيهات بصوت عالي بدل ما ينفّذها
_LEAK_MARKS = ["director", "دايركتور", "ديركتور", "transcript", "ترانسكريبت", "راوي قصص",
               "لهجة مصرية", "صوت رجالي", "نطق فصيح", "إيقاع مشوق", "ايقاع مشوق", "وقفة قصيرة"]


def _leaked(full: Path, text: str) -> bool:
    """يسمع أول ٢٥ ثانية ويتأكد إن الراوي مابيقراش التوجيهات (بيحصل عشوائيًا مع Gemini TTS).
    لو مفيش موديل قدر يسمع: يرمي خطأ، فالفيديو يتأجل بدل ما يتنشر من غير فحص."""
    from google.genai import types
    clip = full.with_name("check.mp3")
    subprocess.run([config.FFMPEG, "-y", "-loglevel", "error", "-i", str(full), "-t", "25",
                    "-ac", "1", "-b:a", "48k", str(clip)], check=True)
    data = clip.read_bytes()
    ask = "اكتب الكلام المسموع في التسجيل ده حرفيًا بالظبط، من غير أي تعليق."
    last = None
    for model in config.TEXT_MODELS:
        for attempt in range(2):
            try:
                r = llm.client().models.generate_content(
                    model=model, contents=[types.Part.from_bytes(data=data, mime_type="audio/mp3"), ask])
                heard = (r.text or "").lower()
                if heard.strip():
                    return any(m in heard for m in _LEAK_MARKS)
            except Exception as err:  # noqa: BLE001
                last = err
                if not llm.is_switchable(err):
                    break
                if attempt == 0 and ("503" in str(err) or ("429" in str(err) and "PerDay" not in str(err))):
                    time.sleep(15)
                    continue
                break
    raise RuntimeError(f"مقدرتش أتأكد إن الصوت سليم (موديلات Gemini مشغولة): {str(last)[:80]}")


def narrate(texts: List[str], out_dir: Path) -> List[Path]:
    """يرجّع ملف wav لكل مشهد بنفس الترتيب."""
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = [clean(t) for t in texts]
    ready = [out_dir / f"voice_{i:02d}.wav" for i in range(1, len(texts) + 1)]
    if all(p.exists() for p in ready):           # تشغيلة سابقة خلّصت الصوت
        return ready
    raws: List[Path] = []
    engine = config.TTS_ENGINE
    if engine == "gemini":
        try:
            # نداء واحد للفيديو كله: صوت متصل وطبيعي، وبيوفّر الحصة المجانية ٧ مرات
            full = out_dir / "full.wav"
            joined = "\n\n".join(texts)
            for attempt in range(3):
                if not full.exists():
                    # كل إعادة بتبدأ بالموديل اللي بعده: بعض الموديلات بتقرا التوجيهات أكتر من غيرها
                    _gemini_one(joined, full, skip=attempt)
                if not _leaked(full, joined):
                    break
                log.warning("   ⚠️ الراوي قرا التوجيهات بصوت عالي — بعيد التسجيل (%d/3)", attempt + 1)
                full.unlink()
            else:
                raise RuntimeError("الراوي بيقرا التوجيهات بصوت عالي ٣ مرات ورا بعض")
            log.info("   🔊 السرد كامل (Gemini، %.1f ثانية)", duration(full))
            raws = _split(full, texts, out_dir)
        except Exception as err:  # noqa: BLE001
            if config.STRICT_QUALITY:
                why = ("حصة Gemini خلصت النهارده" if ("429" in str(err) or "RESOURCE_EXHAUSTED" in str(err))
                       else "خطأ في Gemini")
                raise RuntimeError(f"⏸️ الصوت اتأجل ({why}): {str(err)[:120]}")
            log.warning("   Gemini TTS فشل (%s) — هعيد كل السرد بـ edge-tts", str(err)[:80])
            engine = "edge"
    if engine != "gemini":
        raws = _edge_all(texts, out_dir)
        log.info("   🔊 %d مشهد (edge-tts)", len(raws))

    final = []
    for i, raw in enumerate(raws, 1):
        dst = out_dir / f"voice_{i:02d}.wav"
        _polish(raw, dst)
        final.append(dst)
    return final
