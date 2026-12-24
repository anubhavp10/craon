$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path .venv/Scripts/python.exe)) {
    uv venv
    if ($LASTEXITCODE) { throw "Could not create virtual environment" }
    uv pip install -r requirements.txt
    if ($LASTEXITCODE) { throw "Could not install backend packages" }
}
if (!(Test-Path web/node_modules/next/package.json)) {
    npm.cmd ci --prefix web --no-fund --no-audit
    if ($LASTEXITCODE) { throw "Could not install web packages" }
}
$api = Start-Process -FilePath ".venv/Scripts/python.exe" -ArgumentList "-m","uvicorn","main:app","--port","8123" -PassThru -WindowStyle Hidden -RedirectStandardError "api.log"
$env:API_URL = "http://127.0.0.1:8123"
try {
    Write-Host "Open http://127.0.0.1:3038 once Next is ready"
    web/node_modules/.bin/next.cmd dev web --webpack -H 127.0.0.1 -p 3038
} finally {
    if (!$api.HasExited) { Stop-Process -Id $api.Id }
}


