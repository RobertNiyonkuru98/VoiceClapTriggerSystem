<#
.SYNOPSIS
  Close the windows that scripts\start-local.ps1 opened, and what runs in them. Nothing else.
#>
$ErrorActionPreference = 'Stop'
$StateFile = Join-Path $PSScriptRoot '.local-run.json'
if (-not (Test-Path $StateFile)) {
    Write-Host 'Nothing to stop: start-local.ps1 has nothing running.'
    exit 0
}
$failed = 0
foreach ($w in @(Get-Content $StateFile -Raw | ConvertFrom-Json | ForEach-Object { $_ })) {
    $p = Get-Process -Id $w.id -ErrorAction SilentlyContinue
    # the start time must match: Windows reuses process numbers
    if (-not $p -or $p.StartTime.ToUniversalTime().Ticks -ne $w.started) {
        Write-Host "Already closed: $($w.label)"
        continue
    }
    $ErrorActionPreference = 'Continue'
    & taskkill.exe /PID $w.id /T /F 2>&1 | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    Start-Sleep -Milliseconds 300
    if (Get-Process -Id $w.id -ErrorAction SilentlyContinue) {
        Write-Host "Could not stop: $($w.label) (taskkill code $code)" -ForegroundColor Red
        $failed++
    } else {
        Write-Host "Stopped: $($w.label)"
    }
}
if ($failed) { exit 1 }
Remove-Item $StateFile
exit 0
