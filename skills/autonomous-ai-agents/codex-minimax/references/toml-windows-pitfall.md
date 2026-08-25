# Windows TOML Config Pitfall

## The Bug

`~/.codex/config.toml` on Windows fails to parse if it contains Windows-style
backslash paths as TOML string values.

**Error:**
```
Error loading config.toml:
C:\Users\Administrator\.codex\config.toml:17:15: missing escaped value, expected `b`, `e`, `f`, `n`, `r`, `\`, `"`, `x`, `u`, `U`
   |
17 | source = "\\\\?\\C:\\Users\\Administrator\\.codex\\.tmp\\bundled-marketplaces\\openai-bundled"
   |               ^
```

**Root cause:** TOML strings treat `\` as an escape introducer. `\U`, `\C`, `\U`
etc. are not valid TOML escape sequences, so the parser errors immediately.
The `\\?\` prefix (Windows extended-length path syntax) is especially problematic
because `\?` is also not a valid escape.

**Affected fields:** Any TOML string containing Windows paths — `[marketplaces]`,
`[projects]`, `[mcp_servers.node_repl]`, `command =`, `source =`, etc.

## The Fix

Replace all backslashes with forward slashes in path values:

```toml
# Wrong:
source = "C:\\Users\\Administrator\\.codex\\.tmp\\bundled-marketplaces\\openai-bundled"

# Correct:
source = "C:/Users/Administrator/.codex/.tmp/bundled-marketplaces/openai-bundled"
```

The same applies to `command` paths, `[projects]` directory keys, and any other
path-in-string values.

## Signs of the Problem

- `codex doctor` reports `✗ config — config could not be loaded`
- `codex exec` immediately exits with `Error loading config.toml`
- The config worked previously on the same machine (meaning it was likely edited
  manually and backslashes were reintroduced)

## OpenClaw-Managed Keys — Actual Behavior

Some machines show in `~/.codex/auth.json`:
```json
{ "auth_mode": "apikey", "OPENAI_API_KEY": "PROXY_MANAGED" }
```

The `PROXY_MANAGED` marker is intended to signal that the OpenClaw gateway
(`node.exe ... openclaw ... gateway --port 18789`) injects the real key at runtime.
**In practice the gateway injection does not work for the Codex CLI** — the key
must be explicitly placed in `config.toml` as `experimental_bearer_token`.

Symptom: `codex doctor` shows `✓ auth` but `codex exec` returns `401 Unauthorized`.

Fix: Put the real key directly in `~/.codex/config.toml`:
```toml
experimental_bearer_token = "sk-cp-REAL_KEY_HERE"
```

Verify with curl:
```bash
curl -s "https://api.minimaxi.com/v1/responses" \
  -H "Authorization: Bearer sk-cp-REAL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"minimax-m2.7","input":{"messages":[{"role":"user","content":"hi"}]}}'
# 200 = key works; 401 = key invalid
```
