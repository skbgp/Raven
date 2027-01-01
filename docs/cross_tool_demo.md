# Reading Raven cases from Claude Code

This transcript shows what a second MCP client could retrieve from Raven’s local Meko
instance after the signature shift. It was recorded on December 27. The
[January benchmark](BENCHMARK.md) used separate, temporary datapacks for each seed.
The [saved comparisons](learned-cases.json) preserve the ten citations that changed a payment action.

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

## What the search found

Two records came from the incident library. Three came from payments during the shift.
The case references in the last three results let an analyst compare the retrieved text
with the [original shift](../backend/raven/data/demo_run.json).

## Reproduce

```bash
./scripts/meko.sh start          # local Meko on :7777, datapacks already seeded by the last run
./scripts/cross_tool.sh          # ~1–2 min; prints Claude Code's answer
./scripts/cross_tool.sh "what do we know about device dev-ab3250?"
```
