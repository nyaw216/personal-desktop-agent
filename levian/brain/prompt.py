"""Perintah dan skema untuk semua otak AI. Satu tempat, supaya model lokal dan Haiku diuji dengan soal yang sama."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from levian.contracts import ACTIONS, LABELS, REFUSALS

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
        "- Lebih baik memilih tanya daripada menebak.\n\n"
        f"Contoh:\n{examples}"
    )
