<#
.SYNOPSIS
  Start MTEAS on this computer: backend, web app, home device engine and device screen,
  each in its own labelled window. Stop them with scripts\stop-local.ps1.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -LocalApi
#>
[CmdletBinding()]
param(
    [switch]$LocalApi,       # make the web app talk to the local backend, whatever frontend\.env says
    [switch]$Simulate,       # device engine without the microphone
    [switch]$NoBrowser,      # do not open the two browser pages
    [switch]$CheckOnly,      # only check what is needed, start nothing
    [switch]$AllowRemoteDb   # allow a database that is not on this computer
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$StateFile = Join-Path $PSScriptRoot '.local-run.json'
$Ports = @{ 8000 = 'backend'; 8770 = 'device engine'; 5174 = 'device screen'; 5173 = 'web app' }
$script:Problems = 0

function Good($text) { Write-Host "  OK       $text" -ForegroundColor Green }
function Missing($text, $fix) {
    $script:Problems++
    Write-Host "  MISSING  $text" -ForegroundColor Red
    Write-Host "           Fix: $fix" -ForegroundColor Yellow
}
function Test-Listening($port) {
    [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
}
function Wait-Port($port, $seconds) {
    for ($i = 0; $i -lt $seconds * 2; $i++) {
        if (Test-Listening $port) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
function Quote($text) { "'" + $text.Replace("'", "''") + "'" }

Write-Host "Checking $Root"

if (Test-Path $StateFile) {
    $old = @(Get-Content $StateFile -Raw | ConvertFrom-Json | ForEach-Object { $_ })
    $alive = @($old | Where-Object {
        $p = Get-Process -Id $_.id -ErrorAction SilentlyContinue
        $p -and $p.StartTime.ToUniversalTime().Ticks -eq $_.started
    })
    if ($alive.Count) {
        Write-Host "MTEAS is already started. Stop it first:" -ForegroundColor Yellow
        Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1"
        exit 1
    }
    Remove-Item $StateFile
}

# Python side
if (Test-Path $Python) {
    Good 'Python virtual environment (.venv)'
    Push-Location $Root
    $dbArg = @()
    if ($AllowRemoteDb) { $dbArg = @('--allow-remote-db') }
    & $Python (Join-Path $PSScriptRoot 'check_local.py') @dbArg
    if ($LASTEXITCODE -ne 0) { $script:Problems++ }
    Pop-Location
} else {
    Missing 'Python virtual environment (.venv)' `
        'python -m venv .venv ; .venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-pi.txt   (then run this script again)'
}

# Node side
$node = Get-Command node.exe -ErrorAction SilentlyContinue
if ($node) { Good 'Node.js' } else { Missing 'Node.js' 'install the LTS version from https://nodejs.org, then open a new PowerShell' }
foreach ($app in 'device', 'frontend') {
    if (Test-Path (Join-Path $Root "$app\node_modules\vite\bin\vite.js")) { Good "$app packages (node_modules)" }
    else { Missing "$app packages (node_modules)" "cd $app ; npm install ; cd .." }
}

foreach ($port in $Ports.Keys) {
    if (Test-Listening $port) {
        Missing "port $port ($($Ports[$port])) is already in use" `
            "close the window that is running it (find it with: Get-Process -Id (Get-NetTCPConnection -LocalPort $port -State Listen).OwningProcess)"
    }
}

if ($script:Problems) {
    Write-Host "`nNot started. Fix the MISSING lines above, then run this script again." -ForegroundColor Red
    exit 1
}
if ($CheckOnly) { Write-Host "`nEverything needed is there." -ForegroundColor Green; exit 0 }

$started = @()
function Start-Window($label, $folder, $command) {
    $inner = "`$Host.UI.RawUI.WindowTitle = $(Quote "MTEAS - $label"); " +
             "Write-Host $(Quote "=== MTEAS $label ===") -ForegroundColor Cyan; $command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($inner))
    $p = Start-Process powershell.exe -PassThru -WorkingDirectory $folder `
        -ArgumentList '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded
    $script:started += [pscustomobject]@{ label = $label; id = $p.Id; started = $p.StartTime.ToUniversalTime().Ticks }
    # written after every window, so stop-local can clean up even if a later step fails
    ConvertTo-Json @($script:started) | Set-Content -Path $StateFile -Encoding ASCII
    Write-Host "Started: $label"
}

$py = "& $(Quote $Python)"
Start-Window '1 Backend' $Root "$py -m uvicorn backend.main:app --reload"
if (-not (Wait-Port 8000 90)) {
    Write-Host 'The backend is not answering yet. Read the red text in the "1 Backend" window.' -ForegroundColor Yellow
}

$web = ''
if ($LocalApi) { $web = "`$env:VITE_API_URL = 'http://localhost:8000'; `$env:VITE_WS_URL = 'ws://localhost:8000'; " }
Start-Window '2 Web app' (Join-Path $Root 'frontend') ($web + 'node node_modules\vite\bin\vite.js --port 5173 --strictPort')

$engine = "$py -m pi.node --no-gpio --ui-port 8770 --backend-url http://localhost:8000 --device-token dev_kigali_123 --sim-door"
if ($Simulate) { $engine += ' --simulate' }
Start-Window '3 Device engine' $Root $engine

Start-Window '4 Device screen' (Join-Path $Root 'device') 'node node_modules\vite\bin\vite.js --strictPort'

$late = @()
foreach ($port in 8000, 8770, 5173, 5174) {
    if (-not (Wait-Port $port 60)) { $late += "$($Ports[$port]) (port $port)" }
}
if ($late) {
    Write-Host "`nNot answering: $($late -join ', '). Read that window, then run scripts\stop-local.ps1." -ForegroundColor Red
    exit 1
}
if (-not $NoBrowser) {
    Start-Process 'http://127.0.0.1:5174'
    Start-Process 'http://localhost:5173'
}
Write-Host "`nMTEAS is running." -ForegroundColor Green
Write-Host '  Device screen  http://127.0.0.1:5174'
Write-Host '  Web app        http://localhost:5173   (responder_police / police123, admin / admin123)'
Write-Host '  Stop with      powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1'
if (-not $LocalApi) {
    Write-Host '  Note: without -LocalApi the web app uses the address in frontend\.env, if that file exists.' -ForegroundColor Yellow
}
exit 0
