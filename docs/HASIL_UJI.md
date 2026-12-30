# Hasil uji pemahaman perintah

![Perintah yang benar per model](hasil.svg)

## Aturan, ditetapkan sebelum mengukur

Aksi dan isinya benar ≥ 90%, salah jalan ≤ 2%, jawaban < 4 detik. Yang lulus lalu diadu lagi di kalimat yang belum pernah dilihat siapa pun.

"Salah jalan" berarti Levian menjalankan sesuatu yang tidak diminta. Bertanya balik tidak dihitung salah jalan, tetapi dihitung tidak benar bila kalimatnya jelas.

## 150 kalimat uji

120 perintah sehari-hari dan 30 jebakan (ambigu, di luar kemampuan, atau sekadar bercerita). Laptop: RTX 4070 Laptop 8 GB, model Q4_K_M, llama.cpp Vulkan.

| Mesin | Aksi dan isi benar | Salah jalan | Bertanya | p50 / p95 (ms) | Muat (dtk) | VRAM | Lulus |
|---|---|---|---|---|---|---|---|
| Pengenal cepat saja | 85,3% | 0,0% | 34,7% | 6 / 10 | 0,3 | 0 | – |
| FunctionGemma 270M, dilatih khusus, setelah pengenal | 98,0% | 0,7% | 21,3% | 7 / 647 | 4,5 | – | ya |
| FunctionGemma 270M, dilatih khusus, sendirian | 94,7% | 3,3% | 22,0% | 602 / 892 | 4,5 | – | tidak |
| **Qwen 3.5 4B, setelah pengenal** | 97,3% | 1,3% | 21,3% | 7 / 378 | 4,7 | 2877 MB | ya |
| Qwen 3.5 4B sendirian | 94,0% | 2,0% | 24,0% | 309 / 442 | 4,7 | 2877 MB | ya |
| Gemma 4 E4B, setelah pengenal | 95,3% | 3,3% | 20,0% | 7 / 891 | 4,4 | 3157 MB | tidak |
| Gemma 4 E4B sendirian | 94,0% | 4,7% | 20,0% | 792 / 1017 | 4,4 | 3157 MB | tidak |
| Gemma 4 E2B, setelah pengenal | 94,7% | 4,0% | 19,3% | 7 / 532 | 3,8 | 1614 MB | tidak |
| Gemma 4 E2B sendirian | 95,3% | 4,0% | 18,7% | 470 / 581 | 3,8 | 1614 MB | tidak |
| Qwen 3.5 2B, setelah pengenal | 92,7% | 4,0% | 22,0% | 7 / 182 | 5,4 | 1356 MB | tidak |
| Qwen 3.5 2B sendirian | 83,3% | 8,0% | 27,3% | 154 / 210 | 5,4 | 1356 MB | tidak |
| Gemini 3.5 Flash-Lite (API), setelah pengenal | 94,0% | 3,3% | 22,7% | 7 / 3699 | – | – | tidak |
| Gemini 3.5 Flash-Lite (API) sendirian | 86,7% | 7,3% | 24,7% | 1077 / 6077 | – | – | tidak |
| Haiku 5.5 | belum diukur | | | | | | |

Dua kombinasi lulus: FunctionGemma dan Qwen 3.5 4B, sama-sama di belakang pengenal cepat. Otak AI dipanggil untuk 24% kalimat; sisanya selesai di pengenal cepat dalam ±7 ms.

## 67 kalimat baru

52 perintah dan 15 jebakan, ditulis setelah semua aturan dan pelatihan selesai ([baru.jsonl](../evals/data/baru.jsonl)). Tidak ada yang diubah sesudah melihat hasilnya.

| Mesin, setelah pengenal | Aksi dan isi benar | Salah jalan | p50 / p95 (ms) |
|---|---|---|---|
| Pengenal cepat saja | 77,6% | 0,0% | 10 / 16 |
| **Qwen 3.5 4B** | **95,5%** | **0,0%** | 12 / 339 |
| Gemma 4 E4B | 95,5% | 3,0% | 12 / 707 |
| Gemma 4 E2B | 92,5% | 4,5% | 12 / 450 |
| Gemini 3.5 Flash-Lite (API, paket gratis) | 89,6% | 4,5% | 8 / 5300 |
| FunctionGemma 270M, dilatih khusus | 89,6% | 6,0% | 12 / 828 |

**Yang dipakai: Qwen 3.5 4B di belakang pengenal cepat.** Hanya kombinasi itu yang lulus kedua batas di dua set. FunctionGemma unggul tipis di 150 kalimat pertama, tetapi jatuh di kalimat baru: gaya kalimat latihnya mirip set uji pertama. Tiga kesalahan Qwen di set baru semuanya bertanya balik, bukan salah jalan. Di set baru otak AI lebih sering dipanggil, 34%.

Biaya per 100 perintah: Rp0, karena semuanya jalan di laptop. Haiku belum diukur karena belum ada kunci API. Perintahnya: `python -m evals.llm haiku uji …`.

Gemini diukur lewat paket gratis pada 31 Desember 2026, dengan kalimat yang sudah disamarkan. Waktunya termasuk jaringan. Gemini 3.8 Flash tidak bisa diukur: paket gratisnya berhenti setelah 20 permintaan. Karena belum ada AI luar yang lulus batas salah jalan, jawaban AI luar selalu menunggu satu klik sebelum Levian membuka atau mencatat sesuatu.

## Kalimat liar

Dua set di atas masih terlalu rapi. Tiga penulis otomatis yang terpisah, tanpa melihat kode pencocokan, menulis kalimat yang lebih berantakan: salah ketik parah, curhat dulu baru minta, campur Jawa dan Inggris, ralat di tengah kalimat, larangan, dan jebakan. Versi lama langsung jatuh:

| Set, otak Qwen 3.5 4B di belakang pengenal cepat | Kalimat | Versi lama: benar / salah jalan | Sekarang: benar / salah jalan |
|---|---|---|---|
| Mandiri (`mandiri`) | 95 | 89,5% / 3,2% | dipakai memperbaiki |
| Liar, untuk memperbaiki (`liar_dev`) | 119 | 74,0% / 5,0% | dipakai memperbaiki |
| Liar, tahanan pertama (`liar_tahan`) | 119 | 73,1% / 5,0% | 83,2% / 7,6% saat pertama dibuka, lalu ikut dipakai memperbaiki |
| **Liar, akhir (`liar_akhir`)** | **120** | tidak diukur | **90,8% / 0,8%** |

**Angka yang bisa dipegang adalah baris terakhir.** Set itu ditulis saat perbaikan masih berjalan, dinilai satu kali setelah semuanya dikunci, dan tidak ada yang disetel sesudahnya. Separuh jawaban muncul dalam 0,26 detik, 95% dalam 0,37 detik. Bila pertanyaan yang sudah menawarkan jawaban benar ikut dihitung, 92,5% beres dengan paling banyak satu klik. Tanpa otak lokal: 64,2% benar, 0% salah jalan, dan 90,8% beres dengan satu klik.

Yang berubah:

- Otak lokal diberi daftar app, game, situs, mata kuliah, dan proyek di laptop, jadi "yutub" dan "porto" dikenali. Daftar itu tidak pernah ikut ke AI luar.
- Benda yang akan dibuka harus disebut di kalimatnya. Kalau hanya tebakan otak, Levian menawarkan tombol dulu.
- "Tutup" butuh tanda menyudahi. "ZOOM ZOOM ZOOM" ditanya dulu, bukan langsung ditutup.
- "Buka spotify, eh ga usah, claude aja" mengikuti ralatnya. "Jgn buka discord" tidak menjalankan apa-apa.
- Pengenal cepat dilatih ulang dengan 333 kalimat dari tiga set yang dipakai memperbaiki.

Di versi sekarang, 150 kalimat pertama mendapat 99,3% / 0,7% dan 67 kalimat baru 98,5% / 0%. Keduanya sudah pernah dilihat, jadi hanya menunjukkan tidak ada yang mundur. Tabel perbandingan model di atas diukur dengan versi lama.

## Yang perlu dibaca hati-hati

- **Selisih antarmodel di set uji tipis.** Salah jalan 2 lawan 5 kalimat dari 150 bisa saja kebetulan. Di 342 kalimat latih yang diambil acak, urutannya terbalik: Gemma 4 E4B 97,1% benar (salah jalan 1,5%), Qwen 3.5 4B 88,3% (salah jalan 1,2%). Qwen lebih sering bertanya balik. Pilihan mengikuti aturan yang dibuat sebelum mengukur, lalu diperkuat set 67 kalimat baru.
- **Sebagian besar kalimat uji karangan,** dan kedua set uji ditulis oleh penulis yang sama dengan kalimat latih. Angka di pemakaian nyata kemungkinan lebih rendah.
- **Dua aturan diubah setelah melihat kesalahan di set uji:** menolak "hapus/uninstall/format", dan koma sebagai pemisah anak kalimat. Sebelum itu pengenal cepat mendapat 82,7% dengan salah jalan 0,7%.
- Perintah sistem untuk otak AI diperbaiki dari kesalahan di sampel latih, bukan di set uji.
- FunctionGemma dilatih sendiri dengan 1.060 kalimat latih.

## Mengulang

```powershell
python -m evals.llm qwen3.5-4b uji <folder model> <llama-server.exe> <folder hasil>\qwen3.5-4b-uji.json
python -m evals.gabungan <folder hasil>
python -m evals.grafik <folder hasil>\gabungan.json
# set kalimat baru: ganti `uji` dengan `baru`, `mandiri`, `liar_dev`, `liar_tahan`, atau `liar_akhir`, lalu
python -m evals.gabungan <folder hasil baru> --data=baru
```
