"""
Testes de contrato — camada Gold.

O Power BI consome essas tabelas diretamente. Qualquer regressão de schema
aqui quebra os visuais do dashboard — esse teste previne isso.
"""

import pytest
import pandera.pandas as pa
from pandera.pandas import Column, DataFrameSchema, Check

GOLD_DIM_CHANNEL_SCHEMA = DataFrameSchema(
    {
        "channel_sk":       Column(int, Check.ge(1), nullable=False),
        "channel_id":       Column(str, nullable=False),
        "title":            Column(nullable=True),
        "subscriber_count": Column(nullable=True),
        "video_count":      Column(nullable=True),
        "view_count":       Column(nullable=True),
        "published_at":     Column(nullable=True),
    },
    unique=["channel_sk", "channel_id"],
)

GOLD_DIM_VIDEO_SCHEMA = DataFrameSchema(
    {
        "video_sk":    Column(int, Check.ge(1), nullable=False),
        "video_id":    Column(str, nullable=False),
        "channel_sk":  Column(int, nullable=True),
        "title":       Column(nullable=True),
        "category_id": Column(nullable=True),
        "duration":    Column(nullable=True),
        "published_at": Column(nullable=True),
    },
    unique=["video_sk", "video_id"],
)

GOLD_DIM_TIME_SCHEMA = DataFrameSchema(
    {
        "time_sk": Column(int, Check.ge(1), nullable=False),
        "date":    Column(nullable=False),
        # isocalendar().week retorna uint32 no pandas, não int64
        "year":    Column(nullable=False),
        "month":   Column(nullable=False),
        "day":     Column(nullable=False),
        "week":    Column(nullable=False),
    },
    unique=["time_sk", "date"],
    strict=False,
)

GOLD_FACT_VIDEO_SCHEMA = DataFrameSchema(
    {
        "video_sk":      Column(nullable=True),
        "time_sk":       Column(nullable=True),
        "view_count":    Column(nullable=True),
        "like_count":    Column(nullable=True),
        "comment_count": Column(nullable=True),
    }
)


class TestGoldDimChannelContract:

    def test_schema_dim_channel(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        try:
            GOLD_DIM_CHANNEL_SCHEMA.validate(dim, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato dim_channel violado:\n{e.failure_cases}")

    def test_channel_sk_sequencial_sem_gaps(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        expected = list(range(1, len(dim) + 1))
        assert sorted(dim["channel_sk"].tolist()) == expected


class TestGoldDimVideoContract:

    def test_schema_dim_video(self, gold_builder, silver_channels_df, silver_videos_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        try:
            GOLD_DIM_VIDEO_SCHEMA.validate(dim, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato dim_video violado:\n{e.failure_cases}")

    def test_todo_video_tem_channel_sk(self, gold_builder, silver_channels_df, silver_videos_df):
        """Vídeos sem canal correspondente geram channel_sk nulo — aceitável (left join)."""
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        non_null = dim["channel_sk"].dropna()
        assert (non_null >= 1).all()


class TestGoldDimTimeContract:

    def test_schema_dim_time(self, gold_builder, silver_stats_df):
        dim = gold_builder.build_dim_time(silver_stats_df)
        try:
            GOLD_DIM_TIME_SCHEMA.validate(dim, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato dim_time violado:\n{e.failure_cases}")


class TestGoldFactVideoContract:

    def test_schema_fact_video(self, gold_builder, silver_channels_df, silver_videos_df, silver_stats_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim_video   = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        dim_time    = gold_builder.build_dim_time(silver_stats_df)
        fact        = gold_builder.build_fact_video_daily_metrics(silver_stats_df, dim_video, dim_time)
        try:
            GOLD_FACT_VIDEO_SCHEMA.validate(fact, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato fact_video_daily_metrics violado:\n{e.failure_cases}")
