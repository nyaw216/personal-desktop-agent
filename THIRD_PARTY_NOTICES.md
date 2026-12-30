# Komponen pihak ketiga

| Komponen | Lisensi | Dipakai untuk |
|---|---|---|
| llama.cpp (`llama-server`) | MIT | Menjalankan model lokal. Teks lisensinya ikut di folder `engine/` |
| LLVM OpenMP runtime | Apache-2.0 WITH LLVM-exception | Ikut di paket llama.cpp |
| Gemma 4 (diunduh atas permintaan user) | [Apache-2.0](https://ai.google.dev/gemma/docs/gemma_4_license) | Otak lokal |
| Qwen 3.5 (pembanding) | Apache-2.0 | Benchmark |
| multilingual-e5-small | MIT | Pengenal kalimat |
| FastAPI, onnxruntime, uvicorn, httpx, pywebview, psutil, pypdf, keyring, numpy, pythonnet, nvidia-ml-py | MIT / BSD | Kerangka app |
| tokenizers | Apache-2.0 | Pengenal kalimat |
| pywin32 | PSF | Akses Windows |

Model Gemma dan Qwen tidak disertakan di repo ini maupun di paket app.
