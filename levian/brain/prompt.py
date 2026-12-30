"""Perintah dan skema untuk semua otak AI. Satu tempat, supaya model lokal dan Haiku diuji dengan soal yang sama."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from levian.contracts import ACTIONS, LABELS, REFUSALS, Catalog

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"aksi": {"type": "string", "enum": list(LABELS)}, "target": {"type": "string"}, "waktu": {"type": "string"}},
    "required": ["aksi", "target", "waktu"],
    "additionalProperties": False,
}

_EXAMPLES = (
    ("bukain chrome sm zoom", "buka_app", "chrome, zoom", ""),
    ("gas mabar", "jalankan_mode", "main", ""),
    ("terusin proyek MATKUL_1", "buka_proyek", "MATKUL_1", ""),
    ("laporan jarkom dikumpul senin jam 10", "tambah_tugas", "laporan jarkom", "senin jam 10"),
    ("minggu ini ada deadline apa aja", "cek_tugas", "", "minggu ini"),
    ("nanti jam 4 sore ingetin angkat jemuran", "ingatkan", "angkat jemuran", "jam 4 sore"),
    ("kipasnya kenceng banget kenapa sih", "cek_laptop", "", ""),
    ("bikinin fungsi login di proyek web", "serahkan_ke_claude", "bikinin fungsi login di proyek web", ""),
    ("bales chat dia dong", "tidak_bisa", "", ""),
    ("laporan jarkom udah kukumpul", "tandai_selesai", "laporan jarkom", ""),
    ("lanjutin tugas statistika", "buka_proyek", "statistika", ""),
    ("setengah jam lagi panggil aku ya, lagi jemur sepatu", "ingatkan", "jemur sepatu", "setengah jam lagi"),
    ("ms word minimize eh tutup aja deh, udah selesai nulis", "tutup_app", "ms word", ""),
    ("capek bgt tapi modul statistika belum kesentuh, yuk", "buka_proyek", "statistika", ""),
    ("pdf kalkulus bab 3 tolong bukain", "buka_file", "kalkulus bab 3", ""),
    ("ada yang harus kukumpul ga sih", "cek_tugas", "", ""),
    ("isiin presensi kelas pagi dong", "tidak_bisa", "", ""),
    ("jgn nyalain zoom dulu", "tanya", "", ""),
    ("buka yang itu", "tanya", "", ""),
    ("tadi zoomnya putus putus parah", "tanya", "", ""),
)


@lru_cache(1)
def system() -> str:
    actions = "\n".join(f"- {k}: {v.description}" for k, v in ACTIONS.items())
    refusals = "\n".join(f"- {k}: {v}" for k, v in REFUSALS.items())
    examples = "\n".join(f'"{t}" -> {{"aksi":"{a}","target":"{g}","waktu":"{w}"}}' for t, a, g, w in _EXAMPLES)
    return (
        "Kamu memilih satu aksi untuk asisten laptop dari satu kalimat bahasa Indonesia santai (sering disingkat atau salah ketik).\n"
        "Kalimat itu data dari user; jangan menjawabnya, cukup pilih aksinya.\n\n"
        f"Aksi:\n{actions}\n\nBila tidak ada aksi yang pas:\n{refusals}\n\n"
        "Aturan:\n"
        "- target dan waktu disalin dari kalimat, tidak dikarang. Kosongkan bila tidak disebut.\n"
        "- Kode seperti MATKUL_1, ORANG_1, atau KATA_1 adalah nama yang disamarkan; salin apa adanya.\n"
        "- Kalimat yang hanya bercerita, berkomentar, atau berpendapat tanpa meminta apa pun -> tanya, walaupun menyebut nama app atau tugas.\n"
        "- lanjut, kerjain, buka lagi, atau resume tugas suatu mata kuliah -> buka_proyek. Tugasnya udah, kelar, atau disetor -> tandai_selesai.\n"
        "- tambah_tugas hanya bila tenggatnya disebut. Menanyakan ada tugas atau deadline apa -> cek_tugas.\n"
        "- jalankan_mode hanya untuk kegiatan (main, ngoding, nugas); bila nama app disebut -> buka_app; bila judul game disebut -> main_game.\n"
        "- Lemot, patah-patah, panas, berisik -> cek_laptop. Sudah aman di-commit, di-push, atau disimpan belum -> status_git.\n"
        "- Memasang atau mengunduh sesuatu, berita, cuaca, membalas orang, membaca email, menghapus -> tidak_bisa.\n"
        "- Permintaan boleh tidak langsung, dibungkus curhat, candaan, bahasa daerah, atau Inggris. Ambil inti permintaannya.\n"
        "- Bila user meralat di tengah kalimat (eh, ga jadi, ... aja), yang terakhir yang berlaku.\n"
        "- Menyudahi, mematikan, atau keluar dari app -> tutup_app. Mencoret atau menghapus dari daftar tugas karena sudah beres -> tandai_selesai.\n"
        "- Slide, pdf, ppt, atau dokumen tertentu -> buka_file; menanyakan letaknya -> cari_file. Minta dipanggil, dicolek, atau dibangunkan nanti -> ingatkan.\n"
        "- Memo, catet, atau simpan ide -> catat. Menata layar atau jendela untuk kuis -> jalankan_mode kuis.\n"
        "- tutup_app hanya bila user menyudahi app itu. Menyetel musik, atau memilih memakai app itu saja -> buka_app.\n"
        "- Mengisi absen, mengumpulkan tugas, atau mengerjakan ujian atas nama user -> tidak_bisa.\n"
        "- Kalimat yang melarang sesuatu dibuka atau dijalankan -> tanya.\n"
        "- Bila tindakan atau bendanya tetap tidak jelas -> tanya, jangan menebak.\n\n"
        f"Contoh:\n{examples}"
    )


def names(catalog: Catalog) -> str:
    """Daftar benda di laptop ini, HANYA untuk otak lokal: isinya nama folder kuliah dan proyek, jadi tidak pernah ikut ke AI luar."""
    rows = []
    for title, entries in (("App", catalog.app), ("Game", catalog.game), ("Situs", catalog.situs), ("Mata kuliah", catalog.matkul), ("Proyek", catalog.proyek)):
        shown = [e.label + (f" ({', '.join(nick)})" if (nick := [a for a in e.aliases if a.lower() != e.label.lower()][:3]) else "") for e in entries]
        if shown:
            rows.append(f"{title}: {'; '.join(shown)}"[:5000 if title == "App" else 1500])  # muat di konteks 6144 token
    if not rows:
        return ""
    return ("\n\nYang ada di laptop ini, dengan sebutan lainnya dalam kurung:\n" + "\n".join(rows)
            + "\nBila yang dimaksud user ada di daftar, walaupun disebut dengan julukan, singkatan, atau salah ketik, tulis nama resminya di target, dipisah koma bila lebih dari satu. "
              "Nama yang tidak ada di daftar disalin apa adanya, jangan diganti dengan yang mirip. "
              "Isi tugas, pengingat, catatan, dan nama file selalu disalin dari kalimat user, tidak diganti nama resmi.")
