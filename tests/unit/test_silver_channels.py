"""
Testes unitários de process_channels.

Cada teste cobre um comportamento isolado da transformação.
I/O (to_parquet, read_parquet) é interceptado via mock — nenhum arquivo é lido ou escrito.
"""

import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload
from src.transform.silver_processing import process_channels


def _capture_channels(payloads):
    """Chama process_channels e retorna o DataFrame que seria gravado.

    Path.exists retorna False para evitar que a lógica de append
    leia um parquet inexistente em disco.
    """
    captured = []
    with patch.object(Path, "exists", return_value=False), \
         patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
        process_channels(payloads)
    return captured[0] if captured else pd.DataFrame()


class TestProcessChannelsDeduplication:

    def test_canal_duplicado_entre_payloads_mantém_uma_linha(self, duplicate_channel_payload):
        df = _capture_channels(duplicate_channel_payload)
        assert df["channel_id"].nunique() == len(df)

    def test_dois_canais_distintos_retornam_duas_linhas(self, two_channels_payload):
        df = _capture_channels(two_channels_payload)
        assert len(df) == 2

    def test_payload_unico_retorna_uma_linha(self, single_payload):
        df = _capture_channels(single_payload)
        assert len(df) == 1


class TestProcessChannelsDates:

    def test_published_at_convertido_para_datetime(self, single_payload):
        df = _capture_channels(single_payload)
        assert pd.api.types.is_datetime64_any_dtype(df["published_at"])

    def test_data_invalida_vira_nat(self, payload_invalid_date):
        df = _capture_channels(payload_invalid_date)
        assert df["published_at"].isna().all()

    def test_data_valida_nao_vira_nat(self, single_payload):
        df = _capture_channels(single_payload)
        assert df["published_at"].notna().all()

    def test_extraction_date_preenchida(self, single_payload):
        df = _capture_channels(single_payload)
        assert "extraction_date" in df.columns
        assert df["extraction_date"].notna().all()
        assert pd.api.types.is_datetime64_any_dtype(df["extraction_date"])


class TestProcessChannelsRobustness:

    def test_payloads_vazio_retorna_dataframe_vazio(self, empty_payload):
        df = _capture_channels(empty_payload)
        assert len(df) == 0

    def test_colunas_obrigatorias_presentes(self, single_payload):
        df = _capture_channels(single_payload)
        expected = {"channel_id", "extraction_date", "title", "description",
                    "published_at", "subscriber_count", "video_count", "view_count"}
        assert expected.issubset(set(df.columns))

    def test_channel_id_preenchido(self, single_payload):
        df = _capture_channels(single_payload)
        assert df["channel_id"].notna().all()

    def test_subscriber_count_numerico(self, single_payload):
        """A API retorna counts como string — o pipeline deve converter para numérico."""
        df = _capture_channels(single_payload)
        assert pd.api.types.is_numeric_dtype(df["subscriber_count"])


class TestProcessChannelsExtractionDate:
    """Testa o comportamento com extraction_date — core da Prioridade 1."""

    def test_mesmo_canal_em_datas_diferentes_retorna_duas_linhas(self, payload_two_extraction_dates):
        """Mesmo canal extraído em semanas diferentes deve gerar 2 snapshots."""
        df = _capture_channels(payload_two_extraction_dates)
        assert len(df) == 2
        assert df["channel_id"].nunique() == 1
        assert df["extraction_date"].nunique() == 2

    def test_mesmo_canal_na_mesma_data_retorna_uma_linha(self, duplicate_channel_payload):
        """Mesmo canal + mesma data = dedup → 1 linha."""
        df = _capture_channels(duplicate_channel_payload)
        assert df[df["channel_id"] == "UC_ALPHA"].shape[0] == 1
