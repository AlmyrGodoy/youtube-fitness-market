"""
Testes unitários de process_stats.

Foco: conversão numérica e deduplicação.
O pipeline converte viewCount/likeCount/commentCount de string para float.
"""

import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload, make_video_item
from src.transform.silver_processing import process_stats


def _capture_stats(payloads):
    captured = []
    with patch.object(Path, "exists", return_value=False), \
         patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
        process_stats(payloads)
    return captured[0] if captured else pd.DataFrame()


class TestProcessStatsNumericConversion:

    def test_view_count_convertido_para_numerico(self, single_payload):
        df = _capture_stats(single_payload)
        assert pd.api.types.is_numeric_dtype(df["view_count"])

    def test_like_count_convertido_para_numerico(self, single_payload):
        df = _capture_stats(single_payload)
        assert pd.api.types.is_numeric_dtype(df["like_count"])

    def test_comment_count_convertido_para_numerico(self, single_payload):
        df = _capture_stats(single_payload)
        assert pd.api.types.is_numeric_dtype(df["comment_count"])

    def test_string_numerica_vira_float(self, single_payload):
        df = _capture_stats(single_payload)
        assert df["view_count"].iloc[0] == 50000.0

    def test_valor_invalido_vira_nan(self):
        vid = make_video_item("vid_x", "UC_X", view_count="INVALIDO")
        payload = [make_raw_payload("UC_X", video_items=[vid])]
        df = _capture_stats(payload)
        assert df.loc[df["video_id"] == "vid_x", "view_count"].isna().all()

    def test_campo_ausente_na_api_vira_nan(self):
        """
        Canais com comentários desativados não retornam commentCount.
        A API omite o campo — o pipeline deve tolerar isso.
        """
        vid = make_video_item("vid_x", "UC_X")
        vid["statistics"].pop("commentCount")
        payload = [make_raw_payload("UC_X", video_items=[vid])]
        df = _capture_stats(payload)
        assert df.loc[df["video_id"] == "vid_x", "comment_count"].isna().all()


class TestProcessStatsDeduplication:

    def test_video_duplicado_mantém_uma_linha(self, payload_with_duplicate_videos):
        df = _capture_stats(payload_with_duplicate_videos)
        assert df["video_id"].nunique() == len(df)


class TestProcessStatsSchema:

    def test_colunas_obrigatorias_presentes(self, single_payload):
        df = _capture_stats(single_payload)
        assert {"video_id", "extraction_date", "view_count",
                "like_count", "comment_count"}.issubset(set(df.columns))

    def test_extraction_date_preenchida(self, single_payload):
        df = _capture_stats(single_payload)
        assert "extraction_date" in df.columns
        assert df["extraction_date"].notna().all()
        assert pd.api.types.is_datetime64_any_dtype(df["extraction_date"])

    def test_payload_vazio_retorna_dataframe_vazio(self, empty_payload):
        df = _capture_stats(empty_payload)
        assert len(df) == 0
