import os
import sys
import json
import datetime
import time
from pathlib import Path
from google.cloud import storage

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Import posting helpers from auto_post, youtube_post, and buffer_post
from auto_post import post_to_instagram, post_to_facebook
from youtube_post import upload_short, get_youtube_service, extract_thumbnail
from buffer_post import post_to_buffer, get_buffer_config

SCRIPT_DIR = Path(__file__).parent.resolve()

def post_reel_by_type(reel_name, video_blob_name, metadata_blob_name, temp_name, bucket, config):
    print(f"\n  === Publishing Reel: {reel_name} ===")
    
    metadata_blob = bucket.blob(metadata_blob_name)
    video_blob = bucket.blob(video_blob_name)
    
    if not metadata_blob.exists() or not video_blob.exists():
        print(f"  [Status] Skipping {reel_name}: Video or metadata not found in bucket.")
        return False
        
    print(f"  [GCS] Downloading metadata: {metadata_blob_name}...")
    metadata_str = metadata_blob.download_as_text(encoding="utf-8")
    metadata = json.loads(metadata_str)
    
    caption = metadata.get("caption") or metadata.get("description") or ""
    deity = metadata.get("deity", "")
    
    metadata_date_str = metadata.get("date")
    formatted_date = ""
    if metadata_date_str:
        try:
            d_obj = datetime.date.fromisoformat(metadata_date_str)
            months_en = {
                1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
                7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"
            }
            formatted_date = f"{d_obj.day} {months_en[d_obj.month]} {d_obj.year}"
        except Exception:
            pass
    
    print("  [GCS] Ensuring video is public...")
    video_blob.make_public()
    public_video_url = video_blob.public_url
    print(f"  [GCS] Public URL: {public_video_url}")

    ig_user_id = config.get("instagram_business_account_id")
    page_id = config.get("facebook_page_id")
    
    # Check if YouTube is configured
    youtube_enabled = False
    try:
        get_youtube_service()
        youtube_enabled = True
        print("  [YouTube] Credentials verified. Upload is enabled.")
    except Exception as e:
        print(f"  [YouTube] Skipped: Credentials not configured or invalid. Info: {e}")
        
    # Check if Buffer (Twitter/LinkedIn) is configured
    buffer_enabled = False
    try:
        get_buffer_config()
        buffer_enabled = True
        print("  [Buffer] Credentials verified. Twitter/LinkedIn upload is enabled.")
    except Exception as e:
        print(f"  [Buffer] Skipped: Credentials not configured. Info: {e}")
        
    # Download video locally if needed (Facebook or YouTube)
    temp_video_path = Path(temp_name)
    downloaded_locally = False
    if (page_id and "YOUR_" not in page_id) or youtube_enabled:
        try:
            print(f"  [GCS] Downloading reel to runner temp storage for local upload...")
            video_blob.download_to_filename(str(temp_video_path))
            downloaded_locally = True
        except Exception as e:
            print(f"  [GCS] Failed to download video locally: {e}")

    # Platform 1: Instagram
    ig_success = False
    if ig_user_id and "YOUR_" not in ig_user_id:
        try:
            ig_success = post_to_instagram(public_video_url, caption, config)
        except Exception as e:
            print(f"  [Instagram] Exception during publish: {e}")
    else:
        print("  [Instagram] Skipped: Instagram Account ID not configured.")
        
    # Platform 2: Facebook
    fb_success = False
    if page_id and "YOUR_" not in page_id:
        if downloaded_locally and temp_video_path.exists():
            try:
                fb_success = post_to_facebook(temp_video_path, caption, config)
            except Exception as e:
                print(f"  [Facebook] Exception during publish: {e}")
        else:
            print("  [Facebook] Skipped: Local video download failed.")
    else:
        print("  [Facebook] Skipped: Facebook Page ID not configured.")
        
    # Platform 3: YouTube Shorts
    yt_success = False
    if youtube_enabled:
        if downloaded_locally and temp_video_path.exists():
            try:
                # Include #Shorts in title/description for Shorts shelf discovery
                if "Panchang" in reel_name or "panchang" in reel_name.lower():
                    title = f"आज का पंचांग (Aaj Ka Panchang) - {formatted_date} #Shorts"
                else:
                    title = f"आज का राशिफल (Aaj Ka Rashifal) - {formatted_date} #Shorts"
                desc = f"{caption}\n\n#Panchang #Rashifal #Shorts"
                if "Panchang" in reel_name or "panchang" in reel_name.lower():
                    tags = ["shorts", "panchang", "aaj_ka_panchang", "daily_panchang", "today_panchang", "shloka", "bhakti", "hindu_calendar", "sanatan"]
                else:
                    tags = ["shorts", "rashifal", "aaj_ka_rashifal", "daily_rashifal", "today_horoscope", "rashifal_2026", "rashibhavishya", "jyotish", "astrology"]
                # upload_short now auto-extracts and sets thumbnail internally
                yt_success = upload_short(str(temp_video_path), title, desc, tags) is not None
            except Exception as e:
                print(f"  [YouTube] Exception during publish: {e}")
        else:
            print("  [YouTube] Skipped: Local video download failed.")
            
    # Platform 4: Buffer (Twitter & LinkedIn)
    # Extract a thumbnail from the local video and upload to Firebase for use as thumbnailUrl
    buffer_success = False
    if buffer_enabled:
        try:
            public_thumb_url = None
            if downloaded_locally and temp_video_path.exists():
                thumb_path = extract_thumbnail(str(temp_video_path), at_seconds=2.5)
                if thumb_path and Path(thumb_path).exists():
                    # Upload thumbnail to Firebase Storage
                    try:
                        thumb_blob_name = f"reels/thumbnail_{Path(temp_video_path).stem}.jpg"
                        thumb_blob = bucket.blob(thumb_blob_name)
                        thumb_blob.upload_from_filename(str(thumb_path))
                        thumb_blob.make_public()
                        public_thumb_url = thumb_blob.public_url
                        print(f"  [Thumbnail] Uploaded to Firebase: {public_thumb_url}")
                    except Exception as e:
                        print(f"  [Thumbnail] Firebase upload failed: {e}")
                    finally:
                        try:
                            Path(thumb_path).unlink()
                        except Exception:
                            pass
            buffer_success = post_to_buffer(public_video_url, caption, thumbnail_url=public_thumb_url)
        except Exception as e:
            print(f"  [Buffer] Exception during publish: {e}")
            
    # Clean up local temp file
    if temp_video_path.exists():
        try:
            temp_video_path.unlink()
        except Exception as e:
            print(f"  [Cleanup Warning] Failed to delete temporary video file {temp_video_path}: {e}")
            
    print(f"  [Result] {reel_name} posted. Instagram: {'SUCCESS' if ig_success else 'FAILED'}, Facebook: {'SUCCESS' if fb_success else 'FAILED'}, YouTube: {'SUCCESS' if yt_success else 'FAILED'}, Buffer: {'SUCCESS' if buffer_success else 'FAILED'}")
    return ig_success or fb_success or yt_success or buffer_success

def main():
    print(f"\n[CLOUD POSTER] Daily Reels Publisher")
    
    target_date_str = os.environ.get("POST_DATE_OVERRIDE")
    if target_date_str:
        today_date = datetime.date.fromisoformat(target_date_str)
    else:
        today_date = datetime.date.today()
        
    ds = today_date.strftime("%Y-%m-%d")
    print(f"  Target Date: {today_date.strftime('%d %B %Y')} ({ds})")

    from pipeline import storage_bucket
    bucket = storage_bucket()

    access_token = os.environ.get("META_ACCESS_TOKEN")
    ig_user_id = os.environ.get("INSTAGRAM_BUSINESS_ACCOUNT_ID")
    page_id = os.environ.get("FACEBOOK_PAGE_ID")
    
    if access_token:
        access_token = access_token.strip()
    if ig_user_id:
        ig_user_id = ig_user_id.strip()
    if page_id:
        page_id = page_id.strip()
    
    config_path = SCRIPT_DIR / "meta_config.json"
    if not (access_token and ig_user_id and page_id) and config_path.exists():
        print("  [Config] Environment secrets missing. Falling back to local meta_config.json...")
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                local_config = json.load(f)
                access_token = access_token or local_config.get("meta_access_token")
                ig_user_id = ig_user_id or local_config.get("instagram_business_account_id")
                page_id = page_id or local_config.get("facebook_page_id")
        except Exception as e:
            print(f"  [Warning] Error loading local config: {e}")

    config = {
        "meta_access_token": access_token,
        "instagram_business_account_id": ig_user_id,
        "facebook_page_id": page_id
    }
    
    if not access_token or "YOUR_" in access_token:
        print("  [Error] Meta Access Token is not configured. Cannot post to social media.")
        return

    # Define both reels
    reels = [
        {
            "name": "Panchang & Shloka",
            "video_blob": f"reels/panchang_shloka_reel_{ds}.mp4",
            "metadata_blob": f"reels/metadata_panchang_{ds}.json",
            "temp_name": f"temp_panchang_{ds}.mp4"
        },
        {
            "name": "Rashifal",
            "video_blob": f"reels/rashifal_reel_{ds}.mp4",
            "metadata_blob": f"reels/metadata_rashifal_{ds}.json",
            "temp_name": f"temp_rashifal_{ds}.mp4"
        }
    ]

    posted_count = 0
    for idx, r_info in enumerate(reels):
        if idx > 0 and posted_count > 0:
            # Add a delay between the two postings for organic reach optimization
            # Waiting uses GitHub Actions minutes, so the cloud job sets a shorter gap.
            delay_mins = int(os.environ.get("POST_GAP_MINUTES", "30"))
            print(f"\n[Organic Optimization] Sleeping for {delay_mins} minutes before posting next Reel...")
            time.sleep(delay_mins * 60)
            
        success = post_reel_by_type(
            reel_name=r_info["name"],
            video_blob_name=r_info["video_blob"],
            metadata_blob_name=r_info["metadata_blob"],
            temp_name=r_info["temp_name"],
            bucket=bucket,
            config=config
        )
        if success:
            posted_count += 1

    # 6. Delete uploaded video and metadata blobs from Firebase Storage to keep storage usage near zero
    print("\n[Cleanup] Cleaning up uploaded blobs from Firebase Storage to preserve free quota...")
    for r_info in reels:
        try:
            v_blob = bucket.blob(r_info["video_blob"])
            m_blob = bucket.blob(r_info["metadata_blob"])
            if v_blob.exists():
                v_blob.delete()
                print(f"  Deleted: {r_info['video_blob']}")
            if m_blob.exists():
                m_blob.delete()
                print(f"  Deleted: {r_info['metadata_blob']}")
        except Exception as e:
            print(f"  [Cleanup Warning] Failed to delete temporary blobs: {e}")

    print(f"\n[CLOUD POSTER] Daily publishing sequence finished. Total posted: {posted_count}")
    if posted_count == 0:
        # Fail the run so an empty day shows red in GitHub Actions instead of a silent green.
        sys.exit("[CLOUD POSTER] Nothing was posted today.")

if __name__ == "__main__":
    main()
