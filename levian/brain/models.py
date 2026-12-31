"""Model lokal yang dipakai. Dipilih lewat `evals/`, lihat docs/HASIL_UJI.md."""

from levian.brain.local import Model

QWEN_2B = Model("qwen3.5-2b", "Qwen 3.5 2B", "Qwen3.5-2B-Q4_K_M.gguf", "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf", "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", 1281)
QWEN_4B = Model("qwen3.5-4b", "Qwen 3.5 4B", "Qwen3.5-4B-Q4_K_M.gguf", "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf", "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4", 2741)
GEMMA_E2B = Model("gemma-4-e2b", "Gemma 4 E2B", "gemma-4-E2B-it-Q4_K_M.gguf", "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-Q4_K_M.gguf", "740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8", 3107)
GEMMA_E4B = Model("gemma-4-e4b", "Gemma 4 E4B", "gemma-4-E4B-it-Q4_K_M.gguf", "https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-Q4_K_M.gguf", "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87", 4977)
GEMMA_26B = Model("gemma-4-26b", "Gemma 4 26B", "gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf", "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-qat-GGUF/resolve/main/gemma-4-26B-A4B-it-qat-UD-Q4_K_XL.gguf",
                  "a7c5bc715f5ff8e99a3e8901ce7d2b42b402c669bf24f7c5250747633d0f5891", 14501, ("-ncmoe", "20", "-t", "8", "--cache-ram", "0"), sharp=True, ram_gb=12, helper="mtp-gemma-4-26B-A4B-it.gguf",
                  more=(("mtp-gemma-4-26B-A4B-it.gguf", "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-qat-GGUF/resolve/main/mtp-gemma-4-26B-A4B-it.gguf", "7272d97595f0d4c74bd7b623492b7dbdaafd8b7c72f329a8270ba4eca68f768a"),))
"""Campuran pakar: 4 miliar yang aktif tiap kata, jadi sebagian besar boleh tinggal di RAM dan tetap cepat."""
ALL = {m.id: m for m in (QWEN_2B, QWEN_4B, GEMMA_E2B, GEMMA_E4B, GEMMA_26B)}
CHOSEN = QWEN_4B
"""Jalan di hampir semua laptop, dan menggantikan `BEST` selama RAM sedang penuh."""
BEST = GEMMA_26B


def for_laptop(ram_gb: float, vram_gb: float) -> tuple[Model, Model | None]:
    """(model terbaik yang sanggup dijalankan laptop ini, penggantinya). Angkanya ukuran total, bukan yang sedang bebas."""
    return (BEST, CHOSEN) if ram_gb >= 30 and vram_gb >= 7.5 else (CHOSEN, None)
