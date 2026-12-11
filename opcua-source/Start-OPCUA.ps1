$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose configuration failed. Check Docker Desktop and .env.' }
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Startup failed. Check that the existing lab Docker network is running.' }
docker compose ps
Write-Host 'Source and collector started. MES confirmation requires the SQL migration and imported Node-RED flow.'
Write-Host 'Read recent messages: docker compose logs --tail 30 opcua-collector'
