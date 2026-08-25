# WeCom Voice Chat - Reference Notes

Session-specific details and workarounds for WeCom voice configuration.

## Known Working Configuration (2026-08-25)

### Provider Setup
- **TTS**: MiniMax (`speech-02-hd`, `female-shaonv` — see SKILL.md note about old `Chinese_female_Warm` ID)
- **STT**: Groq (`whisper-large-v3-turbo`)
- **Bot**: WeCom AI Bot with WebSocket gateway

### Credentials Location
```
~/.hermes/.env
```
```
WECOM_BOT_ID=aibQUSqPsE_YSZ46_Tl0Uq0TyZmP8EahI_N
WECOM_SECRET=YWtEQcBPs8xCBKxrqhUa0lPQZ7QVrQYKQrA4NB7VZ0w
```

### Config Path (Windows)
```
C:\Users\Administrator\AppData\Local\hermes\profiles\agnes\config.yaml
```

## Common Issues

### Issue: Gateway won't restart from inside
**Symptom**: `hermes gateway restart` returns "Blocked: command or referenced script cannot restart or stop the gateway from inside the gateway process"
**Fix**: Run from a separate terminal window, not inside the Hermes gateway process.

### Issue: Bot credentials not taking effect
**Symptom**: WeCom bot not connecting after config change
**Fix**: Restart gateway, verify with `hermes doctor | grep wecom`

### Issue: Voice not working after config
**Symptom**: Tools disabled or voice commands not responding
**Fix**: 
```bash
hermes tools enable tts stt
hermes config get voice --json  # Verify auto_tts: true
```

## Provider Comparison for Chinese Voice

| Provider | Chinese TTS | Notes |
|----------|-------------|-------|
| MiniMax | ✅ Good | Native Chinese support, multiple voices |
| Edge TTS | ✅ Free | Azure voices, requires no API key |
| ElevenLabs | ⚠️ Limited | Better for English, Chinese ok but not great |
| OpenAI | ✅ Good | gpt-4o-mini-tts supports Chinese |

## Voice Commands Reference

```
/voice on      # Enable voice-to-voice mode
/voice tts     # Always read responses aloud
/voice off     # Disable voice features
```

## Testing Voice

1. Send voice message in WeCom to bot
2. Verify STT transcription appears
3. Bot responds with text + audio
4. Check gateway logs for voice processing errors

### Tip: How to look up the currently active bot ID
Don't trust memory or older docs — the bot ID rotates. To confirm what is
actually wired up right now:
```bash
grep -i -E "wecom|wechat" "C:/Users/Administrator/AppData/Local/hermes/.env"
grep -i -E "wecom|wechat" "C:/Users/Administrator/AppData/Local/hermes/config.yaml"
```
The `.env` file is the canonical home (`WECOM_BOT_ID` / `WECOM_SECRET`).

### Tip: Bot ID rotation history
- 2026-08-25: rotated to `aibQUSqPsE_YSZ46_Tl0Uq0TyZmP8EahI_N` (previous
  `aibAws6Kad_DW99TzdAZYNMFG8Kf6cjWjuT` abandoned).
