# File: pipelines/load/gold_builder.py
# Layer: Gold

import pandas as pd
from pathlib import Path

# =========================
# PATHS
# =========================
SILVER_DIR = Path("data/silver")
GOLD_FACT_DIR = Path("data/gold/fact")
GOLD_DIM_DIR = Path("data/gold/dim")

GOLD_FACT_DIR.mkdir(parents=True, exist_ok=True)
GOLD_DIM_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# LOAD SILVER
# =========================
channels = pd.read_parquet(SILVER_DIR / "channels/channels.parquet")
videos = pd.read_parquet(SILVER_DIR / "videos/videos.parquet")
stats = pd.read_parquet(SILVER_DIR / "stats/video_stats.parquet")

# =========================
# DIMENSIONS
# =========================
def build_dim_channel():
    df = channels.copy().reset_index(drop=True)
    df["channel_sk"] = df.index + 1
    return df[[
        "channel_sk",
        "channel_id",
        "title",
        "subscriber_count",
        "video_count",
        "view_count",
        "published_at"
    ]]

def build_dim_video(dim_channel):
    df = videos.merge(
        dim_channel[["channel_sk", "channel_id"]],
        on="channel_id",
        how="left"
    ).reset_index(drop=True)

    df["video_sk"] = df.index + 1
    return df[[
        "video_sk",
        "video_id",
        "channel_sk",
        "title",
        "category_id",
        "duration",
        "published_at"
    ]]

def build_dim_time():
    dates = pd.to_datetime(videos["published_at"], errors="coerce").dropna().dt.date.unique()
    df = pd.DataFrame({"date": dates})
    df["time_sk"] = df.index + 1
    df["year"] = pd.to_datetime(df["date"]).dt.year
    df["month"] = pd.to_datetime(df["date"]).dt.month
    df["day"] = pd.to_datetime(df["date"]).dt.day
    df["week"] = pd.to_datetime(df["date"]).dt.isocalendar().week.astype(int)
    return df

def build_dim_category():
    df = videos[["category_id"]].drop_duplicates().reset_index(drop=True)
    df["category_sk"] = df.index + 1
    return df[[
        "category_sk",
        "category_id"
    ]]

# =========================
# FACT
# =========================
def build_fact_video_daily_metrics(dim_video, dim_time):
    df = stats.merge(
        dim_video[["video_sk", "video_id"]],
        on="video_id",
        how="left"
    )

    df = df.merge(
        videos[["video_id", "published_at"]],
        on="video_id",
        how="left"
    )

    df["date"] = pd.to_datetime(df["published_at"], errors="coerce").dt.date

    df = df.merge(
        dim_time[["time_sk", "date"]],
        on="date",
        how="left"
    )

    return df[[
        "video_sk",
        "time_sk",
        "view_count",
        "like_count",
        "comment_count"
    ]]

# =========================
# BUILD
# =========================
dim_channel = build_dim_channel()
dim_video = build_dim_video(dim_channel)
dim_time = build_dim_time()
dim_category = build_dim_category()
fact_video = build_fact_video_daily_metrics(dim_video, dim_time)

# =========================
# EXPORT PARQUET (POWER BI)
# =========================
dim_channel.to_parquet(GOLD_DIM_DIR / "dim_channel.parquet", index=False)
dim_video.to_parquet(GOLD_DIM_DIR / "dim_video.parquet", index=False)
dim_time.to_parquet(GOLD_DIM_DIR / "dim_time.parquet", index=False)
dim_category.to_parquet(GOLD_DIM_DIR / "dim_category.parquet", index=False)

fact_video.to_parquet(
    GOLD_FACT_DIR / "fact_video_daily_metrics.parquet",
    index=False
)
