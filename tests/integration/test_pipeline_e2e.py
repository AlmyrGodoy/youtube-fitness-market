"""
Testes de integração — pipeline Bronze → Silver → Gold ponta a ponta.

Usa diretórios temporários (tmp_path) — nenhum dado real é tocado.
Valida o fluxo completo: extração de payload → Silver → dimensões e fatos Gold.
"""

import json
import pytest
import pandas as pd
from pathlib import Path
from unittest.mock import patch
from tests.conftest import make_raw_payload


# ─────────────────────────────────────────────
# FIXTURE: ambiente temporário com Bronze
# ─────────────────────────────────────────────

@pytest.fixture
def temp_env(tmp_path):
    """
    Cria estrutura de diretórios isolada e grava payloads Bronze no disco.
    """
    bronze_dir = tmp_path / "data" / "bronze" / "youtube_api_raw"
    bronze_dir.mkdir(parents=True)

    silver_ch  = tmp_path / "data" / "silver" / "channels"
    silver_vid = tmp_path / "data" / "silver" / "videos"
    silver_st  = tmp_path / "data" / "silver" / "stats"
    for d in [silver_ch, silver_vid, silver_st]:
        d.mkdir(parents=True)

    gold_dim  = tmp_path / "data" / "gold" / "dim"
    gold_fact = tmp_path / "data" / "gold" / "fact"
    for d in [gold_dim, gold_fact]:
        d.mkdir(parents=True)

    # Grava dois payloads no Bronze (semana 1)
    payloads = [
        make_raw_payload("UC_ALPHA", "Alpha Fitness", extraction_ts="2024-01-15T20:52:00"),
        make_raw_payload("UC_BETA",  "Beta Maromba",  extraction_ts="2024-01-15T20:52:00"),
    ]
    for i, p in enumerate(payloads):
        (bronze_dir / f"youtube_raw_ch{i}_20240115_200000.json").write_text(
            json.dumps(p), encoding="utf-8"
        )

    return {
        "root":       tmp_path,
        "bronze":     bronze_dir,
        "silver_ch":  silver_ch,
        "silver_vid": silver_vid,
        "silver_st":  silver_st,
        "gold_dim":   gold_dim,
        "gold_fact":  gold_fact,
    }


# ─────────────────────────────────────────────
# TESTES SILVER
# ─────────────────────────────────────────────

class TestSilverIntegration:
    """Bronze → Silver com arquivos reais em tmp_path."""

    def test_process_channels_grava_parquet(self, temp_env, monkeypatch):
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        payloads = list(sp.load_raw_files())
        sp.process_channels(payloads)

        parquet = temp_env["silver_ch"] / "channels.parquet"
        assert parquet.exists()
        df = pd.read_parquet(parquet)
        assert len(df) == 2
        assert set(df["channel_id"]) == {"UC_ALPHA", "UC_BETA"}

    def test_process_channels_tem_extraction_date(self, temp_env, monkeypatch):
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        payloads = list(sp.load_raw_files())
        sp.process_channels(payloads)

        df = pd.read_parquet(temp_env["silver_ch"] / "channels.parquet")
        assert "extraction_date" in df.columns
        assert df["extraction_date"].notna().all()

    def test_process_videos_grava_parquet(self, temp_env, monkeypatch):
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        payloads = list(sp.load_raw_files())
        sp.process_videos(payloads)

        parquet = temp_env["silver_vid"] / "videos.parquet"
        assert parquet.exists()
        df = pd.read_parquet(parquet)
        assert len(df) == 4  # 2 vídeos por canal

    def test_process_stats_grava_parquet(self, temp_env, monkeypatch):
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])

        payloads = list(sp.load_raw_files())
        sp.process_stats(payloads)

        parquet = temp_env["silver_st"] / "video_stats.parquet"
        assert parquet.exists()
        df = pd.read_parquet(parquet)
        assert pd.api.types.is_numeric_dtype(df["view_count"])

    def test_pipeline_silver_idempotente(self, temp_env, monkeypatch):
        """Executar a Silver duas vezes com os mesmos dados não deve duplicar registros."""
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        for _ in range(2):
            payloads = list(sp.load_raw_files())
            sp.process_channels(payloads)

        df = pd.read_parquet(temp_env["silver_ch"] / "channels.parquet")
        assert df[["channel_id", "extraction_date"]].duplicated().sum() == 0

    def test_silver_acumula_extrações_com_datas_diferentes(self, temp_env, monkeypatch):
        """
        Prioridade 2 — duas extrações com datas diferentes devem acumular,
        produzindo 2 snapshots por canal (channel_id × extraction_date).
        """
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        # Primeira extração: semana 1
        payloads_w1 = [
            make_raw_payload("UC_ALPHA", extraction_ts="2024-01-15T20:52:00"),
            make_raw_payload("UC_BETA",  extraction_ts="2024-01-15T20:52:00"),
        ]
        sp.process_channels(payloads_w1)

        # Segunda extração: semana 2
        payloads_w2 = [
            make_raw_payload("UC_ALPHA", extraction_ts="2024-01-22T20:52:00"),
            make_raw_payload("UC_BETA",  extraction_ts="2024-01-22T20:52:00"),
        ]
        sp.process_channels(payloads_w2)

        df = pd.read_parquet(temp_env["silver_ch"] / "channels.parquet")
        # 2 canais × 2 datas de extração = 4 linhas acumuladas
        assert len(df) == 4
        assert df[["channel_id", "extraction_date"]].duplicated().sum() == 0


# ─────────────────────────────────────────────
# TESTES GOLD
# ─────────────────────────────────────────────

class TestGoldIntegration:
    """Silver → Gold com parquets reais em tmp_path.

    Prioridade 3: funções build_* recebem DataFrames como parâmetro —
    sem sys.modules.pop, sem patch de pandas.read_parquet.
    """

    @pytest.fixture(autouse=True)
    def _run_silver(self, temp_env, monkeypatch):
        """Executa a Silver antes de cada teste Gold."""
        import src.transform.silver_processing as sp
        monkeypatch.setattr(sp, "BRONZE_DIR",          temp_env["bronze"])
        monkeypatch.setattr(sp, "SILVER_CHANNELS_DIR", temp_env["silver_ch"])
        monkeypatch.setattr(sp, "SILVER_VIDEOS_DIR",   temp_env["silver_vid"])
        monkeypatch.setattr(sp, "SILVER_STATS_DIR",    temp_env["silver_st"])

        payloads = list(sp.load_raw_files())
        sp.process_channels(payloads)
        sp.process_videos(payloads)
        sp.process_stats(payloads)

    def test_dim_channel_tem_surrogate_key(self, temp_env, gold_builder):
        silver_dir = temp_env["root"] / "data" / "silver"
        channels = pd.read_parquet(silver_dir / "channels" / "channels.parquet")

        dim = gold_builder.build_dim_channel(channels)
        assert "channel_sk" in dim.columns
        assert dim["channel_sk"].min() == 1
        assert dim["channel_id"].nunique() == len(dim)

    def test_pipeline_gold_completo_sem_erros(self, temp_env, gold_builder):
        """Garante que as 5 funções de build executam sem exceção."""
        silver_dir = temp_env["root"] / "data" / "silver"
        channels = pd.read_parquet(silver_dir / "channels" / "channels.parquet")
        videos   = pd.read_parquet(silver_dir / "videos"   / "videos.parquet")
        stats    = pd.read_parquet(silver_dir / "stats"     / "video_stats.parquet")

        dim_channel  = gold_builder.build_dim_channel(channels)
        dim_video    = gold_builder.build_dim_video(dim_channel, videos)
        dim_time     = gold_builder.build_dim_time(stats)
        dim_category = gold_builder.build_dim_category(videos)
        fact         = gold_builder.build_fact_video_daily_metrics(stats, dim_video, dim_time)

        assert len(dim_channel) == 2
        assert len(dim_video)   == 4
        assert len(dim_time)    >= 1
        assert len(fact)        >= 1

    def test_dim_time_usa_extraction_date(self, temp_env, gold_builder):
        """Prioridade 1: dim_time deve ser derivado de extraction_date dos stats."""
        silver_dir = temp_env["root"] / "data" / "silver"
        stats = pd.read_parquet(silver_dir / "stats" / "video_stats.parquet")

        dim = gold_builder.build_dim_time(stats)
        expected_dates = set(pd.to_datetime(stats["extraction_date"]).dt.date)
        actual_dates   = set(pd.to_datetime(dim["date"]).dt.date)
        assert actual_dates == expected_dates
