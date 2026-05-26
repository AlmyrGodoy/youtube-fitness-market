# YouTube Fitness Market — Inteligência de Mercado

Pipeline de dados e dashboard analítico para monitoramento competitivo do mercado de fitness no YouTube. O projeto extrai dados de 33+ canais via YouTube API v3, processa em três camadas (Bronze → Silver → Gold) e entrega KPIs de vídeo, canal e mercado em um dashboard Power BI.

---

## Arquitetura

```
YouTube API v3
     │
     ▼
┌─────────────┐
│   BRONZE    │  JSON bruto por canal  →  data/bronze/
│  (Extract)  │  youtube_api_extractor.py
└─────────────┘
     │
     ▼
┌─────────────┐
│   SILVER    │  Parquet limpo e tipado  →  data/silver/
│ (Transform) │  silver_processing.py
└─────────────┘
     │
     ▼
┌─────────────┐
│    GOLD     │  Star schema + KPIs  →  data/gold/
│   (Load)    │  gold_builder.py
│             │  gold_kpi_builder.py
└─────────────┘
     │
     ▼
┌─────────────┐
│  Power BI   │  dashboards/power_bi/
│  Dashboard  │
└─────────────┘
```

---

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Extração | YouTube Data API v3, `requests`, `python-dotenv` |
| Processamento | Python 3.11, `pandas`, `numpy` |
| Armazenamento | Apache Parquet (`pyarrow`) |
| Visualização | Power BI (formato PBIP versionado) |
| Controle de versão | Git / GitHub |

---

## Estrutura do Projeto

```
youtube-fitness-market/
├── config/
│   ├── api_keys.env          # Credenciais da API (gitignored)
│   └── ids_canais.xlsx       # Lista de IDs dos canais monitorados
├── dashboards/
│   └── power_bi/             # Projeto Power BI (formato PBIP)
│       ├── *.SemanticModel/  # Modelo semântico em TMDL
│       └── *.Report/         # Definição do relatório em JSON
├── data/
│   ├── bronze/               # JSON bruto da API (gitignored)
│   ├── silver/               # Parquet limpo (gitignored)
│   └── gold/
│       ├── dim/              # Tabelas dimensão (gitignored)
│       └── fact/             # Tabelas fato e KPIs (gitignored)
├── docs/
│   ├── architecture.md
│   ├── business_questions.md
│   └── kpis.md
├── pipelines/
│   ├── extract/
│   │   └── youtube_api_extractor.py
│   ├── transform/
│   │   └── silver_processing.py
│   └── load/
│       ├── gold_builder.py
│       └── gold_kpi_builder.py
├── requirements.txt
└── README.md
```

---

## Configuração do Ambiente

### 1. Pré-requisitos

- Python 3.11+
- Chave de API do YouTube ([Google Cloud Console](https://console.cloud.google.com/))
- Power BI Desktop (para visualizar o dashboard)

### 2. Instalar dependências

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/macOS

pip install -r requirements.txt
```

### 3. Configurar credenciais

Crie o arquivo `config/api_keys.env`:

```env
YOUTUBE_API_KEY=sua_chave_aqui
YOUTUBE_CHANNEL_IDS=ID1,ID2,ID3,...
```

Os IDs dos canais monitorados também estão referenciados em `config/ids_canais.xlsx`.

---

## Executando o Pipeline

Execute cada script a partir da raiz do projeto, na ordem abaixo:

```bash
# 1. Extração — captura JSON bruto de cada canal via API
python pipelines/extract/youtube_api_extractor.py

# 2. Transformação — limpa e tipifica os dados em Parquet
python pipelines/transform/silver_processing.py

# 3. Carga — constrói o star schema dimensional
python pipelines/load/gold_builder.py

# 4. KPIs — calcula métricas de vídeo, canal e mercado
python pipelines/load/gold_kpi_builder.py
```

Após a execução, abra o arquivo `.pbip` no Power BI Desktop para atualizar o dashboard.

---

## Modelo de Dados (Gold)

O modelo segue o padrão **star schema** com 4 dimensões e 4 fatos.

### Dimensões

| Tabela | Chave | Atributos principais |
|---|---|---|
| `dim_channel` | `channel_sk` | title, subscriber_count, video_count, view_count, published_at |
| `dim_video` | `video_sk` | title, category_id, duration, published_at, channel_sk (FK) |
| `dim_time` | `time_sk` | date, year, month, day, week |
| `dim_category` | `category_sk` | category_id |

### Fatos

| Tabela | Granularidade | Medidas |
|---|---|---|
| `fact_video_daily_metrics` | Vídeo × Data | view_count, like_count, comment_count |
| `fact_video_kpis_daily` | Vídeo × Data | engagement_rate, like_rate, comment_rate, views_per_day_since_publish |
| `fact_channel_kpis_daily` | Canal × Data | total_views_daily, subscriber_count, subscriber_growth_rate, views_growth_rate |
| `fact_market_kpis_daily` | Data | total_views_market, total_subscribers_market, avg_engagement_market |

---

## KPIs Calculados

### Nível de Vídeo

| KPI | Fórmula |
|---|---|
| `engagement_rate` | (likes + comments) / views |
| `like_rate` | likes / views |
| `comment_rate` | comments / views |
| `views_per_day_since_publish` | views / dias desde publicação |
| `days_since_publish` | data_referência − data_publicação |

### Nível de Canal

| KPI | Fórmula |
|---|---|
| `total_views_daily` | Soma de views dos vídeos no período |
| `subscriber_growth` | subscriber_count − subscriber_count[dia anterior] |
| `subscriber_growth_rate` | subscriber_growth / subscriber_count[dia anterior] |
| `views_growth_rate` | variação percentual de views diárias |

### Nível de Mercado

| KPI | Fórmula |
|---|---|
| `total_views_market` | Soma de views de todos os canais no dia |
| `total_subscribers_market` | Soma de inscritos de todos os canais no dia |
| `market_share_views` | views_canal / total_views_market |
| `market_share_subscribers` | inscritos_canal / total_subscribers_market |
| `avg_engagement_market` | Média de engagement_rate de todos os vídeos no dia |

> Divisões por zero são tratadas pela função `safe_divide()`, retornando 0.

---

## Dashboard Power BI

O projeto utiliza o formato **PBIP** (Power BI Project), que permite versionamento completo em Git — tanto do modelo semântico (`TMDL`) quanto da definição do relatório (`JSON`).

**Capacidades analíticas do dashboard:**

- Ranking de canais por views, inscritos e engajamento
- Evolução temporal de métricas por canal
- Market share de views e inscritos
- Análise de vídeos por taxa de engajamento
- Crescimento relativo e absoluto de canais

---

## Dados e Privacidade

- Todos os dados são públicos, extraídos via YouTube Data API v3
- Arquivos de dados (`data/`) e credenciais (`config/api_keys.env`) são ignorados pelo Git
- Nenhum dado de usuário final (viewer) é coletado

---

## Contribuição

1. Crie um branch a partir de `main`
2. Implemente as alterações
3. Abra um Pull Request com descrição do que foi feito e por quê
