#!/bin/sh
# Smoke test of a running tdmcp server: status, initialize, tools/list, get_context.
# Usage: scripts/smoke.sh [port]
set -e
PORT="${1:-40500}"
URL="http://127.0.0.1:$PORT"

call() {
  curl -sS -X POST "$URL/mcp" \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    -d "$1"
  echo
}

echo "== GET /"
curl -sS "$URL/?echo"; echo
echo "== initialize"
call '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"0"}}}'
echo "== tools/list"
call '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
echo "== get_context"
call '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_context","arguments":{}}}'
echo "== list_ops"
call '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"list_ops","arguments":{}}}'
