#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
if [[ ! -f .env ]]; then
  cp .env.example .env
fi
docker compose -f infra/compose/compose.dev.yml --env-file .env up --build
