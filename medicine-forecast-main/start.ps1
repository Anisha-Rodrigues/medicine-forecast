$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $VenvPy) {
    $Py = $VenvPy
    $PyArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $Py = "py"
    $PyArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
} else {
    $Py = "python"
    $PyArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
}

Write-Host "Starting Medelex Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath $Py -ArgumentList $PyArgs -WorkingDirectory (Join-Path $Root "backend") -PassThru

Write-Host "Starting Medelex Frontend on http://localhost:5173 ..." -ForegroundColor Cyan
Set-Location (Join-Path $Root "frontend")
try {
    npm run dev
} finally {
    if ($BackendProc -and !$BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force
    }
}
