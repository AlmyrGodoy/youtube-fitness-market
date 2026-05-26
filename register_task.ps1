<#
.SYNOPSIS
    Registra o pipeline no Task Scheduler do Windows.
    Executa todo domingo as 20:00 de forma autonoma.

.DESCRIPTION
    Execute este script UMA vez como administrador.
    Para alterar o horario ou dia, remova a tarefa e execute novamente.

.EXAMPLE
    # Abra o PowerShell como Administrador e execute:
    .\register_task.ps1

    # Para forcar execucao imediata apos registrar:
    Start-ScheduledTask -TaskName "YouTubeFitnessMarket_Pipeline"
#>

#Requires -RunAsAdministrator
#Requires -Version 5.1

$ProjectRoot = $PSScriptRoot
$TaskName    = "YouTubeFitnessMarket_Pipeline"
$ScriptPath  = Join-Path $ProjectRoot "run_pipeline.ps1"
$PowerShell  = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"

# ─────────────────────────────────────────────
# VALIDAÇÃO
# ─────────────────────────────────────────────
if (-not (Test-Path $ScriptPath)) {
    Write-Error "Script nao encontrado: $ScriptPath"
    exit 1
}

# ─────────────────────────────────────────────
# REMOVE TAREFA ANTERIOR SE EXISTIR
# ─────────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Tarefa anterior removida."
}

# ─────────────────────────────────────────────
# DEFINE ACAO, GATILHO E CONFIGURACOES
# ─────────────────────────────────────────────
$action = New-ScheduledTaskAction `
    -Execute    $PowerShell `
    -Argument   "-NonInteractive -ExecutionPolicy Bypass -File `"$ScriptPath`"" `
    -WorkingDirectory $ProjectRoot

# Toda segunda-feira as 08:00 (ajuste DaysOfWeek e At conforme necessario)
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At "08:00"

$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit    (New-TimeSpan -Hours 3) `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstances     IgnoreNew

# ─────────────────────────────────────────────
# REGISTRA
# ─────────────────────────────────────────────
$task = Register-ScheduledTask `
    -TaskName   $TaskName `
    -Action     $action `
    -Trigger    $trigger `
    -Settings   $settings `
    -RunLevel   Highest `
    -Description "Pipeline semanal — YouTube Fitness Market Intelligence"

Write-Host ""
Write-Host "Tarefa registrada com sucesso!"
Write-Host "  Nome    : $($task.TaskName)"
Write-Host "  Agenda  : Toda segunda-feira as 08:00"
Write-Host "  Script  : $ScriptPath"
Write-Host ""
Write-Host "Comandos uteis:"
Write-Host "  Executar agora  : Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "  Ver historico   : Get-ScheduledTaskInfo -TaskName '$TaskName'"
Write-Host "  Remover tarefa  : Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
