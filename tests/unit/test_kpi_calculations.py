"""
Testes unitários dos cálculos de KPI.

Testa safe_divide e as fórmulas de engajamento diretamente,
sem depender de arquivos em disco.
"""

import pytest
import numpy as np
import pandas as pd
from src.load.gold_kpi_builder import safe_divide


class TestSafeDivide:

    def test_divisao_normal(self):
        result = safe_divide(np.array([10.0]), np.array([2.0]))
        assert result[0] == pytest.approx(5.0)

    def test_divisao_por_zero_retorna_zero(self):
        result = safe_divide(np.array([5.0]), np.array([0.0]))
        assert result[0] == 0.0

    def test_mix_zero_e_nao_zero(self):
        num = np.array([10.0, 5.0, 0.0])
        den = np.array([2.0,  0.0, 0.0])
        result = safe_divide(num, den)
        assert result[0] == pytest.approx(5.0)
        assert result[1] == 0.0
        assert result[2] == 0.0

    def test_series_pandas(self):
        num = pd.Series([100.0, 200.0])
        den = pd.Series([0.0,   50.0])
        result = safe_divide(num, den)
        assert result[0] == 0.0
        assert result[1] == pytest.approx(4.0)


class TestVideoKPIFormulas:
    """
    Testa as fórmulas de KPI diretamente no DataFrame,
    sem passar pela cadeia completa de merge.
    """

    @pytest.fixture
    def base_df(self):
        return pd.DataFrame({
            "video_sk":   [1, 2, 3],
            "channel_sk": [1, 1, 2],
            "time_sk":    [1, 2, 1],
            "view_count":    [10000.0, 5000.0, 0.0],
            "like_count":    [500.0,   200.0,  0.0],
            "comment_count": [50.0,    30.0,   0.0],
            "published_at":  pd.to_datetime(["2024-01-10", "2024-01-15", "2024-01-16"]),
            "date":          pd.to_datetime(["2024-01-18", "2024-01-18", "2024-01-18"]),
        })

    def test_engagement_rate_formula(self, base_df):
        df = base_df.copy()
        df["engagement_rate"] = safe_divide(
            df["like_count"] + df["comment_count"],
            df["view_count"],
        )
        expected = (500 + 50) / 10000
        assert df["engagement_rate"].iloc[0] == pytest.approx(expected)

    def test_engagement_rate_zero_views_retorna_zero(self, base_df):
        df = base_df.copy()
        df["engagement_rate"] = safe_divide(
            df["like_count"] + df["comment_count"],
            df["view_count"],
        )
        assert df.loc[df["view_count"] == 0, "engagement_rate"].iloc[0] == 0.0

    def test_days_since_publish_minimo_um(self, base_df):
        df = base_df.copy()
        df["days_since_publish"] = (
            pd.to_datetime(df["date"]) - df["published_at"].dt.tz_localize(None)
        ).dt.days.clip(lower=1)
        assert (df["days_since_publish"] >= 1).all()

    def test_views_per_day_nao_negativo(self, base_df):
        df = base_df.copy()
        df["days_since_publish"] = (
            pd.to_datetime(df["date"]) - df["published_at"].dt.tz_localize(None)
        ).dt.days.clip(lower=1)
        df["views_per_day"] = safe_divide(df["view_count"], df["days_since_publish"])
        assert (df["views_per_day"] >= 0).all()


class TestChannelKPIFormulas:

    @pytest.fixture
    def channel_series(self):
        """Série temporal de um canal com dois dias de extração."""
        return pd.DataFrame({
            "channel_sk":        [1, 1],
            "time_sk":           [1, 2],
            "date":              pd.to_datetime(["2024-01-15", "2024-01-22"]),
            "total_views_daily": [10000.0, 12000.0],
            "subscriber_count":  [100000.0, 101000.0],
        }).sort_values(["channel_sk", "date"])

    def test_subscriber_growth_day_over_day(self, channel_series):
        df = channel_series.copy()
        df["subscriber_growth"] = df.groupby("channel_sk")["subscriber_count"].diff()
        assert df["subscriber_growth"].iloc[1] == pytest.approx(1000.0)

    def test_primeiro_dia_tem_growth_nan(self, channel_series):
        df = channel_series.copy()
        df["subscriber_growth"] = df.groupby("channel_sk")["subscriber_count"].diff()
        assert pd.isna(df["subscriber_growth"].iloc[0])

    def test_views_growth_rate_formula(self, channel_series):
        df = channel_series.copy()
        df["views_growth"] = df.groupby("channel_sk")["total_views_daily"].diff()
        df["views_growth_rate"] = safe_divide(
            df["views_growth"],
            df.groupby("channel_sk")["total_views_daily"].shift(1),
        )
        expected = (12000 - 10000) / 10000
        assert df["views_growth_rate"].iloc[1] == pytest.approx(expected)


class TestMarketKPIFormulas:

    def test_market_share_views_soma_um(self):
        """A soma de market_share_views de todos os canais no mesmo dia = 1."""
        channel = pd.DataFrame({
            "channel_sk":        [1, 2, 3],
            "time_sk":           [1, 1, 1],
            "total_views_daily": [10000.0, 20000.0, 30000.0],
        })
        total = channel["total_views_daily"].sum()
        channel["market_share_views"] = safe_divide(channel["total_views_daily"], np.array([total] * 3))
        assert channel["market_share_views"].sum() == pytest.approx(1.0)

    def test_market_share_soma_zero_views_retorna_zero(self):
        """Mercado sem views não deve gerar divisão por zero."""
        channel = pd.DataFrame({
            "total_views_daily": [0.0, 0.0],
        })
        total = channel["total_views_daily"].sum()  # 0
        result = safe_divide(channel["total_views_daily"], np.array([total, total]))
        assert (result == 0.0).all()
