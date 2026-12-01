#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

REPO_DIR="${OAP_HOME_REPO:-$HOME/on-any-postcode}"
ENV_FILE="${OAP_HOME_ENV:-$HOME/.config/oap/home-node.env}"
MODE="${1:---local-private}"
VENV_DIR="${OAP_HOME_VENV:-$REPO_DIR/.venv}"

[[ -d "$REPO_DIR/.git" ]] || { echo "OAP Home Node refused: repository missing at $REPO_DIR" >&2; exit 2; }
if [[ "$MODE" == "--bridge" || -n "${OAP_HOME_ENV:-}" ]]; then
  [[ -f "$ENV_FILE" ]] || { echo "OAP Home Node refused: private environment file missing at $ENV_FILE" >&2; exit 2; }
fi
[[ -x "$VENV_DIR/bin/python" ]] || { echo "OAP Home Node refused: Python environment missing at $VENV_DIR" >&2; exit 2; }

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

cd "$REPO_DIR"
export OAP_WORKER_ID="${OAP_WORKER_ID:-termux-$(hostname 2>/dev/null || echo android)}"
export OAP_ENV_REVISION="$(git rev-parse HEAD 2>/dev/null || echo termux-unknown)"

# Local-only operation uses the original bounded organism worker, not the
# outbound inference bridge. Keep the existing legacy supervisor available
# only through an explicit operator selection.
case "${1:---local-private}" in
  --local-private|--local-status)
    [[ $# -le 1 ]] || exit 2
    export OAP_SURFACE_ROLE=local-private OAP_PUBLIC_ISOLATION=false
    export OAP_INFERENCE_OFFLINE_ONLY=1 OAP_INFERENCE_COMPATIBILITY_FALLBACK=0
    export OAP_HOME_NODE_BRIDGE_ENABLED=0
    unset OAP_SMI_GITHUB_READ_TOKEN OAP_HOME_NODE_BRIDGE_SECRET OAP_HOME_NODE_BRIDGE_URL
    unset RENDER_GIT_COMMIT
    umask 077
    state_dir="${OAP_HOME_STATE:-$HOME/.local/state/oap-home-node}"
    if [[ "$MODE" == "--local-private" ]]; then
      command -v flock >/dev/null 2>&1 || { echo "Local worker refused: flock unavailable" >&2; exit 2; }
      mkdir -p "$state_dir"
      exec 9>"$state_dir/local-organism.lock"
      flock -n 9 || { echo "Local organism already running; existing worker untouched" >&2; exit 2; }
    fi
    "$VENV_DIR/bin/python" - "$state_dir/workers.json" "$MODE" <<'PY'
import ipaddress
import json
import os
import sys
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict
from mission_control import postgres_db
from mission_control.organism_runtime import runtime_status

def blocked(reason):
    raise SystemExit("Local organism refused: " + reason)

state = Path(sys.argv[1])
if sys.argv[2] == "--local-private" and state.exists():
    try:
        pid = int(json.loads(state.read_text())["supervisor_pid"])
        if pid > 0:
            os.kill(pid, 0)
            blocked("existing supervisor is active; do not start a second worker")
    except ProcessLookupError:
        pass
    except (OSError, ValueError, TypeError, KeyError):
        blocked("existing supervisor state could not be verified")

try:
    cfg = conninfo_to_dict(postgres_db._database_url())
    if not cfg or cfg.get("service") or os.environ.get("PGSERVICE"):
        blocked("explicit local database connection required")
    # Reject external hosts, service aliases and implicit libpq destination.
    host = cfg.get("host", "")
    if host not in {"127.0.0.1", "::1"}:
        blocked("database host must be an explicit loopback address")
    address = cfg.get("hostaddr") or os.environ.get("PGHOSTADDR")
    if address and not ipaddress.ip_address(address).is_loopback:
        blocked("database address is not local")
except Exception:
    blocked("local database configuration invalid")
status = runtime_status()
if not status.get("schema_ready"):
    blocked(str(status.get("error") or "runtime schema not ready"))
if sys.argv[2] == "--local-status":
    from mission_control.organism_runtime import latest_health_receipt

    print(json.dumps({
        "mode": "local-private",
        "runtime": status,
        "health_receipt": latest_health_receipt() if status.get("schema_ready") else None,
        "independent_certification": False,
    }, indent=2))
    raise SystemExit(0 if status.get("schema_ready") else 2)
if status.get("worker_fresh"):
    blocked("an active worker heartbeat already exists")
print("Local runtime schema verified; starting bounded organism worker.")
PY
    [[ "$MODE" != "--local-status" ]] || exit 0
    termux-wake-lock >/dev/null 2>&1 || true
    trap 'termux-wake-unlock >/dev/null 2>&1 || true' EXIT
    # Keep the lock and wake lock until the foreground worker exits.
    "$VENV_DIR/bin/python" -m mission_control.organism_worker
    exit
    ;;
  --bridge) [[ $# -eq 1 ]] || exit 2 ;;
  *) echo "Usage: termux_home_node_run.sh [--local-private|--local-status|--bridge]" >&2; exit 2 ;;
esac

termux-wake-lock >/dev/null 2>&1 || true
cleanup() {
  termux-wake-unlock >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

exec "$VENV_DIR/bin/python" "$REPO_DIR/scripts/oap_home_node_supervisor.py"
