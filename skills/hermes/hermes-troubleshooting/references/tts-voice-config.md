# TTS Voice Configuration Quick Reference

Companion to the **"TTS output is in the wrong language"** section of `hermes-troubleshooting`.

## Default voices per provider (as shipped)

| Provider | Default voice | Locale |
|---|---|---|
| `edge` | `en-US-AriaNeural` | en-US |
| `elevenlabs` | `pNInz6obpgDQGcFmaJgB` (Adam) | en |
| `openai` | `alloy` | en |
| `minimax` | `English_expressive_narrator` | en |
| `mistral` | `c69964a6-ab8b-4f8a-9465-ec0925096ec8` (Paul) | en |
| `gemini` | `Kore` | en |
| `xai` | `eve` | en |
| `piper` | `en_US-lessac-medium` | en-US |
| `neutts` | (uses ref_audio / ref_text) | — |
| `kittentts` | `Jasper` | en |

Every shipped default is English. Setting `tts.provider: <x>` alone will not change the spoken language — you must also set `tts.<provider>.voice`.

## Microsoft Edge (edge-tts) voice selection

Edge is the recommended default — free, no API key, broad language coverage. The voice name encodes locale + name + technology suffix:

```
<LOCALE>-<NAME>Neural
   |         |      |
   |         |      └─ "Neural" indicates the DNN-backed voice
   |         └──────── Given name (Xiaoxiao, Jenny, Ryan...)
   └────────────────── BCP-47 locale (zh-CN, ja-JP, en-GB...)
```

### Mandarin Chinese (zh-CN)

| Voice ID | Gender | Style notes |
|---|---|---|
| `zh-CN-XiaoxiaoNeural` | F | Standard pick — warm, clear, default for most use |
| `zh-CN-XiaoyiNeural` | F | Young, lively |
| `zh-CN-XiaomoNeural` | F | Emotional / story narration |
| `zh-CN-XiaoxuanNeural` | F | Steady, news-anchor |
| `zh-CN-XiaoruiNeural` | F | Mature |
| `zh-CN-XiaomengNeural` | F | Child |
| `zh-CN-YunxiNeural` | M | Young, casual |
| `zh-CN-YunjianNeural` | M | Sports / energetic |
| `zh-CN-YunyangNeural` | M | News / professional |
| `zh-CN-YunhaoNeural` | M | Mature |
| `zh-CN-YunfengNeural` | M | Story narration |
| `zh-CN-liaoning-XiaobeiNeural` | F | Northeastern accent |
| `zh-CN-shaanxi-XiaoniNeural` | F | Shaanxi accent |
| `zh-CN-sichuan-YunxiNeural` | M | Sichuan accent |

### Other locales (selected)

| Locale | Female | Male |
|---|---|---|
| zh-HK (Cantonese) | HiuMaanNeural | WanLungNeural |
| zh-TW (Taiwanese Mandarin) | HsiaoChenNeural, HsiaoYuNeural | YunJheNeural |
| ja-JP | NanamiNeural, AoiNeural | KeitaNeural, DaichiNeural |
| ko-KR | SunHiNeural, SeoHyeonNeural | InJoonNeural, HyunsuNeural |
| en-US | JennyNeural, AriaNeural, AnaNeural | GuyNeural, DavisNeural, TonyNeural |
| en-GB | SoniaNeural, BellaNeural | RyanNeural, AlfieNeural |

Full list (200+ voices, by locale/gender/style): run the script below.

## How to actually list every installed edge voice

The `edge-tts` package ships `edge-tts --list-voices`. From any Hermes shell:

```bash
# All voices
edge-tts --list-voices

# Just Chinese voices, filterable
edge-tts --list-voices | grep -i "zh-"
edge-tts --list-voices | grep "zh-CN" | grep "Female"

# Voices matching a language code
edge-tts --list-voices --voice-filter "zh-CN-XiaoxiaoNeural"
```

A copy-pasteable snippet that prints voices with locale, short name, and gender:

```bash
edge-tts --list-voices 2>/dev/null \
  | python -c "
import csv, sys
for row in csv.reader(sys.stdin):
    # columns: Name, ShortName, Gender, Locale, SuggestedCodec, FriendlyName, Status
    if len(row) < 4 or not row[1].endswith('Neural'):
        continue
    print(f\"{row[3]:<10} {row[2]:<6} {row[1]}\")
" | sort
```

## Setting a voice

```bash
# Always use hermes config set — direct edits to config.yaml are blocked
hermes config set tts.edge.voice zh-CN-XiaoxiaoNeural
hermes config get tts.edge.voice    # confirm before re-running TTS
```

For non-edge providers the key path is `tts.<provider>.<voice_field>`. Check the source for the exact field name — common variants:

| Provider | Voice config field | Example |
|---|---|---|
| edge | `tts.edge.voice` | `zh-CN-XiaoxiaoNeural` |
| openai | `tts.openai.voice` | `alloy`, `shimmer`, `echo` |
| elevenlabs | `tts.elevenlabs.voice_id` | `pNInz6obpgDQGcFmaJgB` |
| minimax | `tts.minimax.voice_id` | `Chinese (Mandarin)_Warm_Bright_Female` |
| mistral | `tts.mistral.voice_id` | UUID from Mistral dashboard |
| gemini | `tts.gemini.voice` | `Kore`, `Puck`, `Aoede`, ... |
| xai | `tts.xai.voice_id` | `eve`, `ara`, `leah`, ... |
| piper | `tts.piper.voice` | `zh_CN-huayan-medium` (after downloading the .onnx) |

## Diagnosing "the voice didn't change"

Symptom: ran `hermes config set`, ran `text_to_speech` again, still sounds the same.

| Cause | Check |
|---|---|
| Cached process holding old config | Restart the Hermes CLI / TUI / gateway — config is read at process start |
| Voice name typo | `hermes config get tts.<provider>.voice` should match exactly; `edge` is case-sensitive on the suffix (`...Neural` not `...neural`) |
| Provider is different from what you configured | `hermes config get tts.provider` — if you set `tts.edge.voice` but `tts.provider` is `openai`, the edge voice is ignored |
| Voice requires download (piper) | Piper voices need the `.onnx + .onnx.json` pair in the piper cache; missing files silently fall back |
| Rate limits / 429 on cloud provider | File comes back tiny or with a JSON error inside; check stderr from `text_to_speech` |

## Cloud Mandarin (higher quality than edge, when edge isn't enough)

| Provider | Mandarin voice | Notes |
|---|---|---|
| minimax | `Chinese (Mandarin)_Warm_Bright_Female` (speech-02-hd) | Free tier available; voice clones via reference audio |
| openai | `shimmer`, `nova` (gpt-4o-mini-tts) | Excellent prosody; ~$0.015/min |
| elevenlabs | `pMsjj...` etc. (multilingual_v2) | Best naturalness; clone your own |
| gemini | `Kore`, `Aoede` | Good prosody, 30 prebuilt voices |

For CLI TTS specifically (not the WeCom gateway pipeline), `edge` with `zh-CN-XiaoxiaoNeural` is the right default 90% of the time. Switch to cloud when you need emotion, voice cloning, or natural multi-speaker dialogue.
