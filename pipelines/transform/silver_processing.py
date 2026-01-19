# File: pipelines/transform/silver_processing.py
# Layer: Silver

import json
import pandas as pd
from pathlib import Path

# =========================
# PATHS
# =========================
BRONZE_DIR = Path("data/bronze/youtube_api_raw")
SILVER_CHANNELS_DIR = Path("data/silver/channels")
SILVER_VIDEOS_DIR = Path("data/silver/videos")
SILVER_STATS_DIR = Path("data/silver/stats")

for d in [SILVER_CHANNELS_DIR, SILVER_VIDEOS_DIR, SILVER_STATS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# =========================
# LOAD BRONZE
# =========================
def load_raw_files():
    files = list(BRONZE_DIR.glob("*.json"))
    for file in files:
        with open(file, "r", encoding="utf-8") as f:
            yield json.load(f)

# =========================
# TRANSFORMS
# =========================
def process_channels(payloads):
    records = []

    for p in payloads:
        for ch in p["channel"]["items"]:
            records.append({
                "channel_id": ch["id"],
                "title": ch["snippet"].get("title"),
                "description": ch["snippet"].get("description"),
                "published_at": ch["snippet"].get("publishedAt"),
                "subscriber_count": ch["statistics"].get("subscriberCount"),
                "video_count": ch["statistics"].get("videoCount"),
                "view_count": ch["statistics"].get("viewCount"),
            })

    df = pd.DataFrame(records).drop_duplicates(subset=["channel_id"])
    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce")

    df.to_parquet(SILVER_CHANNELS_DIR / "channels.parquet", index=False)

def process_videos(payloads):
    records = []

    for p in payloads:
        for batch in p["videos"]:
            for v in batch["items"]:
                records.append({
                    "video_id": v["id"],
                    "channel_id": v["snippet"].get("channelId"),
                    "title": v["snippet"].get("title"),
                    "description": v["snippet"].get("description"),
                    "category_id": v["snippet"].get("categoryId"),
                    "published_at": v["snippet"].get("publishedAt"),
                    "duration": v["contentDetails"].get("duration"),
                })

    df = pd.DataFrame(records).drop_duplicates(subset=["video_id"])
    df["published_at"] = pd.to_datetime(df["published_at"], errors="coerce")

    df.to_parquet(SILVER_VIDEOS_DIR / "videos.parquet", index=False)

def process_stats(payloads):
    records = []

    for p in payloads:
        for batch in p["videos"]:
            for v in batch["items"]:
                stats = v.get("statistics", {})
                records.append({
                    "video_id": v["id"],
                    "view_count": stats.get("viewCount"),
                    "like_count": stats.get("likeCount"),
                    "comment_count": stats.get("commentCount"),
                })

    df = pd.DataFrame(records).drop_duplicates(subset=["video_id"])

    for col in ["view_count", "like_count", "comment_count"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df.to_parquet(SILVER_STATS_DIR / "video_stats.parquet", index=False)

# =========================
# ENTRYPOINT
# =========================
if __name__ == "__main__":
    payloads = list(load_raw_files())
    process_channels(payloads)
    process_videos(payloads)
    process_stats(payloads)
