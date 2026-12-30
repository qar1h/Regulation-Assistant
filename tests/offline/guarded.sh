#!/bin/bash
# guarded.sh LABEL python-args...   Python, only with the S9 offline guard: no model, no connection, no evaluation data.
cd "$(dirname "$0")/../.." || exit 9
R=$(pwd -W 2>/dev/null || pwd)
export PYTHONPATH="$R/tests/offline/guard;$R" GUARD_LOG="${GUARD_LOG:-$R/data/benchmark/s9/guard.log}" GUARD_SUITE="$1" PYTHONUTF8=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1; shift
mkdir -p "$(dirname "$GUARD_LOG")"
venv/Scripts/python -c "
import sitecustomize as G, socket, sys
sys.exit(not (getattr(G, 'S9_GUARD', None) == 's9-offline-guard-1' and socket.socket.connect is G._c))" || { echo "NO GUARD"; exit 9; }
exec venv/Scripts/python "$@"
