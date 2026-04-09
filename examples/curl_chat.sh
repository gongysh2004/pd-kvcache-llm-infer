#!/usr/bin/env bash
# T032: example calls (gateway default :8000)
set -euo pipefail
BASE="${BASE_URL:-http://127.0.0.1:8000}"
MODEL="${MODEL_ID:-default}"

echo "=== non-stream ==="
curl -sS "$BASE/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}],\"max_tokens\":32,\"stream\":false}" | head -c 800
echo ""

echo "=== stream (first lines) ==="
curl -sSN "$BASE/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Hi\"}],\"max_tokens\":24,\"stream\":true}" | head -n 15
