#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║       Document Translator            ║"
echo "╚══════════════════════════════════════╝"
echo ""

# ── Backend ────────────────────────────────────────────────────────────────
cd "$ROOT/backend"

if [ ! -d "venv" ]; then
  echo "Creating Python virtual environment…"
  python3 -m venv venv
fi

source venv/bin/activate

echo "Installing / verifying Python dependencies…"
pip install -q -r requirements.txt

echo "Starting backend on http://localhost:8000"
uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

# ── Frontend ───────────────────────────────────────────────────────────────
cd "$ROOT/frontend"

if [ ! -d "node_modules" ]; then
  echo "Installing frontend dependencies…"
  npm install
fi

echo "Starting frontend on http://localhost:5173"
npm run dev &
FRONTEND_PID=$!

# ── Ready ──────────────────────────────────────────────────────────────────
echo ""
echo "  Backend  →  http://localhost:8000"
echo "  Frontend →  http://localhost:5173"
echo ""
echo "  Press Ctrl+C to stop both servers."
echo ""

trap 'echo "Shutting down…"; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null' EXIT INT TERM
wait
