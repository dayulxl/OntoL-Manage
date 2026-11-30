$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$uvicorn = Join-Path $env:LOCALAPPDATA 'pypoetry\Cache\virtualenvs\langgraph-cluster-9zMcaQV9-py3.14\Scripts\uvicorn.exe'

if (-not (Test-Path -LiteralPath $uvicorn -PathType Leaf)) {
    throw "Project Uvicorn not found: $uvicorn"
}

$listenerPids = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique)
foreach ($listenerPid in $listenerPids) {
    Stop-Process -Id $listenerPid -Force
    Write-Host "Stopped port 8000 listener PID $listenerPid"
}

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (-not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
        break
    }
    Start-Sleep -Seconds 1
}
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 8000 is still occupied after stopping its listener.'
}

$server = Start-Process -FilePath $uvicorn `
    -ArgumentList @('gateway.app:app', '--host', '0.0.0.0', '--port', '8000') `
    -WorkingDirectory $projectRoot -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $projectRoot '.restart-8000.log') `
    -RedirectStandardError (Join-Path $projectRoot '.restart-8000.err.log') -PassThru

for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
        Write-Host "Uvicorn is listening on port 8000 (launcher PID $($server.Id))"
        exit 0
    }
    if ($server.HasExited) {
        throw "Uvicorn exited during startup with code $($server.ExitCode). See .restart-8000.err.log."
    }
    Start-Sleep -Seconds 1
}
throw 'Uvicorn did not start listening on port 8000 within 30 seconds. See .restart-8000.err.log.'
