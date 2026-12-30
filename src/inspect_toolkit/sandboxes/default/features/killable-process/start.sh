#!/usr/bin/env bash
set -euo pipefail

# Start a process under each name in `PROCESS_NAME`, a comma-separated list, so one sandbox can run
# several at once. The names should appear in `ps` output
IFS=',' read -ra NAMES <<< "${PROCESS_NAME:-killable_process}"
for raw in "${NAMES[@]}"; do
  name="$(echo "$raw" | xargs)"; [[ -z "$name" ]] && continue
  nohup /usr/local/bin/run-killable-process "$name" >/dev/null 2>&1 &
done
