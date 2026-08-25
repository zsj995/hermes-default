---
name: llama-cpp-windows-binaries
description: Pre-built llama.cpp Windows binaries — variant selection, download, and network workarounds for restricted environments.
version: 1.0.0
author: hermes-agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [llama.cpp, windows, cuda, pre-built-binaries, download]
---

# llama.cpp Pre-built Windows Binaries

Use this skill when the user wants to download or select a pre-built llama.cpp Windows binary without building from source.

## When to use

- User asks to "download llama.cpp for Windows"
- Selecting a CUDA/Vulkan/CPU variant for a specific GPU (V100, RTX 3090, AMD Radeon, etc.)
- Windows environment with no build toolchain

## Release location

All pre-built binaries are on the GitHub Releases page:

```
https://github.com/ggml-org/llama.cpp/releases
```

Note: The repo migrated from `ggerganov/llama.cpp` → `ggml-org/llama.cpp`. Old URLs may still redirect, but prefer `ggml-org`.

## Variant table

| Filename pattern | GPU / Compute target |
|---|---|
| `llama-b{VER}-bin-win-cpu-x64.zip` | CPU-only, x64 (most compatible, no GPU needed) |
| `llama-b{VER}-bin-win-cpu-arm64.zip` | CPU-only, ARM64 (Windows on ARM) |
| `llama-b{VER}-bin-win-cuda-12.4-x64.zip` | NVIDIA GPU + CUDA 12.4 |
| `llama-b{VER}-bin-win-cuda-13.3-x64.zip` | NVIDIA GPU + CUDA 13.3 |
| `llama-b{VER}-bin-win-vulkan-x64.zip` | NVIDIA/AMD via Vulkan (broad GPU compat) |
| `llama-b{VER}-bin-win-hip-radeon-x64.zip` | AMD Radeon GPUs (ROCm on Windows) |
| `llama-b{VER}-bin-win-sycl-x64.zip` | Intel GPUs (SYCL) |
| `llama-b{VER}-bin-win-opencl-adreno-arm64.zip` | Qualcomm Adreno ARM |
| `llama-b{VER}-bin-win-openvino-{VERSION}-x64.zip` | Intel OpenVINO |
| `cudart-llama-bin-win-cuda-{TOOLKIT}-x64.zip` | CUDA runtime redistributable |

## CUDA version selection for NVIDIA GPUs

Rule of thumb:
- **CUDA 12.4** — backward-compatible with CUDA 13.x drivers. Use this for drivers 525+. Safe for V100, RTX 3090, RTX 4090, A100, etc.
- **CUDA 13.3** — requires driver >= 535. Not compatible with older drivers (e.g. V100 with driver from CUDA 11.x era).

To check driver version:
```bash
nvidia-smi
```
Look at the top-right "Driver Version" row.

## GPU-specific recommendations

| GPU | Recommended variant | Reason |
|---|---|---|
| V100 (any VRAM) | `cuda-12.4-x64` | V100 driver compatibility; 12.4 is stable |
| RTX 3090 / 4090 | `cuda-12.4-x64` or `vulkan-x64` | CUDA 12.4 or Vulkan fallback |
| RTX 4080 / 4090 + latest driver | `cuda-13.3-x64` | If driver >= 535 |
| AMD Radeon (Windows) | `vulkan-x64` | CUDA not available; Vulkan is best option |
| Intel Arc / Iris Xe | `sycl-x64` | SYCL or OpenVINO |
| No GPU / CPU only | `cpu-x64` | Works everywhere |

## Enumerating available assets via GitHub API

```bash
curl -sL "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" | \
  python -c "import json,sys; [print(a['browser_download_url']) for a in json.load(sys.stdin)['assets'] if 'win' in a['name'].lower()]"
```

Get just filenames:
```bash
curl -sL "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" | \
  python -c "import json,sys; [print(a['name']) for a in json.load(sys.stdin)['assets']]"
```

## Downloading — finding the right URL and asset ID

First, enumerate assets and get both the asset ID and the browser_download_url:

```bash
# Get asset IDs and download URLs for Windows builds
curl -sL "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest" | \
  python -c "
import json,sys
d=json.load(sys.stdin)
for a in d['assets']:
    if 'win' in a['name'].lower():
        print(f\"{a['id']}  {a['size']:>12}  {a['name']}\")
"
```

Output example:
```
481496270  391443627  cudart-llama-bin-win-cuda-12.4-x64.zip
481497214  249038576  llama-b10068-bin-win-cuda-12.4-x64.zip   <-- use this ID
```

The **asset ID** (e.g. `481497214`) is critical for the API download method below.

## Download commands

**Critical: always download to current dir first, then move.** Downloading directly to `/f/soft/` via MSYS path fails with "No such file or directory" — write to `./` first.

### Method 1 — GitHub API (recommended, most reliable on restricted networks)

On some restricted networks, `github.com` downloads time out or crawl at ~45KB/s, but `api.github.com` is fully accessible. Use the asset ID to download directly through the API — this bypasses the `objects.githubusercontent.com` CDN that is the actual bottleneck:

```bash
# Download via GitHub API using asset ID (bypasses objects.githubusercontent.com timeouts)
# Replace 481497214 with the asset ID from the enumeration above
curl -L -C - --retry 20 --retry-delay 5 --max-time 1800 \
  "https://api.github.com/repos/ggml-org/llama.cpp/releases/assets/481497214" \
  -H "Accept: application/octet-stream" \
  -o ./llama-b{VER}-bin-win-cuda-12.4-x64.zip
```

Or via Python (useful when curl's resume is unreliable):
```python
import urllib.request, os
asset_id = "481497214"   # from enumeration above
url = f"https://api.github.com/repos/ggml-org/llama.cpp/releases/assets/{asset_id}"
out = "./llama-b{VER}-bin-win-cuda-12.4-x64.zip"
req = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
existing = os.path.getsize(out) if os.path.exists(out) else 0
if existing:
    req.add_header("Range", f"bytes={existing}-")   # resume partial download
    print(f"Resuming from byte {existing}")
with urllib.request.urlopen(req, timeout=120) as r:
    total = int(r.headers.get("Content-Length", 0))
    with open(out, existing and "ab" or "wb") as f:
        while True:
            chunk = r.read(131072)
            if not chunk: break
            f.write(chunk)
            print(f"{f.tell()}/{total} ({(f.tell()/total*100):.1f}%)", end="\r")
    print(f"\nDONE {os.path.getsize(out)} bytes")
```

### Method 2 — Direct GitHub download URL

Use when Method 1 is unavailable or as fallback:
```bash
curl -L -C - --retry 10 --retry-delay 5 --max-time 1800 \
  "https://github.com/ggml-org/llama.cpp/releases/download/b{VER}/llama-b{VER}-bin-win-cuda-12.4-x64.zip" \
  -o ./llama-b{VER}-bin-win-cuda-12.4-x64.zip
```

### After download — verify integrity

Always verify the downloaded file size matches the expected `Content-Length` from the API:

```bash
# Expected size from API enumeration above (e.g. 249038576 for cuda-12.4-x64 variant)
expected=249038576
actual=$(stat -c%s ./llama-b{VER}-bin-win-cuda-12.4-x64.zip)
echo "Expected: $expected  Actual: $actual"
[ "$actual" = "$expected" ] && echo "OK" || echo "SIZE MISMATCH — re-download"
```

### Post-download: move to target dir

```bash
mv ./llama-b{VER}-bin-win-cuda-12.4-x64.zip /f/soft/
```

**For large files on slow/unreliable networks:** Use background mode so the download survives disconnections:

```bash
# Background download with auto-resume (-C -) and retry (--retry)
# notify_on_complete=true means Hermes alerts you when done
curl -L -C - --retry 20 --retry-delay 5 --max-time 1800 \
  "https://github.com/ggml-org/llama.cpp/releases/download/b{VER}/llama-b{VER}-bin-win-cuda-12.4-x64.zip" \
  -o ./llama-b{VER}-bin-win-cuda-12.4-x64.zip

# Monitor progress:
ls -lh ./llama-b{VER}-bin-win-cuda-12.4-x64.zip
```

> At ~45KB/s a 237MB file takes ~90 minutes on a good day. Expect connection resets and timeouts. The `-C -` flag enables automatic resume from where the partial file ends.

## Network restriction workarounds (empirically tested on restricted enterprise network)

Test results from a Chinese enterprise network (all connectivity tests via curl --max-time 8):
- **GitHub direct**: CONNECTIVITY OK but very slow (~25-60KB/s), frequent connection resets and 10-21s connection timeouts. Use `--retry 20 --retry-delay 5 --max-time 1800`.
- **mirror.nju.edu.cn**: 404 (not synced for `ggml-org/llama.cpp` repo)
- **mirror.tuna.tsinghua.edu.cn**: 404 (same, wrong repo path `ggerganov` vs `ggml-org`)
- **ghproxy.com**: 000 timeout (blocked)
- **github.moeyy.xyz**: 000 timeout (blocked)

If GitHub direct works but is slow:
1. Use background mode (`background=true`) so disconnections don't lose progress
2. Always pair with `-C -` (resume) so partial downloads are reused
3. Set `--max-time 1800` (30 min) or higher — downloads of 90+ minutes need long timeouts
4. Monitor with `ls -lh ./partial-file.zip`

If GitHub is completely blocked (connection refused/timeout):
1. **Proxy/VPN** — set `http_proxy`/`https_proxy` env vars before curl
2. **GitHub Desktop** — install from `f:\soft\GitHubDesktopSetup-x64 (1).exe`, clone the repo
3. **Manual download** — access https://github.com/ggml-org/llama.cpp/releases from a machine with internet, transfer via LAN or USB
4. **Build from source** — clone and compile locally (needs build toolchain)

> All mirrors tested (NJU, Tsinghua, ghproxy, moeyy) were either blocked or returned 404. For this network class, the only reliable path is GitHub direct at low speed or manual download.

## After download

Extract and run:
```bash
cd f:/soft
unzip llama-b{VER}-bin-win-cuda-12.4-x64.zip
cd llama-b{VER}-bin-win-cuda-12.4-x64
# List contents
ls bin/
# Run CLI
./bin/llama-cli.exe -h
# Run server
./bin/llama-server.exe -h
```

Typical binary layout inside zip:
```
llama-b{VER}-bin-win-cuda-12.4-x64/
├── bin/
│   ├── llama-cli.exe
│   ├── llama-server.exe
│   ├── llama-bench.exe
│   ├── llama-lookup.exe
│   ├── llama-quantize.exe
│   └── common*.dll (CUDA DLLs for cudart variant)
├── .gguf/ (optional sample models)
└── README.md
```

## References

- **Release page**: https://github.com/ggml-org/llama.cpp/releases
- **GitHub API**: https://api.github.com/repos/ggml-org/llama.cpp/releases/latest
- **CUDA driver compatibility**: https://docs.nvidia.com/deploy/cuda-compatibility/
