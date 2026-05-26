# File: src/transform/silver_processing.py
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
        extraction_date = pd.to_datetime(p["extraction_ts"]).date()
        for ch in p["channel"]["items"]:
            stats = ch.get("statistics", {})
            records.append({
                "channel_id":       ch["id"],
                "extraction_date":  extraction_date,
                "title":            ch["snippet"].get("title"),
                "description":      ch["snippet"].get("description"),
                "published_at":     ch["snippet"].get("publishedAt"),
                "subscriber_count": stats.get("subscriberCount"),
                "video_count":      stats.get("videoCount"),
                "view_count":       stats.get("viewCount"),
            })

    path = SILVER_CHANNELS_DIR / "channels.parquet"

    if not records:
        df = pd.DataFrame(columns=["channel_id", "extraction_date", "title",
                                   "description", "published_at",
                                   "subscriber_count", "video_count", "view_count"])
        df["published_at"]   = pd.to_datetime(df["published_at"])
        df["extraction_date"] = pd.to_datetime(df["extraction_date"])
        df.to_parquet(path, index=False)
        return

    df = pd.DataFrame(records).drop_duplicates(subset=["channel_id", "extraction_date"])
    df["published_at"]   = pd.to_datetime(df["published_at"], errors="coerce")
    df["extraction_date"] = pd.to_datetime(df["extraction_date"])

    for col in ["subscriber_count", "video_count", "view_count"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Prioridade 2 — append incremental: acumula snapshots históricos
    if path.exists():
        existing = pd.read_parquet(path)
        df = pd.concat([existing, df]).drop_duplicates(
            subset=["channel_id", "extraction_date"], keep="last"
        ).reset_index(drop=True)

    df.to_parquet(path, index=False)


def process_videos(payloads):
    records = []

    for p in payloads:
        extraction_date = pd.to_datetime(p["extraction_ts"]).date()
        for batch in p["videos"]:
            for v in batch["items"]:
                records.append({
                    "video_id":       v["id"],
                    "channel_id":     v["snippet"].get("channelId"),
                    "extraction_date": extraction_date,
                    "title":          v["snippet"].get("title"),
                    "description":    v["snippet"].get("description"),
                    "category_id":    v["snippet"].get("categoryId"),
                    "published_at":   v["snippet"].get("publishedAt"),
                    "duration":       v.get("contentDetails", {}).get("duration"),
                })

    path = SILVER_VIDEOS_DIR / "videos.parquet"

    if not records:
        df = pd.DataFrame(columns=["video_id", "channel_id", "extraction_date",
                                   "title", "description", "category_id",
                                   "published_at", "duration"])
        df["published_at"]   = pd.to_datetime(df["published_at"])
        df["extraction_date"] = pd.to_datetime(df["extraction_date"])
        df.to_parquet(path, index=False)
        return

    df = pd.DataFrame(records).drop_duplicates(subset=["video_id", "extraction_date"])
    df["published_at"]   = pd.to_datetime(df["published_at"], errors="coerce")
    df["extraction_date"] = pd.to_datetime(df["extraction_date"])

    if path.exists():
        existing = pd.read_parquet(path)
        df = pd.concat([existing, df]).drop_duplicates(
            subset=["video_id", "extraction_date"], keep="last"
        ).reset_index(drop=True)

    df.to_parquet(path, index=False)


def process_stats(payloads):
    records = []

    for p in payloads:
        extraction_date = pd.to_datetime(p["extraction_ts"]).date()
        for batch in p["videos"]:
            for v in batch["items"]:
                stats = v.get("statistics", {})
                records.append({
                    "video_id":       v["id"],
                    "extraction_date": extraction_date,
                    "view_count":     stats.get("viewCount"),
                    "like_count":     stats.get("likeCount"),
                    "comment_count":  stats.get("commentCount"),
                })

    path = SILVER_STATS_DIR / "video_stats.parquet"

    if not records:
        df = pd.DataFrame(columns=["video_id", "extraction_date",
                                   "view_count", "like_count", "comment_count"])
        for col in ["view_count", "like_count", "comment_count"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["extraction_date"] = pd.to_datetime(df["extraction_date"])
        df.to_parquet(path, index=False)
        return

    df = pd.DataFrame(records).drop_duplicates(subset=["video_id", "extraction_date"])

    for col in ["view_count", "like_count", "comment_count"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["extraction_date"] = pd.to_datetime(df["extraction_date"])

    if path.exists():
        existing = pd.read_parquet(path)
        df = pd.concat([existing, df]).drop_duplicates(
            subset=["video_id", "extraction_date"], keep="last"
        ).reset_index(drop=True)

    df.to_parquet(path, index=False)


# =========================
# ENTRYPOINT
# =========================
if __name__ == "__main__":
    payloads = list(load_raw_files())
    process_channels(payloads)
    process_videos(payloads)
    process_stats(payloads)
