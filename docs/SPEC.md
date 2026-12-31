# Levian: spesifikasi satu halaman

**Untuk siapa:** satu orang di laptop Windows-nya sendiri, yang ingin mulai main, belajar, atau bekerja dengan ngobrol biasa. Levian datang kosong dan belajar dari pemiliknya.

**Alur utama:** login → sapaan dan maksimal tiga hal penting → ngobrol → Levian menyusun langkah, meminta satu persetujuan bila ada yang ditutup atau dipindah → tiap langkah jalan, hasilnya dicek, baru dilaporkan beserta sebab yang gagal.

## Kriteria terima
1. Perintah pendek yang dikenali mulai dikerjakan < 1 detik setelah Enter, dan rencana beberapa langkah < 4 detik, tanpa AI luar.
2. "Sudah kubuka" hanya muncul setelah prosesnya terbukti hidup. Bila tidak, Levian berkata gagal.
3. Kalimat ambigu atau di luar kemampuan tidak menjalankan apa pun.
4. Aksi kuning (menutup app, memindah file) menampilkan rinciannya dan menunggu satu klik.
5. Mode Privat: tidak ada satu pun sambungan keluar, seluruh perintah tetap jalan.
6. Data merah (kunci, email, NIM, nomor HP, tautan bertoken) tidak pernah masuk kiriman, log, atau database kiriman.
7. Situs lain di browser tidak bisa memanggil API lokal.
8. App yang disuruh disisakan tidak pernah masuk daftar tutup.
9. Permintaan yang jelas dijawab dengan tindakan atau alasan, tidak pernah dengan "oke" saja.
10. Obrolan bisa dibuka lagi, dilanjutkan, dan dihapus tanpa meninggalkan salinan.
11. Levian yang baru dipasang tidak menyebut app, situs, atau kegiatan yang tidak ada di laptop itu. Kegiatan yang isinya belum diketahui ditanyakan sekali, lalu diingat.
12. Jadwal tidak pernah melanggar syarat yang disebut user, bertabrakan, atau melewati tenggat. Yang tidak muat disebutkan, bukan disembunyikan.

**Tidak termasuk:** menghapus file, mengirim pesan, membaca email, LMS, perintah shell bebas.

**Data:** SQLite di `%LOCALAPPDATA%\Levian`. Kunci API di Windows Credential Manager. Riwayat dihapus setelah 90 hari.

**Risiko terbesar:** salah eksekusi. Diukur lewat `evals/` dengan aturan lulus yang ditetapkan sebelum mengukur: aksi benar ≥ 90%, salah eksekusi ≤ 2%.

**Stack:** Python, FastAPI, pywebview (WebView2), SQLite, HTML/CSS/JS tanpa langkah build. Model lokal dijalankan `llama-server` bawaan app.
