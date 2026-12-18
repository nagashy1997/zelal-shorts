"""نقطة التشغيل.

  python run.py daily              # يعمل شورت النهارده ويرفعه ويبعتلك على تليجرام
  python run.py daily --no-upload  # تجربة محلية: يعمل الفيديو بس
  python run.py poll               # ينفذ ضغطات زراير تليجرام
  python run.py report             # تقرير الأرقام على تليجرام
  python run.py auth               # مرة واحدة: تفويض يوتيوب
"""
import logging
import sys
import traceback
import warnings

warnings.filterwarnings("ignore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
for noisy in ("httpx", "googleapiclient", "google_genai", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

from factory import pipeline, telegram, youtube  # noqa: E402


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "daily"
    try:
        if cmd == "daily":
            n = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--count=")), None)
            pipeline.daily(upload="--no-upload" not in sys.argv, count=n)
        elif cmd == "poll":
            pipeline.poll()
        elif cmd == "report":
            pipeline.report()
        elif cmd == "auth":
            youtube.authorize()
        else:
            print(__doc__)
            return 2
    except Exception as err:  # noqa: BLE001
        traceback.print_exc()
        if cmd != "auth":
            telegram.send(f"🚨 <b>المصنع وقف</b> ({cmd})\n<code>{str(err)[:500]}</code>")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
