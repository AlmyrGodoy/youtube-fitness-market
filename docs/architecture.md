# Arquitetura de Dados — YouTube Fitness Market

> Documento vivo. Atualizar quando o volume triplicar, o time crescer ou o negócio mudar.

---

## 1. Visão Geral

Pipeline de dados batch para inteligência de mercado do segmento fitness no YouTube. Extrai dados de 34 canais via YouTube API v3, processa em três camadas (Bronze → Silver → Gold) e entrega KPIs em um dashboard Power BI.

**Contexto de decisão (referência para as ADRs abaixo):**

| Dimensão | Situação atual |
|---|---|
| Volume | ~68K vídeos, ~452 MB de JSON bruto |
| Frequência | Batch periódico (atualmente manual) |
| Time | 1 pessoa |
| Orçamento | Zero — local, sem cloud |

---

## 2. Arquitetura Atual

```
┌──────────────────────────────────────────────────────────────────────┐
│                        EXTRAÇÃO (Bronze)                             │
│                                                                      │
│   YouTube API v3  ──►  youtube_api_extractor.py  ──►  JSON bruto    │
│   (34 canais)          (requests + python-dotenv)    data/bronze/   │
│                                                       452 MB         │
└──────────────────────────────────────┬───────────────────────────────┘
                                       │ execução manual
                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                       TRANSFORMAÇÃO (Silver)                         │
│                                                                      │
│   silver_processing.py                                               │
│   ├── process_channels()  →  channels.parquet   (34 linhas)         │
│   ├── process_videos()    →  videos.parquet     (68.267 linhas)     │
│   └── process_stats()     →  video_stats.parquet (68.267 linhas)    │
│                                                                      │
│   Regras: deduplicação, parse de datetime, conversão numérica        │
└──────────────────────────────────────┬───────────────────────────────┘
                                       │ execução manual
                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                          CARGA (Gold)                                │
│                                                                      │
│   gold_builder.py          →  Star Schema (dim + fact base)          │
│   gold_kpi_builder.py      →  Facts de KPI agregados                │
│                                                                      │
│   Dimensões: dim_channel, dim_video, dim_time, dim_category          │
│   Fatos:     fact_video_daily_metrics                                │
│              fact_video_kpis_daily                                   │
│              fact_channel_kpis_daily                                 │
│              fact_market_kpis_daily                                  │
└──────────────────────────────────────┬───────────────────────────────┘
                                       │ Power BI lê diretamente
                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        VISUALIZAÇÃO                                  │
│                                                                      │
│   Power BI Desktop (formato PBIP — versionado em Git)               │
│   Lê Parquet diretamente de data/gold/                              │
└──────────────────────────────────────────────────────────────────────┘
```

**Execução atual (manual, em sequência obrigatória):**
```bash
python pipelines/extract/youtube_api_extractor.py
python pipelines/transform/silver_processing.py
python pipelines/load/gold_builder.py
python pipelines/load/gold_kpi_builder.py
```

---

## 3. Decisões de Arquitetura (ADRs)

### ADR-001 — Engine de processamento: pandas

**Data:** 2026-01
**Contexto:** Escolha do engine para transformar JSON bruto em Parquet estruturado.
**Opções consideradas:** pandas, polars, DuckDB
**Decisão:** pandas
**Motivo:** Volume atual (68K linhas) está bem abaixo do limite prático do pandas (~5M linhas). Time de uma pessoa, integração imediata com pyarrow para Parquet. Sem ganho real de polars ou DuckDB nesse volume.
**Trade-offs aceitos:** Performance inferior a polars para volumes maiores; sintaxe encadeada menos legível que polars em transformações complexas.
**Revisão em:** Quando o volume de vídeos superar 2M linhas ou o tempo de processamento passar de 5 minutos.

---

### ADR-002 — Formato de armazenamento: Apache Parquet

**Data:** 2026-01
**Contexto:** Formato intermediário entre camadas e destino final consumido pelo Power BI.
**Opções consideradas:** CSV, Parquet, DuckDB (arquivo .duckdb)
**Decisão:** Parquet (via pyarrow, compressão snappy)
**Motivo:** Preserva tipos nativamente (datetime, int, float), leitura colunar eficiente, suporte nativo no Power BI. Para o volume atual, um arquivo por tabela é suficiente — sem necessidade de particionamento.
**Trade-offs aceitos:** Não legível por humanos sem ferramenta; sem suporte a ACID (upsert requer reescrever o arquivo inteiro).
**Revisão em:** Quando precisar de upsert incremental sem reprocessar tudo — migrar para Delta Lake.

---

### ADR-003 — Orquestração: nenhuma (execução manual)

**Data:** 2026-01
**Contexto:** Coordenar a execução dos 4 scripts em sequência.
**Opções consideradas:** Task Scheduler (Windows), Prefect, Apache Airflow
**Decisão:** Execução manual (sem orquestrador)
**Motivo:** Pipeline linear simples (A → B → C → D), sem ramificações. Time de uma pessoa. Sem SLA formal. Airflow seria over-engineering; Prefect adicionaria dependência de serviço externo sem benefício proporcional.
**Trade-offs aceitos:** Sem retry automático; sem alerta em caso de falha; reprocessamento manual se um script falhar no meio.
**Revisão em:** Quando a extração precisar rodar diariamente de forma autônoma — Task Scheduler ou Prefect Cloud (free tier).

---

### ADR-004 — Destino: arquivos locais (sem warehouse)

**Data:** 2026-01
**Contexto:** Onde armazenar os dados para consulta analítica e visualização.
**Opções consideradas:** DuckDB, BigQuery, Power BI DirectQuery em Parquet
**Decisão:** Parquet em disco local, consumido diretamente pelo Power BI
**Motivo:** Volume abaixo de 1 GB total. Zero custo. Power BI lê Parquet nativamente. Sem necessidade de servidor de banco.
**Trade-offs aceitos:** Sem capacidade de consulta SQL ad-hoc sem ferramenta adicional; dados não acessíveis por múltiplos usuários simultaneamente; sem histórico de versões dos dados.
**Revisão em:** Quando mais de uma pessoa precisar consultar os dados ou o volume passar de 5 GB — DuckDB como camada de consulta local ou BigQuery para colaboração.

---

### ADR-005 — Padrão de modelagem: Medallion (Bronze / Silver / Gold)

**Data:** 2026-01
**Contexto:** Estruturar o pipeline de forma que seja auditável e reprocessável.
**Decisão:** Medallion Architecture com três camadas
**Motivo:** Bronze preserva o dado bruto da API para auditoria e reprocessamento sem nova chamada à API. Silver limpa e tipifica. Gold agrega e calcula KPIs para consumo direto.
**Trade-offs aceitos:** Triplicação do armazenamento (mesmo dado em três formatos); três scripts em vez de um.
**Revisão em:** Sem data definida — padrão adequado para crescimento.

---

## 4. Modelo de Dados

### Camada Silver

| Tabela | Linhas | Descrição |
|---|---|---|
| `channels.parquet` | 34 | Um registro por canal, métricas point-in-time |
| `videos.parquet` | 68.267 | Metadados de todos os vídeos extraídos |
| `video_stats.parquet` | 68.267 | Métricas de engajamento point-in-time |

### Camada Gold — Star Schema

```
         dim_time
            │ time_sk
            │
dim_channel─┼─channel_sk──► fact_video_daily_metrics ◄──video_sk──dim_video
                             (68.267 linhas)                           │
                                                        category_id──dim_category
```

| Tabela | Linhas | Granularidade declarada |
|---|---|---|
| `fact_video_daily_metrics` | 68.267 | Vídeo × Data |
| `fact_video_kpis_daily` | 68.267 | Vídeo × Data |
| `fact_channel_kpis_daily` | 36.742 | Canal × Data |
| `fact_market_kpis_daily` | 3.978 | Data |

---

## 5. Limitações Identificadas

> Esta seção documenta problemas arquiteturais encontrados na análise dos dados.
> Nenhum é bloqueante hoje, mas todos têm impacto na confiabilidade dos KPIs.

---

### LIMITAÇÃO 1 — `fact_video_daily_metrics` não é diário `[ALTA SEVERIDADE]`

**O problema:**
O nome sugere uma série temporal diária (vídeo × dia de medição), mas a granularidade real é **vídeo × data de publicação**. O `time_sk` é derivado de `published_at` do vídeo, não da data de extração.

Evidência encontrada na análise:
- Cada `video_sk` aparece exatamente **uma vez** no fact (max = 1 linha por vídeo).
- Num fact diário real, um vídeo com 2 anos de histórico apareceria ~730 vezes.

**Impacto direto:**
- `subscriber_growth` em `fact_channel_kpis_daily` retorna **zero para 100% dos registros** — o `diff()` é calculado sobre o mesmo valor de `subscriber_count` capturado em uma única extração.
- Não é possível comparar o desempenho de um vídeo ao longo do tempo.
- `views_per_day_since_publish` é calculado corretamente (views / dias desde publicação), mas com dados point-in-time, não com snapshots diários reais.

**Causa raiz:**
A arquitetura foi modelada para extrações periódicas acumuladas, mas a extração atual é uma única captura (snapshot). A dimensão temporal do fact aponta para a data errada.

**Solução:** Ver Seção 6 — Prioridade 1.

---

### LIMITAÇÃO 2 — Sem extração incremental `[ALTA SEVERIDADE]`

**O problema:**
Cada execução do pipeline reconstrói tudo do zero: apaga e reescreve todos os Parquet. Não há acúmulo de histórico de métricas ao longo do tempo.

**Impacto direto:**
- KPIs de crescimento (`subscriber_growth`, `views_growth`) não têm dados reais para calcular.
- Impossível responder "como o canal X cresceu nos últimos 30 dias?".

**Solução:** Ver Seção 6 — Prioridade 2.

---

### LIMITAÇÃO 3 — Código executado no nível do módulo `[MÉDIA SEVERIDADE]`

**O problema:**
`gold_builder.py` e `gold_kpi_builder.py` leem arquivos Parquet e executam funções de build fora de `if __name__ == "__main__"`:

```python
# gold_builder.py — executa ao importar o módulo
channels = pd.read_parquet(SILVER_DIR / "channels/channels.parquet")
dim_channel = build_dim_channel()
```

**Impacto direto:**
- Importar o módulo em testes sem mocks causa `FileNotFoundError`.
- Impossível usar as funções `build_*` em notebooks ou scripts de diagnóstico sem efeitos colaterais.
- Os testes atualmente contornam isso com `sys.modules.pop` e `patch('pandas.read_parquet')`.

**Solução:** Ver Seção 6 — Prioridade 3.

---

### LIMITAÇÃO 4 — Sem orquestração automática `[BAIXA SEVERIDADE]`

**O problema:**
Os 4 scripts são executados manualmente em sequência. Não há retry automático nem alerta de falha. Se `silver_processing.py` falhar no meio da execução, `gold_builder.py` processará dados parciais silenciosamente.

**Solução:** Ver Seção 6 — Prioridade 4.

---

## 6. Recomendações de Evolução

### Prioridade 1 — Corrigir a granularidade temporal do fact

Adicionar `extraction_date` na Silver a partir do `extraction_ts` que já existe no JSON do Bronze:

```python
# silver_processing.py
records.append({
    ...
    "extraction_date": pd.to_datetime(p["extraction_ts"]).date(),
})
```

Usar `extraction_date` como chave temporal no fact, substituindo `published_at`:

```python
# gold_builder.py — build_fact_video_daily_metrics
df["date"] = pd.to_datetime(df["extraction_date"]).dt.date  # antes: published_at
```

**Resultado:** `fact_channel_kpis_daily` com `subscriber_growth` real entre extrações. O `time_sk` passa a representar "quando medimos", não "quando o vídeo foi publicado".

---

### Prioridade 2 — Extração incremental com acúmulo no Bronze

O extractor já grava com timestamp no nome do arquivo. O problema está na Silver, que sobrescreve os Parquet a cada execução.

A Silver deve fazer **append + dedup** por chave composta:

```python
# Ao invés de sobrescrever:
df.to_parquet(SILVER_CHANNELS_DIR / "channels.parquet")

# Acumular por canal × data de extração:
if (SILVER_CHANNELS_DIR / "channels.parquet").exists():
    existing = pd.read_parquet(SILVER_CHANNELS_DIR / "channels.parquet")
    df = pd.concat([existing, df]).drop_duplicates(
        subset=["channel_id", "extraction_date"], keep="last"
    )
df.to_parquet(SILVER_CHANNELS_DIR / "channels.parquet", index=False)
```

**Resultado:** Cada execução do pipeline adiciona uma nova "fotografia" das métricas, habilitando análise de tendência real.

---

### Prioridade 3 — Refatorar entrypoints do Gold

Mover leituras e chamadas de build para `main()`:

```python
# gold_builder.py
def main():
    channels = pd.read_parquet(SILVER_DIR / "channels/channels.parquet")
    videos   = pd.read_parquet(SILVER_DIR / "videos/videos.parquet")
    stats    = pd.read_parquet(SILVER_DIR / "stats/video_stats.parquet")

    dim_channel = build_dim_channel(channels)
    dim_video   = build_dim_video(dim_channel, videos)
    ...

if __name__ == "__main__":
    main()
```

**Resultado:** Testes sem mocks complexos; funções `build_*` reutilizáveis em notebooks sem efeito colateral.

---

### Prioridade 4 — Automatizar execução com Task Scheduler

Criar `run_pipeline.ps1` com verificação de exit code:

```powershell
$python = ".venv\Scripts\python.exe"
& $python pipelines/extract/youtube_api_extractor.py; if (-not $?) { exit 1 }
& $python pipelines/transform/silver_processing.py;   if (-not $?) { exit 1 }
& $python pipelines/load/gold_builder.py;             if (-not $?) { exit 1 }
& $python pipelines/load/gold_kpi_builder.py;         if (-not $?) { exit 1 }
Write-Host "Pipeline concluido com sucesso - $(Get-Date)"
```

Registrar no Task Scheduler do Windows para executar semanalmente.

---

## 7. Arquitetura Futura (após Prioridades 1 e 2)

```
YouTube API v3
     │
     ▼  (semanal via Task Scheduler)
┌──────────────────────────────────────────────┐
│  BRONZE — JSON acumulado com timestamp       │
│  youtube_raw_{channel}_{YYYYMMDD}.json       │
│  (append por execução, nunca sobrescreve)    │
└──────────────────┬───────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────┐
│  SILVER — Parquet acumulado                  │
│  chave: channel_id × extraction_date         │
│  chave: video_id   × extraction_date         │
│  (append + dedup por chave composta)         │
└──────────────────┬───────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────┐
│  GOLD — Star Schema com série temporal real  │
│  time_sk = extraction_date (não published_at)│
│  subscriber_growth real entre extrações      │
│  market share evoluindo ao longo do tempo    │
└──────────────────┬───────────────────────────┘
                   │
                   ▼
             Power BI Desktop
```

---

## 8. O que NÃO mudar

| Componente | Justificativa |
|---|---|
| **pandas** | Volume atual não justifica migração para polars ou DuckDB |
| **Parquet** | Formato correto para o destino (Power BI); sem necessidade de Delta Lake enquanto o pipeline for rebuild-on-run |
| **Medallion Architecture** | Padrão adequado e deve ser mantido independente das outras mudanças |
| **Power BI formato PBIP** | Versionamento em Git é boa prática — continuar |
| **Star schema no Gold** | Modelagem correta; o problema é a chave temporal, não o modelo dimensional em si |
