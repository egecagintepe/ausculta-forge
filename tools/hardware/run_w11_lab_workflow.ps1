<#
.SYNOPSIS
AuscultaForge - December 2, 2026 (W11) Unified Laboratory Workflow Launcher
#>

param(
    [switch]$Preflight,
    [switch]$Simulate,
    [string]$Operator = "Kaan_Ozan_Ege",
    [string]$Port = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$Py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Launcher = Join-Path $RepoRoot "tools\hardware\w11_lab_launcher.py"

if (-not (Test-Path $Py)) {
    throw "[HATA] Python sanal ortami (.venv) bulunamadi: $Py"
}

if ($Preflight) {
    & $Py $Launcher --preflight --operator $Operator
    exit $LASTEXITCODE
}

if ($Simulate) {
    & $Py $Launcher --simulate --operator $Operator
    exit $LASTEXITCODE
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  AUSCULTAFORGE - 2 ARALIK 2026 (W11) LABORATUVAR IS AKISI" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

& $Py $Launcher --preflight --operator $Operator | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "[BLOCKED] Yazilim on-kontrolu (Preflight) basarisiz oldu."
}
Write-Host "[OK] Yazilim on-kontrolu: SOFTWARE_READY" -ForegroundColor Green

& $Py $Launcher --live --operator $Operator --port $Port
exit $LASTEXITCODE
