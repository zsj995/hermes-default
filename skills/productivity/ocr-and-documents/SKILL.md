---
name: ocr-and-documents
description: "Extract text from PDFs, scans, and images. Pick the right tool: pymupdf for text-based PDFs, RapidOCR for images and simple scans, marker-pdf for complex layouts with equations or tables."
version: 3.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [PDF, Documents, Research, Arxiv, Text-Extraction, OCR, RapidOCR, PaddleOCR, Screenshots, Chinese-OCR]
    related_skills: [powerpoint]
---

# PDF & Document Extraction

For DOCX: use `python-docx` (parses actual document structure, far better than OCR).
For PPTX: see the `powerpoint` skill (uses `python-pptx` with full slide/notes support).
This skill covers **PDFs and scanned documents**.

## Step 1: Remote URL Available?

If the document has a URL, **always try `web_extract` first**:

```
web_extract(urls=["https://arxiv.org/pdf/2402.03300"])
web_extract(urls=["https://example.com/report.pdf"])
```

This handles PDF-to-markdown conversion via Firecrawl with no local dependencies.

Only use local extraction when: the file is local, web_extract fails, or you need batch processing.

## Step 2: Choose Local Extractor

| Feature | pymupdf (~25MB) | RapidOCR (~80MB models) | marker-pdf (~3-5GB) |
|---------|-----------------|-------------------------|---------------------|
| **Text-based PDF** | ✅ | ❌ | ✅ |
| **Scanned PDF (OCR)** | ❌ | ✅ (best for simple scans) | ✅ (best for complex) |
| **Image / screenshot OCR** | ❌ | ✅ (default choice) | ⚠️ (overkill) |
| **Chinese OCR quality** | n/a | ✅ (excellent, zh+en built-in) | ✅ (90+ languages) |
| **Tables** | ✅ (basic) | ⚠️ (boxes, no structure) | ✅ (high accuracy) |
| **Equations / LaTeX** | ❌ | ❌ | ✅ |
| **Code blocks** | ❌ | ❌ | ✅ |
| **Forms** | ❌ | ❌ | ✅ |
| **Headers/footers removal** | ❌ | ❌ | ✅ |
| **Reading order detection** | ❌ | ⚠️ (top-to-bottom, left-to-right only) | ✅ |
| **Images extraction** | ✅ (embedded) | n/a | ✅ (with context) |
| **EPUB** | ✅ | n/a | ✅ |
| **Markdown output** | ✅ (via pymupdf4llm) | ❌ | ✅ (native, higher quality) |
| **Install size** | ~25MB | ~80MB (models on first run) | ~3-5GB (PyTorch + models) |
| **Speed** | Instant | ~0.3s/image (CPU) | ~1-14s/page (CPU), ~0.2s/page (GPU) |

**Decision rules:**

- **Have a URL?** → `web_extract` first (see Step 1 above).
- **Text-based PDF (you can copy text from it in a viewer)?** → `pymupdf`.
- **Screenshot, photo of text, or single-page scan?** → **RapidOCR** (default for image OCR, best Chinese quality).
- **Multi-page scanned PDF, especially with tables, equations, or complex layout?** → `marker-pdf`.
- **Low disk space (<5 GB free)?** → skip `marker-pdf`; use RapidOCR per page if needed (rasterize each page with pymupdf, OCR with RapidOCR — slower than marker but ~50× smaller install).

If the user needs marker capabilities but the system lacks ~5GB free disk:
> "This document needs OCR/advanced extraction (marker-pdf), which requires ~5GB for PyTorch and models. Your system has [X]GB free. Options: free up space, provide a URL so I can use web_extract, or I can OCR it page-by-page with RapidOCR (smaller install, lower quality on complex layouts)."

---

## pymupdf (lightweight)

```bash
pip install pymupdf pymupdf4llm
```

**Via helper script**:
```bash
python scripts/extract_pymupdf.py document.pdf              # Plain text
python scripts/extract_pymupdf.py document.pdf --markdown    # Markdown
python scripts/extract_pymupdf.py document.pdf --tables      # Tables
python scripts/extract_pymupdf.py document.pdf --images out/ # Extract images
python scripts/extract_pymupdf.py document.pdf --metadata    # Title, author, pages
python scripts/extract_pymupdf.py document.pdf --pages 0-4   # Specific pages
```

**Inline**:
```bash
python3 -c "
import pymupdf
doc = pymupdf.open('document.pdf')
for page in doc:
    print(page.get_text())
"
```

---

## RapidOCR (image & screenshot OCR — default for images)

Use for screenshots, photos of text, single-page scans, or rasterized PDF pages where layout is simple. Built on PaddleOCR (Baidu) via ONNX Runtime — Chinese + English work out of the box without installing language packs.

```bash
pip install rapidocr-onnxruntime    # already preinstalled in the Hermes venv
```

First run downloads ~80 MB of ONNX models to `%LOCALAPPDATA%\RapidOCR` (Windows) or `~/.RapidOCR` (Unix). Models are cached; subsequent runs are instant.

**Via helper script**:
```bash
python scripts/ocr_rapid.py screenshot.png                # plain text, one region per line
python scripts/ocr_rapid.py screenshot.png --json        # boxes + confidence
python scripts/ocr_rapid.py scan.pdf --dpi 200            # rasterize PDF at 200 DPI then OCR
python scripts/ocr_rapid.py scan.pdf --pages 0-3         # only first 4 pages
python scripts/ocr_rapid.py scan.pdf --json --json-out out.json   # write structured output
python scripts/ocr_rapid.py a.png b.jpg c.tiff            # batch multiple images
```

**Inline (no script)**:
```python
from rapidocr_onnxruntime import RapidOCR

engine = RapidOCR()                                    # downloads models on first run
result, _elapse = engine('screenshot.png')

# result is a list of [box, text, confidence_str] or None
if result:
    for box, text, score in result:
        # box is a 4-point polygon [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
        print(f"{float(score):.2f}  {text}")
```

**OCR a PDF page-by-page without marker-pdf** (handy when disk space is tight or you only need a couple of pages):

```python
import pymupdf
from rapidocr_onnxruntime import RapidOCR

engine = RapidOCR()
doc = pymupdf.open("scanned.pdf")
zoom = 200 / 72  # 200 DPI
mat = pymupdf.Matrix(zoom, zoom)
for i, page in enumerate(doc):
    pix = page.get_pixmap(matrix=mat, alpha=False)
    result, _ = engine(pix.tobytes("png"))
    if result:
        print(f"--- Page {i+1} ---")
        for _box, text, score in result:
            print(f"{float(score):.2f}  {text}")
```

### What RapidOCR does and doesn't do

✅ Good at: clean printed Chinese/English/Japanese/Korean, screenshots, receipts, ID cards, single-page scans, books with simple single-column layout.

❌ Not good at: complex multi-column layout (text from different columns interleaves by y-coordinate), preserving table structure, equations, recognizing handwriting reliably, low-DPI phone photos of text — see marker-pdf for those.

The boxes are sorted top-to-bottom then left-to-right, but two boxes at similar y-coordinates in different columns will be emitted in arbitrary order.

### Common pitfalls

- **First-run download** is ~80 MB from a public CDN. On restricted networks pre-stage the models by copying the `RapidOCR` directory from a machine with internet access.
- **Result is `None`** when no text is detected — check the image isn't blank, all-one-color, or rotated 90°/180°.
- **`text_score` threshold** (default 0.5 in the script, configurable via `--min-score`) drops low-confidence regions. For noisy screenshots raise it to 0.6–0.7; for clean prints lower it to 0.3 to recover faint text.
- **Image format support** is what OpenCV's `imdecode` handles: PNG, JPG, BMP, TIFF, WebP. Animated GIFs only get the first frame. HEIC/HEIF need conversion first (`pip install pillow-heif`).
- **Bounding boxes are polygons**, not rectangles. To get a tight rectangle: `[min(x for x,y in box), min(y for x,y in box), max(...), max(...)]`.
- **Confidence is a string** in the raw API (`"0.9876"`) — convert with `float()` before comparing.

### When to choose RapidOCR over Tesseract

If you're weighing this against `pytesseract`:

| | RapidOCR | Tesseract |
|---|---|---|
| Chinese accuracy (clean print) | Higher | Lower, needs `chi_sim` pack |
| English accuracy | Comparable | Comparable, mature |
| Handwriting | Better | Worse |
| Install footprint | ~80 MB models | ~30 MB + language packs |
| Speed on CPU | Fast | Faster on tiny images |
| Built-in language detection | No (pick model) | Partial |

Default to RapidOCR for anything with Chinese. For English-only bulk OCR on Linux servers, Tesseract still wins on footprint.

---

## marker-pdf (high-quality OCR)

```bash
# Check disk space first
python scripts/extract_marker.py --check

pip install marker-pdf
```

**Via helper script**:
```bash
python scripts/extract_marker.py document.pdf                # Markdown
python scripts/extract_marker.py document.pdf --json         # JSON with metadata
python scripts/extract_marker.py document.pdf --output_dir out/  # Save images
python scripts/extract_marker.py scanned.pdf                 # Scanned PDF (OCR)
python scripts/extract_marker.py document.pdf --use_llm      # LLM-boosted accuracy
```

**CLI** (installed with marker-pdf):
```bash
marker_single document.pdf --output_dir ./output
marker /path/to/folder --workers 4    # Batch
```

---

## Arxiv Papers

```
# Abstract only (fast)
web_extract(urls=["https://arxiv.org/abs/2402.03300"])

# Full paper
web_extract(urls=["https://arxiv.org/pdf/2402.03300"])

# Search
web_search(query="arxiv GRPO reinforcement learning 2026")
```

## Split, Merge & Search

pymupdf handles these natively — use `execute_code` or inline Python:

```python
# Split: extract pages 1-5 to a new PDF
import pymupdf
doc = pymupdf.open("report.pdf")
new = pymupdf.open()
for i in range(5):
    new.insert_pdf(doc, from_page=i, to_page=i)
new.save("pages_1-5.pdf")
```

```python
# Merge multiple PDFs
import pymupdf
result = pymupdf.open()
for path in ["a.pdf", "b.pdf", "c.pdf"]:
    result.insert_pdf(pymupdf.open(path))
result.save("merged.pdf")
```

```python
# Search for text across all pages
import pymupdf
doc = pymupdf.open("report.pdf")
for i, page in enumerate(doc):
    results = page.search_for("revenue")
    if results:
        print(f"Page {i+1}: {len(results)} match(es)")
        print(page.get_text("text"))
```

No extra dependencies needed — pymupdf covers split, merge, search, and text extraction in one package.

---

## Notes

- `web_extract` is always first choice for URLs
- pymupdf is the safe default — instant, no models, works everywhere
- **RapidOCR** is the default for image OCR (screenshots, single-page scans) and Chinese-heavy content
- marker-pdf is for complex multi-column layouts, equations, tables with structure — install only when needed
- All helper scripts accept `--help` for full usage
- RapidOCR downloads ~80 MB of models to `%LOCALAPPDATA%\RapidOCR` (Windows) or `~/.RapidOCR` (Unix) on first run
- marker-pdf downloads ~2.5GB of models to `~/.cache/huggingface/` on first use
- For Word docs: `pip install python-docx` (better than OCR — parses actual structure)
- For PowerPoint: see the `powerpoint` skill (uses python-pptx)
