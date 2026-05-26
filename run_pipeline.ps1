<#
.SYNOPSIS
    Executa o pipeline completo YouTube Fitness Market Intelligence.
    Sequência: Extract → Silver → Gold Builder → Gold KPIs

.DESCRIPTION
    Roda os 4 módulos em ordem obrigatória.
    Para imediatamente se qualquer etapa falhar (exit code != 0).
    Grava timestamp de início e fim de cada etapa em logs/.

.EXAMPLE
    # Execução manual no terminal:
    .\run_pipeline.ps1
#>

#Requires -Version 5.1
Set-StrictMode -Version Latest

# ─────────────────────────────────────────────
# CONFIGURAÇÃO
# ─────────────────────────────────────────────
$ProjectRoot = $PSScriptRoot
$Python      = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LogDir      = Join-Path $ProjectRoot "logs"
$LogFile     = Join-Path $LogDir "pipeline_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"

# ─────────────────────────────────────────────
# VALIDAÇÕES INICIAIS
# ─────────────────────────────────────────────
if (-not (Test-Path $Python)) {
    Write-Error "Python nao encontrado em: $Python`nCrie o ambiente virtual com: python -m venv .venv"
    exit 1
}

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
Set-Location $ProjectRoot

# ─────────────────────────────────────────────
# FUNÇÕES
# ─────────────────────────────────────────────
function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') [$Level] $Message"
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Invoke-Step {
    param([string]$Label, [string]$Script)
    $start = Get-Date
    Write-Log "INICIO  $Label"

    & $Python $Script
    $code = $LASTEXITCODE

    $elapsed = [math]::Round(((Get-Date) - $start).TotalSeconds, 1)

    if ($code -ne 0) {
        Write-Log "FALHA   $Label  (exit $code, ${elapsed}s)" "ERROR"
        Write-Log "Pipeline interrompido. Corrija o erro acima e re-execute." "ERROR"
        exit 1
    }

    Write-Log "OK      $Label  (${elapsed}s)"
}

# ─────────────────────────────────────────────
# PIPELINE
# ─────────────────────────────────────────────
$pipelineStart = Get-Date

Write-Log "============================================"
Write-Log "Pipeline YouTube Fitness Market Intelligence"
Write-Log "Projeto : $ProjectRoot"
Write-Log "Log     : $LogFile"
Write-Log "============================================"

Invoke-Step "[1/4] Extract  — YouTube API -> Bronze"      "src\extract\youtube_api_extractor.py"
Invoke-Step "[2/4] Silver   — Bronze -> Parquet limpo"    "src\transform\silver_processing.py"
Invoke-Step "[3/4] Gold     — Star schema (dims + fact)"  "src\load\gold_builder.py"
Invoke-Step "[4/4] Gold KPI — Metricas agregadas"         "src\load\gold_kpi_builder.py"

$totalElapsed = [math]::Round(((Get-Date) - $pipelineStart).TotalSeconds, 1)
Write-Log "============================================"
Write-Log "Pipeline concluido com sucesso em ${totalElapsed}s"
Write-Log "============================================"
exit 0
