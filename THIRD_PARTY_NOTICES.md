# Komponen pihak ketiga

| Komponen | Lisensi | Dipakai untuk |
|---|---|---|
| llama.cpp (`llama-server`) | MIT | Menjalankan model lokal. Teks lisensinya ikut di folder `engine/` |
| NVIDIA CUDA runtime (hanya diunduh di laptop NVIDIA, tidak ikut paket) | [NVIDIA CUDA Toolkit EULA](https://docs.nvidia.com/cuda/eula/index.html) | Mempercepat llama.cpp |
| LLVM OpenMP runtime | Apache-2.0 WITH LLVM-exception | Ikut di paket llama.cpp |
| Qwen 3.5 4B (diunduh atas permintaan user) | Apache-2.0 | Otak lokal |
| Gemma 4 26B dan model pendampingnya untuk mempercepat jawaban (MTP, diunduh atas permintaan user) | Apache-2.0 | Otak lokal untuk laptop yang kuat |
| Gemma 4 E2B dan E4B, Qwen 3.5 2B, FunctionGemma (pembanding) | Apache-2.0, Apache-2.0, [Gemma Terms of Use](https://ai.google.dev/gemma/terms) | Benchmark |
| multilingual-e5-small | MIT | Pengenal kalimat |
| FastAPI, onnxruntime, uvicorn, httpx, pywebview, psutil, pypdf, keyring, numpy, pythonnet, nvidia-ml-py | MIT / BSD | Kerangka app |
| tokenizers | Apache-2.0 | Pengenal kalimat |
| pywin32 | PSF | Akses Windows |

Model Gemma dan Qwen tidak disertakan di repo ini maupun di paket app.
