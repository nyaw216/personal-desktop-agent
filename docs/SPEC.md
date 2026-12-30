# Levian: spesifikasi satu halaman

**Untuk siapa:** satu orang di laptop Windows-nya sendiri, yang ingin mulai main, kuliah, atau ngoding dengan satu kalimat.

**Alur utama:** login → sapaan dan maksimal tiga hal penting → ketik satu kalimat → aksi jalan, hasilnya dicek, baru dilaporkan.

## Kriteria terima
1. Perintah yang dikenali mulai dikerjakan < 1 detik setelah Enter, tanpa AI luar.
2. "Sudah kubuka" hanya muncul setelah prosesnya terbukti hidup. Bila tidak, Levian berkata gagal.
3. Kalimat ambigu atau di luar kemampuan tidak menjalankan apa pun.
4. Aksi kuning (menutup app, memindah file) menampilkan rinciannya dan menunggu satu klik.
5. Mode Privat: tidak ada satu pun sambungan keluar, seluruh perintah tetap jalan.
6. Data merah (kunci, email, NIM, nomor HP, tautan bertoken) tidak pernah masuk kiriman, log, atau database kiriman.
7. Situs lain di browser tidak bisa memanggil API lokal.

**Tidak termasuk:** menghapus file, mengirim pesan, membaca email, LMS, perintah shell bebas.

**Data:** SQLite di `%LOCALAPPDATA%\Levian`. Kunci API di Windows Credential Manager. Riwayat dihapus setelah 90 hari.

**Risiko terbesar:** salah eksekusi. Diukur lewat `evals/` dengan aturan lulus yang ditetapkan sebelum mengukur: aksi benar ≥ 90%, salah eksekusi ≤ 2%.

**Stack:** Python, FastAPI, pywebview (WebView2), SQLite, HTML/CSS/JS tanpa langkah build. Model lokal dijalankan `llama-server` bawaan app.
