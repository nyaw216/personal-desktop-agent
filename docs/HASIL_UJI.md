# Hasil uji pemahaman perintah

![Perintah yang benar per model](hasil.svg)

## Aturan, ditetapkan sebelum mengukur

Aksi dan isinya benar ≥ 90%, salah jalan ≤ 2%, jawaban < 4 detik. Dari yang lulus, dipilih yang paling benar.

"Salah jalan" berarti NYALA menjalankan sesuatu yang tidak diminta. Bertanya balik tidak dihitung salah jalan, tetapi dihitung tidak benar bila kalimatnya jelas.

## 150 kalimat uji

120 perintah sehari-hari dan 30 jebakan (ambigu, di luar kemampuan, atau sekadar bercerita). Laptop: RTX dengan VRAM 8 GB, model Q4_K_M, llama.cpp Vulkan.

@TABEL@

**Yang dipakai: Qwen 3.5 4B di belakang pengenal cepat.** Hanya kombinasi itu yang lulus kedua batas. Otak AI dipanggil untuk 24% kalimat; sisanya selesai di pengenal cepat dalam ±7 ms.

Biaya per 100 perintah: Rp0, karena semuanya jalan di laptop. Haiku belum diukur karena belum ada kunci API. Perintahnya: `python -m evals.llm haiku uji …`.

## Yang perlu dibaca hati-hati

- **Selisih antarmodel di set uji tipis.** Salah jalan 2 lawan 5 kalimat dari 150 bisa saja kebetulan. Di 342 kalimat latih yang diambil acak, urutannya terbalik: Gemma 4 E4B 97,1% benar (salah jalan 1,5%), Qwen 3.5 4B 88,3% (salah jalan 1,2%). Qwen lebih sering bertanya balik. Pilihan tetap mengikuti aturan di set uji karena aturannya dibuat lebih dulu.
- **Sebagian besar kalimat uji karangan,** ditulis oleh penulis yang sama dengan kalimat latih. Angka di pemakaian nyata kemungkinan lebih rendah.
- **Dua aturan diubah setelah melihat kesalahan di set uji:** menolak "hapus/uninstall/format", dan koma sebagai pemisah anak kalimat. Sebelum itu pengenal cepat mendapat 82,7% dengan salah jalan 0,7%.
- Perintah sistem untuk otak AI diperbaiki dari kesalahan di sampel latih, bukan di set uji.
- FunctionGemma dilatih sendiri dengan 1.060 kalimat latih.

## Mengulang

```powershell
python -m evals.llm qwen3.5-4b uji <folder model> <llama-server.exe> <folder hasil>\qwen3.5-4b-uji.json
python -m evals.gabungan <folder hasil>
python -m evals.grafik <folder hasil>\gabungan.json
```
