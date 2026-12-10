#!/usr/bin/env bash
#
# Stop what start.sh started, and nothing else.
#
# PostgreSQL is left running: this script did not start it, and stopping a
# database service somebody else may be using is not its business.

set -uo pipefail
cd "$(dirname "$0")/.."

stopped=0
for name in api web; do
  pidfile=".run/${name}.pid"
  [ -f "$pidfile" ] || continue
  pid="$(cat "$pidfile")"
  if kill -0 "$pid" 2>/dev/null; then
    # The dev servers spawn children; take the group down with them.
    kill -TERM -- "-$(ps -o pgid= "$pid" | tr -d ' ')" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
    printf '  stopped %s (pid %s)\n' "$name" "$pid"
    stopped=1
  fi
  rm -f "$pidfile"
done

[ "$stopped" -eq 1 ] || printf '  nothing was running\n'
printf '  PostgreSQL left alone\n'
