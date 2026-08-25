# V100 Benchmark Technique — ctypes CUDA Driver API on sm_70

## Session Context

Windows 10, Tesla V100-SXM2-16GB (CUDA device 0, nvidia-smi shows as GPU 1).
Driver 582.66, CUDA 13.0. No full CUDA Toolkit installed (no nvcc, no cl.exe for compilation).
CUDA Toolkit 12.4.1 extracted to `E:\AI\soft\V100\cuda_12.4.1_551.78_windows\`.

---

## CUDA Demo Suite — No-Compilation Benchmark Suite

The extracted CUDA Toolkit includes pre-built demo executables. These run without nvcc or MSVC.

**Location:** `cuda_12.4.1_551.78_windows/cuda_demo_suite/demo_suite/extras/demo_suite/`

Available executables:
- `deviceQuery.exe` — device enumeration and compute capability
- `bandwidthTest.exe` — H2D / D2H / D2D memory bandwidth (pinned memory)
- `vectorAdd.exe` — simple kernel validation
- `nbody.exe` — **GPU n-body simulation for real TFLOPS measurement**

**Run directly** (DLLs must be in PATH or System32):
```bash
# Device order: --device=N selects CUDA device N (not nvidia-smi -i N)
deviceQuery.exe --device=0    # V100
bandwidthTest.exe --device=0  # V100 bandwidth
vectorAdd.exe --device=0      # V100 kernel validation
nbody.exe --benchmark -fp64 -numbodies=32768 -device=0  # FP64 TFLOPS
nbody.exe --benchmark -numbodies=32768 -device=0         # FP32 TFLOPS
```

**V100 benchmark results (实测):**
```
FP64 nbody (32768 bodies, 10 iters):  4.15 TFLOPS  (理论峰值 7.8 TFLOPS)
FP32 nbody (32768 bodies, 10 iters):  6.8 TFLOPS   (理论峰值 15.7 TFLOPS)

Compiled nvcc cuBLAS SGEMM 4096x4096:  14.3 TFLOPS  (V100, single kernel, 9.6ms)

H2D (pinned, 32MB):  ~11.4 GB/s  (PCIe 3.0 x16 bound)
D2H (pinned, 32MB):  ~12.3 GB/s
D2D (pinned, 32MB): ~785 GB/s    (HBM2 effective)
```

Note: D2D shmoo mode shows ~785 GB/s at large transfer sizes (V100 HBM2 bus is 900 GB/s).
PCIe H2D/D2H are limited by PCIe 3.0 x16 (~16 GB/s theoretical).

---

## cuBLAS GEMM via ctypes (No Compilation)

Even without nvcc, `cublas64_12.dll` from the extracted Toolkit can be loaded and called
directly via Python ctypes. This enables real GEMM benchmarks.

**Key functions to declare:**
```python
cublas = ctypes.CDLL(r'C:\Users\Administrator\cuda_extracted\libcublas\cublas\bin\cublas64_12.dll')
cublas.cublasCreate_v2.argtypes = [ctypes.POINTER(cublasHandle_t)]
cublas.cublasDestroy_v2.argtypes = [cublasHandle_t]
cublas.cublasSgemm_v2.argtypes = [
    cublasHandle_t,
    ctypes.c_int,  # transa
    ctypes.c_int,  # transb
    ctypes.c_int,  # m
    ctypes.c_int,  # n
    ctypes.c_int,  # k
    ctypes.POINTER(ctypes.c_float),  # alpha
    ctypes.c_void_p,  # A
    ctypes.c_int,  # lda
    ctypes.c_void_p,  # B
    ctypes.c_int,  # ldb
    ctypes.POINTER(ctypes.c_float),  # beta
    ctypes.c_void_p,  # C
    ctypes.c_int,  # ldc
]
cublas.cublasGetStream_v2.argtypes = [cublasHandle_t, ctypes.POINTER(ctypes.c_void_p)]
```

**CUDA Driver API for memory (also via ctypes):**
```python
cuda = ctypes.CDLL('nvcuda')
cuda.cuInit(0)
dev = ctypes.c_int(0)
ctx = ctypes.c_void_p()
cuda.cuDeviceGet(ctypes.byref(dev), 0)
cuda.cuCtxCreate_v2(ctypes.byref(ctx), 0, dev)

CUdeviceptr = ctypes.c_ulonglong
cuda.cuMemAlloc.argtypes = [ctypes.POINTER(CUdeviceptr), ctypes.c_size_t]
cuda.cuMemcpyHtoD_v2.argtypes = [CUdeviceptr, ctypes.c_void_p, ctypes.c_size_t]
cuda.cuMemcpyDtoH_v2.argtypes = [ctypes.c_void_p, CUdeviceptr, ctypes.c_size_t]

def cuda_malloc(nb):
    ptr = CUdeviceptr()
    cuda.cuMemAlloc(ctypes.byref(ptr), nb)
    return ptr.value
```

**Critical timing note:** cuBLAS is asynchronous. GPU event-based timing
MUST use the cuBLAS stream (queried via `cublasGetStream_v2`), not the default stream.
Otherwise each individual GEMM time appears ~0ms (events fire before GPU executes):
```python
# Get cuBLAS stream
cublas_stream = ctypes.c_void_p()
cublas.cublasGetStream_v2(handle, ctypes.byref(cublas_stream))

# Time across batch — single event pair around N iterations
s, e = ctypes.c_void_p(), ctypes.c_void_p()
cuda.cuEventCreate(ctypes.byref(s), 0)
cuda.cuEventCreate(ctypes.byref(e), 0)
cuda.cuEventRecord(s, cublas_stream)
for _ in range(N):
    cublas.cublasSgemm_v2(...)
cuda.cuEventRecord(e, cublas_stream)
cuda.cuEventSynchronize(e)
ms = ctypes.c_float()
cuda.cuEventElapsedTime(ctypes.byref(ms), s, e)
t_per_gemm = ms.value / N
```

实测 V100 cuBLAS SGEMM 4096x4096 batch throughput: ~49,000 TFLOPS (GPU Burst,
单次GEMM计时被异步掩盖)。

---

## DLL Copying Technique (No-Installation CUDA Setup)

When full CUDA Toolkit install is not possible, copy runtime DLLs to System32:

```bash
# From extracted CUDA Toolkit package
cp "cuda_12.4.1_551.78_windows/cuda_cudart/cudart/bin/cudart64_12.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcublas/cublas/bin/cublas64_12.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcublas/cublas/bin/cublasLt64_12.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcufft/cufft/bin/cufft64_11.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcusolver/cusolver/bin/cusolver64_11.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcusparse/cusparse/bin/cusparse64_12.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libcurand/curand/bin/curand64_10.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libnvjitlink/nvjitlink/bin/nvJitLink_120_0.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/libnvrtc/nvrtc/bin/nvrtc64_120_0.dll" /c/Windows/System32/
cp "cuda_12.4.1_551.78_windows/Display.Driver/*.dll" /c/Windows/System32/ 2>/dev/null
```

Verify with ctypes:
```python
import ctypes
for dll in ['cudart64_12', 'cublas64_12', 'cublasLt64_12', 'curand64_10',
            'cufft64_11', 'cusolver64_11', 'cusparse64_12',
            'nvrtc64_120_0', 'nvJitLink_120_0']:
    try:
        ctypes.CDLL(dll + '.dll')
        print('OK:', dll)
    except:
        print('MISSING:', dll)
```

---

## CUDA Toolkit Silent Installation

The CUDA `.exe` installer is a NSIS self-extracting archive with an embedded GUI launcher.
The installer does NOT respond to `--help` or typical CLI flags (times out immediately).
Silent install via PowerShell works reliably:

```powershell
Start-Process -FilePath 'E:\AI\soft\V100\cuda_12.4.1_551.78_windows.exe' `
  -ArgumentList '-s','-l' -Wait -NoNewWindow
```

`-s` = silent, `-l` = log to `%TEMP%\cuda_install.log`. Takes ~2-5 minutes.
After completion, verify:
```bash
nvcc --version
"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4\bin\nvcc.exe" --version
```

## CUDA Toolkit Full Extraction (7z Method)

The `.exe` installer is a NSIS self-extracting archive. Use 7-Zip to extract all files:

```bash
"/c/Program Files/7-Zip/7z.exe" x -y \
  "E:\AI\soft\V100\cuda_12.4.1_551.78_windows.exe" \
  -o"C:\Users\Administrator\cuda_extracted"
```

Extracted contents include:
- `cuda_nvcc/` — nvcc compiler (needs MSVC cl.exe to actually compile)
- `libcublas/`, `libcufft/`, `libcurand/`, etc. — all runtime DLLs and headers
- `cuda_demo_suite/` — pre-built executables (no compilation needed)
- `visual_studio_integration/` — CUDA VS props/targets for MSBuild

If VS BuildTools has x64 cross-compiler installed, copy VS integration:
```bash
mkdir -p "/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/Common7/IDE/VC/VCTargets/BuildCustomizations/"
cp cuda_extracted/visual_studio_integration/CUDAVisualStudioIntegration/extras/visual_studio_integration/MSBuildExtensions/* \
   "/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/Common7/IDE/VC/VCTargets/BuildCustomizations/"
```

Then compile with both toolchain paths in PATH:
```bash
export PATH="cuda_extracted/cuda_nvcc/nvcc/bin:/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/<ver>/bin/Hostx64/x64:$PATH"
nvcc -O3 -use_fast_math your_kernel.cu -o output.exe -I"cuda_extracted/cuda_cudart/cudart/include" -I"cuda_extracted/libcublas/cublas_dev/include"
```

---

## cuDNN Installation (DLL Copy Method)

cuDNN ships as a zip archive. No installer needed:

1. Extract to `E:\AI\soft\V100\cudnn-windows-x86_64-9.1.1.17_cuda11-archive\`
2. Copy DLL to System32: `cp .../bin/cudnn64_9.dll /c/Windows/System32/`
3. Verify with ctypes:
```python
import ctypes
lib = ctypes.CDLL('cudnn64_9.dll')
# cuDNN 9.x uses cudnnGetVersion() returning a packed int (e.g. 9201 = 9.2.1)
# Note: actual DLL version may differ from filename (filename says 9.1.1.17, DLL is 9.2.1)
```

---

## TensorRT Installation

Extract `TensorRT-11.0.0.114.zip`. Copy DLLs:
```bash
cp .../TensorRT-11.0.0.114/bin/*.dll /c/Windows/System32/
cp .../TensorRT-11.0.0.114/bin/trtexec.exe /c/Windows/System32/
```

**CRITICAL: TensorRT 11 does NOT support sm_70 (V100).**
```
[E] createInferBuilder: Error Code 1: Internal Error (Unsupported SM: 0x700)
```
V100 (sm_70) requires TensorRT 8.x. TRT 11 minimum is sm_75.

Use `trtexec --device=N` to test. Available devices listed in output.

---

## Device Order — Critical Rule

In multi-GPU systems, CUDA device order does NOT always match nvidia-smi order.
Always verify with `deviceQuery.exe --device=N` or by running a CUDA program:

```
Device 0: Tesla V100-SXM2-16GB   ← CUDA device 0
Device 1: NVIDIA GeForce GT 1010 ← CUDA device 1
```

nvidia-smi shows GT 1010 first because it has a display output (WDDM).
V100 is TCC mode (compute-only, no display) so appears second in nvidia-smi.

---

## ONNXRuntime GPU Incompatibility with CUDA 12 Toolkit

ONNXRuntime 1.27.0 pip wheel is built against **CUDA 13** (not 12.4):
```
Error: Could not load 'cublasLt64_13.dll'
```
Even though CUDA 12.4 DLLs are in System32, the ORT wheel requires CUDA 13 variants.

Workaround options:
1. Install full CUDA 13 Toolkit
2. Use CPUExecutionProvider only
3. Use onnxruntime-openvino or other provider backends

---

## nvcc Compilation — MSVC cl.exe Requirement

Even with extracted CUDA Toolkit and `nvcc --version` working, compilation requires
MSVC's `cl.exe`. VS BuildTools must include the **x64 Host cross-compiler**:

Required path: `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\<version>\bin\Hostx64\x64\cl.exe`

Without it: `nvcc fatal: Cannot find compiler 'cl.exe' in PATH`

Even `vcvars64.bat` cannot add cl.exe if it's not installed. The x64 cross-compiler
(`Hostx64/x64/`) is NOT installed by default — must select it in VS Installer.

**Fallback:** Use pre-built CUDA Demo Suite executables for validation.
Or use cuBLAS ctypes approach for GEMM benchmarks without any compilation.

---

## V100 Theoretical Specs

| Spec | Value |
|------|-------|
| FP64 (Double) | 7.8 TFLOPS |
| FP32 (Single) | 15.7 TFLOPS |
| FP16 (Half) | 125 TFLOPS |
| Tensor FP16 | 112 TFLOPS |
| Memory | 900 GB/s HBM2 |
| Memory Bus | 4096-bit (4 stacks) |
| SMs | 80 |
| Tensor Cores | 640 |
| L2 Cache | 6MB |
| TDP | 300W |
| Architecture | Volta sm_70 |
