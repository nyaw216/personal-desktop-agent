# Levian

Asisten laptop Windows. Tulis satu kalimat, Levian membuka app, menyiapkan game atau tugas kuliah, mencari file, dan mengingatkan tenggat. Bawaannya, tidak ada yang keluar dari laptop.

## Memakai

- **Panel** menempel di desktop, di atas wallpaper. Isinya sapaan, paling banyak tiga hal penting, dan kotak perintah.
- **Bar cepat** muncul dengan `Alt+Spasi` dari app mana pun. `Esc` menutupnya.
- **Kartu** muncul untuk pengingat dan tenggat. Selama game berjalan, hanya yang mendesak yang tampil dan klik tembus ke game.

| Tulis | Yang terjadi |
|---|---|
| `buka discord sama spotify` | Dua app dibuka, dan Levian memastikan jendelanya benar-benar muncul |
| `mau main monhun` | Game Steam dijalankan bersama Discord |
| `lanjut tugas nlp` | Folder dan file terakhir mata kuliah itu dibuka |
| `siapin workspace kuis` | LMS di kiri, Gemini di kanan |
| `tubes nlp dikumpul jumat jam 23.59` | Tenggat dicatat dan diingatkan |
| `ada yang belum disave ga?` | Commit yang belum di-push dan jendela yang belum disimpan |
| `kok laptopku ngelag` | Suhu, RAM, dan app yang paling membebani |
| `rapihin downloads` | Rencana pemindahan ditampilkan dulu dan bisa dibatalkan |

Menutup app dan memindahkan file selalu menunggu satu klik. Levian tidak bisa menghapus file, mengirim pesan, atau membaca email.

## Mengajari Levian

Kegiatan yang belum dikenal bisa diajarkan lewat kalimat biasa:

| Tulis | Yang terjadi |
|---|---|
| `kalau aku mau nonton anime, buka discord sama spotify` | Rutinitas baru |
| `sekarang kalau aku minta lanjut tugas nlp, buka whatsapp juga ya` | Langkah tambahan untuk perintah yang sudah ada |
| `aku mau rekaman podcast` | Belum dikenal, jadi Levian bertanya apa saja yang dibuka |
| `kamu sudah diajari apa aja` · `lupain nonton anime` | Melihat dan melupakan |

Levian menunjukkan dulu apa yang ditangkapnya dan baru mengingat setelah satu klik. Yang bisa diajarkan hanya **membuka** app, game, situs, dan folder; menutup, menghapus, dan mengirim tidak bisa. Kalimat ajaran dibaca dengan aturan pasti di laptop, tidak pernah dikirim ke AI.

## Laptop tanpa GPU kuat

| Laptop | Yang terjadi |
|---|---|
| GPU dengan VRAM 4 GB ke atas | Otak lokal memakai ±2,9 GB VRAM dan menjawab dalam ±0,3 detik |
| Tanpa GPU, RAM 16 GB | Levian pindah sendiri ke prosesor: ±1,4 detik per kalimat, RAM ±4,5 GB, muat pertama ±16 detik (diukur dengan 4 inti Intel laptop kelas gaming; prosesor lebih lama akan lebih lambat) |
| Lebih kecil dari itu | Tanpa otak lokal, pengenal cepat tetap mengenali perintah umum. AI luar bisa dipasang di Setelan dengan kunci sendiri |

## Cara kerja

1. **Pengenal cepat** (e5-small dan TF-IDF, di prosesor) mengenali perintah dalam hitungan milidetik.
2. Kalau ragu, **otak lokal** (llama.cpp di GPU) membaca kalimatnya. Model dilepas dari GPU setelah 5 menit menganggur atau saat game berjalan.
3. Kalau tetap ragu, Levian **bertanya**. Ia tidak menebak.
4. Setiap aksi **diperiksa hasilnya** sebelum dilaporkan selesai.

Model hanya memilih dari daftar 17 aksi. Kodenya yang mencocokkan nama dengan benda yang benar-benar ada di laptop dan menjalankannya.

Hasil pengukuran dan cara mengulanginya ada di [docs/HASIL_UJI.md](docs/HASIL_UJI.md).

## Privasi

- Mode **Privat** (bawaan) tidak membuka satu pun sambungan ke AI luar.
- Mode Otomatis dan AI luar (Haiku atau Gemini, dengan kuncimu sendiri) mengirim kalimat yang sudah disamarkan: nama orang, mata kuliah, proyek, dan file diganti kode. Email, NIM, nomor HP, kunci API, dan tautan bertoken membuat kiriman dibatalkan.
- Di paket gratis Gemini, Google boleh memakai kirimanmu untuk mengembangkan produknya. Isi file tidak pernah dikirim ke sana.
- Isi persis setiap kiriman bisa dibaca di **Setelan → Yang dikirim hari ini**.
- Kunci API disimpan di Windows Credential Manager.
- Hanya `levian/privacy/` yang boleh menyentuh jaringan, dan ada uji yang menjaganya.

Batasnya: nama orang yang sama dengan kata umum (misalnya "Bunga") bisa lolos dari penyamaran.

## Menjalankan dari kode

Butuh Windows 11 dan Python 3.13.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python scripts\siapkan.py   # mesin llama.cpp dan pengenal kalimat, dengan checksum
.venv\Scripts\python run_levian.py
.venv\Scripts\python -m pytest
```

Membuat paket dan memasangnya: `python scripts\bangun.py <folder hasil> --pasang`.

Data Levian ada di `%LOCALAPPDATA%\Levian`. Lisensi komponen pihak ketiga ada di [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
