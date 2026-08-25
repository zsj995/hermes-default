---
name: vision-analyze
description: Analyze images with the Hermes vision_analyze tool — URL/path formats, peak-hour overload handling, retry patterns, and result consistency caveats.
category: media
---

# Vision Analyze

Use the `vision_analyze` tool to read and answer questions about an image. Supports remote URLs, local file paths (Windows backslash or POSIX), file:// URLs, and data:image/... URLs.

## When to use

- User pastes an image path or URL and asks what's in it
- User wants OCR / text extraction from a screenshot
- User wants visual QA ("is the button blue?", "does this screenshot show X?")
- A subagent needs to see an image you can't embed in your own context

## Basic usage

```
vision_analyze(
  image_url="D:\\PIC\\photo.jpeg",      # Windows backslash path works as-is
  question="What's in the top-left corner?"
)
```

Tips for the `question` field:
- Be specific. "What color is the top-left corner?" > "What is this image?"
- For verification tasks, name the exact thing you want confirmed.
- For OCR, include the expected text type ("Chinese characters", "English text", etc.).

## Pitfalls

### 529 overload during peak hours
The MiniMax vision backend returns HTTP 529 during peak hours (often on-the-hour). Message: "当前服务集群负载较高，请稍后重试" or similar.

Fix: wait 30-90 seconds and retry. Usually clears within 1-5 minutes. Don't bail after one failure — this is transient, not a real error. A two-retry loop with `terminal(command="sleep 30")` between calls reliably clears it.

### Model non-determinism
Same image can produce meaningfully different descriptions across calls (verified: same file described as "gray rounded-rectangle placeholder" on one call and "light-blue solid background" on another). Vision models sample, not retrieve.

Mitigations:
- For verification, ask narrow factual questions ("top-left color?") rather than open-ended ones ("what's in this?").
- For critical outputs, take 2 calls and compare — if they disagree, ask a third.

### No native vision on some active models
`vision_analyze` falls back to an auxiliary vision model when the active chat model lacks native vision (e.g. MiniMax-M3 routes through the fallback). Functionally equivalent, just slightly higher latency.

### Paths and URL forms
All of these work as `image_url`:
- Windows backslash: `D:\PIC\foo.jpeg`
- POSIX absolute: `/c/Users/Administrator/Pictures/foo.jpeg`
- file URL: `file:///D:/PIC/foo.jpeg`
- http(s) URL: `https://example.com/image.png`
- Data URL: `data:image/png;base64,...`

Don't bother URL-encoding spaces or backslashes for local paths — the tool accepts them literally.

## When NOT to use

- Large multi-page PDFs → use the `ocr-and-documents` skill instead.
- Batch image analysis across 10+ files → delegate to a subagent (one vision call per image floods your context).
- Image generation → use the `image_gen` toolset via `delegate_task`, not `vision_analyze`.