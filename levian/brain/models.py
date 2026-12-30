"""Model lokal yang dipakai. Dipilih lewat `evals/`, lihat docs/HASIL_UJI.md."""

from levian.brain.local import Model

QWEN_2B = Model("qwen3.5-2b", "Qwen 3.5 2B", "Qwen3.5-2B-Q4_K_M.gguf", "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf", "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", 1281)
QWEN_4B = Model("qwen3.5-4b", "Qwen 3.5 4B", "Qwen3.5-4B-Q4_K_M.gguf", "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf", "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4", 2741)
GEMMA_E2B = Model("gemma-4-e2b", "Gemma 4 E2B", "gemma-4-E2B-it-Q4_K_M.gguf", "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-Q4_K_M.gguf", "740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8", 3107)
GEMMA_E4B = Model("gemma-4-e4b", "Gemma 4 E4B", "gemma-4-E4B-it-Q4_K_M.gguf", "https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-Q4_K_M.gguf", "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87", 4977)
ALL = {m.id: m for m in (QWEN_2B, QWEN_4B, GEMMA_E2B, GEMMA_E4B)}
CHOSEN = QWEN_4B
