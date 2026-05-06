#!/bin/bash
# SustainAgent — Start React + FastAPI
# Usage: ./start.sh        启动服务
#        ./start.sh stop   停止服务

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"

stop() {
    pkill -f "uvicorn backend.main:app" 2>/dev/null
    pkill -f "vite.*--host" 2>/dev/null
    echo "Services stopped."
}

if [ "$1" = "stop" ]; then
    stop
    exit 0
fi

# Stop existing instances first
stop

# Start FastAPI backend
echo "Starting FastAPI backend on :8001 ..."
.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8001 > /tmp/sustainagent-api.log 2>&1 &
API_PID=$!

# Start React frontend
echo "Starting React frontend on :5173 ..."
cd frontend
npx vite --host 0.0.0.0 --port 5173 > /tmp/sustainagent-ui.log 2>&1 &
UI_PID=$!
cd "$PROJECT_DIR"

# Wait for services to be ready
sleep 5

# Health check
if curl -s http://localhost:8001/api/health > /dev/null 2>&1; then
    echo "  API:      http://localhost:8001       (PID $API_PID)"
else
    echo "  API:      FAILED (check /tmp/sustainagent-api.log)"
fi

if curl -s http://localhost:5173 > /dev/null 2>&1; then
    echo "  Frontend: http://localhost:5173       (PID $UI_PID)"
else
    echo "  Frontend: FAILED (check /tmp/sustainagent-ui.log)"
fi

echo ""
echo "Open http://localhost:5173 in your browser."
echo "Stop with: ./start.sh stop"
