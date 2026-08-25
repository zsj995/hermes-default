# vision_analyze — Provider-Specific Quirks (minimax-cn)

Observed behavior when the active model is **MiniMax-M3** served via
**minimax-cn** during the conversation of 2026-08-17. Capture this for future
sessions; verify against current behavior before relying on it.

## Diagnosis from that session

- The active model did **not** have native vision. `vision_analyze` was routing
  to a cloud auxiliary vision model.
- That auxiliary model returned accurate, detailed descriptions when it worked
  (e.g. correctly identified a minky fabric sample and answered "lemon yellow"
  for the upper-left corner of one specific image).
- It then started failing repeatedly for unrelated images in the same session —
  529 overloads, then silent "I can't see the image" responses with `success: true`.

## Quirk 1: Hourly-peak 529 cluster

The provider returns HTTP 529 with Chinese messages:

- "当前服务集群负载较高，请稍后重试，感谢您的耐心等待。 (2064)"
- "当前为整点高峰时段，服务器短暂繁忙，通常 1-5 分钟内恢复。请稍后重试 (2064)"

The 2064 sub-code and the wording indicate a load-shedding policy at the top of
each hour. **Back-to-back retries within the same minute are futile** — the
cluster stays hot for several minutes. If two retries within 60s both return
529, switch strategy.

## Quirk 2: success=true but no image received

```json
{
  "success": true,
  "analysis": "您好！很抱歉，我在这条消息中并没有看到您所提到的图片..."
}
```

The auxiliary model itself reports it didn't get the image bytes. This is NOT
a path problem (the same path worked moments earlier in the same session).
Most likely cause: the auxiliary service's image-pickup step failed after the
overload event. Don't trust `success: true` as proof of vision — always read
the `analysis` content.

## Quirk 3: Path character gotcha — full-width underscore

The user keeps images in `D:\PIC＿Desktop\`. Note the underscore between PIC
and Desktop is **full-width** (U+FF3F `＿`), not half-width (U+005F `_`).

If you copy-paste the path with a half-width underscore, `ls` will report
"no such file or directory" — but the directory does exist. Always verify
with `ls -la` (or `search_files target=files`) before trusting a path string
that contains CJK-looking characters.

Use forward slashes for `vision_analyze` on Windows:

```
✅ D:/PIC＿Desktop/foo.jpg
❌ D:\PIC＿Desktop\foo.jpg     # often rejected
❌ file:///D:/PIC＿Desktop/foo.jpg  # rejected
```

## Quirk 4: Auxiliary vs native — how to tell

In a native-vision session, the image bytes would attach to MY context and
I'd describe the image in my own voice in the same turn.

In an auxiliary-vision session, I receive only the `analysis` text field as
tool output — the image never enters my context.

Reliable test:

1. Call `vision_analyze` on a memorable image.
2. **In the next assistant turn, without calling the tool again**, ask
   "what was in that image I just sent you?"
3. If I can describe it from memory → native vision.
4. If I say I don't have any image → auxiliary (or failure).

## Quirk 5: Stability signal

Across a session:

- Native vision: same quality of answers for the same images throughout.
- Auxiliary vision: sporadic successes, then a cliff where everything fails
  for 5-30 minutes during peak hours, then partial recovery.

If you see the cliff pattern, stop wasting tokens retrying and pivot to local
Ollama vision (see `../scripts/ollama_vision.py`).

## Recommended fallback stack (user's environment)

The user has V100-16G + Ollama + ComfyUI already installed. Local vision is
the most reliable path:

```bash
ollama pull minicpm-v   # ~5GB, Chinese-strong
# or
ollama pull llava:7b    # ~4.7GB, English-strong
# or
ollama pull moondream   # ~1.7GB, ultra-light
```

Then use the script in `../scripts/ollama_vision.py`.