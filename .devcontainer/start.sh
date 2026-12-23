#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p outputs static .codespaces-logs
if ! pgrep -f "uvicorn app:app" >/dev/null 2>&1; then
  nohup python -m uvicorn app:app --host 0.0.0.0 --port 8000 > .codespaces-logs/api.log 2>&1 &
fi
if ! pgrep -f "vite --host 0.0.0.0" >/dev/null 2>&1; then
  nohup npm run dev -- --host 0.0.0.0 > .codespaces-logs/web.log 2>&1 &
fi
echo "D-rockin&rollin starting. API: :8000, Studio: :5173"
