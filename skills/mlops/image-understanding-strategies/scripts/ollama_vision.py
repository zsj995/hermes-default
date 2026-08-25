"""Local Ollama vision helper.

Drop-in replacement for the unreliable cloud vision_analyze flow when the user
has Ollama installed and a vision model pulled (qwen3-vl, minicpm-v, llava,
moondream).

Usage from Python:
    from ollama_vision import describe
    text = describe("D:/path/to/image.jpg", "What's in the upper-left corner?")

Usage from CLI:
    python ollama_vision.py path/to/image.jpg "Describe this image"
    python ollama_vision.py --list    # show installed vision-capable models
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_HOST = "http://localhost:11434"
# Preference order when --model not specified. qwen3-vl:8b is preferred when
# installed (strong Chinese, good OCR); falls back through this list otherwise.
DEFAULT_MODEL_PREFERENCE = ("qwen3-vl:8b", "minicpm-v", "llava:7b", "moondream")
DEFAULT_TIMEOUT = 180  # seconds; vision calls can be slow on first hit
KNOWN_VISION_KEYWORDS = ("llava", "minicpm-v", "moondream", "vision", "vl", "bakllava")


def encode_image(path: str | Path, max_dim: int = 2048, jpeg_quality: int = 85) -> bytes:
    """Return base64-encoded JPEG bytes, downscaling large images first."""
    p = Path(path)
    raw = p.read_bytes()
    if len(raw) <= 5 * 1024 * 1024:
        # Small enough — send as-is
        return base64.b64encode(raw)

    try:
        from PIL import Image

        img = Image.open(io.BytesIO(raw))
        img.thumbnail((max_dim, max_dim))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=jpeg_quality)
        return base64.b64encode(buf.getvalue())
    except ImportError:
        # No Pillow — send the original even if large (Ollama will accept but slowly)
        return base64.b64encode(raw)


def pick_default_model(host: str = DEFAULT_HOST) -> str:
    """Pick the best installed vision model based on DEFAULT_MODEL_PREFERENCE."""
    installed = list_vision_models(host)
    if not installed:
        # Nothing installed — return the top preference; caller will get a 404
        return DEFAULT_MODEL_PREFERENCE[0]
    # Lowercase both for case-insensitive match (e.g. qwen3-vl:8b vs Qwen3-VL:8b)
    installed_lc = {m.lower(): m for m in installed}
    for pref in DEFAULT_MODEL_PREFERENCE:
        for inst_lc, inst_orig in installed_lc.items():
            if pref.lower() in inst_lc:
                return inst_orig
    # Fallback: just return whatever vision-capable model is installed
    return installed[0]


def describe(
    image_path: str,
    prompt: str,
    *,
    model: str | None = None,
    host: str = DEFAULT_HOST,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """Send an image + prompt to Ollama and return the model's text answer."""
    if model is None:
        model = pick_default_model(host)
    img_b64 = encode_image(image_path)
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

    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read())
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Could not reach Ollama at {host}. Is the server running? "
            f"`ollama serve` or check the Ollama desktop app. Underlying error: {e}"
        ) from e
    except TimeoutError as e:
        raise RuntimeError(
            f"Ollama vision call exceeded {timeout}s. The model may be loading "
            f"for the first time — try again, or increase timeout."
        ) from e

    return payload.get("response", "").strip()


def list_vision_models(host: str = DEFAULT_HOST) -> list[str]:
    """Return the names of models pulled locally that are likely vision-capable."""
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=10) as r:
            data = json.loads(r.read())
    except Exception as e:
        print(f"[warn] could not query Ollama at {host}: {e}", file=sys.stderr)
        return []
    models = [m["name"] for m in data.get("models", [])]
    return [m for m in models if any(k in m.lower() for k in KNOWN_VISION_KEYWORDS)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Describe an image using a local Ollama vision model.")
    parser.add_argument("image", help="Path to the image (forward slashes recommended on Windows).")
    parser.add_argument("prompt", nargs="?", default="Describe this image in detail.",
                        help="Question / instruction for the vision model.")
    parser.add_argument("--model", default=None,
                        help="Ollama model name (default: auto-pick best installed VL model)")
    parser.add_argument("--host", default=DEFAULT_HOST,
                        help=f"Ollama host URL (default: {DEFAULT_HOST})")
    parser.add_argument("--list", action="store_true",
                        help="List local vision-capable models and exit.")
    args = parser.parse_args()

    if args.list:
        models = list_vision_models(args.host)
        if models:
            print("\n".join(models))
        else:
            print(f"[no vision models found at {args.host} — try `ollama pull llava:7b`]",
                  file=sys.stderr)
        return 0 if models else 1

    chosen_model = args.model or pick_default_model(args.host)
    print(f"[model] {chosen_model}", file=sys.stderr)
    try:
        print(describe(args.image, args.prompt, model=chosen_model, host=args.host))
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())