"""
Hindu Calendar - "Sandhya" reel studio.

Makes the two daily 9:16 reels with one consistent look:
  panchang  -> output/panchang_shloka_reel_<date>.mp4   (~27 s)
  rashifal  -> output/rashifal_reel_<date>.mp4          (~31 s)

Look: a dawn sky (indigo to saffron) that slowly pans, a gold mandala that
turns behind the text, rising gold dust, and text that fades up in layers.
Every visual is drawn here (HTML/SVG), so there is no stock footage to licence.

Runs the same on Windows (Edge/Chrome) and on Linux / GitHub Actions
(google-chrome or chromium). Needs: Python 3.10+, imageio-ffmpeg, Pillow.

Day data comes from data/<YYYY-MM-DD>.json (exported from the Hindu Calendar app).

  python make_reel.py --kind panchang --date 2026-12-08
  python make_reel.py --kind both                       # today (India time)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import shutil
import subprocess
import time
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).parent.resolve()
ASSETS = SCRIPT_DIR / "assets"
DATA = SCRIPT_DIR / "data"
FONTS = ASSETS / "fonts"
OUTPUT = SCRIPT_DIR / "output"
WORK = OUTPUT / "_studio"
APP_ICON = ASSETS / "icon.png"

W, H = 1080, 1920
FPS = 30
BG_H = 2400          # background is taller than the frame so it can pan
DUST_H = 3840
MANDALA = 1240

# Palette
INK = "#120d26"
GOLD = "#f3c76e"
GOLD_DEEP = "#d89a3a"
CREAM = "#fff3df"
SAFFRON = "#ff8a3d"
MUTED = "rgba(255,243,223,0.72)"

HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई",
             "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
HI_DAYS = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]

ZODIAC = [  # glyph, Hindi, English
    ("\u2648", "मेष", "Aries"), ("\u2649", "वृषभ", "Taurus"), ("\u264A", "मिथुन", "Gemini"),
    ("\u264B", "कर्क", "Cancer"), ("\u264C", "सिंह", "Leo"), ("\u264D", "कन्या", "Virgo"),
    ("\u264E", "तुला", "Libra"), ("\u264F", "वृश्चिक", "Scorpio"), ("\u2650", "धनु", "Sagittarius"),
    ("\u2651", "मकर", "Capricorn"), ("\u2652", "कुंभ", "Aquarius"), ("\u2653", "मीन", "Pisces"),
]

COLOR_HEX = {
    "red": "#d7263d", "maroon": "#7b1e2b", "coral": "#ff7f61", "pink": "#f48fb1",
    "orange": "#ff8a3d", "saffron": "#ff9933", "yellow": "#ffd54f", "turmeric yellow": "#f2b705",
    "gold": "#e5b842", "golden": "#e5b842", "cream": "#f6e7c8", "white": "#f7f4ee",
    "silver": "#c9ccd1", "grey": "#9aa0a6", "gray": "#9aa0a6", "black": "#222",
    "green": "#43a047", "emerald green": "#1f9d6b", "sea green": "#2e8b57", "light green": "#9ccc65",
    "blue": "#1e88e5", "sky blue": "#64b5f6", "dark blue": "#1a3a8a", "navy blue": "#1a237e",
    "purple": "#8e44ad", "violet": "#7e57c2", "brown": "#8d5a3b", "indigo": "#3949ab",
}


# ── helpers ───────────────────────────────────────────────────────────────────
def log(msg: str) -> None:
    print(f"  [studio] {msg}", flush=True)


def esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def hi_time(t: str) -> str:
    """'06:52 AM' -> 'सुबह 6:52'"""
    try:
        clock, ampm = t.strip().split()
        h, m = clock.split(":")
        h = int(h)
        word = "सुबह" if ampm.upper() == "AM" else ("दोपहर" if h in (12, 1, 2) else "शाम")
        return f"{word} {h}:{m}"
    except Exception:
        return t


def hi_date(d: dt.date) -> str:
    return f"{d.day} {HI_MONTHS[d.month - 1]} {d.year}"


def ffmpeg_exe() -> str:
    # Prefer the pinned imageio-ffmpeg build so every machine renders the same way.
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
        sys.exit("ffmpeg not found: pip install imageio-ffmpeg")


def browser_exe() -> str:
    env = os.environ.get("REEL_BROWSER")
    if env:
        return env
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    sys.exit("No Chrome/Edge/Chromium found. Set REEL_BROWSER to its path.")


def font_url(name: str) -> str:
    return (FONTS / name).resolve().as_uri()


BASE_CSS = f"""
@font-face {{ font-family: Rozha; src: url('{font_url("RozhaOne-Regular.ttf")}'); }}
@font-face {{ font-family: Tiro; src: url('{font_url("TiroDevanagariHindi-Regular.ttf")}'); }}
@font-face {{ font-family: Mukta; font-weight: 400; src: url('{font_url("Mukta-Regular.ttf")}'); }}
@font-face {{ font-family: Mukta; font-weight: 600; src: url('{font_url("Mukta-SemiBold.ttf")}'); }}
@font-face {{ font-family: Mukta; font-weight: 700; src: url('{font_url("Mukta-Bold.ttf")}'); }}
@font-face {{ font-family: Sym; src: url('{font_url("NotoSansSymbols.ttf")}'); }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ background: transparent; overflow: hidden; }}
body {{ width: {W}px; height: {H}px; position: relative; font-family: Mukta, sans-serif; color: {CREAM}; }}
.L {{ position: absolute; left: 0; right: 0; }}
.c {{ text-align: center; }}
.kicker {{ font: 600 40px/1 Mukta; letter-spacing: 10px; color: {GOLD}; text-transform: uppercase; }}
.gold {{ background: linear-gradient(180deg, #fff0c2 0%, {GOLD} 45%, {GOLD_DEEP} 100%);
         -webkit-background-clip: text; background-clip: text; color: transparent; }}
.glow {{ filter: drop-shadow(0 6px 30px rgba(255,170,60,0.35)); }}
.shadow {{ text-shadow: 0 4px 24px rgba(10,5,30,0.55); }}
.card {{ background: linear-gradient(180deg, rgba(255,255,255,0.10), rgba(255,255,255,0.04));
         border: 1.5px solid rgba(243,199,110,0.38); border-radius: 30px;
         box-shadow: 0 18px 50px rgba(8,4,24,0.35), inset 0 1px 0 rgba(255,255,255,0.12); }}
.pill {{ display: inline-flex; align-items: center; gap: 14px; padding: 14px 34px; border-radius: 999px;
         border: 1.5px solid rgba(243,199,110,0.55); background: rgba(18,13,38,0.45);
         font: 600 36px/1 Mukta; color: {CREAM}; }}
.rule {{ display: flex; align-items: center; justify-content: center; gap: 22px; }}
.rule i {{ display: block; width: 150px; height: 2px;
           background: linear-gradient(90deg, transparent, {GOLD}); }}
.rule i:last-child {{ transform: scaleX(-1); }}
.rule b {{ width: 16px; height: 16px; background: {GOLD}; transform: rotate(45deg); }}
"""


def page(body: str, extra_css: str = "") -> str:
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}{extra_css}</style></head><body>{body}</body></html>"


def shoot(html: str, out_png: Path, width: int = W, height: int = H) -> None:
    """Headless browser screenshot with a transparent page background."""
    tmp = out_png.with_suffix(".html")
    tmp.write_text(html, encoding="utf-8")
    cmd = [
        browser_exe(), "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
        "--allow-file-access-from-files", "--force-device-scale-factor=1",
        "--default-background-color=00000000", "--virtual-time-budget=4000",
        f"--window-size={width},{height}", f"--screenshot={out_png}", tmp.as_uri(),
    ]
    if out_png.exists():
        out_png.unlink()
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    # Edge on Windows can hand off to a child process and return before the
    # file is written, so wait until the PNG exists and its size settles.
    last = -1
    for _ in range(150):
        size = out_png.stat().st_size if out_png.exists() else -1
        if size > 0 and size == last:
            break
        last = size
        time.sleep(0.2)
    if not out_png.exists():
        sys.exit(f"Browser did not write {out_png.name}. Command: {' '.join(cmd[:3])} ...")
    tmp.unlink(missing_ok=True)


def shoot_layers(html_body: str, n_layers: int, prefix: Path, extra_css: str = "") -> list[Path]:
    """One transparent PNG per layer (.L1, .L2 ...) so each can animate on its own."""
    outs = []
    for i in range(1, n_layers + 1):
        only = f".L{{visibility:hidden}} .L.L{i}, .L.L{i} *{{visibility:visible}}"
        out = prefix.parent / f"{prefix.name}_L{i}.png"
        shoot(page(html_body, extra_css + only), out)
        outs.append(out)
    return outs


# ── shared scenery (drawn once per run) ──────────────────────────────────────
def scenery(work: Path) -> dict[str, Path]:
    rnd = random.Random(108)
    bg = work / "bg.png"
    shoot(page(f"""
<div style="position:absolute;inset:0;background:
  radial-gradient(1200px 900px at 50% 108%, rgba(255,150,60,0.95) 0%, rgba(214,82,40,0.75) 30%, rgba(120,30,60,0.0) 70%),
  radial-gradient(900px 700px at 15% 20%, rgba(90,60,200,0.35), transparent 70%),
  radial-gradient(800px 700px at 90% 45%, rgba(170,40,110,0.30), transparent 70%),
  linear-gradient(180deg, #0b0820 0%, #1a1038 30%, #3a1446 58%, #7a2236 80%, #c4521c 100%);"></div>
<svg width="{W}" height="{BG_H}" style="position:absolute;inset:0;opacity:0.10">
  <defs><pattern id="p" width="120" height="120" patternUnits="userSpaceOnUse">
    <path d="M60 0 L120 60 L60 120 L0 60 Z" fill="none" stroke="{GOLD}" stroke-width="1"/>
    <circle cx="60" cy="60" r="3" fill="{GOLD}"/></pattern></defs>
  <rect width="100%" height="100%" fill="url(#p)"/></svg>
<div style="position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%, transparent 55%, rgba(5,2,15,0.55) 100%)"></div>
""", f"body{{height:{BG_H}px}}"), bg, W, BG_H)

    petals = "".join(
        f'<ellipse cx="620" cy="300" rx="46" ry="210" transform="rotate({a} 620 620)" />'
        for a in range(0, 360, 15))
    inner = "".join(
        f'<ellipse cx="620" cy="440" rx="26" ry="120" transform="rotate({a + 7.5} 620 620)" />'
        for a in range(0, 360, 15))
    dots = "".join(
        f'<circle cx="{620 + 560 * math.cos(math.radians(a)):.1f}" cy="{620 + 560 * math.sin(math.radians(a)):.1f}" r="5"/>'
        for a in range(0, 360, 6))
    mandala = work / "mandala.png"
    shoot(page(f"""
<svg width="{MANDALA}" height="{MANDALA}" style="opacity:0.22">
 <g fill="none" stroke="{GOLD}" stroke-width="2">
  <circle cx="620" cy="620" r="600"/><circle cx="620" cy="620" r="585" stroke-width="1"/>
  <circle cx="620" cy="620" r="520"/><circle cx="620" cy="620" r="330"/><circle cx="620" cy="620" r="170"/>
  {petals}{inner}
 </g>
 <g fill="{GOLD}">{dots}</g>
</svg>""", f"body{{width:{MANDALA}px;height:{MANDALA}px}}"), mandala, MANDALA, MANDALA)

    specks = []
    for _ in range(170):
        x, y = rnd.uniform(0, W), rnd.uniform(0, DUST_H)
        r = rnd.choice([1.5, 2, 2.5, 3, 4, 6])
        o = rnd.uniform(0.25, 0.9) if r < 5 else rnd.uniform(0.15, 0.35)
        blur = ' filter="url(#b)"' if r >= 4 else ""
        specks.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#ffd98a" opacity="{o:.2f}"{blur}/>')
    dust = work / "dust.png"
    shoot(page(f"""
<svg width="{W}" height="{DUST_H}"><defs><filter id="b"><feGaussianBlur stdDeviation="3"/></filter></defs>
{''.join(specks)}</svg>""", f"body{{height:{DUST_H}px}}"), dust, W, DUST_H)

    icon = APP_ICON.resolve().as_uri()
    brand = work / "brand.png"
    shoot(page(f"""
<div class="L c" style="top:170px">
  <span class="pill" style="font-size:30px;padding:10px 28px 10px 12px;background:rgba(18,13,38,0.55)">
    <img src="{icon}" style="width:52px;height:52px;border-radius:14px"> Hindu Calendar</span>
</div>"""), brand)
    return {"bg": bg, "mandala": mandala, "dust": dust, "brand": brand}


# ── scene builders: each returns (duration, [(png, start_offset)]) ───────────
def cta_scene(work: Path, name: str, line: str) -> tuple[float, list]:
    icon = APP_ICON.resolve().as_uri()
    body = f"""
<div class="L L1 c" style="top:430px">
  <img src="{icon}" style="width:250px;height:250px;border-radius:60px;
       box-shadow:0 0 0 3px rgba(243,199,110,0.6),0 30px 90px rgba(255,140,50,0.45)">
  <div class="gold glow" style="font:110px/1.15 Rozha;margin-top:46px">Hindu Calendar</div>
</div>
<div class="L L2 c shadow" style="top:920px;padding:0 110px;font:600 52px/1.45 Mukta">{esc(line)}</div>
<div class="L L3 c" style="top:1170px">
  <span class="pill">Google Play</span>&nbsp;&nbsp;<span class="pill">App Store</span>
  <div style="margin-top:34px;font:600 44px/1 Mukta;color:{GOLD};letter-spacing:2px">todaypanchang.in</div>
</div>
<div class="L L4 c" style="top:1390px;font:600 40px/1 Mukta;color:{MUTED}">रोज़ सुबह के लिए फ़ॉलो करें</div>
"""
    layers = shoot_layers(body, 4, work / name)
    return 5.0, list(zip(layers, [0.2, 0.7, 1.2, 1.8]))


def panchang_scenes(work: Path, d: dt.date, p: dict, mantra: dict) -> list:
    scenes = []
    month, paksha = p.get("month", ""), p.get("paksha", "")
    tithi = p.get("tithi", "")
    rise, sets = hi_time(p.get("sunrise", "")), hi_time(p.get("sunset", ""))
    hero_size = 250 if len(tithi) <= 5 else (200 if len(tithi) <= 7 else 160)

    # 1. Hook
    body = f"""
<div class="L L1 c" style="top:330px">
  <div class="kicker">आज का पंचांग</div>
  <div class="shadow" style="font:600 56px/1 Mukta;margin-top:34px">{hi_date(d)} &nbsp;·&nbsp; {HI_DAYS[d.weekday()]}</div>
</div>
<div class="L L2 c" style="top:560px">
  <div class="shadow" style="font:600 58px/1 Mukta;color:{CREAM}">{esc(month)} &nbsp;·&nbsp; {esc(paksha)} पक्ष</div>
  <div class="gold glow" style="font:{hero_size}px/1.25 Rozha;margin-top:10px;white-space:nowrap">{esc(tithi)}</div>
  <div style="font:600 40px/1 Mukta;color:{MUTED};letter-spacing:4px;margin-top:-6px">तिथि</div>
</div>
<div class="L L3" style="top:1130px;left:110px;right:110px;height:330px">
  <svg width="860" height="250" style="position:absolute;left:0;top:0">
    <defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="{SAFFRON}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient></defs>
    <path d="M30 230 A400 400 0 0 1 830 230" fill="none" stroke="rgba(243,199,110,0.35)" stroke-width="3" stroke-dasharray="4 12"/>
    <line x1="0" y1="232" x2="860" y2="232" stroke="rgba(243,199,110,0.5)" stroke-width="2"/>
    <circle cx="430" cy="62" r="40" fill="url(#g)"/><circle cx="430" cy="62" r="64" fill="rgba(255,180,80,0.18)"/>
  </svg>
  <div style="position:absolute;left:0;top:262px;font:600 40px/1.2 Mukta">सूर्योदय<br><span style="color:{GOLD}">{esc(rise)}</span></div>
  <div style="position:absolute;right:0;top:262px;text-align:right;font:600 40px/1.2 Mukta">सूर्यास्त<br><span style="color:{GOLD}">{esc(sets)}</span></div>
</div>"""
    scenes.append((5.5, list(zip(shoot_layers(body, 3, work / "p1"), [0.3, 0.9, 1.6]))))

    # 2. Five limbs
    rows = [("तिथि", tithi), ("नक्षत्र", p.get("nakshatra", "")), ("योग", p.get("yoga", "")),
            ("करण", p.get("karana", "")), ("वार", p.get("day_name", HI_DAYS[d.weekday()]))]
    body = f"""<div class="L L1 c" style="top:330px"><div class="kicker">पंचांग के पाँच अंग</div>
      <div class="rule" style="margin-top:28px"><i></i><b></b><i></i></div></div>"""
    for i, (label, value) in enumerate(rows):
        top = 470 + i * 170
        body += f"""
<div class="L L{i + 2}" style="top:{top}px;left:90px;right:90px;height:146px">
  <div class="card" style="height:100%;display:flex;align-items:center;justify-content:space-between;padding:0 54px">
    <span style="font:600 40px/1 Mukta;color:{GOLD};letter-spacing:3px">{label}</span>
    <span style="font:74px/1 Rozha;color:{CREAM}">{esc(value)}</span>
  </div></div>"""
    body += f"""<div class="L L7 c" style="top:1340px"><span class="pill">विक्रम संवत {esc(p.get("vikram_samvat", ""))}</span></div>"""
    offs = [0.25] + [0.6 + 0.3 * i for i in range(5)] + [2.3]
    scenes.append((8.0, list(zip(shoot_layers(body, 7, work / "p2"), offs))))

    # 3. Shloka
    sanskrit = esc(mantra.get("sanskrit", "")).replace("\n", "<br>")
    size = 64 if len(mantra.get("sanskrit", "")) <= 90 else (54 if len(mantra.get("sanskrit", "")) <= 140 else 46)
    # A flowing column: hidden layers keep their space, so blocks can never overlap.
    body = f"""
<div class="L L1 c" style="top:330px"><div class="kicker">आज का श्लोक</div>
  <div style="margin-top:30px"><span class="pill">{esc(mantra.get("source", ""))}</span></div></div>
<div style="position:absolute;top:500px;bottom:400px;left:0;right:0;display:flex;flex-direction:column;justify-content:center;gap:56px">
 <div class="L L2 c" style="position:static;padding:0 80px">
  <div class="rule"><i></i><b></b><i></i></div>
  <div class="gold glow" style="font:{size}px/1.7 Tiro;margin:34px 0">{sanskrit}</div>
  <div class="rule"><i></i><b></b><i></i></div>
 </div>
 <div class="L L3 c shadow" style="position:static;padding:0 100px">
  <div style="font:{60 if size == 64 else 54}px/1.3 Rozha;color:{CREAM}">“{esc(mantra.get("hindi", ""))}”</div>
  <div style="font:400 {40 if size == 64 else 36}px/1.5 Mukta;color:{MUTED};margin-top:26px">{esc(mantra.get("meaning", ""))}</div>
 </div>
</div>"""
    scenes.append((9.0, list(zip(shoot_layers(body, 3, work / "p3"), [0.25, 0.8, 3.2]))))

    scenes.append(cta_scene(work, "p4", "रोज़ का पंचांग, मुहूर्त, राशिफल और त्योहार — एक ही ऐप में"))
    return scenes


def rashifal_scenes(work: Path, d: dt.date, data: list) -> list:
    scenes = []
    body = f"""
<div class="L L1 c" style="top:360px"><div class="kicker">आज का राशिफल</div>
  <div class="shadow" style="font:600 56px/1 Mukta;margin-top:34px">{hi_date(d)} &nbsp;·&nbsp; {HI_DAYS[d.weekday()]}</div></div>
<div class="L L2 c" style="top:620px;padding:0 70px">
  <div class="gold glow" style="font:150px/1.2 Rozha">आपका दिन<br>कैसा रहेगा?</div></div>
<div class="L L3 c" style="top:1120px">
  <div style="font:72px/1 Sym;color:{GOLD};letter-spacing:18px;opacity:0.9">{''.join(z[0] + chr(0xFE0E) for z in ZODIAC[:6])}</div>
  <div style="font:72px/1 Sym;color:{GOLD};letter-spacing:18px;opacity:0.9;margin-top:22px">{''.join(z[0] + chr(0xFE0E) for z in ZODIAC[6:])}</div>
  <div style="font:600 42px/1 Mukta;color:{MUTED};margin-top:50px">अपनी राशि पर वीडियो रोकें</div></div>"""
    scenes.append((4.5, list(zip(shoot_layers(body, 3, work / "r0"), [0.3, 0.8, 1.5]))))

    for page_i in range(3):
        body = f"""<div class="L L1 c" style="top:300px"><div class="kicker">राशिफल · {page_i + 1}/3</div></div>"""
        for j in range(4):
            k = page_i * 4 + j
            glyph, name_hi, name_en = ZODIAC[k]
            r = data[k] if k < len(data) else {}
            pred = r.get("prediction") or ""
            color_en = (r.get("lucky_color_en") or r.get("lucky_color") or "").strip()
            swatch = COLOR_HEX.get(color_en.lower(), GOLD)
            top = 380 + j * 280
            body += f"""
<div class="L L{j + 2}" style="top:{top}px;left:60px;right:60px;height:258px">
 <div class="card" style="height:100%;display:flex;gap:34px;align-items:center;padding:0 40px 0 30px">
  <div style="flex:none;width:150px;height:150px;border-radius:50%;display:flex;align-items:center;justify-content:center;
       background:radial-gradient(circle at 35% 30%, rgba(255,210,130,0.35), rgba(255,140,60,0.10));
       border:2px solid rgba(243,199,110,0.6);font:84px/1 Sym;color:{GOLD}">{glyph}&#xFE0E;</div>
  <div style="flex:1;min-width:0">
   <div style="display:flex;align-items:baseline;gap:18px"><span style="font:64px/1.1 Rozha;color:{CREAM}">{name_hi}</span>
     <span style="font:600 30px/1 Mukta;color:{MUTED};letter-spacing:2px">{name_en}</span></div>
   <div style="font:400 34px/1.35 Mukta;color:{CREAM};margin-top:8px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">{esc(pred)}</div>
   <div style="display:flex;gap:26px;margin-top:12px;font:600 30px/1 Mukta;color:{GOLD}">
     <span>शुभ अंक {esc(r.get("lucky_number", ""))}</span>
     <span style="display:flex;align-items:center;gap:10px">शुभ रंग <i style="display:inline-block;width:26px;height:26px;border-radius:50%;background:{swatch};border:2px solid rgba(255,255,255,0.6)"></i> {esc(r.get("lucky_color") or color_en)}</span>
   </div>
  </div></div></div>"""
        layers = shoot_layers(body, 5, work / f"r{page_i + 1}")
        scenes.append((7.0, list(zip(layers, [0.2, 0.5, 0.85, 1.2, 1.55]))))

    scenes.append(cta_scene(work, "r4", "करियर, धन, प्रेम और सेहत — पूरा राशिफल ऐप में"))
    return scenes


# ── video assembly ───────────────────────────────────────────────────────────
def tanpura(out: Path, seconds: float = 40.0) -> Path:
    """Copyright-free tanpura drone (Pa Sa' Sa' Sa cycle) synthesised from scratch."""
    import struct
    import wave
    sr = 32000
    n = int(seconds * sr)
    buf = [0.0] * n
    notes = [196.0, 261.63, 261.63, 130.81]
    step = 1.15
    k = 0
    while k * step < seconds:
        f0 = notes[k % 4]
        start = int(k * step * sr)
        ring = min(int(4.5 * sr), n - start)
        harm = [(h, 0.5 / h ** 1.1) for h in range(1, 8)]
        for i in range(ring):
            t = i / sr
            env = math.exp(-0.9 * t) * min(1.0, t * 60)
            # "jawari" buzz: upper harmonics bloom a little after the pluck
            bloom = 1 - math.exp(-3 * t)
            v = 0.0
            for h, a in harm:
                v += a * (bloom if h > 3 else 1.0) * math.sin(2 * math.pi * f0 * h * t)
            buf[start + i] += v * env
        k += 1
    peak = max(abs(x) for x in buf) or 1
    with wave.open(str(out), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"".join(struct.pack("<h", int(32000 * 0.8 * x / peak)) for x in buf))
    return out


def pick_music(kind: str, d: dt.date, work: Path) -> Path:
    """First match wins:
    scripts/reel/music/<kind>/  (committed, so the cloud job has it)
    scripts/reel/music/         (any kind)
    scripts/reel/assets/<kind>_music/  (local only, gitignored)
    otherwise a synthesised tanpura drone."""
    music = SCRIPT_DIR / "music"
    for folder in (music / kind, music, ASSETS / f"{kind}_music"):
        files = sorted(x for x in folder.glob("*") if x.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")) \
            if folder.exists() else []
        if files:
            return files[d.toordinal() % len(files)]
    return tanpura(work / "tanpura.wav")


def assemble(scenes: list, sc: dict[str, Path], out: Path, music: Path | None) -> None:
    """Render one scene at a time (memory stays small), then join and add music.

    The sky, mandala and dust use the absolute time (t + scene start), so they
    move on smoothly across scene joins."""
    ff = ffmpeg_exe()
    total = sum(s[0] for s in scenes)
    segs, t0 = [], 0.0
    log(f"encoding {out.name} ({total:.1f}s, {sum(len(x[1]) for x in scenes)} text layers)")
    for n, (dur, layers) in enumerate(scenes):
        args = [ff, "-y", "-loglevel", "error"]
        for key in ("bg", "mandala", "dust", "brand"):
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur}", "-i", str(sc[key])]
        T = f"(t+{t0:.3f})"
        f = [
            f"[0:v]crop={W}:{H}:0:'{BG_H - H}*(1-{T}/{total})',setsar=1[bg]",
            f"[1:v]format=rgba,rotate=a='{T}*2*PI/150':c=none:ow={MANDALA}:oh={MANDALA}[man]",
            f"[2:v]format=rgba,crop={W}:{H}:0:'{DUST_H - H}*(1-{T}/{total})'[dust]",
            f"[bg][man]overlay=x={(W - MANDALA) // 2}:y=180:shortest=1[b1]",
            "[b1][dust]overlay=0:0[b2]",
            "[3:v]format=rgba[brand]",
            "[b2][brand]overlay=0:0[v0]",
        ]
        idx, cur = 4, "v0"
        for png, off in layers:
            life = dur - off
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{life:.3f}", "-i", str(png)]
            f.append(
                f"[{idx}:v]format=rgba,fade=t=in:st=0:d=0.55:alpha=1,"
                f"fade=t=out:st={max(life - 0.4, 0.1):.3f}:d=0.4:alpha=1,"
                f"setpts=PTS-STARTPTS+{off:.3f}/TB[l{idx}]")
            f.append(
                f"[{cur}][l{idx}]overlay=x=0:y='if(lt(t,{off + 0.55:.3f}),42*pow(1-(t-{off:.3f})/0.55,2),0)'"
                f":eof_action=pass:eval=frame[v{idx}]")
            cur, idx = f"v{idx}", idx + 1
        f.append(f"[{cur}]format=yuv420p[vout]")
        fg = WORK / f"{out.stem}.s{n}.filter.txt"
        fg.write_text(";\n".join(f), encoding="utf-8")
        seg = WORK / f"{out.stem}.s{n}.mp4"
        args += ["-/filter_complex", str(fg), "-map", "[vout]",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS),
                 "-frames:v", str(round(dur * FPS)), str(seg)]
        res = subprocess.run(args, capture_output=True, text=True)
        if res.returncode != 0 or not seg.exists():
            sys.exit(f"ffmpeg failed on scene {n + 1}:\n{res.stderr[-3000:]}")
        segs.append(seg)
        t0 += dur

    lst = WORK / f"{out.stem}.concat.txt"
    lst.write_text("".join(f"file '{x.as_posix()}'\n" for x in segs), encoding="utf-8")
    args = [ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst)]
    maps = ["-map", "0:v", "-c:v", "copy"]
    if music:
        args += ["-stream_loop", "-1", "-i", str(music)]
        room = "aecho=0.8:0.75:70|190|420:0.3|0.2|0.12,lowpass=f=5200," if music.name == "tanpura.wav" else ""
        args += ["-filter_complex",
                 f"[1:a]{room}atrim=0:{total},asetpts=N/SR/TB,afade=t=in:d=1.2,"
                 f"afade=t=out:st={total - 2.2}:d=2.2,volume=0.85,aresample=48000[aout]"]
        maps += ["-map", "[aout]", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    args += maps + ["-movflags", "+faststart", "-t", f"{total}", str(out)]
    res = subprocess.run(args, capture_output=True, text=True)
    if res.returncode != 0 or not out.exists():
        sys.exit(f"ffmpeg join failed:\n{res.stderr[-3000:]}")
    for x in segs:
        x.unlink(missing_ok=True)


def load_day(d: dt.date) -> dict:
    path = DATA / f"{d.isoformat()}.json"
    if not path.exists():
        sys.exit(f"No data for {d}: {path.name} is missing. The monthly export from the app repo may have failed.")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=["panchang", "rashifal", "both"], default="both")
    ap.add_argument("--date", help="YYYY-MM-DD (default: today in India)")
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()

    ist = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    d = dt.date.fromisoformat(a.date) if a.date else ist
    kinds = ["panchang", "rashifal"] if a.kind == "both" else [a.kind]
    OUTPUT.mkdir(exist_ok=True)
    work = WORK / d.isoformat()
    work.mkdir(parents=True, exist_ok=True)

    day = load_day(d)
    log(f"browser: {Path(browser_exe()).name}")
    sc = scenery(work)
    mantras = json.loads((SCRIPT_DIR / "mantras.json").read_text(encoding="utf-8"))
    mantra = mantras[d.timetuple().tm_yday % len(mantras)]

    for kind in kinds:
        if kind == "panchang":
            scenes = panchang_scenes(work, d, day["panchang"], mantra)
            out = OUTPUT / f"panchang_shloka_reel_{d.isoformat()}.mp4"
        else:
            scenes = rashifal_scenes(work, d, day["rashifal"])
            out = OUTPUT / f"rashifal_reel_{d.isoformat()}.mp4"
        assemble(scenes, sc, out, None if a.no_audio else pick_music(kind, d, work))
        log(f"done -> {out}  ({out.stat().st_size / 1e6:.1f} MB)")

    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
