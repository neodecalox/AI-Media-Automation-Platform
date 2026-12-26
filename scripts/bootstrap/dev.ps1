$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
}
docker compose -f infra/compose/compose.dev.yml --env-file .env up --build
