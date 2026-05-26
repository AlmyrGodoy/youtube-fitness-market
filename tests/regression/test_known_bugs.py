"""
Testes de regressão — bugs que podem ocorrer neste pipeline.

REGRA: cada teste documenta um cenário de falha real ou potencial.
Se um bug surgir em produção, ele vira um teste aqui ANTES do fix.
"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload, make_video_item
from src.transform.silver_processing import process_channels, process_stats
from src.load.gold_kpi_builder import safe_divide


class TestDivisaoPorZero:
    """
    Canais novos ou sem interação têm view_count = 0.
    Uma divisão por zero geraria inf/NaN na Gold e quebraria o dashboard.
    """

    def test_engagement_rate_com_zero_views_retorna_zero(self):
        num = np.array([100.0, 0.0])
        den = np.array([0.0,   0.0])
        result = safe_divide(num, den)
        assert not np.any(np.isinf(result))
        assert not np.any(np.isnan(result))
        assert result[0] == 0.0

    def test_like_rate_zero_views_retorna_zero(self):
        result = safe_divide(np.array([50.0]), np.array([0.0]))
        assert result[0] == 0.0


class TestDuplicatasNaExtracao:
    """
    Falhas de rede ou reprocessamento podem gerar o mesmo canal/vídeo
    duas vezes no Bronze. A Silver deve absorver isso silenciosamente.
    """

    def test_canal_extraido_duas_vezes_produz_uma_linha(self):
        payload_a = make_raw_payload("UC_X", "Canal X")
        payload_b = make_raw_payload("UC_X", "Canal X — reextração")
        payloads = [payload_a, payload_b]

        captured = []
        with patch.object(Path, "exists", return_value=False), \
             patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
            process_channels(payloads)

        df = captured[0]
        assert len(df[df["channel_id"] == "UC_X"]) == 1

    def test_video_duplicado_produz_uma_linha(self):
        vid = make_video_item("vid_dup", "UC_X")
        payload = [make_raw_payload("UC_X", video_items=[vid, vid])]

        captured = []
        with patch.object(Path, "exists", return_value=False), \
             patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
            process_stats(payload)

        df = captured[0]
        assert len(df[df["video_id"] == "vid_dup"]) == 1


class TestCamposAusentesDaAPI:
    """
    A YouTube API omite campos quando o canal desativa métricas públicas.
    Ex: commentCount ausente em canais com comentários desativados.
    subscriberCount ausente quando canal oculta inscritos.
    """

    def test_comment_count_ausente_vira_nan_nao_quebra(self):
        vid = make_video_item("vid_sem_comment", "UC_Y")
        vid["statistics"].pop("commentCount")
        payload = [make_raw_payload("UC_Y", video_items=[vid])]

        captured = []
        with patch.object(Path, "exists", return_value=False), \
             patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
            process_stats(payload)

        df = captured[0]
        assert df.loc[df["video_id"] == "vid_sem_comment", "comment_count"].isna().all()

    def test_subscriber_count_ausente_nao_quebra_channels(self):
        payload = make_raw_payload("UC_Z")
        payload["channel"]["items"][0]["statistics"].pop("subscriberCount")

        captured = []
        with patch.object(Path, "exists", return_value=False), \
             patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
            process_channels([payload])

        df = captured[0]
        assert df.loc[df["channel_id"] == "UC_Z", "subscriber_count"].isna().all()


class TestValoresEdge:
    """
    Casos limite que parecem improváveis mas acontecem com dados reais.
    """

    def test_view_count_zero_nao_e_nulo(self):
        """
        Zero views é diferente de ausência de views.
        O pipeline não deve descartar vídeos com 0 visualizações.
        """
        vid = make_video_item("vid_zero", "UC_W", view_count="0")
        payload = [make_raw_payload("UC_W", video_items=[vid])]

        captured = []
        with patch.object(Path, "exists", return_value=False), \
             patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
            process_stats(payload)

        df = captured[0]
        row = df[df["video_id"] == "vid_zero"]
        assert len(row) == 1
        assert row["view_count"].iloc[0] == 0.0

    def test_days_since_publish_nunca_menor_que_um(self):
        """
        Vídeos publicados hoje teriam days_since_publish = 0,
        causando divisão por zero em views_per_day.
        O clip(lower=1) previne isso.
        """
        days = pd.Series([0, 1, 5, 10]).clip(lower=1)
        assert (days >= 1).all()

    def test_safe_divide_com_series_inteira(self):
        """
        Pandas pode inferir dtype int em algumas colunas.
        safe_divide deve funcionar com int e float.
        """
        num = pd.Series([10, 20, 0], dtype=int)
        den = pd.Series([5, 0, 0], dtype=int)
        result = safe_divide(num, den)
        assert result[0] == pytest.approx(2.0)
        assert result[1] == 0.0
        assert result[2] == 0.0
