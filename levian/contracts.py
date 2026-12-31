"""Kontrak bersama: daftar aksi, tebakan router/otak, dan perintah yang sudah dipastikan isinya.

Semua mesin (pengenal lokal, model lokal, AI luar) mengeluarkan bentuk yang sama: aksi + target + waktu.
Target dan waktu masih berupa kata-kata user; `router.resolve` yang mencocokkannya ke benda nyata.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal

Permission = Literal["hijau", "kuning"]
Kind = Literal["app", "game", "matkul", "proyek", "mode", "situs", "folder", "file"]


@dataclass(frozen=True)
class ActionSpec:
    description: str
    """Dibaca model. Satu kalimat, menyebut batas dengan aksi yang mirip."""
    kinds: tuple[Kind, ...] = ()
    """Jenis benda yang boleh menjadi target. Kosong: target berupa teks bebas atau tidak ada."""
    target: Literal["wajib", "opsional", "tidak"] = "wajib"
    time: Literal["wajib", "opsional", "tidak"] = "tidak"
    permission: Permission = "hijau"


ACTIONS: dict[str, ActionSpec] = {
    "buka_app": ActionSpec("Membuka satu atau beberapa aplikasi. Target: nama aplikasi, pisahkan dengan koma.", ("app",)),
    "tutup_app": ActionSpec("Menutup aplikasi yang sedang jalan. Target: nama aplikasi, pisahkan dengan koma.", ("app",), permission="kuning"),
    "jalankan_mode": ActionSpec(
        "Menyiapkan sekumpulan app untuk satu kegiatan. Target salah satu: main (main game tanpa menyebut judul), ngoding, nugas, "
        "bersih (bersihkan storage), presentasi, kuis (menata layar saat mengerjakan kuis), kemarin (buka lagi yang terakhir terbuka).", ("mode",)),
    "main_game": ActionSpec("Menjalankan satu game yang judulnya disebut. Target: judul game.", ("game",)),
    "buka_proyek": ActionSpec("Melanjutkan tugas mata kuliah atau proyek kode. Target: nama mata kuliah atau proyek.", ("matkul", "proyek")),
    "buka_file": ActionSpec("Membuka satu file yang disebut. Target: kata-kata pada nama file."),
    "buka_situs": ActionSpec("Membuka situs di browser. Target: nama situs.", ("situs",)),
    "cek_tugas": ActionSpec("Menyebutkan tugas, kuis, atau tenggat yang sudah dicatat. Target: mata kuliah bila disebut.", ("matkul",), "opsional", "opsional"),
    "tambah_tugas": ActionSpec("Mencatat tugas, kuis, atau acara baru (rapat, kelas, janji) pada waktu tertentu. Target: namanya. Waktu: tenggat atau jam mulainya.", time="wajib"),
    "tandai_selesai": ActionSpec("Menandai satu tugas sudah selesai atau dikumpulkan. Target: nama tugasnya."),
    "susun_jadwal": ActionSpec("Menjadwalkan: membagi waktu pengerjaan semua tugas yang tercatat, atau mengubah jadwal itu. Bukan untuk mencatat satu acara.", target="tidak", permission="kuning"),
    "lihat_jadwal": ActionSpec("Menunjukkan jadwal pengerjaan yang sudah disusun. Waktu: harinya bila disebut.", target="tidak", time="opsional"),
    "cek_laptop": ActionSpec("Memeriksa kenapa laptop atau game lemot, panas, atau berat, termasuk suhu, RAM, dan sisa disk. Diukur langsung saat itu juga.", target="tidak"),
    "ingatkan": ActionSpec("Memasang pengingat pada waktu tertentu. Target: hal yang diingatkan. Waktu: kapan.", time="wajib"),
    "catat": ActionSpec("Menyimpan catatan atau ide tanpa tenggat. Target: isi catatannya."),
    "cari_file": ActionSpec("Mencari letak file atau materi, belum tahu file yang mana. Target: kata kuncinya."),
    "status_git": ActionSpec("Memeriksa pekerjaan yang belum disimpan, di-commit, atau di-push sebelum laptop dimatikan.", target="tidak"),
    "rapikan_downloads": ActionSpec("Mengusulkan folder untuk file baru di Downloads.", target="tidak"),
    "buka_folder": ActionSpec("Membuka folder atau direktori lalu menyebutkan isinya, boleh di app tertentu. Target: nama foldernya."),
    "cek_app": ActionSpec("Menyebutkan app apa saja yang sedang jalan, termasuk yang di latar, beserta RAM tiap app.", target="tidak"),
    "kecilkan": ActionSpec("Mengecilkan (minimize) jendela app. Target: nama app, atau semua.", ("app",), "opsional"),
    "atur_suara": ActionSpec("Volume dan pemutar musik. Target: naik, turun, senyap, bunyikan, angka 0-100, jeda, lanjut, berikutnya, atau sebelumnya."),
    "cari_web": ActionSpec("Mencari sesuatu di internet lewat browser. Target: yang dicari."),
    "putar_lagu": ActionSpec("Mencarikan lagu, artis, atau playlist tertentu di Spotify. Target: yang dicari."),
    "kunci_layar": ActionSpec("Mengunci layar laptop.", target="tidak"),
    "serahkan_ke_claude": ActionSpec("Pekerjaan kode di proyek user: membuat atau memperbaiki program, skrip, atau website. Bukan untuk soal latihan, rencana, penjelasan, atau tulisan; itu kamu tulis sendiri di jawab. Target: permintaan utuhnya.", permission="kuning"),
    "baca_file": ActionSpec("Membaca isi satu file (pdf, docx, pptx, xlsx, txt, md, kode) supaya kamu bisa merangkum atau menjawab dari isinya. Tidak membukanya di layar. Target: nama filenya."),
    "hitung": ActionSpec("Menghitung angka atau selisih hari dengan tepat. Target: rumus berisi angka saja (boleh sqrt, log basis 10, ln, log2), satu tanggal, atau selisih dua waktu (2027-03-02 12.00 - 2027-03-01 19.00)."),
    "ingat": ActionSpec("Mengingat satu fakta tentang user untuk obrolan berikutnya: orang di sekitarnya, kesukaan, kebiasaan, atau cara ia mau dijawab. Target: satu kalimat lengkap."),
    "lupakan": ActionSpec("Melupakan satu hal dari daftar yang diingat tentang user. Target: hal yang dilupakan."),
}
BRAIN_ONLY = frozenset({"baca_file", "hitung", "ingat", "lupakan"})
"""Hanya dipilih otak AI. Pengenal cepat tidak dilatih mengenalinya."""

REFUSALS: dict[str, str] = {
    "tanya": "Maksudnya belum jelas atau bisa berarti beberapa hal.",
    "tidak_bisa": "Jelas maksudnya, tetapi tidak ada aksinya: mengirim pesan, membaca email, belanja, menghapus file, mengobrol, cuaca, dan lain-lain.",
}
LABELS: tuple[str, ...] = (*(a for a in ACTIONS if a not in BRAIN_ONLY), *REFUSALS)

LESSON = "ingat_kegiatan"
"""Hanya bisa dipilih otak: bukan aksi di laptop, melainkan ajaran yang ditunjukkan dulu lalu disetujui user."""

MODES: dict[str, tuple[str, ...]] = {
    "main": ("main", "main game", "gaming", "ngegame", "mabar"),
    "ngoding": ("ngoding", "coding", "vibecoding", "vibecode", "koding"),
    "nugas": ("nugas", "ngerjain tugas", "belajar", "kuliah"),
    "bersih": ("bersih", "bersihin storage", "bersih bersih", "free up storage", "storage penuh"),
    "presentasi": ("presentasi", "presentasi kelas", "sidang", "present"),
    "kuis": ("kuis", "quiz", "ujian online", "workspace kuis"),
    "kemarin": ("kemarin", "seperti kemarin", "yang terakhir", "sesi terakhir"),
}


@dataclass(frozen=True)
class Guess:
    """Keluaran mesin mana pun, sebelum isinya dipastikan."""
    action: str
    target: str = ""
    time: str = ""
    confidence: float = 1.0
    source: Literal["lokal", "otak", "haiku", "gemini", "klik"] = "lokal"
    exclude: str = ""
    """Yang disisakan: "tutup semua kecuali chrome"."""
    where: str = ""
    """Folder induk."""
    using: str = ""
    """App pembuka folder."""


@dataclass(frozen=True)
class Plan:
    """Pemahaman otak atas satu pesan. Masih tebakan: setiap langkah dipastikan `router.steps` sebelum dijalankan."""
    meaning: str = ""
    steps: tuple[Guess, ...] = ()
    say: str = ""


@dataclass(frozen=True)
class Item:
    kind: Kind
    id: str
    label: str


@dataclass(frozen=True)
class Command:
    """Aksi yang isinya sudah pasti dan siap dijalankan."""
    action: str
    items: tuple[Item, ...] = ()
    text: str = ""
    when: datetime | None = None
    source: str = "lokal"
    where: str = ""
    using: Item | None = None
    lasts: int = 0
    """Lama acara dalam menit, bila disebut."""
    every: str = ""
    """Aturan pengulangan pengingat dari `timeparse.repeats`."""


@dataclass(frozen=True)
class Question:
    """Isinya belum pasti. Levian bertanya, tidak menebak."""
    message: str
    options: tuple[Command, ...] = ()
    refused: bool = False
    """True bila memang di luar kemampuan, bukan sekadar kurang jelas."""
    needs: str = ""
    """Yang masih kurang: "waktu", "isi", "mode", atau "nama". Jawaban berikutnya boleh hanya melengkapi itu."""
    lost: str = ""
    """Nama yang tidak ditemukan. Bila user lalu menyebut nama aslinya, julukannya bisa diingat."""


@dataclass(frozen=True)
class Entry:
    id: str
    label: str
    aliases: tuple[str, ...] = ()


@dataclass
class Catalog:
    """Benda yang benar-benar ada di laptop ini, diisi `sources/`. Untuk uji: `evals/data/catalog.json`."""
    app: list[Entry] = field(default_factory=list)
    game: list[Entry] = field(default_factory=list)
    matkul: list[Entry] = field(default_factory=list)
    proyek: list[Entry] = field(default_factory=list)
    situs: list[Entry] = field(default_factory=list)
    mode: list[Entry] = field(default_factory=lambda: [Entry(k, k, v) for k, v in MODES.items()])

    def of(self, kind: Kind) -> list[Entry]:
        return getattr(self, kind)

    def nickname(self, words: dict[str, str], drop: str = "") -> None:
        """Memasang julukan dari user (julukan → nama resmi), untuk benda jenis apa pun."""
        for kind in ("app", "game", "matkul", "proyek", "situs"):
            setattr(self, kind, [replace(e, aliases=tuple(dict.fromkeys((*(a for a in e.aliases if a != drop), *(w for w, label in words.items() if label == e.label))))) for e in self.of(kind)])
