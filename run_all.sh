#!/usr/bin/env bash
set -euo pipefail

# ========== Config ==========
MCP_PORT=${MCP_PORT:-7010}
AIRLINE_PORT=${AIRLINE_PORT:-7011}
ORCH_PORT=${ORCH_PORT:-7012}

MCP_HEALTH=${MCP_HEALTH:-http://127.0.0.1:${MCP_PORT}/mcp/tools}
AIRLINE_HEALTH=${AIRLINE_HEALTH:-http://127.0.0.1:${AIRLINE_PORT}/.well-known/agent.json}
ORCH_HEALTH=${ORCH_HEALTH:-http://127.0.0.1:${ORCH_PORT}/.well-known/jwks.json}

# ========== Helpers ==========
msg() { printf "[1;34m[run][0m %s
" "$*"; }
err() { printf "[1;31m[err][0m %s
" "$*" >&2; }

require() {
  if ! command -v "$1" >/dev/null 2>&1; then
    err "Missing required command: $1"; exit 1; fi
}

kill_by_pidfile() {
  local pidfile=$1
  if [[ -f $pidfile ]]; then
    local pid
    pid=$(cat "$pidfile" || true)
    if [[ -n ${pid:-} ]] && kill -0 "$pid" 2>/dev/null; then
      msg "Killing PID $pid from $pidfile"; kill "$pid" || true; sleep 0.5
      if kill -0 "$pid" 2>/dev/null; then msg "Force kill $pid"; kill -9 "$pid" || true; fi
    fi
    rm -f "$pidfile"
  fi
}

kill_by_port() {
  local port=$1
  # lsof may not exist everywhere; fallback to fuser if needed
  if command -v lsof >/dev/null 2>&1; then
    local pids
    pids=$(lsof -ti tcp:"$port" || true)
    if [[ -n $pids ]]; then
      msg "Killing processes on port $port: $pids"; kill $pids || true; sleep 0.5
      # force if still present
      pids=$(lsof -ti tcp:"$port" || true)
      [[ -n $pids ]] && kill -9 $pids || true
    fi
  elif command -v fuser >/dev/null 2>&1; then
    fuser -k -n tcp "$port" || true
  fi
}

wait_for() {
  local url=$1; local tries=${2:-60}
  for ((i=1; i<=tries; i++)); do
    if curl -skf "$url" >/dev/null 2>&1; then return 0; fi
    sleep 0.5
  done
  return 1
}

start_service() {
  local name=$1; shift
  local port=$1; shift
  local health=$1; shift
  local pidfile=$1; shift
  local logfile=$1; shift
  local cmd=("$@")

  # Clean previous
  kill_by_pidfile "$pidfile"
  kill_by_port "$port"

  msg "Starting $name on :$port"
  # Use python -m uvicorn to ensure venv interpreter
  nohup "${cmd[@]}" >"$logfile" 2>&1 &
  echo $! > "$pidfile"

  if ! wait_for "$health" 60; then
    err "$name failed to become healthy at $health; see $logfile"; exit 1
  fi
  msg "$name is healthy (pid $(cat "$pidfile"))"
}

# ========== Bootstrap ==========
# activate venv if present
if [[ -d .venv ]]; then source .venv/bin/activate; fi

# Load .env if exists
if [[ -f .env ]]; then set -a; source .env; set +a; fi

require python
require curl

# Ensure uvicorn available via python -m
python - <<'PY'
import importlib.util, sys
spec = importlib.util.find_spec('uvicorn')
if spec is None:
    sys.exit(1)
PY
if [[ $? -ne 0 ]]; then err "uvicorn not installed in this environment"; exit 1; fi

# ========== Start services ==========
mkdir -p logs

start_service "MCP Server"    "$MCP_PORT"    "$MCP_HEALTH"    .pid_mcp   logs/mcp.log   python -m uvicorn mcp_server.app:app --port "$MCP_PORT" --reload
start_service "Airline Agent"  "$AIRLINE_PORT" "$AIRLINE_HEALTH" .pid_airline logs/airline.log python -m uvicorn airline_agent.app:app --port "$AIRLINE_PORT" --reload
start_service "Orchestrator"   "$ORCH_PORT"   "$ORCH_HEALTH"   .pid_orch  logs/orch.log  python -m uvicorn orchestrator.app:app --port "$ORCH_PORT" --reload

msg "All services up. Test with: python orchestrator/orchestrator.py"
msg "To stop: xargs -r kill < <(cat .pid_mcp .pid_airline .pid_orch 2>/dev/null) && rm -f .pid_*"