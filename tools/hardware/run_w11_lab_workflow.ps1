<#
.SYNOPSIS
AuscultaForge — December 2, 2026 (W11) Unified Laboratory Workflow Launcher

.DESCRIPTION
Single PowerShell entry point for the December 2, 2026 EEE495 laboratory session.
Supports:
  -Preflight : Offline software & file readiness check (SOFTWARE_READY / HARDWARE_NOT_CHECKED)
  -Simulate  : Deterministic offline dry run of TEST 01..07 (explicitly labeled SIMULATED)
  (default)  : Guided LIVE physical laboratory workflow with USB CDC discovery,
               5V/3.3V/BTL safety gates, 5x commissioning, and evidence ZIP packaging.

.EXAMPLE
.\tools\hardware\run_w11_lab_workflow.ps1 -Preflight
.\tools\hardware\run_w11_lab_workflow.ps1 -Simulate
.\tools\hardware\run_w11_lab_workflow.ps1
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
Write-Host "  AUSCULTAFORGE — 2 ARALIK 2026 (W11) LABORATUVAR IS AKISI" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Offline preflight
& $Py $Launcher --preflight --operator $Operator | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "[BLOCKED] Yazilim on-kontrolu (Preflight) basarisiz oldu."
}
Write-Host "[OK] Yazilim on-kontrolu: SOFTWARE_READY" -ForegroundColor Green

# 2. Physical safety confirmation
$ConfirmPower = Read-Host "PAM8403 bagimsiz 5V, INMP441 3.3V, BTL izole ve potansiyometre minimumda mi? (EVET yazin)"
if ($ConfirmPower -ne "EVET") {
    Write-Host "[ABORT] Fiziksel guc ve BTL guvenlik onayi verilmedi." -ForegroundColor Red
    exit 1
}

# 3. Delegate to live launcher
& $Py $Launcher --live --operator $Operator
exit $LASTEXITCODE
