---
name: office-documents
description: "Create, read, fill, and edit Word (.doc/.docx) and Excel (.xlsx, .xlsm) office documents, including financial-model-grade xlsx work (formulas, formatting, charts, data cleanup)."
version: 2.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Word, Excel, Office, DOCX, XLSX, XLSM, Document-Editing, Financial-Models, Formulas]
    related_skills: [powerpoint, ocr-and-documents]
---

# Office Documents Skill

Use this skill any time a `.doc`, `.docx`, `.xls`, `.xlsx`, or `.xlsm` file needs to be read, created, filled, or edited. The Excel side of this skill covers the full pipeline: open, edit formulas/formatting, recalculate, validate, deliver.

The skill ships one helper script under `scripts/`:
- `recalc.py` — round-trips an xlsx file through LibreOffice headless to compute every formula, then reports error cells as JSON. Run after every edit that touches formulas.

And one reference under `references/`:
- `headless-tools.md` — Windows-specific gotchas when wrapping soffice (and similar headless CLIs) from Python: forward-slash path requirement inside `-env:UserInstallation`, writable CWD, profile isolation, debug recipe.

The rest of this file is split into Word (`.doc` / `.docx`) and Excel (`.xlsx` / `.xlsm`).

---

# Part 1 — Word documents

## The `.doc` vs `.docx` distinction

`.doc` = Office 97-2003 binary format. `.docx` = Office Open XML (a ZIP of XML files).

`python-docx` only reads `.docx` — opening a `.doc` raises `PackageNotFoundError`.

```
# WRONG — fails on .doc files
from docx import Document
Document('file.doc')   # ❌ PackageNotFoundError

# RIGHT — antiword reads the binary .doc
antiword file.doc       # ✅ plain text to stdout
```

## Reading `.doc` files

```bash
# antiword handles Chinese well and survives most legacy formatting quirks
antiword file.doc

# From Python
import subprocess
result = subprocess.run(['antiword', 'file.doc'], capture_output=True, text=True)
print(result.stdout)
```

## Creating / filling `.docx` files

`python-docx`. Example — filling a form-style table with merged cells:

```python
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

doc = Document()

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run("表格标题")
run.bold = True
run.font.size = Pt(14)

doc.add_paragraph()

tbl = doc.add_table(rows=3, cols=6)
tbl.style = 'Table Grid'

def set_cell(tbl, row, col, text, bold=False, merged=False, merge_to=None):
    cell = tbl.rows[row].cells[col]
    if merged and merge_to is not None:
        cell.merge(tbl.rows[row].cells[merge_to])
    cell.text = text
    if bold:
        for r in cell.paragraphs[0].runs:
            r.bold = True

set_cell(tbl, 0, 0, "姓名", bold=True)
set_cell(tbl, 0, 1, "张三")
set_cell(tbl, 0, 2, "性别", bold=True)
set_cell(tbl, 0, 3, "男")
set_cell(tbl, 0, 4, "身份证号", bold=True)
set_cell(tbl, 0, 5, "320000199001011234")
set_cell(tbl, 1, 0, "家庭住址", bold=True, merged=True, merge_to=5)

doc.save('output.docx')
```

## `.doc` → `.docx` conversion

```bash
# LibreOffice headless — best option when installed
soffice --headless --convert-to docx --outdir . file.doc

# Fallback: read content with antiword, rebuild structure with python-docx
```

## Reading `.docx` files

```bash
python -c "
from docx import Document
doc = Document('file.docx')
for para in doc.paragraphs:
    if para.text.strip():
        print(para.text)
for table in doc.tables:
    print('--- TABLE ---')
    for row in table.rows:
        print(' | '.join(cell.text.strip() for cell in row.cells))
"

# Or markitdown for a quick markdown rendering
python -m markitdown file.docx
```

## Word pitfalls

- **`python-docx` cannot open `.doc`** — use antiword.
- **antiword on Windows + Unicode paths** — `cd` into the file's directory and run on the bare filename; antiword misparses some non-ASCII path components.
- **Merged cells in python-docx** — write text on the top-left cell, then `cell.merge(other_cell)` for the span. Writing text on a child cell does nothing.
- **Save paths** — prefer native forms (`D:/path/file.docx` or `os.path.join`); pure POSIX-style `/c/Users/...` paths sometimes trip Windows-only code paths in underlying libs.

---

# Part 2 — Excel `.xlsx` / `.xlsm`

## Pick the right tool

| Task | Tool |
|---|---|
| Quick scan, see what's in each sheet | `markitdown file.xlsx` — one `## SheetName` per sheet, no cell coordinates |
| Bulk data in / out (tens of thousands of rows) | `pandas.read_excel` / `df.to_excel` |
| Read both formulas and cached values | two-pass `openpyxl.load_workbook` (see below) |
| Create / edit formulas, formatting, charts | `openpyxl` |
| Recalculate every formula after editing | `python scripts/recalc.py file.xlsx` |

> `openpyxl`, `pandas` come preinstalled in the Hermes venv. `markitdown` is optional — install only if you'll use it. LibreOffice (`soffice`) is required for `recalc.py`; on Windows it usually lives at `C:\Program Files\LibreOffice\program\soffice.exe`.

## Reading with openpyxl — the two-pass pattern

One `load_workbook` call can't give you both the formula text and the cached value. Pick a side: `data_only=False` (default) returns formula strings with no values, `data_only=True` returns cached values with formulas gone. To inspect a model:

```python
import openpyxl

wb_v = openpyxl.load_workbook('model.xlsx', data_only=True)    # cached values
wb_f = openpyxl.load_workbook('model.xlsx', data_only=False)   # formula text

for sheet in wb_f.sheetnames:
    print(f"=== {sheet} ===")
    for row in range(1, wb_f[sheet].max_row + 1):
        for col in range(1, wb_f[sheet].max_column + 1):
            f = wb_f[sheet].cell(row, col).value
            v = wb_v[sheet].cell(row, col).value
            if isinstance(f, str) and f.startswith("="):
                print(f"  {wb_f[sheet].cell(row, col).coordinate}: {f}  →  {v}")
```

**Critical gotchas on `data_only`:**

- Saving a workbook that was loaded with `data_only=True` permanently destroys every formula — openpyxl has no way to reconstruct them. Read with `data_only=True` only on a copy.
- `data_only=True` on a file openpyxl itself just wrote returns `None` for every formula cell, because no recalc has run yet. Run `recalc.py` first.
- A formula whose result is the empty string `""` also reads back as `None` under `data_only=True`.

## Writing with openpyxl

```python
import openpyxl
wb = openpyxl.Workbook()
ws = wb.active
ws['A1'] = '姓名'
ws['B1'] = '张三'
ws['A2'] = '=SUM(B1:B10)'   # formula string, no cached value yet
wb.save('output.xlsx')
```

After saving, **always** run `scripts/recalc.py` if the workbook contains formulas. Skipping this is the single commonest cause of "my formula appears blank when someone else opens the file".

## `recalc.py` — mandatory whenever formulas exist

openpyxl writes formulas as plain strings with **no cached value**. Without a recalc pass, `pandas.read_excel`, `load_workbook(data_only=True)`, and most previewers see `None` everywhere. The script:

1. Runs `soffice --headless --convert-to xlsx` on the file (LibreOffice computes every formula and writes the cached result back).
2. Scans the result for cells whose evaluated value is one of `#NULL!`, `#DIV/0!`, `#VALUE!`, `#REF!`, `#NAME?`, `#NUM!`, `#N/A`.
3. Prints a JSON summary.

```bash
python scripts/recalc.py output.xlsx          # default 60s timeout
python scripts/recalc.py output.xlsx 120      # longer timeout for huge models
```

Sample output:

```json
{
  "status": "errors_found",
  "total_formulas": 47,
  "total_errors": 2,
  "error_summary": [
    {"sheet": "Model", "cell": "B17", "error": "#REF!"},
    {"sheet": "Model", "cell": "C23", "error": "#NAME?"}
  ],
  "locations_truncated": false
}
```

Reading the result:
- `"error"` key (instead of `"status"`) means recalc itself failed — re-save the file by hand, install LibreOffice, or fix the external-link issue described below.
- `"errors_found"` with non-zero `total_errors`: fix the named cells and re-run. The JSON names up to 100 locations per error type — `total_errors` is the truth, not the list length.
- `"success"`: every formula evaluates, but **this does not prove the numbers are right**. An off-by-one range or wrong-row reference gives a clean, error-free file with wrong numbers. Spot-check 2–3 formulas by hand after every non-trivial edit before declaring done.

External-link gotcha: if the file contains references like `=[1]Returns!$B$2` (the `[1]` is an index into an external workbook stored on disk), openpyxl strips the cached value on save, soffice then can't resolve the link in the sandbox and rewrites every such cell to `#NAME?`. `recalc.py` refuses to run in that state and tells you to copy the original values out first.

## Formula compatibility — what survives recalc

LibreOffice (the recalc engine here) implements fewer functions than Excel. A function it can't evaluate becomes a literal `#NAME?` baked into the file.

**Safe — works without any prefix:**

`SUM`, `AVERAGE`, `IF`, `INDEX`, `MATCH`, `IFERROR`, `SUMPRODUCT`, `VLOOKUP`, `HLOOKUP`, `OFFSET`, `INDIRECT`, `ROUND`, `FLOOR`, `CEILING`, `ABS`, `MIN`, `MAX`, `COUNT`, `COUNTA`, `SUMIF`, `SUMIFS`, `COUNTIF`, `COUNTIFS`, `AVERAGEIF`, `AVERAGEIFS`, `AND`, `OR`, `NOT`, `TRUE`, `FALSE`, `IFNA`, `LEN`, `LEFT`, `RIGHT`, `MID`, `CONCATENATE`, `TRIM`, `UPPER`, `LOWER`, `YEAR`, `MONTH`, `DAY`, `TODAY`, `NOW`, `DATE`, `TIME`, `ROW`, `COLUMN`, `ROWS`, `COLUMNS`, `ADDRESS`.

**Post-2007 functions that work but only with the `_xlfn.` prefix:**

openpyxl writes your formula into the XML verbatim, and Excel actually stores these names with that prefix internally (its UI hides it). Without the prefix, LibreOffice gives `#NAME?`:

`_xlfn.TEXTJOIN`, `_xlfn.CONCAT`, `_xlfn.IFS`, `_xlfn.SWITCH`, `_xlfn.MAXIFS`, `_xlfn.MINIFS`.

```python
ws['B1'] = '=_xlfn.TEXTJOIN(",", TRUE, A1:A10)'   # correct
ws['B1'] = '=TEXTJOIN(",", TRUE, A1:A10)'         # ❌ becomes #NAME?
```

**Functions that will not work even with the prefix:**

`XLOOKUP`, `XMATCH`, `SORT`, `FILTER`, `UNIQUE`, `SEQUENCE`, `LET`, `LAMBDA` — these are dynamic-array / spill functions. Newer LibreOffice builds can evaluate them, but openpyxl-written files have no spill metadata, so only the top-left cell of the array range gets a value and `recalc.py` happily reports `total_errors: 0` on the truncated result. Use `INDEX`/`MATCH` for lookup, and sort / filter / dedupe in Python before writing cells.

**Quick tell:** a formula LibreOffice couldn't parse comes back written into the file **lowercased**. A `#NAME?` next to a lowercase formula string is your smoking gun.

## Merged cells in openpyxl

Write the value on the top-left anchor cell. Every other cell in the merged range is a `MergedCell` whose `.value` is read-only — assigning to it silently no-ops or raises `AttributeError`.

```python
ws.merge_cells('B2:D2')
ws['B2'] = 'Quarterly Total'   # only this assignment matters
# ws['C2'] = 'anything'         # ❌ MergedCell, read-only
```

## `.xlsm` — keep macros alive

```python
wb = openpyxl.load_workbook('file.xlsm', keep_vba=True)   # WITHOUT this, macros are silently stripped
```

Always pass `keep_vba=True` when loading any `.xlsm`. Saving then also writes `vbaProject.bin` back; the file remains a working macro workbook.

## Cross-sheet references — quote spaces

Sheet names containing a space, hyphen, or starting with a digit must be wrapped in single quotes inside a formula. Forgetting the quotes gives `#VALUE!` on evaluation.

```python
ws['B1'] = "='Assumptions Inputs'!$B$5"   # correct, quotes required
ws['B1'] = "=Assumptions Inputs!$B$5"     # ❌ #VALUE!
```

## Bulk I/O with pandas

```python
import pandas as pd

# Read a single sheet into a DataFrame
df = pd.read_excel('data.xlsx', sheet_name='Sheet1')

# Read all sheets
sheets = pd.read_excel('data.xlsx', sheet_name=None)

# Write — formulas survive only if you go through openpyxl afterwards;
# pandas writes values, not formulas.
df.to_excel('output.xlsx', index=False)
```

For datasets larger than ~100k rows, prefer `openpyxl.read_only=True` (iterates without loading the whole workbook into memory):

```python
wb = openpyxl.load_workbook('huge.xlsx', read_only=True, data_only=True)
for row in wb['Data'].iter_rows(values_only=True):
    ...
```

## Quick scan with markitdown

```bash
python -m markitdown file.xlsx          # shows sheet names and contents, no coordinates
```

Useful for orientation — don't plan formula edits from markitdown output, it has no row/column numbers.

## Financial-model conventions

Apply when the user asks for a financial model or you create one yourself. Skip when the user explicitly says otherwise or the existing file already uses different conventions (existing-file conventions always win).

**Color coding (font color):**

| Color | RGB | Meaning |
|---|---|---|
| Blue | `0, 0, 255` | Hardcoded input the user can change |
| Black | `0, 0, 0` | Formula |
| Green | `0, 128, 0` | Link to another sheet in the same workbook |
| Red | `255, 0, 0` | Link to another file |
| Yellow fill | `255, 255, 0` | Key assumption, or a cell the user must fill in |

```python
from openpyxl.styles import Font, PatternFill
BLUE   = Font(color='0000FF')
GREEN  = Font(color='008000')
RED    = Font(color='FF0000')
YELLOW = PatternFill('solid', fgColor='FFFF00')

ws['B5'].font = BLUE
ws['B5'].value = 1250000
ws['B5'].font = GREEN
ws['B5'].value = "=Assumptions!C12"
ws['C8'].fill = YELLOW   # assumption cell the user must overwrite
```

**Number formats:**

- Currency with named unit in the header (`Revenue ($mm)`): format string `$#,##0`. Always name the unit in the header — never bury the scale in the format.
- Zeros render as `-`: `$#,##0;($#,##0);-` (negatives in parens, zero as dash).
- Percentages stored as **fractions** (`0.15` renders as `15.0%`); storing `15` would render as `1500.0%`. Format string `0.0%`.
- Valuation multiples: `0.0x`.
- Years: store as **text** `"2024"`, not as the integer `2024` (avoids the thousand-separator issue where Excel wants to render it as `2,024`).

**Structural rules:**

- Every assumption lives in its own labeled input cell; formulas reference that cell (`=B5*(1+$B$6)`), never embed the literal (`=B5*1.05`). Easier to scenario-test, easier to audit.
- Use consistent formulas across projection periods — a lone edited cell mid-row is the commonest silent error.
- Guard denominators that can be zero (`=IFERROR(A1/B1, 0)` or `=IF(B1=0, 0, A1/B1)`).

## Documenting assumptions and sources

Every assumption and hardcoded number should have either:

- A cell comment (`ws['B5'].comment = Comment("Source: Company 10-K FY2024 p.45, Revenue Note. URL: ...", "Hermes")`), or
- An adjacent cell at the end of the table restating the assumption in plain text with its source.

If the number came from the user, say so plainly: `Hardcoded from user; pending Q3 10-Q confirmation`.

When you create a workbook for the user to fill in, leave a short legend naming which cells are editable and include one realistic example row showing expected format. **Do not** add such a row to a file the user asked you to edit — match the file's conventions.

When editing an existing file, find its designated input cells first (a distinct font color, fill, or shading) and write only there. Leave every existing formula untouched unless the user explicitly asked you to change it.

## Excel pitfalls — full list

- `python-docx` does not open `.xlsx`. Use `openpyxl`.
- `data_only=True` strips formulas on save — read with it only on copies.
- `data_only=True` returns `None` for every formula in a file openpyxl just wrote — run `recalc.py` first.
- Merged cells: only the top-left anchor is writable; other cells are read-only `MergedCell`.
- `.xlsm` without `keep_vba=True` on `load_workbook`: macros are silently stripped.
- Sheet names with spaces, hyphens, or leading digits: quote them in cross-sheet references.
- Dynamic-array functions (`XLOOKUP`, `SORT`, `FILTER`, `UNIQUE`, `SEQUENCE`, `LET`, `LAMBDA`): recalc won't warn you that only the top-left cell got a value — verify the spill yourself.
- Post-2007 functions (`TEXTJOIN`, `CONCAT`, `IFS`, `SWITCH`, `MAXIFS`, `MINIFS`) need the `_xlfn.` prefix when written via openpyxl or they come back `#NAME?`.
- External workbook refs (`=[1]...`): `recalc.py` refuses to run because every link cell would silently become `#NAME?`.
- A green recalc proves formulas **evaluate** — not that the numbers are **right**. Always spot-check 2–3 formula results by hand after non-trivial edits.
- Save with native-style paths on Windows (`D:/path/file.xlsx` or `os.path.join`); POSIX-style `/c/Users/...` paths can fail in underlying C extensions.

---

# Dependencies

```bash
pip install openpyxl        # xlsx read/write (preinstalled in Hermes venv)
pip install python-docx     # docx read/write (preinstalled)
pip install pandas          # bulk tabular I/O (preinstalled)
pip install markitdown      # optional, for quick md scan
# LibreOffice required for scripts/recalc.py
```

LibreOffice install paths:
- Windows: official installer puts `soffice.exe` at `C:\Program Files\LibreOffice\program\` — add to PATH or rely on the auto-detect in `recalc.py`.
- macOS: `brew install --cask libreoffice`.
- Linux: `apt install libreoffice` (or your distro equivalent).