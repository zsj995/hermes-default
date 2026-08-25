# Wrapping headless CLI tools (soffice focus) from Python on Windows

When you need to shell out to a headless binary from an agent — `soffice` for xlsx/docx/pptx/pdf conversions, `chrome`/`chromium` for HTML-to-PDF, `pandoc` for markup conversion, anything similar — these patterns save an afternoon of debugging. Specific to `soffice` but general enough to copy.

## The recurring soffice traps (Windows)

1. **`-env:UserInstallation=file:///<profile>` requires forward slashes inside the path.** A Windows-native path with backslashes (`file:///D:\Temp\lo_profile`) causes soffice to exit with code 1 and write nothing to stderr. Normalize before constructing the URL:
   ```python
   profile_url = "file:///" + str(profile_path).replace("\\", "/")
   ```

2. **soffice refuses to run unless the current working directory is writable.** If the calling process inherits a read-only CWD (rare but it happens under some agents and CI runners), soffice dies silently. Pass `cwd=` to `subprocess.run`:
   ```python
   workdir = Path(tempfile.mkdtemp(prefix="tool_work_"))
   subprocess.run(cmd, cwd=str(workdir), ...)
   ```

3. **Use a fresh user-profile directory per run.** Without `-env:UserInstallation`, two concurrent recalcs collide on the default profile lock and one of them exits non-zero. The URL form above gives you a private profile so parallel calls don't fight each other.

4. **`soffice.exe` is at `C:\Program Files\LibreOffice\program\soffice.exe` on most Windows installs but is not on PATH.** Auto-detect:
   ```python
   candidates = ["soffice", "soffice.exe", "libreoffice"]  # try PATH first
   for name in candidates:
       found = shutil.which(name)
       if found: return found
   for cand in [r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]:
       if os.path.isfile(cand): return cand
   raise FileNotFoundError("...")
   ```

5. **`--convert-to xlsx` (or any format) is the recalc trick.** LibreOffice's calc engine computes every formula as part of the conversion round-trip and writes the cached values back into the file. This is the cleanest way to populate `data_only=True` readers after openpyxl has written a workbook of formulas.

## The pattern in one block

```python
def run_soffice_convert(input_path: Path, output_format: str, timeout: int = 60) -> Path:
    soffice = find_soffice()                      # see trap #4
    workdir = Path(tempfile.mkdtemp(prefix="lo_"))
    profile = Path(tempfile.mkdtemp(prefix="lo_profile_"))
    profile_url = "file:///" + str(profile).replace("\\", "/")   # trap #1
    try:
        cmd = [
            soffice,
            f"-env:UserInstallation={profile_url}",  # trap #3
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--nofirststartwizard",
            "--convert-to", output_format,
            "--outdir", str(workdir),
            str(input_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, cwd=str(workdir))   # trap #2
        if proc.returncode != 0:
            raise RuntimeError(f"soffice exit {proc.returncode}: {proc.stderr[:500]}")
        out = workdir / (input_path.stem + "." + output_format.split(":")[0])
        if not out.is_file():
            raise RuntimeError(f"soffice produced no output: {proc.stdout[:300]}")
        return out
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)
```

## Validating the result

A wrapper that succeeds at the subprocess level can still produce a broken file. For soffice → xlsx conversions (i.e. anything that involves formulas), the minimum verification is:

```python
import openpyxl
# Two-pass load: see the office-documents SKILL.md for why both passes matter
wb_f = openpyxl.load_workbook(out, data_only=False)
wb_v = openpyxl.load_workbook(out, data_only=True)
for sheet in wb_f.sheetnames:
    for row_f, row_v in zip(wb_f[sheet].iter_rows(), wb_v[sheet].iter_rows()):
        for cf, cv in zip(row_f, row_v):
            if isinstance(cf.value, str) and cf.value.startswith("="):
                if cv.value is None:
                    print(f"NOT RECALCULATED: {sheet}!{cf.coordinate} = {cf.value}")
                if isinstance(cv.value, str) and cv.value.startswith("#"):
                    print(f"FORMULA ERROR:    {sheet}!{cv.coordinate} = {cv.value}")
```

A cell whose formula evaluates to a string starting with `#` (`#NAME?`, `#REF!`, `#VALUE!`, `#DIV/0!`, `#NULL!`, `#NUM!`, `#N/A`) is an Excel error sentinel and means the formula didn't compute. A cell whose `data_only` value is `None` but has a formula string means recalc never happened.

## Debugging recipe — does my wrapper actually work?

When a new soffice wrapper misbehaves, run this end-to-end probe before touching the wrapper:

```bash
# From a writable directory (cd /tmp or equivalent):
"C:\Program Files\LibreOffice\program\soffice.exe" \
    --headless \
    --calc \
    --convert-to xlsx \
    --outdir <writable-output-dir> \
    <some-input.xlsx>
```

If THAT works, the wrapper's problem is one of:
- bad `-env:UserInstallation` URL (trap #1)
- non-writable CWD (trap #2)
- missing path quoting around spaces in your arguments
- timeout too short for a large file

If that doesn't work, the problem is the install itself — wrong binary, missing dependency, antivirus blocking the spawn, etc.

## Generalizes beyond soffice

These patterns apply to almost any headless CLI tool with per-run state:

- **Per-run isolated profile dir** — same pattern as `-env:UserInstallation`. For Chrome, it's `--user-data-dir=<temp>`; for pandoc, no equivalent (it's stateless); for imagemagick, `-limit` for memory caps.
- **Writable CWD requirement** — Chrome headless fails the same way if CWD is read-only.
- **Auto-detect in standard install paths** — don't assume PATH. Office apps, browsers, and CAD tools all live in vendor-specific install dirs.
- **Validate the produced file** — every wrapper should load the result back and check for the expected shape, not just trust exit code 0. Exit 0 + empty/corrupt output is a common failure mode.