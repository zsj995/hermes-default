---
name: vision-image-analysis
description: Using Hermes's vision_analyze tool for image understanding — covers Windows path pitfalls (full-width characters), the native-vs-auxiliary diagnostic, scope vs. image generation, and follow-up workflows.
---

# Vision / Image Analysis in Hermes

Use this skill when you need to understand or describe images (local files, URLs, browser screenshots) via the `vision_analyze` tool, or when diagnosing whether the active model has native vision capability.

## When to use vision_analyze

`vision_analyze(image_url, question)` returns a text analysis of an image. Inputs:

- **Local file**: absolute path. On Windows, the path must use a form the tool recognizes (see *Path pitfalls*).
- **URL**: HTTP/HTTPS only.
- **Data URL**: `data:image/...;base64,...`.
- **Browser screenshot path**: returned by `browser_vision` as `screenshot_path` — pass it back to `vision_analyze` for a second-look with a fresh question.

The tool handles both general descriptions ("describe this image") and specific questions ("what color is in the top-left?", "OCR the text in this receipt").

## Path pitfalls (Windows host)

The tool's `Invalid image source. Provide an HTTP/HTTPS URL or a valid local file path.` error almost always means the path didn't reach it correctly. Diagnose in this order:

1. **Full-width characters**. Chinese-language file systems commonly substitute `＿` (U+FF3F, full-width low line) for `_` (U+005F), `（` for `(`, etc. `D:\PIC＿Desktop\foo.jpeg` is NOT the same as `D:\PIC_Desktop\foo.jpeg`. When in doubt, `ls -la` the parent directory and copy the exact bytes from the listing — don't retype from memory.
2. **Slash direction**. Most vision tools accept both `/` and `\`. If one form fails, try the other.
3. **Hidden whitespace** from copy-paste (NBSP, leading/trailing spaces).

**Workflow**: path failed → verify it exists with terminal → copy the actual name verbatim → retry.

## Native vision vs. auxiliary fallback — diagnostic

Different Hermes setups run on different underlying models. Some have *native vision* (image pixels enter the model's context directly); others fall back to an *auxiliary vision model* that processes the image server-side and returns a text description the agent never actually sees.

How to tell which mode your current setup is in:

1. Call `vision_analyze(image_url=<any local image>, question="<specific question>")`.
2. Inspect the response:
   - **Structured `analysis` text field returned by the tool** → *auxiliary path*. The image was processed by an external model; you only see the resulting text. You never actually "saw" pixels.
   - **Image attached to your context for the next turn** (you can describe it without re-calling the tool) → *native vision*. Your main model processed the pixels.
3. **Stronger test**: after a `vision_analyze` call, ask a follow-up about the image in a new turn WITHOUT calling the tool again. If you can answer, native. If you say "I don't see an image", auxiliary.

Be honest about the result when the user asks "do you have native vision" — don't claim native vision just because `vision_analyze` works.

## Scope boundaries

- **vision_analyze** is *understanding only*. It cannot draw, edit, or generate images.
- For **image generation** (draw from prompt, inpaint, style transfer), see the `comfyui` skill if ComfyUI is installed, or delegate to a subagent with the `image_gen` toolset enabled.
- For **document OCR** (PDFs, scans with text extraction), prefer `ocr-and-documents` skill — better tools for that domain.

## Common follow-up workflows

- **Re-ask with sharper question**: re-call `vision_analyze` with a more specific question. The tool is stateless; each call is independent.
- **Cross-reference with browser**: take a fresh `browser_vision` screenshot and pipe its `screenshot_path` to `vision_analyze`.
- **Pixel-level precision** (exact hex values, fine OCR): vision_analyze's text output may not suffice — be candid about this rather than guessing.

## Pitfalls

- Don't claim "native vision" just because the tool returned an answer. The diagnostic above distinguishes the two.
- Don't retry the same path blindly. If "Invalid image source" recurs, verify the exact bytes of the path with `ls`.
- Don't try to use `vision_analyze` for image generation — it'll fail or hallucinate, and wastes a turn.
- When the user asks "what model are you / do you have native vision", combine this skill's diagnostic with the relevant provider facts before answering.