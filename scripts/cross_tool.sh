#!/usr/bin/env bash
# Raven · cross-tool proof — any MCP client reads the same datapack
#
# Connects Claude Code (the `claude` CLI on this machine) to the project-local Meko MCP
# endpoint and asks it to search raven-intel with Meko's own tools (conversation_create →
# datapack_search → context_search). No Meko state is prepared for it: the same datapack
# the Raven agents write is simply visible to another agent over one MCP endpoint.
#
#   ./scripts/cross_tool.sh                       # default question (confirmed patterns)
#   ./scripts/cross_tool.sh "what do we know about device dev-ab3250?"
#
# Takes ~1–2 minutes (Claude Code runs its own agent loop). Requires the `claude` CLI
# logged in, and local Meko running (./scripts/meko.sh start).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
"$ROOT/scripts/meko.sh" start >/dev/null
TOKEN="$(cat "$ROOT/.meko-data/client.token")"
CFG="$(mktemp -t raven-mcp-XXXXXX).json"
trap 'rm -f "$CFG"' EXIT
printf '{"mcpServers":{"meko":{"type":"http","url":"http://127.0.0.1:7777/mcp","headers":{"Authorization":"Bearer %s"}}}}' "$TOKEN" > "$CFG"

QUESTION="${1:-You have the Meko MCP tools (server name meko). The datapack raven-intel holds confirmed fraud patterns. Create a conversation, search raven-intel with context_search for confirmed attacker patterns, and report the confirmed pattern names you found plus which Meko tool calls you made. Under 90 words.}"

echo "▸ asking Claude Code (via Meko MCP -> http://127.0.0.1:7777/mcp)…"
echo "$QUESTION" | claude -p --mcp-config "$CFG" --allowedTools "mcp__meko" --max-turns 10
