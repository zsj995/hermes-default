#!/usr/bin/env python3
"""
ocr_rapid.py — image / scanned-PDF OCR via RapidOCR (PaddleOCR models on ONNX).

Use this when the input is a screenshot, a photo of text, a single-page scan,
or a PDF whose pages are images (no embedded text). For text-based PDFs use
extract_pymupdf.py; for complex layouts (multi-column, equations, tables with
structure) prefer extract_marker.py.

Usage:
    python ocr_rapid.py screenshot.png                 # plain text
    python ocr_rapid.py screenshot.png --json           # boxes + confidence
    python ocr_rapid.py scan.pdf --dpi 200             # rasterize PDF at 200 DPI
    python ocr_rapid.py scan.pdf --pages 0-3           # only first 4 pages
    python ocr_rapid.py scan.pdf --json --json-out out.json
    python ocr_rapid.py img1.png img2.jpg --batch      # multiple images

Output:
    Default: stdout, one detected text region per line in reading order,
    blank line between pages (for PDFs).
    --json: stdout (or --json-out file) with the full structure:
        { "pages": [ { "page": 1, "regions": [
            {"box": [[x1,y1],[x2,y2],[x3,y3],[x4,y4]], "text": "...", "score": 0.987}
        ] } ] }

Notes:
- First run downloads ~80 MB of ONNX models to %LOCALAPPDATA%\\RapidOCR (Windows)
  or ~/.RapidOCR (Unix). Models are cached; subsequent runs are instant.
- Chinese + English are supported by the default model (built-in zh+en dict).
  For other languages pass --lang to override the recognition model.
- RapidOCR does NOT preserve tables, columns, or reading order beyond sorting
  boxes top-to-bottom and left-to-right. For complex layouts use extract_marker.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp", ".gif"}


def is_pdf(path: Path) -> bool:
    return path.suffix.lower() == ".pdf"


def is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def parse_pages(spec: str | None, total: int) -> list[int]:
    """Parse '0-4' / '1,3,5' / '0-' into a list of zero-indexed page numbers."""
    if spec is None:
        return list(range(total))
    out: set[int] = set()
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if "-" in chunk:
            a, b = chunk.split("-", 1)
            a = int(a) if a else 0
            b = int(b) if b else total - 1
            out.update(range(a, b + 1))
        else:
            out.add(int(chunk))
    return sorted(p for p in out if 0 <= p < total)


def rasterize_pdf(pdf_path: Path, pages: list[int], dpi: int) -> list[tuple[int, bytes]]:
    """Render each requested PDF page to a PNG byte buffer. Returns [(page_idx, png_bytes), ...]."""
    import pymupdf  # pymupdf (the maintained fork; PyMuPDF also works)
    doc = pymupdf.open(pdf_path)
    zoom = dpi / 72.0
    matrix = pymupdf.Matrix(zoom, zoom)
    out: list[tuple[int, bytes]] = []
    for i in pages:
        if i >= len(doc):
            continue
        pix = doc[i].get_pixmap(matrix=matrix, alpha=False)
        out.append((i, pix.tobytes("png")))
    return out


def run_ocr(engine, image_bytes: bytes) -> list[list]:
    """Invoke RapidOCR on image bytes. Returns list of [box, text, score_str] or [].

    RapidOCR's LoadImage accepts str paths, Path, bytes, and decoded np.ndarray.
    Passing bytes is the right choice for PDF-rasterized PNG buffers, but its
    internal decoder occasionally fails on PNGs produced by certain PIL/pymupdf
    builds. Decode ourselves with cv2 first and pass the ndarray for robustness.
    """
    import cv2
    import numpy as np
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        # Fallback: let RapidOCR try its own decoder
        result, _elapse = engine(image_bytes)
    else:
        result, _elapse = engine(img)
    return result if result else []


def format_plain(pages: list[dict]) -> str:
    """One line per region, blank line between pages."""
    chunks: list[str] = []
    for page in pages:
        chunks.append(f"--- Page {page['page']} ---")
        for r in page["regions"]:
            chunks.append(r["text"])
        chunks.append("")  # blank separator
    return "\n".join(chunks)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="OCR images and scanned PDFs using RapidOCR (PaddleOCR models on ONNX)."
    )
    ap.add_argument("inputs", nargs="+", help="One or more image/PDF files")
    ap.add_argument("--json", action="store_true", help="Emit full structured JSON")
    ap.add_argument("--json-out", help="With --json, write to this file instead of stdout")
    ap.add_argument("--dpi", type=int, default=200, help="Rasterization DPI for PDFs (default 200)")
    ap.add_argument("--pages", help="Page range for PDFs, e.g. '0-4' or '1,3,5'")
    ap.add_argument("--lang", help="Override default zh+en recognition model (e.g. 'en', 'korean', 'japan')")
    ap.add_argument("--min-score", type=float, default=0.5, help="Drop regions below this confidence (default 0.5)")
    ap.add_argument("--quiet", action="store_true", help="Suppress per-file progress on stderr")
    args = ap.parse_args()

    # Import here so --help doesn't pay the import cost
    from rapidocr_onnxruntime import RapidOCR

    eng_kwargs = {}
    if args.lang:
        eng_kwargs["lang"] = args.lang
    engine = RapidOCR(**eng_kwargs)

    all_pages: list[dict] = []
    t0 = time.time()
    for raw in args.inputs:
        p = Path(raw)
        if not p.is_file():
            print(f"skip (not found): {p}", file=sys.stderr)
            continue
        if not args.quiet:
            print(f"[ocr] {p}", file=sys.stderr)

        if is_pdf(p):
            # Pre-scan to know total pages for range parsing
            import pymupdf
            total = len(pymupdf.open(p))
            pages = parse_pages(args.pages, total)
            rendered = rasterize_pdf(p, pages, args.dpi)
            for page_idx, png_bytes in rendered:
                regions = run_ocr(engine, png_bytes)
                # region: [box, text, score_str]
                cleaned = [
                    {"box": r[0], "text": r[1], "score": float(r[2])}
                    for r in regions
                    if float(r[2]) >= args.min_score
                ]
                all_pages.append({"page": page_idx + 1, "source": str(p), "regions": cleaned})

        elif is_image(p):
            regions = run_ocr(engine, p.read_bytes())
            cleaned = [
                {"box": r[0], "text": r[1], "score": float(r[2])}
                for r in regions
                if float(r[2]) >= args.min_score
            ]
            all_pages.append({"page": 1, "source": str(p), "regions": cleaned})

        else:
            print(f"skip (unsupported extension): {p}", file=sys.stderr)
            continue

    elapsed = time.time() - t0
    if not args.quiet:
        total_regions = sum(len(p["regions"]) for p in all_pages)
        print(
            f"[ocr] done: {len(all_pages)} page(s), {total_regions} region(s), {elapsed:.1f}s",
            file=sys.stderr,
        )

    if args.json:
        out = json.dumps(
            {"elapsed_seconds": round(elapsed, 2), "pages": all_pages},
            ensure_ascii=False,
            indent=2,
        )
        if args.json_out:
            Path(args.json_out).write_text(out, encoding="utf-8")
            if not args.quiet:
                print(f"[ocr] wrote {args.json_out}", file=sys.stderr)
        else:
            print(out)
    else:
        print(format_plain(all_pages))
    return 0


if __name__ == "__main__":
    sys.exit(main())