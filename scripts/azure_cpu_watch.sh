#!/usr/bin/env bash
# Lightweight Azure VM CPU, RAM, and Docker container watcher for Folia.
# Usage:
#   bash scripts/azure_cpu_watch.sh          # print once
#   bash scripts/azure_cpu_watch.sh 5        # refresh every 5 seconds
#   bash scripts/azure_cpu_watch.sh 5 12     # refresh every 5s, 12 samples

set -euo pipefail

INTERVAL="${1:-0}"
COUNT="${2:-0}"

sample_once() {
  local ts load_line mem_line cpu_line
  ts="$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
  load_line="$(cat /proc/loadavg 2>/dev/null | awk '{print $1", "$2", "$3}' || echo 'n/a')"
  mem_line="$(free -m 2>/dev/null | awk '/^Mem:/ {printf "%d/%d MB (%.1f%%)", $3, $2, ($3*100.0)/$2}' || echo 'n/a')"
  cpu_line="$(awk '/^cpu / {idle=$5+$6; total=$2+$3+$4+$5+$6+$7+$8; printf "%d %d", total, idle}' /proc/stat 2>/dev/null || echo '')"

  printf '\n=== Folia Azure VM Monitor [%s] ===\n' "$ts"
  printf 'Host Load (1m, 5m, 15m): %s | RAM: %s | vCPU: %s\n' "$load_line" "$mem_line" "$(nproc 2>/dev/null || echo '?')"

  if command -v docker >/dev/null 2>&1; then
    echo "--- Docker Containers ---"
    docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.PIDs}}' 2>/dev/null \
      || echo "(docker stats requires docker group or sudo)"
  fi

  echo "--- Top 5 CPU Processes ---"
  ps -eo pid,pcpu,pmem,rss,comm --sort=-pcpu 2>/dev/null | head -n 6 | awk 'NR==1{print $0} NR>1{printf "%-7s %5s%% %5s%% %7.1fMB  %s\n", $1, $2, $3, $4/1024, $5}'
}

if [[ "$INTERVAL" == "0" ]]; then
  sample_once
  exit 0
fi

i=0
while true; do
  sample_once
  i=$((i + 1))
  if [[ "$COUNT" != "0" && "$i" -ge "$COUNT" ]]; then
    break
  fi
  sleep "$INTERVAL"
done
