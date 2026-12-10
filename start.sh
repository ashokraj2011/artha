#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Starting NIFTY Swing Radar..."
echo "Backend: http://127.0.0.1:8000"
echo "Frontend: http://localhost:5173"

# Start FastAPI backend
(
  cd "$ROOT_DIR/backend"
  ./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

# Start Vite frontend
(
  cd "$ROOT_DIR/frontend"
  npm run dev -- --host 127.0.0.1 --port 5173
) &
FRONTEND_PID=$!

trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true' EXIT INT TERM
wait
