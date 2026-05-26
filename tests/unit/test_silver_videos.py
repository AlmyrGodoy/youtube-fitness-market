"""
Testes unitários de process_videos.
"""

import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload, make_video_item
from src.transform.silver_processing import process_videos


def _capture_videos(payloads):
    captured = []
    with patch.object(Path, "exists", return_value=False), \
         patch("pandas.DataFrame.to_parquet", lambda self, *a, **kw: captured.append(self.copy())):
        process_videos(payloads)
    return captured[0] if captured else pd.DataFrame()


class TestProcessVideosDeduplication:

    def test_video_duplicado_no_mesmo_batch_mantém_uma_linha(self, payload_with_duplicate_videos):
        df = _capture_videos(payload_with_duplicate_videos)
        assert df["video_id"].nunique() == len(df)

    def test_videos_de_canais_distintos_sem_duplicata(self, two_channels_payload):
        df = _capture_videos(two_channels_payload)
        assert df["video_id"].nunique() == len(df)

    def test_dois_canais_somam_todos_os_videos(self, two_channels_payload):
        df = _capture_videos(two_channels_payload)
        assert len(df) == 4  # 2 vídeos por canal


class TestProcessVideosDates:

    def test_published_at_convertido_para_datetime(self, single_payload):
        df = _capture_videos(single_payload)
        assert pd.api.types.is_datetime64_any_dtype(df["published_at"])

    def test_data_invalida_nos_videos_vira_nat(self):
        vid = make_video_item("vid_x", "UC_X", published_at="nao-e-data")
        payload = [make_raw_payload("UC_X", video_items=[vid])]
        df = _capture_videos(payload)
        assert df.loc[df["video_id"] == "vid_x", "published_at"].isna().all()

    def test_extraction_date_preenchida(self, single_payload):
        df = _capture_videos(single_payload)
        assert "extraction_date" in df.columns
        assert df["extraction_date"].notna().all()
        assert pd.api.types.is_datetime64_any_dtype(df["extraction_date"])


class TestProcessVideosSchema:

    def test_colunas_obrigatorias_presentes(self, single_payload):
        df = _capture_videos(single_payload)
        expected = {"video_id", "channel_id", "extraction_date", "title",
                    "category_id", "published_at", "duration"}
        assert expected.issubset(set(df.columns))

    def test_channel_id_propagado_corretamente(self, single_payload):
        df = _capture_videos(single_payload)
        assert (df["channel_id"] == "UC_ALPHA").all()

    def test_payload_vazio_retorna_dataframe_vazio(self, empty_payload):
        df = _capture_videos(empty_payload)
        assert len(df) == 0
