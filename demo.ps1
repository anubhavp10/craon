$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE) { throw "Start Docker Desktop and rerun this command." }
if (Test-Path .venv/Scripts/python.exe) {
    & .venv/Scripts/python.exe setup_vision.py
} else {
    python setup_vision.py
}
if ($LASTEXITCODE) { throw "Could not verify both model files. Rerun the command to resume." }
docker compose -f compose.yaml -f compose.vision.yaml up -d --build --wait --wait-timeout 480
if ($LASTEXITCODE) { throw "Compose could not start the vision stack." }
for ($attempt=0; $attempt -lt 45; $attempt++) {
    try {
        $status = Invoke-RestMethod http://127.0.0.1:3000/api/library -TimeoutSec 5
        if ($status.vision) {
            Write-Host "Local video analysis is ready at http://127.0.0.1:3000"
            return
        }
    } catch {
        Write-Host "Waiting for the web service"
    }
    Start-Sleep -Seconds 3
}
docker compose -f compose.yaml -f compose.vision.yaml logs --tail 14 vision
throw "Vision is still unavailable. Check the model logs above."
