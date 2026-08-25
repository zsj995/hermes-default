#!/usr/bin/env python3
"""
recalc.py — recalculate every formula in an xlsx file using LibreOffice headless,
then report any cells whose final value is an error sentinel.

openpyxl writes formulas as raw strings with no cached values. Until a recalc
pass runs, anything reading `data_only=True` (pandas, the cached-value view,
most previewers) sees `None` for every formula cell. This script forces the
recalc by round-tripping the file through `soffice --convert-to xlsx`, which
loads the workbook, computes every formula, and writes the cached result back
into the file.

Usage:
    python recalc.py <file.xlsx> [timeout_seconds]

Prints a JSON object to stdout:
    {
      "status": "success" | "errors_found",
      "total_formulas": <int>,
      "total_errors": <int>,
      "error_summary": [ {"sheet": ..., "cell": ..., "error": ...}, ... ]
    }

Exit codes:
    0  -- recalc completed (whether or not errors were found in the result)
    1  -- recalc itself failed (LibreOffice missing, timeout, file unreadable,
          external link dependency detected, etc.). The JSON's "error" key
          distinguishes this from a clean run that still found errors.

A clean exit with `status: "errors_found"` means the workbook still contains
broken formulas and needs fixing. A clean exit with `status: "success"` means
the recalc succeeded and no cells evaluate to error sentinels — but it does
NOT prove the numbers are correct; verify 2–3 formulas by hand before trusting
a complex sheet.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Cells whose evaluated value is one of these strings are Excel error sentinels.
ERROR_SENTINELS = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"}

# Cached locations where soffice.exe may live on Windows. The first match wins.
# Linux/macOS users just need `soffice` on PATH.
WINDOWS_SOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def find_soffice() -> str:
    """Locate the soffice executable. Returns the command name or absolute path."""
    # PATH-resolved names first.
    for name in ("soffice", "soffice.exe", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    # Fall back to known Windows install locations.
    for cand in WINDOWS_SOFFICE_CANDIDATES:
        if Path(cand).is_file():
            return cand
    raise FileNotFoundError(
        "soffice not found on PATH and no LibreOffice install found in standard "
        "Windows locations. Install LibreOffice or add its program/ directory to PATH."
    )


def has_external_links(xlsx_path: Path) -> bool:
    """Detect external workbook references like `=[1]Sheet!A1` — openpyxl will
    strip the cached value, soffice will fail to resolve the link on a sandboxed
    machine, and every such cell becomes #NAME? after recalc. Better to refuse
    than to silently destroy the user's data."""
    import openpyxl
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    for sheet in wb.sheetnames:
        ws = wb[sheet]
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("=") and "[" in cell.value:
                    # Heuristic: external link references look like ='[1]Name'!A1
                    return True
    return False


def recalc(xlsx_path: str | Path, timeout: int = 60) -> dict:
    xlsx_path = Path(xlsx_path).resolve()
    if not xlsx_path.is_file():
        return {"error": f"file not found: {xlsx_path}"}

    if has_external_links(xlsx_path):
        return {
            "error": (
                "workbook contains external link references (=[N]Sheet!Cell). "
                "openpyxl strips their cached values on save, soffice cannot resolve "
                "them, and recalc would destroy every linked value. Copy the original "
                "values out first, then re-run."
            )
        }

    soffice = find_soffice()
    workdir = Path(tempfile.mkdtemp(prefix="lo_recalc_work_"))
    profile = Path(tempfile.mkdtemp(prefix="lo_recalc_profile_"))
    # soffice on Windows wants forward slashes inside the profile URL and fails
    # silently (exit 1, empty stderr) if it gets backslashes.
    profile_url = "file:///" + str(profile).replace("\\", "/")
    try:
        cmd = [
            soffice,
            f"-env:UserInstallation={profile_url}",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nofirststartwizard",
            "--calc",
            "--convert-to", "xlsx",
            "--outdir", str(workdir),
            str(xlsx_path),
        ]
        # LibreOffice refuses to run unless CWD is writable; a temp dir is the
        # safest choice regardless of the caller's environment.
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(workdir))
        if proc.returncode != 0:
            return {
                "error": f"soffice exit {proc.returncode}",
                "stderr": proc.stderr.strip()[:500],
                "stdout": proc.stdout.strip()[:500],
            }

        recalced = workdir / xlsx_path.name
        if not recalced.is_file():
            return {
                "error": f"soffice did not produce expected output: {recalced}",
                "stdout": proc.stdout.strip()[:500],
            }

        shutil.move(str(recalced), str(xlsx_path))
    except subprocess.TimeoutExpired:
        return {"error": f"soffice timed out after {timeout}s"}
    except FileNotFoundError as e:
        return {"error": str(e)}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)

    return scan_errors(xlsx_path)


def scan_errors(xlsx_path: Path) -> dict:
    """Open the recalculated file twice — once with formulas, once with cached
    values — and tally those whose evaluated value is an error sentinel."""
    import openpyxl

    wb_formulas = openpyxl.load_workbook(xlsx_path, data_only=False)
    wb_values = openpyxl.load_workbook(xlsx_path, data_only=True)

    total_formulas = 0
    error_cells: list[dict] = []
    for sheet in wb_formulas.sheetnames:
        ws_f = wb_formulas[sheet]
        ws_v = wb_values[sheet]
        for row_f, row_v in zip(ws_f.iter_rows(), ws_v.iter_rows()):
            for cell_f, cell_v in zip(row_f, row_v):
                if isinstance(cell_f.value, str) and cell_f.value.startswith("="):
                    total_formulas += 1
                    v = cell_v.value
                    if isinstance(v, str) and v in ERROR_SENTINELS:
                        error_cells.append(
                            {"sheet": sheet, "cell": cell_v.coordinate, "error": v}
                        )

    truncated = len(error_cells) > 100
    summary = error_cells[:100]

    return {
        "status": "success" if not error_cells else "errors_found",
        "total_formulas": total_formulas,
        "total_errors": len(error_cells),
        "error_summary": summary,
        "locations_truncated": truncated,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"error": "usage: recalc.py <file.xlsx> [timeout_seconds]"}))
        return 1
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    result = recalc(sys.argv[1], timeout)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())