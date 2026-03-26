$env:PYTHONUTF8 = "1"
$env:AI_DM_HOST = if ($env:AI_DM_HOST) { $env:AI_DM_HOST } else { "0.0.0.0" }
$env:AI_DM_PORT = if ($env:AI_DM_PORT) { $env:AI_DM_PORT } else { "8010" }

$pythonPath = ".\backend\venv\Scripts\python.exe"
if (-not (Test-Path $pythonPath)) {
    Write-Error "Python executable not found at $pythonPath"
    exit 1
}

& $pythonPath -m uvicorn backend.app.main:app --reload --host $env:AI_DM_HOST --port $env:AI_DM_PORT
