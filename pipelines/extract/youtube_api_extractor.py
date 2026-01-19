# File: pipelines/extract/youtube_api_extractor.py
# Layer: Bronze

import os
import json
import time
import requests
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# =========================
# ENV & CONFIG
# =========================
load_dotenv("config/api_keys.env")

API_KEY = os.getenv("YOUTUBE_API_KEY")
if not API_KEY:
    raise RuntimeError("YOUTUBE_API_KEY not found in environment")
BASE_URL = "https://www.googleapis.com/youtube/v3"

RAW_DIR = Path("data/bronze/youtube_api_raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# API HELPERS
# =========================
def youtube_get(endpoint: str, params: dict) -> dict:
    params["key"] = API_KEY
    r = requests.get(f"{BASE_URL}/{endpoint}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()

# =========================
# EXTRACTIONS
# =========================
def extract_channel(channel_id: str) -> dict:
    return youtube_get(
        "channels",
        {
            "part": "snippet,contentDetails,statistics,topicDetails",
            "id": channel_id,
        },
    )

def extract_playlist_videos(playlist_id: str) -> list:
    items = []
    params = {
        "part": "snippet,contentDetails",
        "playlistId": playlist_id,
        "maxResults": 50,
    }

    while True:
        data = youtube_get("playlistItems", params)
        items.extend(data.get("items", []))

        if "nextPageToken" not in data:
            break

        params["pageToken"] = data["nextPageToken"]
        time.sleep(0.1)

    return items

def extract_video_details(video_ids: list) -> dict:
    return youtube_get(
        "videos",
        {
            "part": "snippet,statistics,contentDetails,topicDetails",
            "id": ",".join(video_ids),
            "maxResults": 50,
        },
    )

# =========================
# PIPELINE
# =========================
def run(channel_id: str):
    extraction_ts = datetime.utcnow().isoformat()

    channel_data = extract_channel(channel_id)
    
    if not channel_data.get("items"):
        print(f"⚠️ Channel not found or inaccessible: {channel_id}")
        return
    
    uploads_playlist = channel_data["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

    playlist_items = extract_playlist_videos(uploads_playlist)
    video_ids = [item["contentDetails"]["videoId"] for item in playlist_items]

    video_chunks = [video_ids[i:i + 50] for i in range(0, len(video_ids), 50)]
    videos_data = [extract_video_details(chunk) for chunk in video_chunks]

    raw_payload = {
        "extraction_ts": extraction_ts,
        "channel": channel_data,
        "playlist_items": playlist_items,
        "videos": videos_data,
    }

    filename = f"youtube_raw_{channel_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    with open(RAW_DIR / filename, "w", encoding="utf-8") as f:
        json.dump(raw_payload, f, ensure_ascii=False, indent=2)

# =========================
# ENTRYPOINT
# =========================

if __name__ == "__main__":
    CHANNEL_IDS = os.getenv("YOUTUBE_CHANNEL_IDS")

    if not CHANNEL_IDS:
        raise RuntimeError("YOUTUBE_CHANNEL_IDS not found in .env")

    for channel_id in CHANNEL_IDS.split(","):
        run(channel_id.strip())
