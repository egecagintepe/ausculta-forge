param(
    [ValidatePattern('^COM[1-9][0-9]*$')]
    [string] $Port,
    [string] $Output = 'experiments/sessions/wednesday_2026-12-09',
    [switch] $Preview
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python = Join-Path $root '.venv/Scripts/python.exe'
if (!$Preview -and !$Port) { throw 'Fiziksel kampanya için Aygıt Yöneticisinde doğrulanmış -Port COMx verin.' }
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Önce START_HERE_2026-12-09.md içindeki çevrimdışı Python kurulumunu tamamlayın.' }

if (![System.IO.Path]::IsPathRooted($Output)) { $Output = Join-Path $root $Output }
$outputPath = [System.IO.Path]::GetFullPath($Output)
$state = Join-Path $outputPath 'campaign.json'
$arguments = @('-X', 'utf8', (Join-Path $PSScriptRoot 'run_w11_pre_lab_campaign.py'), '--output', $outputPath)
if (!$Preview) {
    $reference = Join-Path $root 'data/raw/week6_real_pcg_20261026/circor/40058_AV.wav'
    $expected = '108df8f77491a5706209aa5b467ed10ac43f2a0b847801fe666ba8146dcbf8e8'
    if ((Get-FileHash -LiteralPath $reference -Algorithm SHA256).Hash -ne $expected) {
        throw 'P01 ve temas kaybı referansının SHA-256 değeri eşleşmiyor.'
    }
    $arguments += @('--port', $Port, '--live')
    if (Test-Path -LiteralPath $state -PathType Leaf) { $arguments += '--resume' }
}

& $python @arguments
exit $LASTEXITCODE
