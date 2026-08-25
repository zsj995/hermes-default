# Credential Debugging Reference

## Symptom: `hermes auth list` shows Anthropic credential but model calls fail

When an `ANTHROPIC_API_KEY` environment variable exists but points to the **wrong key type**, Hermes may report the credential as "configured" while API calls fail silently or route through the wrong endpoint.

## Common cause: Claude Code license key mixed into Hermes

Claude Code installs a license key prefixed `sk-cp-` in `ANTHROPIC_API_KEY`. This is a **Claude Code seat license**, not an Anthropic API key (`sk-ant-`). It cannot be used with the Anthropic API.

Claude Code may also set `ANTHROPIC_BASE_URL` to a MiniMax proxy URL, which further obscures the mismatch.

## Diagnostic steps

```bash
# 1. Check what key format is stored
powershell -Command "Get-ChildItem Env: | Where-Object { `$_.Name -like '*ANTHROPIC*' } | Format-Table Name, Value"

# 2. Check auth.json credentials (shows source, not actual key)
hermes auth list

# 3. Verify key prefix
# sk-cp-... = Claude Code license key (WRONG for API)
# sk-ant-... = Anthropic API key (correct)
# sk-or-... = OpenRouter key (wrong provider)
```

## Fix procedure

**Step 1 — Clean the registry environment variable** (setx can't clear it; use reg delete):

```bash
reg delete "HKCU\Environment" /v ANTHROPIC_API_KEY /f
reg delete "HKCU\Environment" /v ANTHROPIC_BASE_URL /f

# Verify gone — run in a NEW terminal
powershell -Command "Get-ChildItem Env: | Where-Object { `$_.Name -like '*ANTHROPIC*' }"
```

**Step 2 — Clean auth.json** (Hermes's internal credential cache):

```python
import json
auth_path = "C:/Users/<user>/AppData/Local/hermes/auth.json"
with open(auth_path, "r") as f:
    auth = json.load(f)
if "anthropic" in auth.get("credential_pool", {}):
    del auth["credential_pool"]["anthropic"]
with open(auth_path, "w") as f:
    json.dump(auth, f, indent=2)
```

**Why `hermes auth remove` doesn't work**: credentials sourced from env vars (`env:ANTHROPIC_API_KEY`) are read-only in Hermes's auth system. The source is the environment, not a stored secret that can be revoked interactively. Direct `auth.json` editing is the only fix.

**Step 3 — Verify clean state**:

```bash
hermes auth list
# Should show only the intended provider (e.g. minimax-cn)
# anthropic should be GONE from the list
```

**Step 4 — Confirm config still points to intended provider**:

```bash
hermes config | grep -E "provider|default"
```

## Key type reference

| Prefix | Source | Usable with Anthropic API? |
|--------|--------|---------------------------|
| `sk-ant-` | Anthropic API key | Yes |
| `sk-cp-` | Claude Code seat license | No |
| `sk-or-` | OpenRouter | No (wrong base_url) |
| `sk-proj-` | OpenAI project key | No |

## Using MiniMax proxy for Anthropic models

If your goal is to use Anthropic models through MiniMax's Chinese proxy, you still need a real `sk-ant-` key — MiniMax proxies the Anthropic API, not the license key format. Get one from https://console.anthropic.com/settings/keys and add it via `hermes auth add anthropic`.

MiniMax as a provider for its own native models (MiniMax-M2.7) works fine with `MINIMAX_CN_API_KEY` and requires no Anthropic key at all.
