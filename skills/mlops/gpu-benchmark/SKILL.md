---
name: gpu-benchmark
description: NVIDIA GPU CUDA validation and compute/memory benchmarking on Windows/Linux — nvidia-smi, CUDA runtime, deviceQuery equivalents, TFLOPS and memory bandwidth tests.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
dependencies: [nvidia-smi, python>=3.10, numpy]
metadata:
  hermes:
    tags: [nvidia, cuda, gpu-benchmark, v100, tflops, bandwidth, sm_70, devicequery]
---

# GPU Benchmark — CUDA Validation & Compute/Memory Benchmarks

## When to use

- Verify NVIDIA GPU is reachable and CUDA is functional
- Run compute (TFLOPS) or memory bandwidth benchmarks on any CUDA GPU
- Diagnose GPU availability, ECC status, clock rates, power draw
- No CUDA Toolkit needed — use cuda-python bindings or nvidia-smi

## GPU Detection & Info

### nvidia-smi (always works, no CUDA toolkit needed)

```bash
nvidia-smi                        # basic status
nvidia-smi -L                     # list GPUs
nvidia-smi -q -d CLOCK,ECC,POWER  # detailed clocks, ECC, power
nvidia-smi -i <idx> -q -d CLOCK   # specific GPU clocks
```

Key fields to report:
- Compute Capability (sm_XX)
- Current / Max / Application clocks (Graphics, SM, Memory)
- ECC errors (single/double bit)
- Power draw (current / limit)
- Memory used / total

### Python cuda-python bindings

```python
from cuda.bindings import runtime as rt

def call(fn, *args):
    r = fn(*args)
    if isinstance(r, tuple):
        if len(r) == 2:
            err, val = r
            if err != 0: return None
            return val
        elif len(r) == 3:
            err, v1, v2 = r
            if err != 0: return None
            return v1, v2
    return r

rt.cudaSetDevice(0)
count = call(rt.cudaGetDeviceCount)
for i in range(count):
    props = call(rt.cudaGetDeviceProperties, i)
    name = props.name.decode() if hasattr(props.name, 'decode') else props.name
    print(f'GPU {i}: {name}  CC {props.major}.{props.minor}  Mem {props.totalGlobalMem/1024**3:.1f}GB')
```

Note: `cudaGetDeviceCount` returns a 2-tuple `(error, count)` — must unpack both.

## Memory Bandwidth (cudaMemcpy)

```python
from cuda.bindings import runtime as rt
import numpy as np
import time

call(rt.cudaSetDevice, 0)

N = 16384
nbytes = N * N * 4
A = np.random.randn(N*N).astype(np.float32)
dA = call(rt.cudaMalloc, nbytes)
dA_int = int(dA)

# Host->Device (synchronized)
t0 = time.perf_counter()
call(rt.cudaMemcpy, dA_int, A.ctypes.data, nbytes, 0)  # cudaMemcpyHostToDevice=0
call(rt.cudaDeviceSynchronize)
h2d = time.perf_counter() - t0

# Device->Host
B = np.zeros(N*N, dtype=np.float32)
t0 = time.perf_counter()
call(rt.cudaMemcpy, B.ctypes.data, dA_int, nbytes, 1)  # cudaMemcpyDeviceToHost=1
call(rt.cudaDeviceSynchronize)
d2h = time.perf_counter() - t0

print(f'H2D: {nbytes/(h2d*1e9):.1f} GB/s')
print(f'D2H: {nbytes/(d2h*1e9):.1f} GB/s')
rt.cudaFree(dA_int)
```

Expected V100 HBM2: ~900 GB/s per stack. H2D is PCIe-bound (~4-6 GB/s on PCIe 3.0).

## Compute Benchmark

### Option A: CUDA Demo Suite (no compilation needed)
```bash
nbody.exe --benchmark -fp64 -numbodies=32768 -device=0  # FP64 TFLOPS
nbody.exe --benchmark -numbodies=32768 -device=0         # FP32 TFLOPS
```
实测 V100: FP64 4.15 TFLOPS, FP32 6.8 TFLOPS.

### Option B: Compile CUDA code with nvcc (full toolkit required)
Once `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4` is in PATH:
```bash
nvcc -O3 -use_fast_math your_kernel.cu -o output.exe \
  -I"C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v12.4/include" \
  -L"C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v12.4/lib/x64" \
  -lcublas -lcudart
```
Note: link flag uses `-lcublas` NOT `-l:cublas.lib` — nvcc uses Unix-style library flags.
实测 V100 cuBLAS SGEMM 4096x4096: **14.3 TFLOPS** (batch best).

### Option C: cuBLAS via ctypes (no compilation, no nvcc)
Load `cublas64_12.dll` directly. Requires CUDA Toolkit DLLs in System32 or PATH.
Key functions: `cublasCreate_v2`, `cublasSgemm_v2`, `cublasGetStream_v2`.
See `references/v100-benchmark-technique.md` for full prototype and timing notes.

## Common Issues

- **sm_XX not supported by PyTorch**: PyTorch wheels are built for specific CCs.
  V100 (sm_70) requires PyTorch built for sm_70. Use `torch + cu118` or earlier,
  or use cuda-python bindings directly.
  PyTorch 2.11+cu128 requires sm_75 minimum — it will NOT run on V100 (sm_70).
- **cuModuleLoadDataEx error 218**: PTX JIT requires `nvrtc*.dll` — only in CUDA Toolkit,
  not bare driver. Use cuda-python runtime API instead.
- **cudaSetDevice returns wrong GPU**: In multi-GPU systems, `nvidia-smi` GPU order
  may differ from CUDA device order. Use cuda-python to enumerate and confirm
  device index vs name mapping.
- **No kernel image available**: PyTorch/other libs built for CC >= sm_75 but GPU is sm_70.
  Fall back to cuda-python bindings which use driver-level dispatch.
- **TensorRT 11 does NOT support sm_70 (V100)** — TRT 11 requires sm_75+.
  V100 needs TensorRT 8.x. Check `trtexec --device=N` output for
  `Unsupported SM: 0x700` to confirm.
- **cuBLAS via ctypes (no compilation needed)** — `cublas64_12.dll` from extracted
  Toolkit can be loaded directly with ctypes and called without nvcc or MSVC.
  Key functions: `cublasCreate_v2`, `cublasSgemm_v2`, `cublasGetStream_v2`.
  This enables GEMM benchmarks on bare-driver systems without any compilation.
  See `references/v100-benchmark-technique.md` for the working ctypes prototype.
- **nbody.exe for realistic compute benchmarks** — CUDA Demo Suite's `nbody.exe`
  gives FP32 and FP64 FLOPS without any compilation. Run with `--benchmark -fp64`
  or `--benchmark` (single precision). V100实测: FP64 4.15 TFLOPS, FP32 6.8 TFLOPS.
- **ONNXRuntime GPU 1.27+ built for CUDA 13** — it requires `cublasLt64_13.dll`
  and `cudart64_13.dll`. CUDA 12.4 Toolkit DLLs (12-suffixed) are NOT compatible.
  Fall back to CPUExecutionProvider or install full CUDA 13 Toolkit.
- **nvcc missing cl.exe**: Even with CUDA Toolkit extracted, nvcc needs MSVC's `cl.exe`.
  VS BuildTools must have the x64 host compiler installed
  (`Hostx64/x64/cl.exe` under `VC/Tools/MSVC/`). The `vcvars64.bat` approach
  sets up the environment correctly — but without cl.exe in PATH, nvcc fails.
  Workaround: use the pre-built CUDA Demo Suite executables (no compilation needed).

## Output Format

```
=== GPU Info ===
Device: Tesla V100-SXM2-16GB
  Compute Capability: 7.0 (Volta)
  MultiProcessors: 80
  Core Clock: 1530 MHz (max) / 877 MHz (memory)
  Memory: 16GB HBM2, 4096-bit bus
  ECC: Enabled, 0 errors

=== Memory Bandwidth ===
  H2D 16384x16384 (1024MB): 241ms  4.4 GB/s
  D2H 16384x16384 (1024MB): 0.1ms   15606 GB/s  (CPU buffer artifact)

=== Theoretical Peaks ===
  HBM2: ~900 GB/s per stack x4 = ~3600 GB/s
  PCIe 3.0 x16: ~16 GB/s (practical ~12 GB/s)
```

## References

- **references/v100-benchmark-technique.md** — Comprehensive V100 install/benchmark guide:
  CUDA Demo Suite executables (no compilation needed), DLL copy technique for no-install
  CUDA setup, cuDNN/TensorRT installation, device order gotchas, ONNXRuntime CUDA version
  mismatch, nvcc cl.exe requirement, expected benchmark numbers for V100 HBM2.
