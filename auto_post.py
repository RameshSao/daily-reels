import json
import time
import requests
from pathlib import Path
from google.cloud import storage

SCRIPT_DIR = Path(__file__).parent.resolve()
CONFIG_PATH = SCRIPT_DIR / "meta_config.json"

def generate_seo_caption(date_str, deity, source):
    """
    Generates a highly-optimized SEO devotional and astrological caption for the post.
    """
    caption = f"""जय श्री {deity}! 🙏✨

आज के इस पावन वीडियो में सुनिए {deity} का दिव्य मंत्र/श्लोक ({source}) और उसका सरल हिंदी भावार्थ। 

इसके साथ ही जानिए आज का संपूर्ण दैनिक राशिफल (Daily Rashifal) आपकी राशि के अनुसार।

🔮 आज का मुख्य राशिफल अपडेट:
#मेष #वृषभ #मिथुन #कर्क #सिंह #कन्या #तुला #वृश्चिक #धनु #मकर #कुंभ #मीन 

📲 सनातन संस्कृति, हिंदू पंचांग और दैनिक ज्योतिषीय गणनाओं से जुड़े रहने के लिए आज ही डाउनलोड करें "Hindu Calendar" ऐप (Google Play Store & App Store)।

🚩 आपका दिन मंगलमय और कल्याणकारी हो! जय श्री राम।

#hinducalendar #dailyhoroscope #rashifal #aajkarashifal #gitaquotes #hindushloka #sanatandharma #bhaktisongs #devotionalreels #vedicscience #{deity.replace(' ', '')} #{source.replace('.', '').replace(' ', '')}
"""
    return caption

def upload_to_firebase(video_path, config):
    """
    Uploads the generated video file to Firebase Storage (Google Cloud Storage)
    and makes it public so that the Instagram Reels API can download it.
    """
    bucket_name = config.get("firebase_bucket_name")
    credentials_path = SCRIPT_DIR / config.get("credentials_json_path", "../../credentials.json")
    
    if not credentials_path.exists():
        raise FileNotFoundError(f"Firebase credentials not found at {credentials_path}")
        
    print(f"  [GCS] Authenticating using credentials from {credentials_path.name}...")
    client = storage.Client.from_service_account_json(str(credentials_path))
    bucket = client.bucket(bucket_name)
    
    blob_name = f"reels/{video_path.name}"
    blob = bucket.blob(blob_name)
    
    print(f"  [GCS] Uploading {video_path.name} to gs://{bucket_name}/{blob_name}...")
    blob.upload_from_filename(str(video_path))
    
    print("  [GCS] Making upload public for Instagram API access...")
    blob.make_public()
    
    print(f"  [GCS] Upload successful. Public URL: {blob.public_url}")
    return blob.public_url

def check_blob_exists(blob_name, config) -> bool:
    """
    Checks if a blob exists in the Firebase Storage bucket.
    """
    bucket_name = config.get("firebase_bucket_name")
    credentials_path = SCRIPT_DIR / config.get("credentials_json_path", "../../credentials.json")
    if not credentials_path.exists():
        return False
    client = storage.Client.from_service_account_json(str(credentials_path))
    bucket = client.bucket(bucket_name)
    return bucket.blob(blob_name).exists()

def upload_metadata_to_firebase(metadata_dict, destination_blob_name, config) -> str:
    """
    Uploads a dictionary as a JSON file to Firebase Storage.
    """
    bucket_name = config.get("firebase_bucket_name")
    credentials_path = SCRIPT_DIR / config.get("credentials_json_path", "../../credentials.json")
    if not credentials_path.exists():
        raise FileNotFoundError(f"Firebase credentials not found at {credentials_path}")
    client = storage.Client.from_service_account_json(str(credentials_path))
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(destination_blob_name)
    blob.upload_from_string(
        json.dumps(metadata_dict, ensure_ascii=False, indent=2),
        content_type="application/json"
    )
    print(f"  [GCS] Uploaded metadata to gs://{bucket_name}/{destination_blob_name}")
    return blob.public_url

def post_to_instagram(video_url, caption, config):
    """
    Publishes the Reel video to Instagram Business account.
    """
    access_token = config.get("meta_access_token")
    ig_user_id = config.get("instagram_business_account_id")
    
    if not access_token or not ig_user_id or "YOUR_" in access_token or "YOUR_" in ig_user_id:
        print("  [Instagram] Skipping: Meta Access Token or Instagram User ID not configured.")
        return False
        
    print("  [Instagram] Creating Reels container...")
    url = f"https://graph.facebook.com/v19.0/{ig_user_id}/media"
    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "access_token": access_token
    }
    
    r = requests.post(url, data=payload)
    res = r.json()
    if "id" not in res:
        print(f"  [Instagram] Error creating container: {res}")
        return False
        
    container_id = res["id"]
    print(f"  [Instagram] Container created (ID: {container_id}). Waiting for processing...")
    
    # Poll container status until FINISHED
    status_url = f"https://graph.facebook.com/v19.0/{container_id}"
    params = {
        "fields": "status_code",
        "access_token": access_token
    }
    
    for attempt in range(20):
        time.sleep(10)
        status_res = requests.get(status_url, params=params).json()
        status = status_res.get("status_code", "UNKNOWN")
        print(f"    [Instagram] Processing status (Attempt {attempt+1}): {status}")
        
        if status == "FINISHED":
            break
        elif status in ("ERROR", "EXPIRED"):
            print(f"    [Instagram] Processing failed: {status_res}")
            return False
    else:
        print("    [Instagram] Timeout waiting for video processing.")
        return False
        
    # Publish container
    print("  [Instagram] Publishing Reel live...")
    publish_url = f"https://graph.facebook.com/v19.0/{ig_user_id}/media_publish"
    publish_payload = {
        "creation_id": container_id,
        "access_token": access_token
    }
    pr = requests.post(publish_url, data=publish_payload)
    pres = pr.json()
    
    if "id" in pres:
        print(f"  [Instagram] Reel Published successfully! ID: {pres['id']}")
        return True
    else:
        print(f"  [Instagram] Publish failed: {pres}")
        return False

def post_to_facebook(video_path, caption, config):
    """
    Publishes the Reel video to the Facebook Page.
    """
    access_token = config.get("meta_access_token")
    page_id = config.get("facebook_page_id")
    
    if not access_token or not page_id or "YOUR_" in access_token or "YOUR_" in page_id:
        print("  [Facebook] Skipping: Meta Access Token or Facebook Page ID not configured.")
        return False
        
    # Fetch Page Access Token using the System User Access Token
    try:
        page_token_url = f"https://graph.facebook.com/v19.0/{page_id}"
        pt_params = {
            "fields": "access_token",
            "access_token": access_token
        }
        pt_res = requests.get(page_token_url, params=pt_params).json()
        if "access_token" in pt_res:
            print("  [Facebook] Successfully exchanged System User Token for Page Access Token.")
            access_token = pt_res["access_token"]
        else:
            print(f"  [Facebook Warning] Could not get Page Access Token: {pt_res}. Attempting with original token.")
    except Exception as e:
        print(f"  [Facebook Warning] Error fetching Page Access Token: {e}")
        
    print("  [Facebook] Initializing Reel upload session...")
    url = f"https://graph.facebook.com/v19.0/{page_id}/video_reels"
    params = {
        "upload_phase": "start",
        "access_token": access_token
    }
    r = requests.post(url, params=params)
    res = r.json()
    
    if "video_id" not in res or "upload_url" not in res:
        print(f"  [Facebook] Error starting session: {res}")
        return False
        
    video_id = res["video_id"]
    upload_url = res["upload_url"]
    print(f"  [Facebook] Upload session initialized (Video ID: {video_id}). Uploading bytes...")
    
    # Upload binary file via POST/PUT request
    with open(video_path, "rb") as f:
        headers = {
            "Authorization": f"OAuth {access_token}",
            "offset": "0",
            "file_size": str(video_path.stat().st_size)
        }
        ur = requests.post(upload_url, data=f, headers=headers)
        ures = ur.json()
        
    if not ures.get("success", False):
        print(f"  [Facebook] Video upload failed: {ures}")
        return False
        
    print("  [Facebook] Upload complete. Finalizing and publishing Reel...")
    publish_params = {
        "upload_phase": "finish",
        "video_state": "PUBLISHED",
        "video_id": video_id,
        "description": caption,
        "access_token": access_token
    }
    pr = requests.post(url, params=publish_params)
    pres = pr.json()
    
    if pres.get("success", False):
        print("  [Facebook] Reel published successfully to Page!")
        return True
    else:
        print(f"  [Facebook] Publish failed: {pres}")
        return False

def auto_post_main(video_path, date_str, deity, source):
    """
    Main entry point for uploading and posting the video.
    """
    video_path = Path(video_path)
    if not video_path.exists():
        print(f"[AUTO POST] Error: Video file {video_path} does not exist.")
        return False
        
    if not CONFIG_PATH.exists():
        print(f"\n[AUTO POST] Configuration file not found at {CONFIG_PATH}.")
        print("  Please fill in your API tokens and credentials in meta_config.json to enable auto-posting.")
        return False
        
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    print(f"\n[AUTO POST] Starting Automated Publishing Sequence...")
    print(f"  Video   : {video_path.name}")
    print(f"  Date    : {date_str}")
    print(f"  Deity   : {deity}")
    print(f"  Source  : {source}")
    
    caption = generate_seo_caption(date_str, deity, source)
    
    # Save the caption to a file next to the video
    caption_txt_path = video_path.parent / f"caption_{video_path.stem}.txt"
    caption_txt_path.write_text(caption, encoding="utf-8")
    print(f"  [INFO] Saved SEO caption locally to {caption_txt_path.name}")
    
    try:
        # Upload to GCS/Firebase (required for Instagram)
        public_url = upload_to_firebase(video_path, config)
        
        # Publish to Instagram Reels
        post_to_instagram(public_url, caption, config)
        
        # Publish to Facebook Reels
        post_to_facebook(video_path, caption, config)
        
        print("\n[AUTO POST] Publishing sequence complete!")
        return True
        
    except Exception as e:
        print(f"\n[AUTO POST] Exception occurred: {e}")
        return False
