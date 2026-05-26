"""
Testes unitários das funções de construção de dimensões Gold.

As funções build_* agora recebem DataFrames como parâmetro — nenhum mock necessário.
"""

import pytest
import pandas as pd


class TestDimChannel:

    def test_surrogate_key_começa_em_1(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        assert dim["channel_sk"].min() == 1

    def test_surrogate_key_unico(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        assert dim["channel_sk"].nunique() == len(dim)

    def test_channel_id_unico(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        assert dim["channel_id"].nunique() == len(dim)

    def test_colunas_obrigatorias(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        expected = {"channel_sk", "channel_id", "title", "subscriber_count",
                    "video_count", "view_count", "published_at"}
        assert expected.issubset(set(dim.columns))

    def test_numero_de_canais_correto(self, gold_builder, silver_channels_df):
        dim = gold_builder.build_dim_channel(silver_channels_df)
        assert len(dim) == silver_channels_df["channel_id"].nunique()


class TestDimVideo:

    def test_surrogate_key_começa_em_1(self, gold_builder, silver_channels_df, silver_videos_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        assert dim["video_sk"].min() == 1

    def test_video_sk_unico(self, gold_builder, silver_channels_df, silver_videos_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        assert dim["video_sk"].nunique() == len(dim)

    def test_channel_sk_referencia_dim_channel(self, gold_builder, silver_channels_df, silver_videos_df):
        """Todos os channel_sk de dim_video devem existir em dim_channel."""
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        valid_keys = set(dim_channel["channel_sk"])
        assert set(dim["channel_sk"].dropna()).issubset(valid_keys)

    def test_colunas_obrigatorias(self, gold_builder, silver_channels_df, silver_videos_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        expected = {"video_sk", "video_id", "channel_sk", "title",
                    "category_id", "duration", "published_at"}
        assert expected.issubset(set(dim.columns))

    def test_numero_de_videos_correto(self, gold_builder, silver_channels_df, silver_videos_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        assert len(dim) == silver_videos_df["video_id"].nunique()


class TestDimTime:

    def test_surrogate_key_começa_em_1(self, gold_builder, silver_stats_df):
        dim = gold_builder.build_dim_time(silver_stats_df)
        assert dim["time_sk"].min() == 1

    def test_dates_unicas(self, gold_builder, silver_stats_df):
        dim = gold_builder.build_dim_time(silver_stats_df)
        assert dim["date"].nunique() == len(dim)

    def test_colunas_de_calendario_presentes(self, gold_builder, silver_stats_df):
        dim = gold_builder.build_dim_time(silver_stats_df)
        assert {"year", "month", "day", "week"}.issubset(set(dim.columns))

    def test_dim_time_usa_extraction_date(self, gold_builder, silver_stats_df):
        """Prioridade 1: dim_time deve derivar de extraction_date, não published_at."""
        dim = gold_builder.build_dim_time(silver_stats_df)
        expected_dates = set(pd.to_datetime(silver_stats_df["extraction_date"]).dt.date)
        actual_dates = set(pd.to_datetime(dim["date"]).dt.date)
        assert actual_dates == expected_dates

    def test_year_month_day_extraidos_corretamente(self, gold_builder, silver_stats_df):
        dim = gold_builder.build_dim_time(silver_stats_df)
        sample_date = pd.to_datetime(silver_stats_df["extraction_date"].iloc[0])
        row = dim[pd.to_datetime(dim["date"]) == sample_date.normalize()]
        assert not row.empty
        assert row["year"].iloc[0]  == sample_date.year
        assert row["month"].iloc[0] == sample_date.month
        assert row["day"].iloc[0]   == sample_date.day


class TestDimCategory:

    def test_category_sk_unico(self, gold_builder, silver_videos_df):
        dim = gold_builder.build_dim_category(silver_videos_df)
        assert dim["category_sk"].nunique() == len(dim)

    def test_category_id_unico(self, gold_builder, silver_videos_df):
        dim = gold_builder.build_dim_category(silver_videos_df)
        assert dim["category_id"].nunique() == len(dim)


class TestFactVideoDaily:

    def test_video_sk_referencia_dim_video(self, gold_builder, silver_channels_df, silver_videos_df, silver_stats_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim_video   = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        dim_time    = gold_builder.build_dim_time(silver_stats_df)
        fact        = gold_builder.build_fact_video_daily_metrics(silver_stats_df, dim_video, dim_time)
        valid_keys  = set(dim_video["video_sk"])
        assert set(fact["video_sk"].dropna()).issubset(valid_keys)

    def test_colunas_obrigatorias(self, gold_builder, silver_channels_df, silver_videos_df, silver_stats_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim_video   = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        dim_time    = gold_builder.build_dim_time(silver_stats_df)
        fact        = gold_builder.build_fact_video_daily_metrics(silver_stats_df, dim_video, dim_time)
        assert {"video_sk", "time_sk", "view_count", "like_count", "comment_count"}.issubset(
            set(fact.columns)
        )

    def test_view_count_nao_negativo(self, gold_builder, silver_channels_df, silver_videos_df, silver_stats_df):
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim_video   = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        dim_time    = gold_builder.build_dim_time(silver_stats_df)
        fact        = gold_builder.build_fact_video_daily_metrics(silver_stats_df, dim_video, dim_time)
        assert (fact["view_count"].fillna(0) >= 0).all()

    def test_time_sk_referencia_dim_time(self, gold_builder, silver_channels_df, silver_videos_df, silver_stats_df):
        """time_sk no fact deve existir em dim_time — join sem orphans."""
        dim_channel = gold_builder.build_dim_channel(silver_channels_df)
        dim_video   = gold_builder.build_dim_video(dim_channel, silver_videos_df)
        dim_time    = gold_builder.build_dim_time(silver_stats_df)
        fact        = gold_builder.build_fact_video_daily_metrics(silver_stats_df, dim_video, dim_time)
        valid_time_keys = set(dim_time["time_sk"])
        assert set(fact["time_sk"].dropna()).issubset(valid_time_keys)
