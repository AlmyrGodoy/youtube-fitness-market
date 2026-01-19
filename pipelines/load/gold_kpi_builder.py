# File: pipelines/load/gold_kpi_builder.py
# Layer: Gold

import pandas as pd
import numpy as np
from pathlib import Path

# =========================
# PATHS
# =========================
GOLD_FACT_DIR = Path("data/gold/fact")
GOLD_DIM_DIR = Path("data/gold/dim")

GOLD_FACT_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# LOAD DATA
# =========================
fact_video = pd.read_parquet(GOLD_FACT_DIR / "fact_video_daily_metrics.parquet")
dim_video = pd.read_parquet(GOLD_DIM_DIR / "dim_video.parquet")
dim_channel = pd.read_parquet(GOLD_DIM_DIR / "dim_channel.parquet")
dim_time = pd.read_parquet(GOLD_DIM_DIR / "dim_time.parquet")

# =========================
# HELPERS
# =========================
def safe_divide(numerator, denominator):
    return np.where(denominator == 0, 0, numerator / denominator)

# =========================
# VIDEO KPIs (DAILY)
# =========================
def build_video_kpis_daily():
    df = fact_video.merge(
        dim_video[["video_sk", "channel_sk", "published_at"]],
        on="video_sk",
        how="left"
    ).merge(
        dim_time[["time_sk", "date"]],
        on="time_sk",
        how="left"
    )

    date = pd.to_datetime(df["date"])
    published_at = pd.to_datetime(df["published_at"]).dt.tz_localize(None)

    df["days_since_publish"] = (
        date - published_at
    ).dt.days.clip(lower=1)
    
    df["engagement_rate"] = safe_divide(
        df["like_count"] + df["comment_count"],
        df["view_count"]
    )
    df["like_rate"] = safe_divide(df["like_count"], df["view_count"])
    df["comment_rate"] = safe_divide(df["comment_count"], df["view_count"])
    df["views_per_day_since_publish"] = safe_divide(
        df["view_count"],
        df["days_since_publish"]
    )

    return df[[
        "video_sk",
        "channel_sk",
        "time_sk",
        "view_count",
        "like_count",
        "comment_count",
        "engagement_rate",
        "like_rate",
        "comment_rate",
        "views_per_day_since_publish"
    ]]

# =========================
# CHANNEL KPIs (DAILY)
# =========================
def build_channel_kpis_daily(video_kpis):
    df = video_kpis.groupby(
        ["channel_sk", "time_sk"],
        as_index=False
    ).agg(
        total_views_daily=("view_count", "sum"),
        total_likes_daily=("like_count", "sum"),
        total_comments_daily=("comment_count", "sum")
    )

    df = df.merge(
        dim_channel[["channel_sk", "subscriber_count"]],
        on="channel_sk",
        how="left"
    ).merge(
        dim_time[["time_sk", "date"]],
        on="time_sk",
        how="left"
    )

    df = df.sort_values(["channel_sk", "date"])

    df["subscriber_count"] = pd.to_numeric(
        df["subscriber_count"],
        errors="coerce"
    ).fillna(0)
    
    
    df["subscriber_growth"] = (
        df.groupby("channel_sk")["subscriber_count"].diff()
    )
    df["subscriber_growth_rate"] = safe_divide(
        df["subscriber_growth"],
        df.groupby("channel_sk")["subscriber_count"].shift(1)
    )

    df["views_growth"] = (
        df.groupby("channel_sk")["total_views_daily"].diff()
    )
    df["views_growth_rate"] = safe_divide(
        df["views_growth"],
        df.groupby("channel_sk")["total_views_daily"].shift(1)
    )

    return df[[
        "channel_sk",
        "time_sk",
        "total_views_daily",
        "total_likes_daily",
        "total_comments_daily",
        "subscriber_count",
        "subscriber_growth",
        "subscriber_growth_rate",
        "views_growth",
        "views_growth_rate"
    ]]

# =========================
# MARKET KPIs (DAILY)
# =========================
def build_market_kpis_daily(channel_kpis, video_kpis):
    market = channel_kpis.groupby(
        "time_sk",
        as_index=False
    ).agg(
        total_views_market=("total_views_daily", "sum"),
        total_subscribers_market=("subscriber_count", "sum")
    )

    market = market.merge(
        dim_time[["time_sk", "date"]],
        on="time_sk",
        how="left"
    )

    channel_views = channel_kpis.merge(
        market[["time_sk", "total_views_market", "total_subscribers_market"]],
        on="time_sk",
        how="left"
    )

    channel_views["market_share_views"] = safe_divide(
        channel_views["total_views_daily"],
        channel_views["total_views_market"]
    )
    channel_views["market_share_subscribers"] = safe_divide(
        channel_views["subscriber_count"],
        channel_views["total_subscribers_market"]
    )

    avg_engagement = video_kpis.groupby(
        "time_sk",
        as_index=False
    )["engagement_rate"].mean().rename(
        columns={"engagement_rate": "avg_engagement_market"}
    )

    market = market.merge(avg_engagement, on="time_sk", how="left")

    return market[[
        "time_sk",
        "total_views_market",
        "total_subscribers_market",
        "avg_engagement_market"
    ]]

# =========================
# BUILD & SAVE
# =========================
video_kpis_daily = build_video_kpis_daily()
channel_kpis_daily = build_channel_kpis_daily(video_kpis_daily)
market_kpis_daily = build_market_kpis_daily(channel_kpis_daily, video_kpis_daily)

video_kpis_daily.to_parquet(
    GOLD_FACT_DIR / "fact_video_kpis_daily.parquet",
    index=False
)
channel_kpis_daily.to_parquet(
    GOLD_FACT_DIR / "fact_channel_kpis_daily.parquet",
    index=False
)
market_kpis_daily.to_parquet(
    GOLD_FACT_DIR / "fact_market_kpis_daily.parquet",
    index=False
)
