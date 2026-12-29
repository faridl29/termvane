#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
port="${1:-8000}"
if [ "$#" -ge 2 ]; then
  shift
  exec python3 app.py --host 127.0.0.1 --port "$port" "$@"
fi
exec python3 app.py --host 127.0.0.1 --port "$port"
