import os
import json
import subprocess
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "meta_config.json"

def get_youtube_service():
    """Load credentials and build YouTube service."""
    config = {}
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
        except Exception as e:
            print(f"[YouTube Warning] Could not load config file: {e}")
        
    client_id = os.environ.get("YOUTUBE_CLIENT_ID") or config.get("youtube_client_id")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET") or config.get("youtube_client_secret")
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN") or config.get("youtube_refresh_token")
    
    if not (client_id and client_secret and refresh_token):
        raise ValueError("YouTube credentials missing in environment or meta_config.json")
        
    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret
    )
    
    # Force a token refresh to verify credentials work
    try:
        credentials.refresh(Request())
    except Exception as e:
        raise RuntimeError(f"Failed to refresh YouTube access token: {e}")
        
    return build("youtube", "v3", credentials=credentials)

def extract_thumbnail(video_path, at_seconds=0.5):
    """Extract a frame from the video at the given time as a JPEG thumbnail.
    
    The first segment is now a static title card with NO fade-in, so we extract
    at 0.5s to get the fully-rendered title card as a crisp thumbnail.
    Returns the path to the extracted JPEG, or None on failure.
    """
    try:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        import shutil
        ff = shutil.which("ffmpeg")
        if not ff:
            print("[Thumbnail] ffmpeg not found. Skipping thumbnail extraction.")
            return None

    thumb_path = Path(str(video_path)).with_suffix(".thumb.jpg")
    cmd = [
        ff, "-y",
        "-ss", str(at_seconds),
        "-i", str(video_path),
        "-frames:v", "1",
        "-q:v", "2",          # High quality JPEG (1=best, 31=worst)
        "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        str(thumb_path)
    ]
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if thumb_path.exists() and thumb_path.stat().st_size > 0:
        print(f"[Thumbnail] Extracted thumbnail at t={at_seconds}s → {thumb_path.name}")
        return thumb_path
    else:
        print(f"[Thumbnail] Extraction failed: {result.stderr.decode('utf-8', errors='replace')[:200]}")
        return None

def set_youtube_thumbnail(youtube, video_id, thumbnail_path):
    """Upload a custom thumbnail image for the given YouTube video."""
    if not thumbnail_path or not Path(thumbnail_path).exists():
        print("[YouTube Thumbnail] No thumbnail to set.")
        return False
    try:
        print(f"[YouTube Thumbnail] Uploading custom thumbnail for video {video_id}...")
        media = MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=media
        ).execute()
        print("[YouTube Thumbnail] Custom thumbnail set successfully!")
        return True
    except Exception as e:
        print(f"[YouTube Thumbnail] Failed to set thumbnail: {e}")
        return False

def upload_short(video_path, title, description, tags=None, thumbnail_path=None):
    """Uploads a video to YouTube as a Short and sets a custom thumbnail.
    
    Returns the video ID on success, or None on failure.
    Automatically extracts a thumbnail at t=1.5s if thumbnail_path is not provided.
    """
    print(f"\n[YouTube Upload] Starting upload of: {video_path}")
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")
        
    youtube = get_youtube_service()
    
    # Ensure title is within 100 chars
    if len(title) > 100:
        title = title[:97] + "..."
        
    # Standard categoryId '22' is People & Blogs.
    # Shorts are simply videos under 60 seconds. We include #Shorts in description/title.
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags or [],
            "categoryId": "22"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    
    media = MediaFileUpload(
        video_path,
        mimetype="video/mp4",
        chunksize=1024 * 1024, # 1MB chunks
        resumable=True
    )
    
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )
    
    print("[YouTube Upload] Initializing upload request...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[YouTube Upload] Uploading: {int(status.progress() * 100)}% complete...")
            
    video_id = response.get("id")
    print(f"[YouTube Upload] SUCCESS! Video ID: {video_id}")
    print(f"[YouTube Upload] URL: https://youtube.com/shorts/{video_id}")
    
    # Extract and set thumbnail if not provided
    thumb = thumbnail_path
    if not thumb:
        thumb = extract_thumbnail(video_path)
    
    if thumb:
        set_youtube_thumbnail(youtube, video_id, thumb)
        # Clean up auto-extracted thumbnail
        if not thumbnail_path and Path(thumb).exists():
            try:
                Path(thumb).unlink()
            except Exception:
                pass
    
    return video_id

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 4:
        print("Usage: python youtube_post.py <video_path> <title> <description> [tags_comma_separated]")
        sys.exit(1)
        
    video = sys.argv[1]
    tit = sys.argv[2]
    desc = sys.argv[3]
    tg = sys.argv[4].split(",") if len(sys.argv) > 4 else None
    
    try:
        upload_short(video, tit, desc, tg)
    except Exception as exc:
        print(f"[Error] YouTube upload failed: {exc}")
        sys.exit(2)
