---
name: wecom-voice-chat
description: "Configure WeCom (企业微信) voice chat in Hermes Agent — TTS/STT setup, bot credentials, and troubleshooting."
version: 1.0.0
author: Hermes Agent
platforms: [windows]
tags: [wecom, voice, tts, stt, enterprise-wechat, configuration]
---

# WeCom Voice Chat Configuration

Configure Hermes Agent for voice chat via Enterprise WeChat (企业微信) bots.

## Quick Reference

```bash
# Enable voice tools
hermes tools enable tts stt

# Set TTS provider (MiniMax recommended for Chinese)
hermes config set tts.provider minimax

# Set STT provider (Groq or local)
hermes config set stt.provider groq

# Configure WeCom bot credentials
hermes config set platforms.wecom.extra.bot_id "YOUR_BOT_ID"
hermes config set platforms.wecom.extra.secret "YOUR_SECRET"

# Verify configuration
hermes config get platforms.wecom --json
hermes doctor
```

## Configuration Steps

### 1. Enable Voice Toolsets
```bash
hermes tools enable tts stt
```

### 2. Configure TTS (Text-to-Speech)
Recommended: MiniMax for Chinese voice quality
```yaml
tts:
  provider: minimax
  minimax:
    model: speech-02-hd
    voice_id: female-shaonv  # tested valid; for male use male-qn-jingying
```

> ⚠️ The voice IDs `Chinese_female_Warm` / `Chinese_male_Warm` shown in older
> docs are NOT accepted by the MiniMax TTS API — they return code 2054
> "voice id not exist". Use the short-hyphen form (e.g. `female-shaonv`,
> `male-qn-jingying`) returned by `GET /v1/voice/list`. Other known-good
> IDs: `female-yujie`, `male-qn-qingse`, `presenter_male`,
> `audiobook_male_1`, `audiobook_female_1`.

### 3. Configure STT (Speech-to-Text)
Options:
- `groq` — Fast, free tier available (`GROQ_API_KEY`)
- `local` — Offline with faster-whisper (requires install)
- `openai` — Paid (`VOICE_TOOLS_OPENAI_KEY`)

```yaml
stt:
  enabled: true
  provider: groq
  language: zh
```

### 4. Configure WeCom Bot
Add to `config.yaml`:
```yaml
platforms:
  wecom:
    enabled: true
    extra:
      bot_id: "your-bot-id"
      secret: "your-secret"
```

Or use CLI:
```bash
hermes config set platforms.wecom.extra.bot_id "aibQUSqPsE_YSZ46_Tl0Uq0TyZmP8EahI_N"
hermes config set platforms.wecom.extra.secret "YWtEQcBPs8xCBKxrqhUa0lPQZ7QVrQYKQrA4NB7VZ0w"
```

### 5. Voice Settings
```yaml
voice:
  record_key: ctrl+b
  submit_mode: direct
  max_recording_seconds: 120
  auto_tts: true  # Auto-read responses
  beep_enabled: true
  barge_in: true
```

## Credential Storage

**Important**: Bot credentials go in `~/.hermes/.env`, NOT `config.yaml`:
```bash
WECOM_BOT_ID=your-bot-id
WECOM_SECRET=your-secret
```

## Troubleshooting

### Gateway Restart Required
After changing voice or platform config, restart gateway:
```bash
# Run from OUTSIDE Hermes (separate terminal)
hermes gateway restart
```

Cannot restart from inside the gateway process — it will kill itself before completing.

### Voice Not Working?
1. Check toolsets are enabled: `hermes tools list | grep -E "tts|stt"`
2. Verify credentials: `hermes doctor | grep -E "MiniMax|Groq"`
3. Test voice commands: `/voice on`, `/voice tts`, `/voice off`

### WeCom Not Connecting?
1. Verify Bot ID and Secret are correct
2. Check gateway is running: `hermes doctor | grep "wecom"`
3. Restart gateway after credential changes

## Provider Options

| Feature | Groq | OpenAI | MiniMax | Local |
|---------|------|--------|---------|-------|
| STT | ✅ Free tier | ✅ Paid | ❌ | ✅ Offline |
| TTS | ❌ | ✅ Paid | ✅ Chinese voices | ✅ Free |
| Speed | Fast | Fast | Medium | Variable |
| Quality | Good | Excellent | Good | Good |

## Notes

- Voice messages from WeCom are auto-transcribed
- Responses are auto-read aloud when `auto_tts: true`
- Chinese voice: use `female-shaonv` / `male-qn-jingying` (NOT the older
  `Chinese_female_Warm` naming — that ID no longer exists in the MiniMax API)
- Requires MiniMax API key (`MINIMAX_CN_API_KEY` for mainland China endpoint) for TTS

## Pitfalls (last verified 2026-08-25)

### `hermes config set` writes to the GLOBAL config, not the active profile
`hermes config path` → `C:\Users\Administrator\AppData\Local\hermes\config.yaml`
`hermes config get tts` reads the profile's `zsj/config.yaml` first, then
falls back to the global config. A successful `set` may not show in `get`
because the profile overrides it. To apply to the active profile too,
edit `C:\Users\Administrator\AppData\Local\hermes\profiles\<active>\config.yaml`
directly, or run `hermes config edit` (opens the global one).

### `stt.provider` warns "saved anyway" — this is harmless
Hermes validates known keys but still writes the value. STT provider still
works after restart.

### WeCom bot credentials go to `~/.hermes/.env`, NOT config.yaml
The skill recommends `hermes config set platforms.wecom.extra.{bot_id,secret}`
which writes to config.yaml — this also works because Hermes bridges extras
into the env at runtime. But the canonical home is the `.env` file.
