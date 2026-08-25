# WeCom Voice Chat Configuration Notes

## Session Learnings (2026-08-24)

### Voice + Text Simultaneous Delivery

**Current Behavior**: With `auto_tts: true`, Hermes sends TWO separate messages to WeCom:
1. Text message (Markdown, up to 4000 chars)
2. Voice message (audio file attachment, MP3 format)

**Reason**: WeCom only supports native voice bubbles for AMR format. MiniMax TTS outputs MP3, which gets sent as a file attachment.

### PR #73508 - Caption Support
Newer Hermes versions include PR #73508 which adds platform-aware auto-TTS delivery with captions. This allows voice messages to include text captions in a single message.

**Check your version**:
```bash
hermes --version
```

**Update if needed**:
```bash
hermes update
```

### Configuration Verified Working
```bash
# Enable voice tools
hermes tools enable tts stt

# Set providers
hermes config set tts.provider minimax
hermes config set stt.provider groq

# Configure WeCom bot
hermes config set platforms.wecom.extra.bot_id "aibAws6Kad_DW99TzdAZYNMFG8Kf6cjWjuT"
hermes config set platforms.wecom.extra.secret "DRHqNbAOASReucKUEDoYsKVXRM9XiBU1A3oWTk2PYzB"

# Verify auto_tts is enabled
hermes config get voice --json  # Should show auto_tts: true
```

### Gateway Restart
After changing voice/platform config, restart gateway from OUTSIDE the Hermes process:
```bash
# Run from a SEPARATE terminal, NOT inside Hermes gateway
hermes gateway restart
```

Cannot restart from inside the gateway process — it will kill itself before completing.

### Credential Storage Options
Credentials can go in EITHER location:
- `~/.hermes/.env`: `WECOM_BOT_ID=...`, `WECOM_SECRET=...`
- `config.yaml` under `platforms.wecom.extra`: `bot_id` and `secret` keys

Both methods work. config.yaml is easier to version-control; .env is better for secrets.

### Troubleshooting
1. Check toolsets enabled: `hermes tools list | grep -E "tts|stt"`
2. Verify credentials: `hermes doctor | grep -E "MiniMax|Groq"`
3. Test voice commands: `/voice on`, `/voice tts`, `/voice off`
4. Check WeCom connection: `hermes doctor | grep wecom`

## Related Skills
- `wecom-voice-chat` — Full voice configuration guide (user-owned, not editable)
- `hermes-troubleshooting` — General troubleshooting (user-owned, not editable)
