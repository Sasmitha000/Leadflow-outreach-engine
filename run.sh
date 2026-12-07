#!/bin/bash
# High-Speed Lead Generation & Outreach Engine Startup Script
cd "$(dirname "$0")"

echo "=========================================================="
echo "  🚀 Starting LeadFlow: Lead Gen & Multi-Channel Engine   "
echo "=========================================================="

# Deactivate any active Anaconda environment to prevent x86 conflicts
if command -v conda &> /dev/null; then
    conda deactivate 2>/dev/null
fi
unset PYTHONHOME
unset PYTHONPATH

# Port: 8000 by default, or LEADFLOW_PORT=8010 ./run.sh
PORT="${LEADFLOW_PORT:-8000}"
# Never kill whatever else is running on the port (it may be another of your apps).
if lsof -ti :"$PORT" >/dev/null 2>&1; then
    echo "Port $PORT is already in use by another program."
    echo "Stop it first, or start LeadFlow on another port:  LEADFLOW_PORT=8010 ./run.sh"
    exit 1
fi

echo "Dashboard running at: http://localhost:$PORT"
echo "Opening browser in 2 seconds..."
echo "Press Ctrl+C to stop."
echo "=========================================================="

# Automatically open the browser
(sleep 2 && open "http://localhost:$PORT") &

# Force native Apple Silicon ARM64 execution
exec arch -arm64 ./venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
