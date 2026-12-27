# Cross-tool proof — another agent (Claude Code) reads the same Meko datapack

Raven's agents are not the only MCP clients that can see its context. Because everything
lives in Meko behind one MCP endpoint, **any MCP client connected to the same Meko can
read the same datapack** — Claude Code, Cursor, Codex, Kiro, OpenCode, a custom client.

`scripts/cross_tool.sh` demonstrates it: it hands the locally installed **Claude Code**
CLI an MCP config pointing at the project-local Meko (`http://127.0.0.1:7777/mcp` +
client token) and asks it, in its own agent loop, to search `raven-intel`.

## Transcript (2026-12-27, local Meko 1.20261215.0)

Prompt given to Claude Code:

> You have the Meko MCP tools (server name meko). The datapack `raven-intel` holds confirmed
> fraud patterns. Create a conversation, search raven-intel with `context_search` for
> confirmed attacker patterns, and report the confirmed pattern names you found plus which
> Meko tool calls you made. Under 90 words.

Claude Code's answer (`claude -p --mcp-config … --allowedTools mcp__meko --max-turns 10`,
6 turns, 125.9 s):

> Found 5 confirmed attacker patterns in `raven-intel`:
>
> 1. **CARD-TESTING** (IR-2026-0318)
> 2. **ATO-SIMSWAP** (IR-2026-0412)
> 3. **ATO-PROFILE-RESET** (CASE-…-D-0027)
> 4. **DEVICE-FARM-ATO** (CASE-…-D-0011)
> 5. **NEW-DEVICE-ATO** (CASE-…-D-0009)
>
> **Meko tool calls:** `conversation_create` (session `raven-intel-patterns`) →
> `datapack_search` (found `raven-intel`, id `1a8f779c-…`) → `context_search`
> (datapack-scoped, query "confirmed attacker patterns") → `context_search`
> (query "CONFIRMED PATTERN prior incident case").

No permission denials were reported; the MCP handshake, tool discovery and all four tool
calls went through Meko's authenticated endpoint.

## Why this matters for the hackathon

- The brief's suggested client list (Claude, Cursor, Codex, any MCP client) is real here: switch
  the MCP URL to Meko Cloud (`https://mcp.mekodata.ai/mcp` + API key) and Claude Code reads
  the same Cloud datapacks Raven writes.
- The same works in reverse: anything Claude Code (or Cursor/Codex) stores in a shared Meko
  datapack via its own Meko tools becomes retrievable by Raven's agents — one datapack, many
  agents, many tools.
- The Raven console's datapack IDs and the Claude Code transcript line up: `raven-signals`
  and `raven-intel` in the sidebar are the same datapacks Claude Code searched.

## Reproduce

```bash
./scripts/meko.sh start          # local Meko on :7777, datapacks already seeded by the last run
./scripts/cross_tool.sh          # ~1–2 min; prints Claude Code's answer
./scripts/cross_tool.sh "what do we know about device dev-ab3250?"
```
