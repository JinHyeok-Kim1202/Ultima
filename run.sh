#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
python -m pip install -r requirements.txt

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo ".env 파일을 생성했습니다. DISCORD_BOT_TOKEN을 설정하거나 DISCORD_DRY_RUN=true로 변경하세요."
  exit 1
fi

exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
