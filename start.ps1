$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir
$env:PYTHONPATH = $RootDir

if (-not (Test-Path (Join-Path $RootDir ".env"))) {
    Write-Host "[OpsMemory] Warning: .env file not found. Copy .env.example to .env and add HINDSIGHT_API_KEY + GROQ_API_KEY." -ForegroundColor Yellow
}

$PythonExe = "python"
if (Test-Path (Join-Path $RootDir ".venv\Scripts\python.exe")) {
    $PythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"
}

Write-Host "[OpsMemory] Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath $PythonExe `
    -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $RootDir `
    -PassThru `
    -NoNewWindow

try {
    Start-Sleep -Seconds 2
    Write-Host "[OpsMemory] Starting Streamlit Command Center on http://localhost:8501 ..." -ForegroundColor Green
    & $PythonExe -m streamlit run (Join-Path $RootDir "frontend\app.py") --server.port 8501 --server.address 127.0.0.1
}
finally {
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Write-Host "`n[OpsMemory] Stopping FastAPI backend (PID $($BackendProc.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
