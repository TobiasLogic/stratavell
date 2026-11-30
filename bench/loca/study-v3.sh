#!/bin/bash
set -euo pipefail
L="${LOCA_ROOT:?set LOCA_ROOT to the LOCA working directory}"
UP="${LOCA_UPSTREAM:?set LOCA_UPSTREAM to the v3 copy of LOCA-bench}"
BIN="${STRATAVELL_BIN:?set STRATAVELL_BIN to the study binary}"
KEY="${FREEPROXY_KEY_FILE:?set FREEPROXY_KEY_FILE}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
lane="${1:?usage: study-v3.sh a|b}"
case "$lane" in
  a) pport=18081; sport=7077 ;;
  b) pport=18082; sport=7094 ;;
  *) echo "lane must be a or b" >&2; exit 2 ;;
esac

(cd "$UP" && sha256sum --check --quiet) <<'EOF' || { echo "the LOCA copy does not match the protocol" >&2; exit 2; }
166b1fd09452aaa6413861ae00e0a804d84e0473881ed3c1edda4edd0824d569  inference/stratavell_ctx.py
bb08d2386f416b2d3613f1dc0450c0f3a18c6d9f7e6e63518a840b13d4c25752  inference/run_react.py
0188f9351652d0c8894dae941a1789f42550b0548d2a91d1131696b2e1064581  gem/tools/mcp_server/config_loader.py
EOF
[ "$(git -C "$UP" rev-parse --short=7 HEAD)" = 8b6fac4 ] || { echo "the LOCA copy is not at 8b6fac4" >&2; exit 2; }
[ -z "$(git -C "$REPO" status --porcelain)" ] || { echo "the repository has uncommitted changes" >&2; exit 2; }
head=$(git -C "$REPO" rev-parse HEAD)
built=$("$BIN" version | python3 -I -c 'import json, sys; d = json.load(sys.stdin); print(d["commit"], str(d["modified"]).lower())')
[ "$built" = "$head false" ] || { echo "the binary ($built) is not a clean build of $head" >&2; exit 2; }

db="$L/work/v3-$lane-stratavell.db"
if [ -e "$db" ] && [ -z "${V3_RESUME:-}" ]; then echo "$db exists; set V3_RESUME=1 to continue a stopped lane" >&2; exit 2; fi
plog="$L/logs/nvproxy-v3-$lane.jsonl"
mkdir -p "$L/logs" "$L/work"

FREEPROXY_UPSTREAM=nvidia FREEPROXY_MIN_GAP=1.6 FREEPROXY_DAILY_CAP=20000 FREEPROXY_KEY_FILE="$KEY" FREEPROXY_LOG="$plog" \
  python3 -I "$HERE/freeproxy.py" "$pport" >> "$L/logs/nvproxy-v3-$lane.out" 2>&1 &
proxy=$!
"$BIN" serve -addr "127.0.0.1:$sport" -db "$db" -summarizer openai -summarizer-url "http://127.0.0.1:$pport/v1" -summarizer-model "$MODEL" >> "$L/logs/v3-$lane-server.log" 2>&1 &
server=$!
trap 'kill "$proxy" "$server" 2>/dev/null || true; wait 2>/dev/null || true' EXIT
echo "$proxy" > "$L/work/v3-$lane-proxy.pid"
echo "$server" > "$L/work/v3-$lane-server.pid"
{
  echo "lane=$lane"
  echo "started=$(date -u +%FT%TZ)"
  echo "repo_commit=$head"
  echo "binary=$BIN"
  echo "binary_sha256=$(sha256sum "$BIN" | cut -d' ' -f1)"
  echo "stratavell=$("$BIN" version | tr -d '\n ')"
  echo "loca_upstream=$UP"
  echo "upstream_diff_sha256=$(git -C "$UP" diff | sha256sum | cut -d' ' -f1)"
  echo "proxy_port=$pport"
  echo "server_port=$sport"
} >> "$L/work/V3_BUILD-$lane"
sleep 3

LOCA_ROOT="$L" LOCA_MODEL="$MODEL" FREEPROXY_PORT="$pport" FREEPROXY_LOG="$plog" FREEPROXY_DAILY_CAP=20000 \
STRATAVELL_URL="http://127.0.0.1:$sport" SCHEDULE_ORDER="order-v3-$lane.json" SCHEDULE_PREFIX=v3 SCHEDULE_PRIOR= \
LOCA_UPSTREAM="$UP" STRATAVELL_PY_CLIENT="$REPO/clients/python/src/stratavell" \
  python3 -I "$HERE/schedule.py"
