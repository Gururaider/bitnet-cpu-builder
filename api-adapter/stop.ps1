$ErrorActionPreference = "Stop"

$Port = 8093
$Python = $env:BITNET_PYTHON
if ([string]::IsNullOrWhiteSpace($Python)) {
    $Python = "python"
}

if ($Python -eq "python") {
    $PythonCommand = Get-Command python -ErrorAction Stop
    $ExpectedPython = $PythonCommand.Source
}
else {
    if (-not (Test-Path $Python)) {
        throw "Python interpreter not found: $Python. Nothing was stopped."
    }
    $ExpectedPython = (Resolve-Path $Python).Path
}

$ExpectedPrefix = "`"$ExpectedPython`" -m uvicorn app:app "

$listeners = @(
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
)

if ($listeners.Count -eq 0) {
    Write-Host "BitNet API adapter is not listening on port $Port."
    exit 0
}

$pids = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)

foreach ($processId in $pids) {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId = $processId"

    if (-not $process -or [string]::IsNullOrWhiteSpace($process.CommandLine)) {
        throw "Cannot verify process $processId. Nothing was stopped."
    }

    if (-not $process.CommandLine.StartsWith(
        $ExpectedPrefix,
        [System.StringComparison]::OrdinalIgnoreCase
    )) {
        throw "Process $processId does not match the expected BitNet adapter interpreter and application. Nothing was stopped."
    }

    if ($process.CommandLine -notmatch "--port\s+$Port(?:\s|$)") {
        throw "Process $processId does not specify port $Port. Nothing was stopped."
    }

    Stop-Process -Id $processId -Force
    Write-Host "Stopped BitNet API adapter PID $processId."
}

Start-Sleep -Milliseconds 500

$remaining = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($remaining) {
    throw "Port $Port is still occupied after stopping the adapter."
}

Write-Host "BitNet API adapter stopped. BitNet inference was not touched."
