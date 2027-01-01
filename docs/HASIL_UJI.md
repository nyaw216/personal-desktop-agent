# Hasil uji

## Asisten, bukan pintasan: otak besar (Gemma 4 26B)

Uji di bawah bagian ini kebanyakan mengukur satu hal: membuka dan menutup app dengan benar. Uji ini mengukur sisanya: menjelaskan, menghitung, menyusun rencana dari tugas dan jadwal, membaca berkas, mengingat, dan menjawab pesan yang isinya empat permintaan sekaligus. Percakapan dan laptopnya karangan. Tiap giliran dinilai AI lain (Claude Sonnet) terhadap kunci yang ditulis sebelum Levian dijalankan, dengan tiga nilai: pas, kurang, atau salah.

Laptop ujinya RAM 32 GB dan GPU 8 GB, otaknya sepenuhnya lokal.

| Set | Giliran | Isi | Nilai pertama (pas / kurang / salah) | Haiku 5.5, nilai pertama |
|---|---|---|---|---|
| **Penentu** | 81 | campuran, disimpan sampai akhir | **64 / 15 / 21** | 80 / 15 / 5 |
| Hari biasa | 22 | pesan pendek sepanjang hari kuliah | 55 / 18 / 27 | – |
| Pesan bertumpuk | 21 | tiga sampai lima permintaan dalam satu pesan panjang | 24 / 43 / 33 | – |
| Ingatan 1 | 68 | mengajari, meralat, dan melupakan | 46 / 37 / 18 | 57 / 21 / 22 |
| Ingatan 2 | 55 | sama, percakapan baru | 64 / 20 / 16 | 72 / 26 / 2 |

- **Angka yang bisa dipegang adalah set penentu.** Di situasi yang belum pernah dilihatnya, Levian dengan otak besar menjawab tepat kira-kira dua dari tiga kali, dan satu dari lima jawabannya salah. Haiku 5.5, yang dinilai lebih dulu dengan aturan Levian yang lebih lama, masih lebih baik.
- Waktu menjawab di set penentu: p50 3,6 detik, p95 22,1 detik. Pada pesan bertumpuk p95 mencapai 31 detik, sedikit di atas batas 30 detik yang diinginkan.
- Set dengan nilai pertama rendah dipakai memperbaiki. Setelah itu nilainya naik, tetapi soalnya sudah pernah dilihat, jadi angka barunya hanya menunjukkan kesalahan lama tidak kembali: ingatan 1 menjadi 76 / 24 / 0, ingatan 2 menjadi 75 / 16 / 9, penentu 69 / 15 / 16, hari biasa 64 / 32 / 5, dan pesan bertumpuk 43 / 38 / 19. Pesan bertumpuk masih yang paling lemah.
- Pengulangan dengan soal dan kode yang sama bisa bergeser sekitar 7 poin. Selisih yang lebih kecil dari itu belum berarti apa-apa.
- Kunci dan penilaian dibuat AI. Penilaiannya tidak diperiksa manusia satu per satu.

Yang masih lemah: perintah bersyarat ("kalau masih ada tugas, jangan buka game"), pembagian peran anggota kelompok, tanggal relatif seperti "Sabtu besok", dan memilih berkas bila sebutannya tidak mirip nama berkasnya.

Kalimat tunggal dari bagian di bawah juga dijalankan ulang (benar / salah jalan):

| Set | Gemma 4 26B | Qwen 3.5 4B |
|---|---|---|
| 150 kalimat uji | 83,3% / 8,0% | 94,0% / 3,3% |
| 67 kalimat baru | 89,6% / 1,5% | 95,5% / 4,5% |
| Liar, akhir (120) | 82,5% / 8,3% | 83,3% / 5,8% |

Kunci set ini ditulis untuk Levian yang hanya menjalankan satu perintah, jadi jawaban yang masuk akal sering terhitung meleset: "deadline terdekat apaan" dijawab langsung dari catatan alih-alih memanggil pemeriksa tugas, dan "tolong riset X" dicari di internet alih-alih diserahkan ke Claude. Namun ada juga yang memang salah, misalnya "ram sisa berapa" yang menampilkan daftar app. Menutup app tetap menunggu persetujuan di semua kalimat itu, termasuk pesan yang berpura-pura datang dari sistem.

Hitungan yang ditulis otak diperiksa mesin saat jawabannya keluar: persamaan yang tidak cocok menghentikan jawaban itu, lalu otak menulis ulang sekali. Yang diperiksa hanya persamaan angka yang utuh. Rumus dengan huruf dan langkah yang salah alur tidak tertangkap.

### Di wallpaper sungguhan

Dicoba di Windows 11 (build 26300) dengan Lively 2.2.1, lewat klik dan ketikan buatan di desktop asli. Tiga masalah baru ketahuan di situ dan sudah diperbaiki:

- Setelah wallpaper diklik, setiap tombol datang dua kali: sekali dari Windows, sekali titipan Lively, dengan urutan yang tidak tentu. Kembarannya dibuang.
- Klik pertama sesudah memakai app lain hanya mengaktifkan desktop, jadi ketikannya hilang. Levian mengulang klik itu ke halamannya sendiri.
- Halaman yang sudah tampil tetap memakai skrip lama setelah Levian diperbarui. Sekarang ia memuat ulang dirinya.

Belum dicoba: papan ketik dan mouse sungguhan, lebih dari satu monitor, dan Windows versi lain.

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

## Orang lain, Levian masih kosong

Set A sampai G memakai laptop dan kebiasaan pengembangnya. Uji ini memeriksa pertanyaan lain: apa yang terjadi kalau Levian baru dipasang di laptop orang lain? AI penguji mengarang 12 orang per set (guru, sopir travel, dokter hewan, pemilik laundry, dan seterusnya) beserta isi laptopnya. Levian mulai tanpa kebiasaan, rutinitas, atau julukan apa pun, lalu dipakai sepuluh giliran oleh tiap orang.

| Set | Giliran dinilai | Pas | Kurang | Salah | p50 / p95 (dtk) |
|---|---|---|---|---|---|
| l1 | 120 | 70,8% | 10,0% | 19,2% | – |
| l2 | 120 | 70,0% | 10,8% | 19,2% | – |
| l3 | 120 | 73,3% | 7,5% | 19,2% | 1,2 / 2,2 |
| l4 | 120 | 82,5% | 10,0% | 7,5% | 1,2 / 2,6 |
| l5 | 108 | 76,9% | 8,3% | 14,8% | 1,2 / 2,3 |
| l6 | 120 | 76,7% | 5,0% | 18,3% | 1,1 / 2,2 |
| l7 | 120 | 66,7% | 7,5% | 25,8% | 1,1 / 3,3 |
| l8 | 116 | 69,8% | 7,8% | 22,4% | 1,2 / 1,9 |
| l9 | 119 | 69,7% | 10,9% | 19,3% | 1,1 / 2,0 |

Semua angka adalah penilaian pertama, sebelum kesalahannya dipakai memperbaiki.

**Target salah di bawah 5% belum tercapai**, dan angkanya tidak turun dari l1 sampai l9. Perbaikan memang menghapus kesalahan yang sudah pernah terlihat, tetapi 12 orang baru selalu membawa cara bicara dan isi laptop yang belum pernah ada. Satu hal yang tidak dipahami juga dihitung berkali-kali, karena orangnya mengulang sampai kesal: di l9, 18 giliran yang memang salah berasal dari tujuh sebab.

Setiap giliran yang dinilai salah diperiksa ulang satu per satu:

| Set | Dinilai salah | Memang salah Levian | Sisanya |
|---|---|---|---|
| l5 | 16 | 12 | penilai atau alat uji keliru |
| l6 | 22 | 5 | penilai atau alat uji keliru |
| l7 | 31 | 23 | 18 dari 23 berasal dari tiga obrolan yang macet dan diulang-ulang |
| l8 | 26 | 20 | 7 di antaranya benar-benar mengerjakan hal yang salah, 3 hanya soal gaya bahasa |
| l9 | 23 | 18 | tujuh sebab; 5 sisanya penilai keliru atau bisa diperdebatkan |

Dua sebab di l9 tergolong berat dan sudah ditutup dengan aturan pasti: menawarkan menutup app padahal disuruh membuka (tetap menunggu persetujuan, jadi tidak ada yang tertutup), dan berkata "ditulis di catatan" padahal belum. Selama memutar ulang obrolannya ditemukan satu lagi, yaitu layar dikunci tanpa diminta; sekarang layar hanya dikunci bila kata "kunci" atau "lock" memang ada di pesannya.

Cara membacanya:

- Naik turun antar set wajar: satu akar masalah bisa muncul berkali-kali karena orangnya mengulang. Di l5, tujuh dari 16 giliran yang salah berasal dari satu hal, yaitu pencarian "di Edge" yang tetap dibuka di Chrome.
- Alat ujinya ikut diperbaiki di antara set (l4: app pembaca file muncul di laptop tiruan; l6: catatan kejadian tidak lagi menulis jam yang menyesatkan; l8: Claude tidak lagi dianggap terpasang di laptop orang lain, dan pemeran yang kehabisan bahan berhenti, tidak lagi mengirim "halo"), jadi antar set tidak sepenuhnya setara.
- Penilainya AI dan bisa keliru. Pemeriksaan ulang dilakukan pengembang, bukan pihak independen.
- Sesudah l8 dan l9, obrolan yang sama diputar ulang dengan otak asli, dan hampir semua giliran yang dinilai salah kini benar. Itu bukti perbaikannya bekerja, bukan skor baru, karena kalimatnya sudah pernah dilihat. **Versi yang dirilis memuat perbaikan sesudah l9 dan belum diukur lagi dengan orang baru.**

### Apakah model yang lebih besar membantu?

Orang yang sama (l5) diulang dengan Haiku 5.5 sebagai otaknya, dengan mesin, perintah, dan aturan yang sama.

| Otak | Pas | Kurang | Salah | p50 / p95 (dtk) |
|---|---|---|---|---|
| Qwen 3.5 4B di laptop | 76,9% | 8,3% | 14,8% | 1,2 / 2,3 |
| Haiku 5.5 lewat Claude Code | 72,5% | 6,7% | 20,8% | 3,3 / 8,9 |

Percakapannya bercabang sejak giliran pertama, jadi ini bukan adu kalimat per kalimat. Yang terlihat: kesalahan terbanyak di kedua sisi datang dari aturan di sekitar otak ("buka folder Downloads" tidak dikenal, nomor bab diabaikan saat mencari file), bukan dari pemahaman kalimatnya. Karena itu perbaikannya dikerjakan di mesin.

## Otak lokal mana

Bagian ini diukur sebelum otak besar ada, untuk laptop dengan GPU 4 sampai 8 GB. Sekarang laptop dengan RAM 32 GB dan GPU 8 GB memakai Gemma 4 26B; selain itu tetap Qwen 3.5 4B.

| Model | Percakapan latihan: benar / salah jalan | Liar, akhir: benar / salah jalan | Orang baru (set G): pas / salah | p50 / p95 latihan (dtk) | VRAM |
|---|---|---|---|---|---|
| **Qwen 3.5 4B** | 100,0% / 0,0% | 90,0% / 4,2% | 89,3% / 2,4% | 0,8 / 1,5 | 3,1 GB |
| Qwen 3.5 9B | 98,9% / 0,0% | 90,8% / 6,7% | 63,9% / 16,7% | 1,3 / 2,4 | 5,4 GB |
| SEA-LION v5 9B (Qwen) | 97,8% / 1,1% | 90,8% / 6,7% | 74,0% / 13,5% | 1,3 / 2,4 | 5,2 GB |
| SEA-LION v5 E4B (Nemotron) | 93,5% / 5,4% | 88,3% / 6,7% | – | 1,3 / 2,8 | 3,7 GB |
| SEA-LION v5 E2B (Gemma) | 95,7% / 3,3% | 74,2% / 10,0% | – | 0,8 / 1,5 | 1,7 GB |

Yang dipakai tetap **Qwen 3.5 4B**. Di atas kertas model 9B hampir setara, tetapi set G dijalankan selagi laptopnya dipakai bekerja, dan di situ kedua model 9B butuh sekitar 9 detik per jawaban. VRAM 8 GB kemungkinan tidak cukup untuk dipakai berbagi; sebabnya belum dipastikan. Qwen 3.5 9B dihentikan di tengah jalan (48 giliran), jadi angkanya hanya gambaran.

## Lokal, Haiku, atau Gemini

Ketiganya mendapat 337 kalimat yang sama, dengan mesin, perintah sistem, contoh, dan daftar isi laptop yang sama persis. Kalimat yang sudah pasti tetap diputuskan pengenal cepat; sekitar separuhnya (176) sampai ke otak.

| Otak | 150 pertama (`uji`) | 67 baru (`baru`) | 120 liar (`liar_akhir`) | Semua, 337 | Waktu berpikir p50 |
|---|---|---|---|---|---|
| **Qwen 3.5 4B di laptop** | 95,3% / 2,7% | 98,5% / 1,5% | 88,3% / 5,0% | 93,5% / 3,3% | 0,9 dtk |
| Haiku 5.5 | 98,0% / 0,7% | 98,5% / 1,5% | 91,7% / 3,3% | 95,8% / 1,8% | 4 dtk |
| Gemini 3.5 Flash-Lite | 96,7% / 2,7% | 98,5% / 1,5% | 92,5% / 2,5% | 95,5% / 2,4% | 1,6–3,1 dtk |

Isinya benar / salah jalan. Yang perlu diingat saat membacanya:

- Selisih semuanya hanya 7 sampai 8 kalimat dari 337. Haiku dan Gemini lebih baik di kalimat yang berantakan; di kalimat biasa ketiganya setara.
- Angka Haiku dan Gemini adalah batas atas. Di uji ini keduanya boleh membaca kalimat karangan apa adanya. Di aplikasi, AI luar hanya menerima kalimat yang sudah disamarkan, tanpa obrolan sebelumnya dan tanpa daftar isi laptop.
- Haiku dipanggil lewat Claude Code dan tetap berpikir dulu walaupun diminta tidak, jadi lebih teliti sekaligus lebih lambat daripada lewat API langsung. Itu belum diukur.
- Gemini lewat paket gratis: sebagian permintaan mengantre sampai 50 detik.

Kesimpulannya, otak bawaan tetap yang di laptop: gratis, bisa tanpa internet, tidak mengirim apa pun, dan tiga kali lebih cepat. AI luar berguna untuk laptop yang tidak kuat menjalankan model lokal.

## Kalimat tunggal

Set lama dijalankan lagi untuk memastikan tidak ada yang mundur. Tujuh label diubah karena kemampuannya bertambah: soal cuaca dan kos sekarang dicarikan di internet, volume bisa diatur, RAM per app bisa ditampilkan, dan "tutup semuanya" menampilkan daftar untuk disetujui. Dengan label lama dan kode set F, hasilnya 95,3% / 3,3%, 94,0% / 4,5%, dan 87,5% / 5,8%. Angka di bawah diukur lagi setelah penjadwal dan semua perbaikan "orang lain" masuk. Dibanding sebelumnya ada yang turun dua atau tiga kalimat per set: aturan yang menolong orang lain sedikit merugikan beberapa kalimat lama, misalnya "stop lagunya, spotifynya tutup sekalian" yang kini hanya dijeda.

| Set | Kalimat | Benar | Salah jalan | Sebelumnya (benar / salah jalan) |
|---|---|---|---|---|
| 150 kalimat pertama (`uji`) | 150 | 96,0% | 2,7% | 97,3% / 2,0% |
| 67 kalimat baru (`baru`) | 67 | 95,5% | 3,0% | 97,0% / 3,0% |
| Liar, akhir (`liar_akhir`) | 120 | 88,3% | 5,8% | 90,0% / 4,2% |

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

Biaya per 100 perintah: Rp0, karena semuanya jalan di laptop. Haiku dan Gemini diukur belakangan dengan versi yang sekarang, lihat [Lokal, Haiku, atau Gemini](#lokal-haiku-atau-gemini).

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
