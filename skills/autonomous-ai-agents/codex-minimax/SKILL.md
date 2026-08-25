---
name: codex-minimax
description: "Configure OpenAI Codex CLI to use MiniMax M2/M2.7 models via OpenAI-compatible endpoint."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux, macos]
metadata:
  hermes:
    tags: [codex, minimax, openai-compatible, model-config]
    related_skills: [codex, claude-code, hermes-agent]
---

# Codex + MiniMax Setup

Codex CLI can be wired to MiniMax's OpenAI-compatible API instead of OpenAI.
MiniMax supports the `/v1/responses` endpoint that Codex uses.

## Use when

You have a MiniMax API key and want to run Codex with MiniMax-M2.7 or MiniMax-M2
as the underlying model, instead of OpenAI's models.

## Architecture: Two modes

This machine uses **Codex++ (CodexPlusPlus)**, a commercial local app that runs a proxy
server on a random high port and routes to MiniMax's cloud API. The `codex` npm CLI
is also installed and routes through the CodexPlusPlus proxy.

```
codex exec --model minimax-m2.7
    → Codex++ proxy (127.0.0.1:<RANDOM_PORT>/v1)
        → MiniMax cloud API
```

## Config file

Path: `~/.codex/config.toml`

```toml
model_provider = "CodexPlusPlus"

[model_providers.CodexPlusPlus]
name = "CodexPlusPlus"
wire_api = "responses"
requires_openai_auth = true
base_url = "http://127.0.0.1:<PORT>/v1"   # PORT = live proxy port (see below)
experimental_bearer_token = "sk-cp-YOUR_KEY_HERE"
model = "minimax-m2.7"
```

**Windows path rule: always use forward slashes (`/`) in all TOML string values
for file paths.** Backslash sequences like `C:\\Users\\...` or `\\\\?\\C:\\...` are invalid
TOML escapes and cause `Error loading config.toml: missing escaped value` at parse time.
See [references/toml-windows-pitfall.md][] for the full error transcript.

Only `experimental_bearer_token` is needed (carries the API key in the
`Authorization: Bearer` header); `api_key` is not used by Codex.

## Finding the live proxy port

Codex++ manager **listens on a random high port every time it restarts**
(e.g. 15721, 56979, 57321, 57696). Always scan to find it:

```bash
netstat -ano | grep LISTEN | grep "127.0.0.1"
# Look for ports in range 57300-57800 or 15721
```

Update `base_url` in config.toml with the current port, then restart the Codex++
manager process.

## Restarting the proxy

The proxy port stops responding periodically. To recover:

```bash
# Kill
taskkill /F /IM "codex-plus-plus-manager.exe"
taskkill /F /IM "codex-plus-plus.exe"

# Restart (allocates new random port)
start "" "C:/Users/Administrator/AppData/Local/Programs/Codex++/codex-plus-plus-manager.exe"
# Then re-scan ports via netstat
```

## Per-invocation model flag

The `model` field in `[model_providers.CodexPlusPlus]` is **not honored** by `codex exec`.
The CLI falls back to its internal model name unless you pass `-m`:

```bash
codex exec --model minimax-m2.7 "task description"
```

For interactive mode:
```bash
codex -m minimax-m2.7
```

## Known working model names

| Model name | Works? | Notes |
|------------|--------|-------|
| `minimax-m2.7` | ✅ | Maps to MiniMax-M2.7 |
| `MiniMax-M2.7` | ✅ | Alias for above |
| `minimax-m2` | ✅ | Maps to MiniMax-M2 |
| `MiniMax-Text-01` | ⚠️ | Different model (embedding/text) |
| `minimax-01` | ❌ | Not found |
| `abab6.5s-chat` | ❌ | Not found |

## Git repo requirement

Codex refuses to run outside a git repository. For scratch work:
```bash
cd /tmp && git init && echo "task" | codex exec --model minimax-m2.7
```

## What does NOT work

| Tool | Reason |
|------|--------|
| Claude Code (`claude` CLI) | Uses Anthropic native `/v1/messages` API. MiniMax does not implement this endpoint. No workaround. |
| Direct to `api.minimaxi.com` | ❌ DEPRECATED — this machine routes through Codex++ proxy instead. Do not use `https://api.minimaxi.com/v1` as base_url. |
| Hermes `openai-codex` provider | Uses Hermes-managed Codex OAuth — not the same as standalone Codex CLI config. |

## Performance

- MiniMax-m2.7 via Codex++ proxy: **~30 tokens/s** generation speed
- Network + API latency: ~22-35s for typical responses
- Model served by MiniMax cloud — not local GPU

## Windows Sandbox: File Writes Blocked

On Windows, Codex sandbox defaults to `read-only`. File creation/write commands fail with:
```
rejected: blocked by policy
```

Use `--sandbox danger-full-access` to disable sandboxing:

```bash
codex exec --model minimax-m2.7 --sandbox danger-full-access "Create hello.py"
```

Note: `--dangerously-bypass-hook-trust` only skips hook trust prompts — it does **not**
bypass the sandbox read-only restriction. The `--sandbox danger-full-access` flag is
required for actual file writes on Windows.

(For Linux, `--yolo` is the equivalent no-sandbox flag; it does not exist on Windows.)

## Verification

```bash
# 1. Find live port
netstat -ano | grep LISTEN | grep "127.0.0.1" | findstr /R "573.. 15721"

# 2. Quick connectivity test
echo "ping" | codex exec --model minimax-m2.7

# 3. Speed test (expect ~30 tokens/s)
echo "Write a 500-word explanation of photosynthesis." | codex exec --model minimax-m2.7
```
