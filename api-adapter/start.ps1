$ErrorActionPreference = "Stop"

$Python = $env:BITNET_PYTHON
if ([string]::IsNullOrWhiteSpace($Python)) {
    $Python = "python"
}

$Project = $PSScriptRoot
$Port = 8093
$BaseUrl = "http://127.0.0.1:$Port"
$BitNetUrl = $env:BITNET_URL
if ([string]::IsNullOrWhiteSpace($BitNetUrl)) {
    $BitNetUrl = "http://127.0.0.1:8092"
}
$BitNetUrl = $BitNetUrl.TrimEnd("/")

if ($Python -ne "python" -and -not (Test-Path $Python)) {
    throw "Python interpreter not found: $Python"
}

try {
    & $Python -c "import fastapi, uvicorn"
    if ($LASTEXITCODE -ne 0) {
        throw "Required Python packages are unavailable."
    }
}
catch {
    throw "Python environment is not ready. Check BITNET_PYTHON and install FastAPI and Uvicorn. $($_.Exception.Message)"
}

try {
    $health = Invoke-RestMethod "$BitNetUrl/health" -TimeoutSec 5
    if ($health.status -ne "ok") {
        throw "BitNet is not healthy."
    }
}
catch {
    throw "BitNet is unavailable at $BitNetUrl. Adapter was not started. $($_.Exception.Message)"
}

try {
    $existing = Invoke-RestMethod "$BaseUrl/health" -TimeoutSec 3
    if ($existing.adapter -eq "ok" -and $existing.bitnet.status -eq "ok") {
        Write-Host "BitNet API adapter is already healthy at $BaseUrl"
        exit 0
    }
}
catch {
    # No healthy adapter is responding; check the port before launching.
}

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    throw "Port $Port is occupied by another process. No process was stopped."
}

$process = Start-Process `
    -FilePath $Python `
    -ArgumentList @(
        "-m", "uvicorn",
        "app:app",
        "--app-dir", $Project,
        "--host", "127.0.0.1",
        "--port", "$Port",
        "--workers", "1"
    ) `
    -WorkingDirectory $Project `
    -WindowStyle Hidden `
    -PassThru

Write-Host "Started adapter launcher PID: $($process.Id)"

$deadline = (Get-Date).AddSeconds(15)
do {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod "$BaseUrl/health" -TimeoutSec 2
        if ($health.adapter -eq "ok" -and $health.bitnet.status -eq "ok") {
            Write-Host "BitNet API adapter is healthy at $BaseUrl"
            exit 0
        }
    }
    catch {
        if ($process.HasExited) {
            throw "Adapter process exited with code $($process.ExitCode)."
        }
    }
} while ((Get-Date) -lt $deadline)

throw "Adapter did not become healthy within 15 seconds. Launcher PID: $($process.Id)"
