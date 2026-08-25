---
name: image-understanding-strategies
description: |
  Vision/image analysis in Hermes Agent — determine whether the current session
  has native vision, use vision_analyze reliably, and fall back to local Ollama
  vision models (llava, minicpm-v, moondream) when cloud auxiliary vision is
  overloaded or unavailable. Trigger when a user asks "can you see this image?",
  uploads a picture, asks to describe/identify/extract from an image, or reports
  that vision_analyze is unreliable / returning errors.
---

# Image Understanding Strategies

A practical playbook for getting vision capabilities to work reliably inside
Hermes Agent sessions, regardless of whether the active model has native vision.

## When to use this skill

Load this when ANY of these signals appear:

- User asks "你有原生图片功能吗 / can you see images?" or similar
- User asks to describe / identify / OCR / analyze an image
- User reports `vision_analyze` is failing (529, "no image attached", wrong answers)
- User asks to set up local vision models (llava, minicpm-v, moondream, etc.)
- Building an image-handling pipeline that needs to be reliable

## Step 1: Diagnose the session's vision capability

Before promising anything, run a 3-image probe and classify the result.

```python
# In one assistant turn, call vision_analyze three times with simple,
# unambiguous questions about three different images the user has access to.
```

Interpretation table:

| Pattern observed                                  | Diagnosis                          | Next step                |
|---------------------------------------------------|------------------------------------|--------------------------|
| All 3 return accurate, detailed descriptions      | Native vision OR working auxiliary | Use `vision_analyze`     |
| 1-2 succeed, others 529 overloaded                | Auxiliary only, time-of-day issue  | Retry off-peak, or local |
| 1-2 succeed, others return "I can't see image"   | Auxiliary, transmission flaky      | Move to local vision     |
| All 3 fail with 529                               | Cloud service down / rate limited  | Move to local vision     |
| All 3 fail with "Invalid image source"            | Path format wrong (see Step 2)     | Fix path, retry          |

A native-vision session will be CONSISTENT — same path, same model, same images
yield the same quality of answer across the whole session. Flakiness = auxiliary.

## Step 2: vision_analyze path format gotchas

Hermes's `vision_analyze` rejects many "almost right" path strings. Rules:

- ✅ Windows local: `D:/folder/file.jpg` (forward slashes, no `file://`)
- ✅ HTTP(S) URL: `https://...`
- ❌ Backslashes: `D:\folder\file.jpg` — often rejected
- ❌ `file:///` prefix — rejected
- ❌ Half-width underscore when filename uses FULL-WIDTH underscore ＿ — silent miss

For Chinese-named directories especially, **always check the actual bytes** with
`ls -la` before assuming the path. Full-width `＿` (U+FF3F) vs half-width `_`
(U+005F) look identical but are different characters and produce different paths.

## Step 3: vision_analyze error patterns

| Error code / message                                | Meaning                              | Action                            |
|-----------------------------------------------------|--------------------------------------|-----------------------------------|
| 529 "整点高峰时段，服务器短暂繁忙"               | Cloud auxiliary vision overloaded    | Wait 1-5 min, retry; or go local  |
| 529 "当前服务集群负载较高"                     | Same family of overload              | Same                               |
| success=true but content says "I can't see image"   | Auxiliary model didn't get the bytes  | Retry with smaller/clearer path; or go local |
| "Invalid image source"                              | Path/url format wrong                | See Step 2                         |

529s cluster around hourly peaks (provider behavior). If multiple retries hit
529 in the same minute, give up on cloud and switch to local — you'll save the
user's time.

## Step 4: Local Ollama vision fallback (recommended default)

When the user has Ollama installed (very common in this user's setup), prefer
local vision for reliability. The user already has a V100-16G and several text
models pulled.

### Pull a vision model

```bash
# Qwen3-VL 8B — strong Chinese, detailed descriptions, good OCR (~6GB)
ollama pull qwen3-vl:8b

# MiniCPM-V — Chinese-strong, smaller, often better for Chinese users
ollama pull minicpm-v

# LLaVA 7B — classic, ~4.7GB, English-strong
ollama pull llava:7b

# Moondream — tiny (~1.7GB), fastest, lower accuracy
ollama pull moondream
```

Pick recommendation order: **qwen3-vl:8b > minicpm-v > llava:7b > moondream** unless
the user has a specific reason (English-only content → llava; extreme size
constraint → moondream; Chinese-language content or OCR → qwen3-vl/minicpm-v).

**Before recommending `ollama pull`, always check what's already installed** with
`curl -s http://localhost:11434/api/tags`. The user often already has one of
these pulled — on a V100-16G + Windows 10 host that frequently uses Ollama, the
VL model is usually `qwen3-vl:8b`. Pulling a duplicate wastes ~5GB of disk.

### Call via Ollama HTTP API

```bash
# Encode image as base64 first
B64=$(base64 -w 0 /path/to/image.jpg)

curl -s http://localhost:11434/api/generate \
  -d "$(jq -n --arg img "$B64" --arg q "Describe this image in detail" '{
    model: "minicpm-v",
    prompt: $q,
    images: [$img],
    stream: false
  }')"
```

Python wrapper for reuse:

```python
import base64, json, urllib.request

def ollama_vision(path: str, prompt: str, model: str = "minicpm-v",
                  host: str = "http://localhost:11434") -> str:
    with open(path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "images": [img_b64],
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"{host}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["response"]
```

A copy of this script is available at `scripts/ollama_vision.py`.

### Performance baseline (qwen3-vl:8b on V100-16G)

For a typical 600x400 JPEG (≈30KB), `qwen3-vl:8b` returns:
- First call: ~24s total (7s model load + 17s inference)
- Warm subsequent calls: ~15–20s
- Output: ~1400 tokens of detailed Chinese description
- VRAM: ~7GB

That's slower than cloud but **fully local and reliable** — no 529s, no
"image not received" failures.

## Step 5: Decision matrix

| Situation                                       | Use                                 |
|-------------------------------------------------|-------------------------------------|
| Native vision confirmed + answer needs reasoning | `vision_analyze` (keeps flow in main agent) |
| One-off question, off-peak                      | `vision_analyze` (lowest friction)  |
| Need reliability, batching, offline             | Local Ollama vision (script above)  |
| Image generation requested                      | ComfyUI (see `comfyui` skill)       |
| Segmentation masks needed                      | SAM (see `segment-anything-model`)  |

## Pitfalls

- **Don't promise "I can see the image" until you've actually gotten a real
  description from a real call.** Auxiliary vision can return a polite "I can't
  see the image" while reporting `success=true`. Always verify the analysis
  content, not just the success flag.
- **Don't loop on 529.** After 2 retries in <1 minute, switch strategies. The
  cluster won't clear in seconds during hourly peaks.
- **Don't assume vision_analyze is native.** Even when it works, look at
  whether the answer appears in MY context or in a returned `analysis` field —
  the latter means auxiliary.
- **Full-width vs half-width characters in paths are silent killers.** When a
  path "doesn't exist" but you can see the file in `ls`, check the bytes.
- **Encoding images as base64 for Ollama can be slow for very large images.**
  For images >5MB, downscale first with Pillow:
  ```python
  from PIL import Image
  img = Image.open(path); img.thumbnail((1024, 1024))
  img.save("/tmp/small.jpg", quality=85)
  ```

## Verification checklist before telling the user "I can see images now"

1. Called local Ollama vision or `vision_analyze` and got a real description
2. The description matches what's actually in the image (user can verify)
3. The flow works for at least 2 different images, not just one lucky hit
4. If using local: confirmed `ollama list` shows the vision model is loaded