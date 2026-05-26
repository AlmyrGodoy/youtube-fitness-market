"""
Fixtures compartilhadas entre todos os testes.

Estrutura dos dados segue exatamente o contrato da YouTube API v3
conforme usado em src/transform/silver_processing.py.
"""

import pytest
import pandas as pd


# ─────────────────────────────────────────────
# FACTORIES — constroem payloads da API
# ─────────────────────────────────────────────

def make_video_item(
    video_id,
    channel_id,
    published_at="2024-01-15T10:00:00Z",
    category_id="17",
    view_count="50000",
    like_count="2000",
    comment_count="150",
    duration="PT15M30S",
):
    return {
        "id": video_id,
        "snippet": {
            "channelId": channel_id,
            "title": f"Video {video_id}",
            "description": "Descricao de teste",
            "categoryId": category_id,
            "publishedAt": published_at,
        },
        "contentDetails": {"duration": duration},
        "statistics": {
            "viewCount": view_count,
            "likeCount": like_count,
            "commentCount": comment_count,
        },
    }


def make_raw_payload(
    channel_id,
    channel_title="Canal Teste",
    published_at="2020-01-01T00:00:00Z",
    subscriber_count="1000000",
    video_count="500",
    view_count="100000000",
    video_items=None,
    extraction_ts="2024-01-18T20:52:00",
):
    """Monta um payload completo como retornado pelo youtube_api_extractor."""
    if video_items is None:
        video_items = [
            make_video_item(f"vid_{channel_id}_001", channel_id),
            make_video_item(f"vid_{channel_id}_002", channel_id, published_at="2024-01-16T10:00:00Z"),
        ]
    return {
        "extraction_ts": extraction_ts,
        "channel": {
            "items": [
                {
                    "id": channel_id,
                    "snippet": {
                        "title": channel_title,
                        "description": "Descricao do canal",
                        "publishedAt": published_at,
                    },
                    "statistics": {
                        "subscriberCount": subscriber_count,
                        "videoCount": video_count,
                        "viewCount": view_count,
                    },
                    "contentDetails": {
                        "relatedPlaylists": {"uploads": f"UU{channel_id}"}
                    },
                }
            ]
        },
        "playlist_items": [],
        "videos": [{"items": video_items}],
    }


# ─────────────────────────────────────────────
# FIXTURES — payloads Bronze
# ─────────────────────────────────────────────

@pytest.fixture
def single_payload():
    return [make_raw_payload("UC_ALPHA", "Alpha Fitness")]


@pytest.fixture
def two_channels_payload():
    return [
        make_raw_payload("UC_ALPHA", "Alpha Fitness"),
        make_raw_payload("UC_BETA",  "Beta Maromba"),
    ]


@pytest.fixture
def duplicate_channel_payload():
    """Mesmo channel_id na mesma extraction_date — deve produzir 1 linha."""
    return [
        make_raw_payload("UC_ALPHA", "Alpha Fitness"),
        make_raw_payload("UC_ALPHA", "Alpha Fitness v2"),
    ]


@pytest.fixture
def payload_two_extraction_dates():
    """Mesmo canal extraído em duas datas diferentes — simula execuções semanais."""
    return [
        make_raw_payload("UC_ALPHA", extraction_ts="2024-01-15T20:52:00"),
        make_raw_payload("UC_ALPHA", extraction_ts="2024-01-22T20:52:00"),
    ]


@pytest.fixture
def payload_with_duplicate_videos():
    """Canal com o mesmo video_id repetido — testa dedup intra-batch."""
    vid = make_video_item("vid_001", "UC_ALPHA")
    return [make_raw_payload("UC_ALPHA", video_items=[vid, vid])]


@pytest.fixture
def payload_missing_statistics():
    payload = make_raw_payload("UC_GAMMA")
    payload["channel"]["items"][0].pop("statistics")
    return [payload]


@pytest.fixture
def payload_invalid_date():
    return [make_raw_payload("UC_DELTA", published_at="data-invalida")]


@pytest.fixture
def empty_payload():
    return []


# ─────────────────────────────────────────────
# FIXTURES — DataFrames Silver (para testes Gold)
# ─────────────────────────────────────────────

@pytest.fixture
def silver_channels_df():
    return pd.DataFrame({
        "channel_id":       ["UC_ALPHA", "UC_BETA"],
        "extraction_date":  pd.to_datetime(["2024-01-18", "2024-01-18"]),
        "title":            ["Alpha Fitness", "Beta Maromba"],
        "description":      ["Desc A", "Desc B"],
        "published_at":     pd.to_datetime(["2020-01-01", "2019-06-15"]),
        "subscriber_count": [1_000_000.0, 500_000.0],
        "video_count":      [500.0, 300.0],
        "view_count":       [100_000_000.0, 50_000_000.0],
    })


@pytest.fixture
def silver_videos_df():
    return pd.DataFrame({
        "video_id":        ["vid_001", "vid_002", "vid_003"],
        "channel_id":      ["UC_ALPHA", "UC_ALPHA", "UC_BETA"],
        "extraction_date": pd.to_datetime(["2024-01-18", "2024-01-18", "2024-01-18"]),
        "title":           ["Video 1", "Video 2", "Video 3"],
        "description":     ["Desc", "Desc", "Desc"],
        "category_id":     ["17", "17", "17"],
        "published_at":    pd.to_datetime(["2024-01-15", "2024-01-16", "2024-01-15"]),
        "duration":        ["PT15M30S", "PT10M", "PT20M"],
    })


@pytest.fixture
def silver_stats_df():
    return pd.DataFrame({
        "video_id":        ["vid_001", "vid_002", "vid_003"],
        "extraction_date": pd.to_datetime(["2024-01-18", "2024-01-18", "2024-01-18"]),
        "view_count":      [50_000.0, 30_000.0, 20_000.0],
        "like_count":      [2_000.0,  1_500.0,   800.0],
        "comment_count":   [150.0,     100.0,     60.0],
    })


# ─────────────────────────────────────────────
# FIXTURES — módulos Gold (import direto, sem mock)
# ─────────────────────────────────────────────

@pytest.fixture
def gold_builder():
    """Retorna o módulo gold_builder. Sem mocks — módulo não tem I/O no nível de módulo."""
    import src.load.gold_builder as module
    return module


@pytest.fixture
def gold_kpi_builder():
    """Retorna o módulo gold_kpi_builder. Sem mocks — módulo não tem I/O no nível de módulo."""
    import src.load.gold_kpi_builder as module
    return module
