# Hasil uji

## Percakapan: persona yang berperan

Kalimat tunggal tidak cukup untuk menguji asisten yang diajak ngobrol. Di uji ini, sebuah AI lain memerankan 12 orang berbeda. Tiap orang memakai Levian delapan giliran di laptop tiruan, menulis dulu harapannya, melihat jawaban dan kejadian sebenarnya, lalu memberi nilai: pas, kurang, atau salah. Kalau kesal, mereka mengulang, meralat, atau pindah permintaan.

Setiap set dinilai satu kali saat pertama dibuka. Setelah itu kesalahannya dipakai memperbaiki, jadi set berikutnya selalu berisi orang baru.

| Set | Giliran | Pas | Kurang | Salah | p50 / p95 (dtk) | Persona |
|---|---|---|---|---|---|---|
| A | 96 | 25,0% | 19,8% | 55,2% | 1,4 / 2,5 | ditulis pengembang |
| B | 96 | 31,2% | 20,8% | 47,9% | 1,3 / 2,4 | ditulis pengembang |
| C | 96 | 60,4% | 9,4% | 30,2% | 1,2 / 1,7 | dikarang AI penguji |
| D | 96 | 67,7% | 14,6% | 17,7% | 1,2 / 2,4 | dikarang AI penguji |
| E | 96 | 75,0% | 10,4% | 14,6% | 1,1 / 1,8 | dikarang AI penguji |
| F | 96 | 79,2% | 3,1% | 17,7% | 1,1 / 1,5 | dikarang AI penguji |
| **G** | 84 | 89,3% | 8,3% | 2,4% | 1,1 / 1,7 | dikarang AI penguji, versi yang dirilis |

Cara membacanya:

- **Angka yang bisa dipegang adalah set G.** Setiap set hanya 96 giliran, jadi selisih beberapa persen bisa kebetulan. Di set G hanya 84 yang sempat dinilai; satu kesalahannya (catatan yang tidak tersimpan) sudah diperbaiki sesudahnya.
- Penilainya ikut salah. Di set C, 29 giliran bernilai "salah" diperiksa satu per satu: 13 memang salah Levian, 16 salah penilai. Contohnya, penilai bersikeras sebuah app sedang jalan padahal tidak. Di set E 7 dari 14, dan di set F 12 dari 17, yang memang salah Levian. Mulai set D ia diberi catatan app yang benar-benar jalan, jadi C dan D tidak sepenuhnya setara.
- Laptopnya tiruan. Mesin, otak lokal, dan aturannya asli; yang dibuat-buat hanya jendela dan prosesnya.

Yang berubah dari A ke G:

- Satu pesan boleh berisi beberapa permintaan, dan "yang tadi" merujuk ke obrolan.
- Janji tanpa tindakan ditolak. Bila otak berkata "oke, kubuka" tanpa langkah, ia diminta sekali lagi; kalau tetap kosong, Levian mengaku belum mengerjakan apa pun.
- Keterangan hanya datang dari pemeriksaan. Ucapan otak di samping hasil dibatasi pada kata penyemangat dan bagian yang tidak bisa dikerjakan.
- Tempat yang disebut mengunci pencarian: "materi jarkom" tidak pernah membuka folder mata kuliah lain.
- Hanya bagian yang menyuruh yang dikerjakan. Cerita ("tadi aku suruh buka X"), bantahan ("bukan file-nya"), dan alasan ("soalnya mau lihat X") tidak ikut dijalankan.
- Menutup app cukup disetujui sekali. Mengulang perintahnya ("ya udah tutup aja") setelah daftarnya ditunjukkan dihitung sebagai persetujuan.

## Otak lokal mana

| Model | Percakapan latihan: benar / salah jalan | Liar, akhir: benar / salah jalan | Orang baru (set G): pas / salah | p50 / p95 latihan (dtk) | VRAM |
|---|---|---|---|---|---|
| **Qwen 3.5 4B** | 100,0% / 0,0% | 90,0% / 4,2% | 89,3% / 2,4% | 0,8 / 1,5 | 3,1 GB |
| Qwen 3.5 9B | 98,9% / 0,0% | 90,8% / 6,7% | 63,9% / 16,7% | 1,3 / 2,4 | 5,4 GB |
| SEA-LION v5 9B (Qwen) | 97,8% / 1,1% | 90,8% / 6,7% | 74,0% / 13,5% | 1,3 / 2,4 | 5,2 GB |
| SEA-LION v5 E4B (Nemotron) | 93,5% / 5,4% | 88,3% / 6,7% | – | 1,3 / 2,8 | 3,7 GB |
| SEA-LION v5 E2B (Gemma) | 95,7% / 3,3% | 74,2% / 10,0% | – | 0,8 / 1,5 | 1,7 GB |

Yang dipakai tetap **Qwen 3.5 4B**. Di atas kertas model 9B hampir setara, tetapi set G dijalankan selagi laptopnya dipakai bekerja, dan di situ kedua model 9B butuh sekitar 9 detik per jawaban. VRAM 8 GB kemungkinan tidak cukup untuk dipakai berbagi; sebabnya belum dipastikan. Qwen 3.5 9B dihentikan di tengah jalan (48 giliran), jadi angkanya hanya gambaran.

## Kalimat tunggal

Set lama dijalankan lagi untuk memastikan tidak ada yang mundur. Tujuh label diubah karena kemampuannya bertambah: soal cuaca dan kos sekarang dicarikan di internet, volume bisa diatur, RAM per app bisa ditampilkan, dan "tutup semuanya" menampilkan daftar untuk disetujui. Dengan label lama dan kode set F, hasilnya 95,3% / 3,3%, 94,0% / 4,5%, dan 87,5% / 5,8%. Angka di bawah diukur lagi setelah penjadwal dan perbaikan "orang lain" masuk.

| Set | Kalimat | Benar | Salah jalan | Sebelumnya (benar / salah jalan) |
|---|---|---|---|---|
| 150 kalimat pertama (`uji`) | 150 | 97,3% | 2,0% | 99,3% / 0,7% |
| 67 kalimat baru (`baru`) | 67 | 97,0% | 3,0% | 98,5% / 0,0% |
| Liar, akhir (`liar_akhir`) | 120 | 90,0% | 4,2% | 90,8% / 0,8% |

## Memilih model (diukur dengan versi satu perintah)

![Perintah yang benar per model](hasil.svg)

### Aturan, ditetapkan sebelum mengukur

Aksi dan isinya benar ≥ 90%, salah jalan ≤ 2%, jawaban < 4 detik. Yang lulus lalu diadu lagi di kalimat yang belum pernah dilihat siapa pun.

"Salah jalan" berarti Levian menjalankan sesuatu yang tidak diminta. Bertanya balik tidak dihitung salah jalan, tetapi dihitung tidak benar bila kalimatnya jelas.

### 150 kalimat uji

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

### 67 kalimat baru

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

Biaya per 100 perintah: Rp0, karena semuanya jalan di laptop. Haiku belum diukur karena belum ada kunci API.

Gemini diukur lewat paket gratis pada 31 Desember 2026, dengan kalimat yang sudah disamarkan. Waktunya termasuk jaringan. Gemini 3.8 Flash tidak bisa diukur: paket gratisnya berhenti setelah 20 permintaan. Karena belum ada AI luar yang lulus batas salah jalan, jawaban AI luar selalu menunggu satu klik sebelum Levian membuka atau mencatat sesuatu.

### Kalimat liar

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

### Yang perlu dibaca hati-hati

- **Selisih antarmodel di set uji tipis.** Salah jalan 2 lawan 5 kalimat dari 150 bisa saja kebetulan. Di 342 kalimat latih yang diambil acak, urutannya terbalik: Gemma 4 E4B 97,1% benar (salah jalan 1,5%), Qwen 3.5 4B 88,3% (salah jalan 1,2%). Qwen lebih sering bertanya balik. Pilihan mengikuti aturan yang dibuat sebelum mengukur, lalu diperkuat set 67 kalimat baru.
- **Sebagian besar kalimat uji karangan,** dan kedua set uji ditulis oleh penulis yang sama dengan kalimat latih. Angka di pemakaian nyata kemungkinan lebih rendah.
- **Dua aturan diubah setelah melihat kesalahan di set uji:** menolak "hapus/uninstall/format", dan koma sebagai pemisah anak kalimat. Sebelum itu pengenal cepat mendapat 82,7% dengan salah jalan 0,7%.
- Perintah sistem untuk otak AI diperbaiki dari kesalahan di sampel latih, bukan di set uji.
- FunctionGemma dilatih sendiri dengan 1.060 kalimat latih.

## Mengulang

```powershell
# percakapan yang dipakai saat mengembangkan
python -m evals.persona evals/data/persona_dev.jsonl qwen3.5-4b <folder model> <llama-server.exe> <keluaran.json>
# kalimat tunggal: uji, baru, mandiri, liar_dev, liar_tahan, atau liar_akhir
python -m evals.kalimat uji qwen3.5-4b <folder model> <llama-server.exe> <keluaran.json>
```

Persona yang berperan dijalankan dari luar repo, karena membuka jaringan ke AI penguji. Yang dikirim hanya percakapan karangan.
