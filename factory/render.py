"""المونتاج بـ ffmpeg: صور بحركة كاميرا + انتقالات + ترجمة عربي محروقة + صوت + أجواء.

مفيش موسيقى خالص (قرار القناة). الخلفية صوت ريح صحراوية خفيف بيتولّد بالكود
نفسه، فمفيش أي مشكلة حقوق ملكية.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import List, Tuple

from factory import config, voice

log = logging.getLogger(__name__)

MOTIONS = ["in", "up", "out", "down"]
ZOOM = 0.16


def _motion(kind: str, n: int) -> Tuple[str, str, str]:
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "in":
        return f"1+{ZOOM}*on/{n}", cx, cy
    if kind == "out":
        return f"{1 + ZOOM}-{ZOOM}*on/{n}", cx, cy
    if kind == "up":
        return f"{1 + ZOOM}", cx, f"(ih-ih/zoom)*(1-on/{n})"
    return f"{1 + ZOOM}", cx, f"(ih-ih/zoom)*on/{n}"


# ──────────────────────────────────────────── الترجمة (ASS)
def _ts(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _chunks(text: str, size: int = 3) -> List[str]:
    words = voice.clean(text).split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= size or w[-1:] in ".،,؟?!:؛":
            out.append(" ".join(cur).strip(".،,:؛"))
            cur = []
    if cur:
        out.append(" ".join(cur).strip(".،,:؛"))
    return out


def _rtl(text: str) -> str:
    """علامة اتجاه يمين لشمال في الأول والآخر، عشان ! و؟ ماتنطّش لأول السطر."""
    return "\u200f" + text + "\u200f"


def captions(texts: List[str], durations: List[float], path: Path, hook: str) -> Path:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.W}
PlayResY: {config.H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Amiri,138,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,4,2,70,70,600,1
Style: Hook,Amiri,112,&H0045D4FF,&H0045D4FF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,260,1
Style: Brand,Amiri,58,&H30FFFFFF,&H30FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,8,40,40,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    total = sum(durations)
    lines.append(f"Dialogue: 0,{_ts(0)},{_ts(total)},Brand,,0,0,0,,{config.CHANNEL_NAME}")
    if hook:
        lines.append(f"Dialogue: 1,{_ts(0)},{_ts(min(3.2, durations[0]))},Hook,,0,0,0,,{{\\fad(150,250)}}{_rtl(hook)}")
    t = 0.0
    for text, dur in zip(texts, durations):
        speak = max(dur - 0.25, 0.5)            # آخر ربع ثانية نفَس (apad)
        parts = _chunks(text)
        weights = [len(p) + 4 for p in parts]
        s = t
        for p, w in zip(parts, weights):
            e = s + speak * w / sum(weights)
            lines.append(f"Dialogue: 2,{_ts(s)},{_ts(e)},Cap,,0,0,0,,{{\\fad(60,0)}}{_rtl(p)}")
            s = e
        t += dur
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return path


# ──────────────────────────────────────────── الفيديو
def _esc(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'").replace(",", r"\,")


def render(images: List[Path], voices: List[Path], texts: List[str], out: Path, hook: str = "") -> Path:
    n = len(images)
    durs = [voice.duration(v) for v in voices]
    T = config.TRANSITION
    total = sum(durs)
    ass = captions(texts, durs, out.with_suffix(".ass"), hook)

    args = [config.FFMPEG, "-y", "-loglevel", "error"]
    for img in images:
        args += ["-i", str(img)]
    for v in voices:
        args += ["-i", str(v)]

    f = []
    for i in range(n):
        length = durs[i] + (T if i < n - 1 else 0)
        frames = int(round(length * config.FPS)) + 1
        z, x, y = _motion(MOTIONS[i % len(MOTIONS)], frames)
        f.append(f"[{i}:v]zoompan=z='{z}':x='{x}':y='{y}':d={frames}:"
                 f"s={config.W}x{config.H}:fps={config.FPS},setsar=1,format=yuv420p[v{i}]")
    prev, acc = "v0", 0.0
    for i in range(1, n):
        acc += durs[i - 1]
        f.append(f"[{prev}][v{i}]xfade=transition=fade:duration={T}:offset={acc:.3f}[x{i}]")
        prev = f"x{i}"
    f.append(f"[{prev}]eq=contrast=1.05:saturation=1.08,vignette=PI/5,"
             f"subtitles='{_esc(ass)}':fontsdir='{_esc(config.FONTS_DIR)}',"
             f"fade=t=out:st={max(total - 0.6, 0):.2f}:d=0.6[vout]")

    f.append("".join(f"[{n + i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[voice]")
    f.append(f"anoisesrc=color=brown:amplitude=0.6:duration={total:.2f},lowpass=f=320,"
             f"highpass=f=60,volume=0.07,afade=t=in:d=1.5[wind]")
    f.append("[voice][wind]amix=inputs=2:duration=first:normalize=0,"
             f"loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st={max(total - 0.6, 0):.2f}:d=0.6[aout]")

    args += ["-filter_complex", ";".join(f), "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart",
             "-t", f"{total:.2f}", str(out)]
    log.info("🎞️  مونتاج %d مشهد (%.1f ثانية)", n, total)
    subprocess.run(args, check=True)
    return out
