#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
export PYTHONPATH="$ROOT_DIR"

if [ ! -f ".env" ]; then
  echo "[OpsMemory] Warning: .env file not found. Copy .env.example to .env and add HINDSIGHT_API_KEY + GROQ_API_KEY."
fi

PYTHON_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
elif ! command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

echo "[OpsMemory] Starting FastAPI backend on http://127.0.0.1:8000 ..."
"$PYTHON_BIN" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

cleanup() {
  if kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
    echo ""
    echo "[OpsMemory] Stopping FastAPI backend (PID $BACKEND_PID)..."
    kill "$BACKEND_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

sleep 2
echo "[OpsMemory] Starting Streamlit Command Center on http://localhost:8501 ..."
"$PYTHON_BIN" -m streamlit run frontend/app.py --server.port 8501 --server.address 127.0.0.1
