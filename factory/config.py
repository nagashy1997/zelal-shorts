"""كل إعدادات المصنع في مكان واحد.

القيم السرية (المفاتيح) بتيجي من متغيرات البيئة:
  • على الجهاز: من ملف .env
  • على GitHub Actions: من Secrets
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # dotenv مش ضروري على GitHub
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

# ───────────────────────────────────────────── المسارات
DATA_DIR = ROOT / "data"
STATE_DIR = ROOT / "state"
OUTPUT_DIR = ROOT / "output"
FONTS_DIR = ROOT / "assets" / "fonts"
for _d in (DATA_DIR, STATE_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

TOPICS_FILE = DATA_DIR / "topics.json"
HISTORY_FILE = STATE_DIR / "history.json"
TG_STATE_FILE = STATE_DIR / "telegram.json"


def _bin(name: str) -> str:
    env = os.getenv(name.upper() + "_BIN")
    if env:
        return env
    found = shutil.which(name)
    if found:
        return found
    # ffmpeg المحلي بتاع المشروع القديم (على الماك)
    old = ROOT.parent / "قناة اليوتيوب الاسلامية" / "bin" / name
    return str(old) if old.exists() else name


FFMPEG = _bin("ffmpeg")
FFPROBE = _bin("ffprobe")

# ───────────────────────────────────────────── المفاتيح
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID") or os.getenv("TELEGRAM_ALLOWED_USER_ID", "")
# توكن يوتيوب كـ JSON كامل (بيتعمل مرة واحدة بالأمر: python run.py auth)
YOUTUBE_TOKEN_JSON = os.getenv("YOUTUBE_TOKEN_JSON", "")
YOUTUBE_TOKEN_FILE = STATE_DIR / "youtube_token.json"   # محلي بس، متجاهل في git
CLIENT_SECRET_FILE = ROOT / "client_secret.json"         # محلي بس، متجاهل في git

# ───────────────────────────────────────────── النشر
CHANNEL_NAME = os.getenv("CHANNEL_NAME", "ظلال من نور")

# طريقة النشر:
#   veto    → يتجدول للنشر بعد VETO_HOURS ساعة، ويبعتلك على تليجرام زرار إلغاء (الافتراضي)
#   approve → يفضل خاص لحد ما تدوس ✅ على تليجرام
#   auto    → يتنشر علني فورًا
PUBLISH_MODE = os.getenv("PUBLISH_MODE", "veto").lower()
VETO_HOURS = float(os.getenv("VETO_HOURS", "6"))

# كام فيديو في اليوم، ومواعيد نشرهم بتوقيت القاهرة
PER_DAY = int(os.getenv("PER_DAY", "3"))
SLOTS = [s.strip() for s in os.getenv("SLOTS", "09:00,15:00,21:00").split(",") if s.strip()]
TIMEZONE = os.getenv("TIMEZONE", "Africa/Cairo")
MIN_LEAD_HOURS = float(os.getenv("MIN_LEAD_HOURS", "2"))   # أقل وقت عشان تلحق تلغي

# بنك السكريبتات الجاهزة (مكتوبة مسبقًا) — بيتاخد منه الأول، ولما يخلص الـ AI يكمّل
BANK_DIR = DATA_DIR / "bank"

# ───────────────────────────────────────────── الموديلات (Gemini المجاني)
# الحصة المجانية محسوبة لكل موديل لوحده، فلو واحد خلص بننتقل للي بعده.
TEXT_MODELS = [m.strip() for m in os.getenv("TEXT_MODELS", ",".join([
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
])).split(",") if m.strip()]

IMAGE_MODELS = [m.strip() for m in os.getenv("IMAGE_MODELS", ",".join([
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-lite-image",
])).split(",") if m.strip()]

# الجودة الثابتة: لو الصوت أو الصور الأساسيين مش متاحين، الفيديو يتأجل لبكرة
# بدل ما يطلع بصوت مختلف أو صور أضعف. (false = يستخدم البدائل الأضعف)
STRICT_QUALITY = os.getenv("STRICT_QUALITY", "true").lower() == "true"
STRICT_IMAGE_PROVIDERS = ["cloudflare", "gemini"]

# ترتيب مزودي الصور — لو واحد فشل بننتقل للي بعده
IMAGE_PROVIDERS = [p.strip() for p in os.getenv("IMAGE_PROVIDERS", "cloudflare,gemini,pollinations").split(",") if p.strip()]

TTS_ENGINE = os.getenv("TTS_ENGINE", "gemini")         # gemini (نطق أصح) أو edge
TTS_MODELS = [m.strip() for m in os.getenv("TTS_MODELS", ",".join([
    "gemini-3.8-flash-tts",
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
])).split(",") if m.strip()]
TTS_GEMINI_VOICE = os.getenv("TTS_GEMINI_VOICE", "Charon")
# بيتبعت بصيغة Director's Notes عشان الموديل ماينطقهوش (لو اتبعت كنص عادي بيتقري بصوت عالي)
TTS_STYLE = os.getenv("TTS_STYLE", (
    "راوي قصص إسلامية مصري: صوت رجالي دافي وواثق، لهجة مصرية طبيعية في الكلام العامي، "
    "ونطق فصيح سليم للآيات والأحاديث، إيقاع مشوّق وسريع شوية، ووقفة قصيرة بين الفقرات."
))
TTS_EDGE_VOICE = os.getenv("TTS_VOICE", "ar-EG-ShakirNeural")
TTS_EDGE_RATE = os.getenv("TTS_RATE", "+0%")
TTS_TEMPO = float(os.getenv("TTS_TEMPO", "1.08"))      # تسريع خفيف يناسب الشورتس

# ───────────────────────────────────────────── الفيديو
W, H = 1080, 1920
FPS = 30
SCENES = (5, 7)
TRANSITION = 0.4          # ثواني الانتقال بين المشاهد
TARGET_WORDS = (110, 150)  # ≈ 45-60 ثانية منطوقة

# ───────────────────────────────────────────── قواعد المحتوى (من النظام القديم)
NO_FACE_RULE = (
    "ABSOLUTE HARD CONSTRAINT: never depict the face, facial features or any recognizable "
    "likeness of a prophet, a companion of the Prophet, or any revered Islamic figure. "
    "Humans may appear ONLY as a distant silhouette against light, a shadow on sand or stone, "
    "a figure seen from far behind, or a hooded form with the face in complete darkness. "
    "Any human figure must be small in the frame and visually receded. No close-up portraits. "
    "No angels or divine beings depicted in any form; show only light."
)

VISUAL_STYLE = (
    "Cinematic epic symbolic style, vertical 9:16 composition. Warm golden-hour backlight, amber "
    "desert sand, deep indigo starry skies, volumetric god rays, flickering torches, drifting dust, "
    "35mm film grain, anamorphic depth. Wide reverent compositions, silhouettes against dramatic "
    "horizons, ancient stone architecture, oases. No text, letters or logos in the image. "
    "Photorealistic, highly detailed."
)

NEGATIVE = "face, portrait, close-up of a person, eyes, modern objects, text, watermark, logo, cartoon"

TRUSTED_SOURCES = [
    "القرآن الكريم", "صحيح البخاري", "صحيح مسلم", "تفسير ابن كثير", "تفسير الطبري",
    "السيرة النبوية لابن هشام", "سير أعلام النبلاء للذهبي", "البداية والنهاية لابن كثير",
]

BASE_TAGS = [
    "قصص الأنبياء", "قصص الصحابة", "قصص إسلامية", "قصص من القرآن",
    "سيرة الصحابة", "shorts", "islamic stories",
]

DESCRIPTION_FOOTER = """
━━━━━━━━━━━━━━
📖 المصادر:
{sources}

⚠️ الصور والصوت في الفيديو منتجين بمساعدة الذكاء الاصطناعي، والنص مبني على المصادر المذكورة.
ولا نجسّد ملامح الأنبياء أو الصحابة احترامًا لمقامهم.

🔔 اشترك في "{channel}" لقصة جديدة كل يوم.
#قصص_إسلامية #shorts
"""
