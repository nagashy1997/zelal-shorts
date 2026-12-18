# ظلال من نور — مصنع الشورتس الأوتوماتيك

شورت إسلامي جديد كل يوم، من غير ما تلمس حاجة، ومجاني بالكامل.

```
كل يوم 12 الضهر (GitHub Actions — مش محتاج الماك يكون مفتوح)
   ↓
١. ياخد أول موضوع من الطابور (data/topics.json) — ولما يقرّب يخلص، يولّد مواضيع جديدة
٢. بحث موثّق من المصادر الصحيحة — ولو القصة مالهاش سند صحيح، يرفضها ويجيب اللي بعدها
٣. سكريبت 45-60 ثانية: خطّاف ← مشاهد ← عبرة ← سؤال للتعليقات
٤. مراجع شرعي آلي تاني بيدوّر على أي غلطة (لو لقى، الفيديو مايتنشرش إلا بموافقتك)
٥. صورة لكل مشهد (Gemini ← Cloudflare ← Pollinations) — من غير وجوه للأنبياء والصحابة
٦. صوت لكل مشهد (Gemini TTS ← edge-tts)
٧. مونتاج: حركة كاميرا + انتقالات + ترجمة عربي + خطّاف مكتوب + صوت ريح (من غير موسيقى)
٨. يترفع على يوتيوب ويتجدول للنشر بعد 6 ساعات
٩. يوصلك على تليجرام بزرارين: ✅ انشر دلوقتي  |  ❌ إلغاء
   (لو ماردّتش، بيتنشر لوحده في معاده)
   ↓
كل نص ساعة: يشوف دوست على إيه وينفّذ
كل جمعة: تقرير المشاهدات على تليجرام
```

## الإعداد (مرة واحدة بس، حوالي 20 دقيقة)

### ١. مفتاح Gemini (مجاني)
من https://aistudio.google.com/apikey ← Create API key.

### ٢. بوت تليجرام
- **اعمل بوت جديد** من @BotFather (ماتستخدمش بوت النظام القديم لو لسه شغال —
  مينفعش اتنين يقروا من نفس البوت).
- رقم حسابك (Chat ID): ابعت أي رسالة لـ @userinfobot.
- ابعت `/start` للبوت الجديد مرة واحدة عشان يقدر يكلمك.

### ٣. يوتيوب
1. في Google Cloud Console: فعّل **YouTube Data API v3**.
2. Credentials ← Create OAuth client ID ← **Desktop app** ← نزّل الملف وسمّيه
   `client_secret.json` وحطّه في الفولدر ده.
3. OAuth consent screen ← **Publish app** (حوّلها لـ In production).
   ⚠️ لو فضلت على Testing، التوكن بيبوظ كل 7 أيام والنظام هيقف.
4. على الماك:
   ```bash
   python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
   ./venv/bin/python run.py auth
   ```
   هيفتح المتصفح، توافق (هيقولك التطبيق مش متحقق منه ← Advanced ← Continue).
   هيطلع ملف `state/youtube_token.json`.

> ⚠️ **مهم جدًا — مراجعة يوتيوب:** أي مشروع Google Cloud جديد، الفيديوهات اللي بترفعها
> عن طريق الـ API بتتقفل على "خاص" لحد ما المشروع ياخد موافقة يوتيوب.
> قدّم على الموافقة مجانًا من هنا (بتاخد من أيام لأسابيع):
> https://support.google.com/youtube/contact/yt_api_form
> لحد ما توافق: الفيديوهات هتترفع وتوصلك على تليجرام عادي، بس هتنشرها يدوي من YouTube Studio.

### ٤. GitHub
1. اعمل Repository جديد (يُفضّل **Public**: الدقايق مجانية بلا حدود.
   المفاتيح مش بتبان أبدًا لأنها في Secrets. ولو Private الحد 2000 دقيقة/شهر، والنظام بياخد حوالي 1900).
2. ارفع الفولدر ده عليه.
3. Settings ← Secrets and variables ← Actions ← **New repository secret**:

| الاسم | القيمة |
|---|---|
| `GEMINI_API_KEY` | مفتاح Gemini |
| `TELEGRAM_BOT_TOKEN` | توكن البوت الجديد |
| `TELEGRAM_CHAT_ID` | رقم حسابك |
| `YOUTUBE_TOKEN_JSON` | محتوى ملف `state/youtube_token.json` كله |
| `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` | اختياري — مصدر صور مجاني إضافي |

4. من تبويب **Actions** ← "شورت يومي" ← **Run workflow** عشان تجرّب أول مرة.

## الإعدادات (Settings ← Variables ← Actions)

| المتغير | الافتراضي | المعنى |
|---|---|---|
| `PUBLISH_MODE` | `veto` | `veto` = يتنشر لوحده بعد مدة إلا لو لغيته · `approve` = مستني موافقتك · `auto` = يتنشر فورًا |
| `VETO_HOURS` | `6` | بعد كام ساعة يتنشر |

ميعاد الشغل اليومي في `.github/workflows/daily.yml` (سطر `cron`، بتوقيت UTC = القاهرة − 2).

## تجربة على الماك

```bash
./venv/bin/python run.py daily --no-upload    # يعمل الفيديو بس في output/
```

## الملفات

| الملف | الوظيفة |
|---|---|
| `factory/topics.py` | طابور المواضيع والسجل (من غير تكرار) |
| `factory/writer.py` | البحث + السكريبت + المراجعة الشرعية |
| `factory/images.py` | الصور (3 مزودين مجانيين بالتبديل) |
| `factory/voice.py` | السرد الصوتي |
| `factory/render.py` | المونتاج والترجمة |
| `factory/youtube.py` | الرفع والجدولة |
| `factory/telegram.py` | الإشعارات والزراير |
| `factory/config.py` | كل الإعدادات وقواعد المحتوى |
