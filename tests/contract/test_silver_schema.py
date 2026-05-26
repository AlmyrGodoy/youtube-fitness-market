"""
Testes de contrato — camada Silver.

Garante que o schema que o Gold espera receber da Silver não regrediu.
Se uma coluna for renomeada ou removida, esse teste falha antes do Gold quebrar.
"""

import pytest
import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Column, DataFrameSchema, Check
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload
from src.transform.silver_processing import (
    process_channels,
    process_videos,
    process_stats,
)

# ─────────────────────────────────────────────
# Schemas de contrato
# ─────────────────────────────────────────────

SILVER_CHANNELS_SCHEMA = DataFrameSchema(
    {
        "channel_id":       Column(str, nullable=False),
        "extraction_date":  Column(nullable=False),
        "title":            Column(nullable=True),
        "description":      Column(nullable=True),
        "published_at":     Column(nullable=True),
        # int64 quando todos os canais expõem o dado; float64 quando há NaN (canal oculta inscritos)
        "subscriber_count": Column(nullable=True),
        "video_count":      Column(nullable=True),
        "view_count":       Column(nullable=True),
    },
    unique=["channel_id", "extraction_date"],
    strict=False,  # colunas extras não invalidam o contrato
)

SILVER_VIDEOS_SCHEMA = DataFrameSchema(
    {
        "video_id":        Column(str, nullable=False),
        "channel_id":      Column(nullable=True),
        "extraction_date": Column(nullable=False),
        "title":           Column(nullable=True),
        "category_id":     Column(nullable=True),
        "published_at":    Column(nullable=True),
        "duration":        Column(nullable=True),
    },
    unique=["video_id", "extraction_date"],
    strict=False,
)

SILVER_STATS_SCHEMA = DataFrameSchema(
    {
        "video_id":        Column(str, nullable=False),
        "extraction_date": Column(nullable=False),
        # pd.to_numeric retorna int64 quando não há NaN, float64 quando há.
        # Validamos apenas que é numérico e >= 0.
        "view_count":      Column(nullable=True),
        "like_count":      Column(nullable=True),
        "comment_count":   Column(nullable=True),
    },
    unique=["video_id", "extraction_date"],
    strict=False,
)


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _run_and_capture(fn, payloads):
    captured = []
    with patch.object(Path, "exists", return_value=False), \
         patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
        fn(payloads)
    return captured[0] if captured else pd.DataFrame()


@pytest.fixture
def std_payload():
    return [
        make_raw_payload("UC_ALPHA", "Alpha Fitness"),
        make_raw_payload("UC_BETA",  "Beta Maromba"),
    ]


# ─────────────────────────────────────────────
# Testes
# ─────────────────────────────────────────────

class TestSilverChannelsContract:

    def test_schema_channels_valido(self, std_payload):
        df = _run_and_capture(process_channels, std_payload)
        try:
            SILVER_CHANNELS_SCHEMA.validate(df, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato Silver Channels violado:\n{e.failure_cases}")

    def test_channel_id_sem_nulos(self, std_payload):
        df = _run_and_capture(process_channels, std_payload)
        assert df["channel_id"].notna().all()

    def test_extraction_date_sem_nulos(self, std_payload):
        df = _run_and_capture(process_channels, std_payload)
        assert df["extraction_date"].notna().all()

    def test_chave_composta_sem_duplicatas(self, std_payload):
        df = _run_and_capture(process_channels, std_payload)
        assert df[["channel_id", "extraction_date"]].duplicated().sum() == 0

    def test_contagens_do_canal_sao_numericas(self, std_payload):
        df = _run_and_capture(process_channels, std_payload)
        for col in ["subscriber_count", "video_count", "view_count"]:
            assert pd.api.types.is_numeric_dtype(df[col]), f"{col} nao e numerico"

    def test_coluna_extra_nao_quebra_schema(self, std_payload):
        """Forward-compat: colunas adicionais não devem invalidar o contrato."""
        df = _run_and_capture(process_channels, std_payload)
        df["coluna_nova_experimental"] = "valor"
        try:
            SILVER_CHANNELS_SCHEMA.validate(df, lazy=True)
        except pa.errors.SchemaErrors:
            pytest.fail("Coluna extra não deveria quebrar o contrato Silver")


class TestSilverVideosContract:

    def test_schema_videos_valido(self, std_payload):
        df = _run_and_capture(process_videos, std_payload)
        try:
            SILVER_VIDEOS_SCHEMA.validate(df, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato Silver Videos violado:\n{e.failure_cases}")

    def test_chave_composta_sem_duplicatas(self, std_payload):
        df = _run_and_capture(process_videos, std_payload)
        assert df[["video_id", "extraction_date"]].duplicated().sum() == 0

    def test_extraction_date_sem_nulos(self, std_payload):
        df = _run_and_capture(process_videos, std_payload)
        assert df["extraction_date"].notna().all()


class TestSilverStatsContract:

    def test_schema_stats_valido(self, std_payload):
        df = _run_and_capture(process_stats, std_payload)
        try:
            SILVER_STATS_SCHEMA.validate(df, lazy=True)
        except pa.errors.SchemaErrors as e:
            pytest.fail(f"Contrato Silver Stats violado:\n{e.failure_cases}")

    def test_sem_valores_negativos(self, std_payload):
        df = _run_and_capture(process_stats, std_payload)
        for col in ["view_count", "like_count", "comment_count"]:
            assert (df[col].fillna(0) >= 0).all(), f"Valor negativo em {col}"

    def test_extraction_date_sem_nulos(self, std_payload):
        df = _run_and_capture(process_stats, std_payload)
        assert df["extraction_date"].notna().all()
