"""
Daily step 1: make today's two reels and put them in Firebase Storage with captions.
post_today.py (step 2) then posts them and deletes them from Storage.

  python pipeline.py                      # today (India time)
  python pipeline.py --date 2026-12-08
  python pipeline.py --date 2026-12-08 --no-upload   # just make the videos

Needs the FIREBASE_SERVICE_ACCOUNT_JSON environment variable (raw or base64 JSON)
unless --no-upload is given.
"""
import argparse
import base64
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).parent.resolve()
OUTPUT = SCRIPT_DIR / "output"


def storage_bucket():
    """Bucket from the service account: <project_id>.firebasestorage.app (override with FIREBASE_BUCKET)."""
    from google.cloud import storage
    raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        sys.exit("FIREBASE_SERVICE_ACCOUNT_JSON is not set.")
    try:
        raw = base64.b64decode(raw, validate=True).decode("utf-8")
    except Exception:
        pass
    info = json.loads(raw)
    client = storage.Client.from_service_account_info(info)
    name = os.environ.get("FIREBASE_BUCKET") or f"{info['project_id']}.firebasestorage.app"
    return client.bucket(name)


def generate_rashifal_caption(date_str):
    return f"""दैनिक राशिफल (Daily Rashifal) - {date_str} 🔮✨
📲 App Link: https://play.google.com/store/apps/details?id=com.hindustan.hinducalendar
🌐 Website: https://todaypanchang.in

आज का दिन आपके जीवन के लिए क्या संकेत लेकर आया है? जानिए अपनी राशि का संपूर्ण भविष्यफल:
💼 करियर और व्यवसाय
💰 धन और आर्थिक स्थिति
❤️ प्रेम और पारिवारिक संबंध
🌿 स्वास्थ्य और ऊर्जा

✨ आज का मुख्य राशिफल अपडेट:
#मेष #वृषभ #मिथुन #कर्क #सिंह #कन्या #तुला #वृश्चिक #धनु #मकर #कुंभ #मीन 

🚩 आपका दिन मंगलमय और कल्याणकारी हो! जय श्री राम।

#dailyhoroscope #rashifal #aajkarashifal #zodiacsigns #astrology #jyotish #horoscope #hinducalendar #vedicastrology #राशिफल #आजकाराशिफल #दैनिकराशिफल #astrologyreels #astrogujarati #astromarathi #rashibhavishya
"""

def generate_panchang_caption(date_str, deity, source):
    return f"""दैनिक पंचांग (Daily Panchang) - {date_str} 🚩✨
📲 App Link: https://play.google.com/store/apps/details?id=com.hindustan.hinducalendar
🌐 Website: https://todaypanchang.in

जय श्री {deity}! 🙏✨

आज के इस पावन वीडियो में सुनिए {deity} का दिव्य मंत्र/श्लोक ({source}) और उसका सरल हिंदी भावार्थ। 

इसके साथ ही जानिए आज का संपूर्ण सनातन दैनिक पंचांग (Daily Panchang) तिथि, नक्षत्र, योग, करण और वार के साथ।

🚩 आपका दिन मंगलमय और कल्याणकारी हो!
#panchang #aajkapanchang #hinducalendar #hindushloka #sanatandharma #bhakti #devotionalreels #vedicscience #gitaquotes #오늘의운세 #आजकापंचांग #पंचांग #दैनिकपंचांग #सुप्रभात #bhaktisongs #{deity.replace(' ', '')} #{source.replace('.', '').replace(' ', '')}
"""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD (default: today in India)")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--force", action="store_true", help="remake even if already uploaded")
    a = ap.parse_args()

    ist = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date()
    d = datetime.date.fromisoformat(a.date) if a.date else ist
    ds = d.isoformat()
    nice = d.strftime("%d %B %Y")
    print(f"[Pipeline] {nice}")

    bucket = None if a.no_upload else storage_bucket()
    names = {
        "panchang": (f"panchang_shloka_reel_{ds}.mp4", f"reels/metadata_panchang_{ds}.json"),
        "rashifal": (f"rashifal_reel_{ds}.mp4", f"reels/metadata_rashifal_{ds}.json"),
    }
    if bucket and not a.force and all(bucket.blob(f"reels/{v}").exists() for v, _ in names.values()):
        print("[Pipeline] Both reels are already in Storage. Nothing to do.")
        return

    res = subprocess.run([sys.executable, str(SCRIPT_DIR / "make_reel.py"), "--kind", "both", "--date", ds])
    if res.returncode != 0:
        sys.exit("[Pipeline] Making the reels failed.")
    if not bucket:
        print(f"[Pipeline] Videos are in {OUTPUT}. Upload skipped.")
        return

    mantras = json.loads((SCRIPT_DIR / "mantras.json").read_text(encoding="utf-8"))
    mantra = mantras[d.timetuple().tm_yday % len(mantras)]
    deity = mantra.get("deity", "श्री कृष्ण")
    source = mantra.get("source", "श्रीमद्भगवद्गीता")
    metas = {
        "panchang": {"caption": generate_panchang_caption(nice, deity, source),
                     "deity": deity, "source": source, "date": ds, "type": "panchang"},
        "rashifal": {"caption": generate_rashifal_caption(nice),
                     "deity": "श्री राम", "source": "दैनिक राशिफल", "date": ds, "type": "rashifal"},
    }
    for kind, (video, meta_blob) in names.items():
        blob = bucket.blob(f"reels/{video}")
        print(f"[Upload] {video}")
        blob.upload_from_filename(str(OUTPUT / video), content_type="video/mp4")
        blob.make_public()
        meta = dict(metas[kind], video_path=blob.public_url)
        bucket.blob(meta_blob).upload_from_string(
            json.dumps(meta, ensure_ascii=False, indent=2), content_type="application/json")
    print("[Pipeline] Uploaded both reels.")


if __name__ == "__main__":
    main()
