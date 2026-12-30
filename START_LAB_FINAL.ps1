param(
    [switch]$Simulate,
    [switch]$Resume,
    [string]$Step = "",
    [string]$Port = "",
    [string]$Operator = "Kaan_Ozan_Ege",
    [string]$OutputDir = "",
    [string]$SkipSteps = "",
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Python sanal ortami bulunamadi: $PythonExe"
}

$Script = Join-Path $RepoRoot "tools\hardware\run_final_lab_campaign.py"
$ArgsList = @($Script, "--operator", $Operator)

if ($Simulate) { $ArgsList += "--simulate" }
if ($Resume) { $ArgsList += "--resume" }
if ($Step -ne "") { $ArgsList += @("--step", $Step) }
if ($Port -ne "") { $ArgsList += @("--port", $Port) }
if ($OutputDir -ne "") { $ArgsList += @("--output-dir", $OutputDir) }
if ($SkipSteps -ne "") { $ArgsList += @("--skip-steps", $SkipSteps) }
if ($NonInteractive) { $ArgsList += "--non-interactive" }

Write-Host "AuscultaForge Final Lab Kampanyasi baslatiliyor..." -ForegroundColor Cyan
& $PythonExe @ArgsList
exit $LASTEXITCODE
