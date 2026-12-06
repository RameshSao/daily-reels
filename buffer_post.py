import os
import json
import requests
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "meta_config.json"

def get_buffer_config():
    """Load Buffer config from meta_config.json."""
    config = {}
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                config = json.load(f)
        except Exception as e:
            print(f"[Buffer Warning] Could not load config file: {e}")
        
    token = os.environ.get("BUFFER_ACCESS_TOKEN") or config.get("buffer_access_token")
    twitter_id = os.environ.get("BUFFER_TWITTER_CHANNEL_ID") or config.get("buffer_twitter_channel_id")
    linkedin_id = os.environ.get("BUFFER_LINKEDIN_CHANNEL_ID") or config.get("buffer_linkedin_channel_id")
    
    if not token:
        raise ValueError("Buffer access token missing in environment or meta_config.json")
        
    return token, twitter_id, linkedin_id

def post_to_channel(token, channel_id, text, video_url, channel_name, thumbnail_url=None):
    """Sends a GraphQL mutation to Buffer to create a post for a specific channel."""
    print(f"\n[Buffer Publish] Posting to {channel_name} (ID: {channel_id})...")
    
    mutation = """
    mutation CreateVideoPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            dueAt
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """
    
    # Build the video asset object
    video_asset = {"url": video_url}

    variables = {
        "input": {
            "text": text,
            "channelId": channel_id,
            "schedulingType": "automatic",
            "mode": "shareNow",
            "assets": [
                {
                    "video": video_asset
                }
            ]
        }
    }
    
    try:
        response = requests.post(
            "https://api.buffer.com",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            json={
                "query": mutation,
                "variables": variables
            },
            timeout=30
        )
    except Exception as e:
        print(f"[Buffer Error] Request failed for {channel_name}: {e}")
        return False
        
    if response.status_code != 200:
        print(f"[Buffer Error] HTTP {response.status_code}: {response.text}")
        return False
        
    res_data = response.json()
    if "errors" in res_data:
        print(f"[Buffer Error] GraphQL errors: {res_data['errors']}")
        return False
        
    create_post_result = res_data.get("data", {}).get("createPost", {})
    if "message" in create_post_result:
        # This is a MutationError returned by the Buffer schema
        print(f"[Buffer Error] Mutation failed: {create_post_result['message']}")
        return False
        
    post_info = create_post_result.get("post", {})
    post_id = post_info.get("id")
    due_at = post_info.get("dueAt")
    print(f"[Buffer Success] Post created successfully! ID: {post_id}, Scheduled/Due: {due_at}")
    return True

def post_to_buffer(video_url, caption, thumbnail_url=None):
    """Posts the video_url to all configured Buffer channels.
    
    Args:
        video_url: Public URL of the video in Firebase Storage.
        caption: Post text/caption with hashtags.
        thumbnail_url: Optional public URL for a custom video thumbnail image.
    """
    try:
        token, twitter_id, linkedin_id = get_buffer_config()
    except Exception as e:
        print(f"[Buffer Config Error] {e}")
        return False
        
    success = False
    
    # Post to X (Twitter) if configured
    if twitter_id and "YOUR_" not in twitter_id:
        tw_success = post_to_channel(token, twitter_id, caption, video_url, "Twitter", thumbnail_url=thumbnail_url)
        success = success or tw_success
    else:
        print("[Buffer] Twitter is skipped (Channel ID not configured).")
        
    # Post to LinkedIn if configured
    if linkedin_id and "YOUR_" not in linkedin_id:
        li_success = post_to_channel(token, linkedin_id, caption, video_url, "LinkedIn", thumbnail_url=thumbnail_url)
        success = success or li_success
    else:
        print("[Buffer] LinkedIn is skipped (Channel ID not configured).")
        
    return success

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python buffer_post.py <public_video_url> <caption>")
        sys.exit(1)
        
    url = sys.argv[1]
    cap = sys.argv[2]
    
    post_to_buffer(url, cap)
