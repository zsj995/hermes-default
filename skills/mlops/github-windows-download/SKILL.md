---
name: github-windows-download
description: Download files from GitHub on Windows with restricted/slow network — API-based, resumable, variant selection.
version: 1.0.0
author: hermes-user
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [github, download, windows, restricted-network, api, resumable]
---

# GitHub Windows 下载指南

## 核心问题

受限网络（~25-60KB/s，objects.githubusercontent.com CDN 超时）下，直接从 github.com 下载文件会频繁超时。

## 解决方案：使用 api.github.com

所有 GitHub Release 资产都可以通过 API 下载，绕过 CDN 超时：

```
https://api.github.com/repos/{owner}/{repo}/releases/assets/{asset_id}
```

**请求头必需**：
```
-H 'Accept: application/octet-stream'
```

## 操作步骤

### 1. 查询最新 release 的资产

```bash
curl -sL "https://api.github.com/repos/{owner}/{repo}/releases/latest" | \
  /c/Python314/python -c "
import json,sys
d=json.load(sys.stdin)
print(f\"Release: {d['tag_name']}\")
for a in d['assets']:
    print(f\"  ID: {a['id']}  Size: {a['size']}  Name: {a['name']}\")
"
```

### 2. 下载文件

```bash
curl -sL "https://api.github.com/repos/{owner}/{repo}/releases/assets/{ASSET_ID}" \
  -H 'Accept: application/octet-stream' \
  -o output.zip
```

### 3. 断点续传

网络中断后自动重试并从断点继续：

```python
import urllib.request, os, time

url = 'https://api.github.com/repos/{owner}/{repo}/releases/assets/{ID}'
out = 'f:/soft/output.zip'

while True:
    existing = os.path.getsize(out) if os.path.exists(out) else 0
    req = urllib.request.Request(url, headers={'Accept': 'application/octet-stream'})
    if existing > 0:
        req.add_header('Range', f'bytes={existing}-')
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            with open(out, 'ab') as f:
                while chunk := r.read(131072):
                    f.write(chunk)
                    print(f'{f.tell()}', end='\r')
            break
    except Exception as e:
        print(f'Error: {e}, retrying...')
        time.sleep(10)
```

## llama.cpp Windows 变体选择

| 变体 | 适用场景 |
|------|----------|
| `win-cuda-12.4-x64` | NVIDIA GPU + CUDA 12.x/13.0 驱动（向后兼容） |
| `win-cuda-13.3-x64` | 需要较新驱动的 CUDA 13.x 环境 |
| `win-cpu-x64` | 无 NVIDIA GPU，通用兼容性 |
| `win-vulkan-x64` | Vulkan 兼容 GPU（AMD/Intel/NVIDIA） |

**CUDA 12.4 vs 13.3**：CUDA 12.4 编译的程序在 CUDA 13.0 驱动下向后兼容；CUDA 13.3 需要较新的驱动版本。

## 典型 llama.cpp 资产名称

```
llama-b{VERSION}-bin-win-cuda-12.4-x64.zip
cudart-llama-bin-win-cuda-12.4-x64.zip   # CUDA 运行时库
```

## 已知问题

- **每次 release asset ID 都不同**，必须重新枚举
- **cudart 包和主 bin 包的 asset ID 是分开的**，需分别查询
- **网络极慢时建议加 timeout=120** 和重试逻辑
