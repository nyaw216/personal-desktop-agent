"""Satu pesan masuk, satu jawaban jujur keluar: pahami, pastikan tiap langkah, minta satu persetujuan bila perlu, kerjakan, lalu laporkan yang benar-benar terjadi."""

from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from levian import doubts, routines
from levian.actions import REGISTRY, desktop, know, launch, work
from levian.actions.base import ActionError, Choice, Context, Preview
from levian.brain import prompt
from levian.brain.local import LocalBrain, LocalUnavailable
from levian.contracts import ACTIONS, LESSON, Command, Guess, Item, Plan, Question
from levian.learning import TOKEN_LIFE, Learning
from levian.privacy.gateway import Blocked, Gateway, Unavailable
from levian.privacy.providers import ALL as PROVIDERS
from levian.reminding import Reminding
from levian.router import steps, timeparse
from levian.router.classifier import Router, isian
from levian.router.resolve import THRESHOLD, resolve, tokens
from levian.scheduling import Scheduling
from levian.sources import document, study
from levian.social import ABILITIES, asks_abilities, called, grateful, greeting, parting, past_thanks, plainly, spelled
from levian.talk import NO, Talk

log = logging.getLogger("levian")
Emit = Callable[[dict[str, Any]], None]
# AI luar belum terbukti salah jalannya di bawah 2% (docs/HASIL_UJI.md), jadi selain membaca, ia menunggu satu klik.
_READS = frozenset({"cek_tugas", "lihat_jadwal", "cek_laptop", "status_git", "cari_file", "cek_app", "baca_file", "hitung"})
"""Tidak mengubah apa pun. Hasilnya dilihat otak dulu sebelum ia memutuskan tindakan."""
_ROUNDS = 3
_OWN_LISTS = frozenset({"tambah_tugas", "ingatkan", "catat"})
_NOTE_IT = re.compile(r"\b(?:catat|catet|masuk(?:in|kan)|tambah(?:in|kan)?|ing[ae]t(?:in|kan)|simp[ae]n|note)\w*\b", re.I)
"""User sendiri yang minta hasil bacaannya dicatat. Daftar milik Levian mudah dihapus lagi, jadi tidak perlu klik tambahan."""
_INSIDE = 9000
"""Huruf dari satu berkas yang dibaca otak dalam satu putaran."""
MAX_TEXT = 2000

TITLES = {
    "baca_file": "Baca isi file", "hitung": "Hitung", "ingat": "Ingat", "lupakan": "Lupakan",
    "buka_app": "Buka app", "tutup_app": "Tutup app", "jalankan_mode": "Siapkan mode", "main_game": "Main game", "buka_proyek": "Lanjut kuliah atau proyek",
    "buka_file": "Buka file", "buka_situs": "Buka situs", "cek_tugas": "Lihat tugas", "tambah_tugas": "Catat tugas baru", "tandai_selesai": "Tandai tugas selesai",
    "susun_jadwal": "Susun jadwal", "lihat_jadwal": "Lihat jadwal", "cek_laptop": "Periksa laptop", "ingatkan": "Pasang pengingat", "catat": "Simpan catatan", "cari_file": "Cari file", "status_git": "Cek yang belum disimpan",
    "rapikan_downloads": "Rapikan Downloads", "serahkan_ke_claude": "Serahkan ke Claude Code", "buka_folder": "Buka folder", "cek_app": "Lihat app yang jalan",
    "kecilkan": "Kecilkan jendela", "atur_suara": "Atur suara", "cari_web": "Cari di internet", "putar_lagu": "Cari lagu", "kunci_layar": "Kunci layar",
}
_AGAIN = {"ingatkan": "ingatkan", "tambah_tugas": "catat tugas", "catat": "catat", "buka_folder": "buka folder", "cari_web": "cari di internet", "putar_lagu": "putar lagu", "atur_suara": "volume"}
"""Awal kalimat untuk menyambung jawaban ke satu langkah yang masih kurang isinya."""

_PLAIN = re.compile(r"(?:(?:tolong|tlg|eh)\s+)?(ing[ae]t(?:in|kan)|catat|catet|note)\b", re.I)
_WHY = re.compile(r"\b(?:kenapa|knp|napa|ngapa|why|kok|alasan(?:nya)?|sebab(?:nya)?|penyebab(?:nya)?)\b", re.I)
_WENT_WRONG = re.compile(r"\b(?:gagal|error|salah|belum|tadi|barusan|g[ie]tu|begitu|ditolak|nolak|fail(?:ed)?|gabisa|(?:g|ga|gak|gk|nggak|tidak|tdk)\s?(?:bisa|jalan|jadi|mau|kebuka|ketutup))\b", re.I)
_RECALL = re.compile(r"\b(?:tadi|barusan|terakhir)\b.*\b(?:ngapain|ngelakuin|lakuin|lakukan|kerja(?:in|kan))\b|\b(?:ngapain|ngelakuin|lakuin|lakukan|kerja(?:in|kan))\b.*\b(?:tadi|barusan)\b", re.I)
_MACHINE = re.compile(r"\b(?:laptop|lemot|lelet|ngelag|lag|panas|kipas|fps|wifi|internet|bat(?:e)?rai|batre|charger|cas)(?:ku|nya)?\b", re.I)
_WRONG = re.compile(r"(?:bukan|salah|keliru|wrong)(?:\s+(?:itu|yang|yg|gitu|tangkap|dong|ah|deh|woi|bro|maksudku|maksudnya))*[\s.!]*", re.I)
_REFERS = re.compile(r"\b(?:tadi|td|barusan|itu|tersebut|lagi|kenapa|knp|gagal|maksud\w*|bukan|sisanya|yang lain(?:nya)?)\b", re.I)
_ACT = r"(?:buka|tutup|catat|pasang|cari|kecil|kunci|simpan|atur|jalan|siap|cek|naik|turun|matik|nyala|ingat|kirim|hapus|unduh)"
_PROMISE = re.compile(rf"\b(?:ku|aku\s+){_ACT}\w*|\b(?:sudah|udah|telah|berhasil|barusan)\s+(?:ku|di|ter|aku\s+)?{_ACT}\w*", re.I)
_CHANGED = re.compile(r"\b(?:sudah|udah|telah|berhasil)\s+(?:ku|di|ter|aku\s+)?(?:ubah|ganti|geser|pindah|perbaiki|perbarui|betul|batal|coret|jadwal|tambah)\w*", re.I)
_ENTRY = re.compile(r"\b(?:tugas|tenggat|deadline|jadwal|pengingat|catatan|agenda|acara|sesi)\w*\b", re.I)
_ITS_FOLDER = re.compile(r"\W*(?:(?:ya ?udah|yaudah|kalau gitu|oke|coba|tolong|eh|gak usah dibuka)\W+)*(?:di)?(?:tunjuk|buka|lihat|liat|kasih\s+(?:lihat|liat|tau|tahu)|tampil)(?:in|kan|i)?\s+(?:aja\s+|saja\s+)?(?:(?:lokasi|letak|tempat)\s+)?(?:folder|lokasi|letak|tempat)(?:nya|\s+(?:file|berkas|dokumen)(?:nya|\s+(?:itu|tadi))?|\s+(?:itu|tadi))(?:\s+(?:file|berkas|dokumen)(?:nya|\s+(?:itu|tadi))?)?(?:\s+(?:aja|saja|dong|deh|ya+|dulu|tadi|itu|di\s+(?:file\s+)?explorer))*\W*", re.I)
_I_MEAN = re.compile(r"\b(?:maksud(?:nya|ku)?|yang\s+(?:gw|gue|aku|saya)\s+maksud)\s+(?:(?:gw|gue|gua|aku|saya|tuh|itu|adalah|ya)\s+)*(?P<it>(?:(?:sub)?folder|file|berkas|dokumen)\s+\S.{1,80})$", re.I | re.S)
_OTHER_ORDER = re.compile(r"\b(?:tutup|cari|catat|hapus|pindah|simpan|jangan|bukan|kirim|isi|ringkas|kerja)\w*\b", re.I)


def _meant(text: str) -> str:
    """"Lemot amat, maksud gw folder FotoKlien": yang sesudah "maksud" itulah permintaannya."""
    m = _I_MEAN.search(text)
    return f"buka {m['it']}" if m and not _OTHER_ORDER.search(m["it"]) and "?" not in m["it"] else text


_COMPLAINT = re.compile(r"\b(?:bukan|bkn|salah|kok|masih|goblok|gblg|tolol|ngawur|ngaco|maksud\w*|(?:se)?harusnya|kenapa|jangan|jgn|ulang|gimana sih)\b", re.I)
_WROTE = re.compile(r"\b(?:sudah|udah|telah|berhasil)\s+(?:ku|aku\s+)(?:buat|tulis|ketik|tempel|masuk|salin|isi|edit|ubah|unggah|cetak)\w*\s+(?:\w+\s+){0,3}?(?:di|ke)\s+(?!sini|bawah|atas)", re.I)
"""Menulis ke dalam app lain tidak pernah bisa, jadi tidak pernah boleh diakui."""
_OWN_DEED = re.compile(r"\bku[btcjskhmp]\w{3,}", re.I)
_SOFT = re.compile(r"\b(?:mau|kalau|kalo|bisa|nanti|bilang|belum|tidak|gak|nggak|tadi|jika|perlu|boleh|supaya|masih|jangan|sebut)\b|\?\s*$", re.I)
_SELF = r"(?:aku|saya|gue|gw|levian|kita)"
_VERBS = (r"(?:buk[ai]|bukak|tutup|nutup|cari|nyari|cek|ngecek|lihat|liat|list|daftar|catat|nyatet|simp[ae]n|pasang|aktif|nyala|mati|puta?r|setel|atur|kasih|tunju[kg]|jalan|siap[ik]|kunci|kecil|ingat|inget|masuk|proses|"
          r"kerja|urus|tampil|coba|ketik|pasti[ik]|bener|ganti|pindah|geser|batal|susun|baca|minimi[sz]e|cop[iy]|salin|upload|kirim|hapus|unduh|sebut|tulis)")
_HANDS_ON = re.compile(rf"\b{_SELF}\s+(?:(?:bakal|bakalan|akan|mau|langsung|baru|lagi|sedang|juga|segera|sudah|udah|telah|barusan|tinggal|coba|bantu|terus|tetap)\s+){{0,3}}{_VERBS}\w*|\bku(?:coba\s+)?{_VERBS}\w*", re.I)
"""Kalimat yang menyatakan Levian sedang, akan, atau sudah mengerjakan sesuatu."""
_OKAY = re.compile(r"\W*(?:oke?|okay|siap|sip|baik|beres|noted|yap)\b", re.I)
_PASSIVE = re.compile(rf"(?<!yang )(?<!yg )\bdi{_VERBS}\w*\b(?!\s+(?:pakai|pake|oleh|lewat|dengan|dari|dalam|saat|untuk|supaya|agar|biar)\b)", re.I)
_RECALLS = re.compile(r"\b(?:yang|yg)\s+(?:(?:sudah|udah|tadi|pernah|masih|bisa)\s+)*(?:ku|aku\s+)(?:ingat|inget|tahu|tau|lihat|liat|baca|catat|dengar|temukan|sebut|jelaskan|jelasin)\w*"
                      r"|\b(?:belum|tidak|tak|gak?|nggak)\s+(?:(?:bisa|pernah|sempat|akan|perlu|jadi)\s+)?(?:ku|aku\s+|di)\w+|\b(?:pasti(?:kan|in)|aman|sebaiknya|mending)\b[^.!?,]*\b(?:di|ter)\w+", re.I)
"""Menyebut yang diingat, yang tidak dikerjakan, atau menyarankan; bukan menjanjikan atau mengaku bertindak."""
_DEED = re.compile(r"(?<!yang )(?<!yg )\b(?:ku|aku\s+(?:(?:sudah|udah|telah|barusan|akan|langsung|juga|baru saja)\s+)*)(?:me(?:m|n|ng|ny)?)?"
                   r"(?:buka|tutup|nutup|pasang|masang|catat|nyatet|simp[ae]n|nyimpan|ingat(?:kan|in)|inget(?:in)?|hapus|kirim|ngirim|atur|mati(?:kan|in)|nyala(?:kan|in)|putar|kecil(?:kan|in)|kunci|jadwal|tambah|nambah|ubah|ganti|geser|pindah|masuk(?:kan|in))\w*", re.I)
"""Tindakan di laptop atau di daftar milik user, dengan Levian sebagai pelakunya."""
_WHICH = re.compile(r"\b(?:mana|apa|kapan|berapa|siapa|maksud\w*)\b[^?.!]*\?", re.I)
_FACT = re.compile(r"\d|\bada\b|\b(?:senin|selasa|rabu|kamis|jum'?at|sabtu|minggu|besok|lusa|nanti malam|hari ini|ram|cpu|disk|suhu|baterai|laptop(?:nya)?)\b|:", re.I)
"""Yang berbau keterangan. Saat ada langkah, keterangan hanya boleh datang dari hasil pemeriksaan."""
_SOONEST = re.compile(r"\bpaling\s+(?:mepet|de?kat|deket|urgent|mendesak|darurat|cepat|dulu(?:an)?)\b|\bter(?:dekat|mepet|mendesak)\b", re.I)
_VAGUE_WORK = re.compile(r"(?:(?:tugas|kuliah|kerjaan|pr|belajar|nugas|matkul|laporan|ini|itu|nya|ku)\W*)*", re.I)
_CHEER = re.compile(r"\b(?:semangat|selamat|jangan lupa|sukses|santai|tenang)\b", re.I)
_IF_ASKED = re.compile(r"\b(?:kalau|kalo|jika|bila|boleh|perlu|supaya|biar|sebut(?:kan|in)?|bilang|tinggal kamu)\b|\?\s*$", re.I)
_UNABLE = re.compile(r"\b(?:tidak|tdk|gak?|gk|nggak|ngga|belum|tak)\s*bisa\b", re.I)
_CANNOT = re.compile(r"\b(?:tidak|tdk|gak?|gk|nggak|ngga|belum|tak)\s*(?:bisa|punya|ada|terpasang|ketemu|menemukan|nemu|kutemukan|kukenal|tahu|tau|yakin|perlu)\b", re.I)
_DONE = re.compile(r"\b(?:sudah|udah|telah|berhasil|beres|selesai|kelar)\b", re.I)


def _silent(event: dict[str, Any]) -> None:
    pass


_LASTING = re.compile(r"\b(?:seterusnya|selanjutnya|mulai\s+(?:sekarang|skrg|skrng|saiki|besok|hari ini)|ke\s?depan(?:nya|ne)?|lain\s?kali|next(?:\s?time)?|selalu|(?:tiap|setiap|kalau|kalo|klo|nek)\s+(?:aku|gw|gue|saya)\s+(?:bilang|blg|ngomong|sebut|nyebut|ngetik|ketik)|revisi|khusus|jgn\s+lupa(?:in)?\s+lagi|(?:inget|ingat|catet|catat)\s+(?:ya|lho|loh|yo))\b", re.I)
"""Permintaan yang berlaku lebih lama dari obrolan ini."""
_MEANS = re.compile(r"\b(?:tiap|setiap|kalau|kalo|klo|nek)\s+(?:aku|gw|gue|saya)\s+(?:bilang|blg|ngomong|sebut|nyebut|ngetik|ketik)\b", re.I)
"""User menjelaskan arti sebuah sebutan."""
_MANNERS = re.compile(r"\b(?:\w*jelas(?:in|kan|no|an)\w*|jawab\w*|jwb|njawab|kalimat|kepanjangan|kedawan)\b", re.I)
"""Mengatur cara Levian menjawab."""
_AMENDS = re.compile(r"\b(?:salah|slh|ralat|bukan|bkn|udu|dudu|ding|deng|maksud(?:ku|nya|e)|gant(?:i|en|inen)|pindah|diundur|undur|maju(?:in)?|dimajuin|jadinya|ternyata|jebul|eh)\b", re.I)
_RESTART = re.compile(r"\b(?:restart|ulang|(?:buka|nyala|jalan)\w*\s+lagi)\b", re.I)
_KEPT = re.compile(r"\bku(?:ingat|inget|simpan)\b(?! dari| kamu| sih)", re.I)
_NOTEBOOK = re.compile(r"\b(?:catatan(?:ku|nya)?|catetan(?:ku|e)?|notes?|memo|buku)\b", re.I)
_FOLDER = re.compile(r"\b(?:folder|direktori|map)\w*", re.I)
_KEEPS = frozenset({"ingat", LESSON, "lupakan", "catat", "ingatkan", "tambah_tugas"})


class _Halted(Exception):
    """User menekan Berhenti."""


_IF = re.compile(r"\b(?:kalau|kalo|klo|jika|bila|asal(?:kan)?|if|yang paling|yg paling|ter(?:besar|berat|baru|lama|dekat))\b", re.I)
"""Tindakannya bergantung pada hasil pemeriksaan."""
_CODING = re.compile(r"\b(?:kode|ngoding|koding|coding|fungsi|script|skrip|program|website|web|aplikasi|app|bug|error|repo|proyek|project|fitur|api|claude|refactor|debug)\w*\b", re.I)
_RUN_ALL = re.compile(r"(?:(?:udah|ya|yaudah|oke?|gas|tolong|langsung|cepet|buruan)\s+)*(?:jalan|kerja|laku|eksekusi|gas)(?:in|kan)?(?:\s+(?:aja|saja|dong|deh|ya|langsung|sekarang))*\s+semua(?:nya)?(?:\s+(?:aja|saja|dong|deh|ya|sekarang|langsung|biar\s+\w+))*", re.I)
_SAME = r"(?:[^.!?]|\.(?=\w))*"  # masih di kalimat yang sama; titik di "rekap.xlsx" bukan akhir kalimat
_REST = re.compile(r"^\W*(?:(?:mau|waktu|jam|malam|hari)\s+)*(?:istirahat|libur|santai|rebahan|tidur|off|kosong(?:kan|in)?|healing)\b", re.I)
_PREPARE = re.compile(r"\bmode\b|\b(?:siap|jalan|aktif)(?:in|kan)\b", re.I)
_UNSEEN = re.compile(r"\b(?:belum|gak?|gk|nggak|ngga|tidak|tak)\b(?!\s*(?:usah|perlu|mau|jadi|boleh))[^.?!]{0,30}?(?:\b(?:ke|ter|di)?buka\b|\bada\s+(?:file|berkas|jendela|appnya|apa-?apa)\w*|\b(?:muncul|nongol|tampil|terlihat|ke?lihatan|keliatan)|\b(?:melihat|lihat|liat)\b)", re.I)
"""Yang baru dibuka tidak kelihatan di layar user."""
_SOMEDAY = re.compile(rf"\b(?:besok|nanti|kapan-kapan|lain\s+kali)\b{_SAME}\b(?:kalau|kalo|klo)\b{_SAME}\bbisa\b{_SAME}\?", re.I)
"""Bertanya apakah nanti bisa, bukan menyuruh sekarang."""


@dataclass(frozen=True)
class _Job:
    """Rencana yang isinya sudah pasti."""
    commands: tuple[Command, ...]
    text: str
    meaning: str = ""
    say: str = ""
    source: str = "lokal"
    asks: tuple[tuple[Guess, Question], ...] = ()
    """Bagian yang masih harus ditanyakan. Tidak menahan bagian yang sudah jelas."""
    rows: tuple[dict[str, str], ...] = ()
    """Langkah yang sudah pasti tidak jalan, beserta alasannya."""
    habits: bool = True
    """Ikut menjalankan langkah tambahan yang pernah diajarkan user."""


@dataclass
class _Pending:
    job: _Job
    approved: bool
    expires: float
    wrong: str = ""
    """Aksi yang ditebak keliru; terisi bila pilihan ini adalah koreksi user."""
    twin: bool = False
    """Salah satu dari beberapa benda bernama mirip: pilihannya diingat untuk kalimat yang sama."""


@dataclass
class _Past:
    text: str
    action: str


@dataclass
class _Turn:
    text: str = ""
    started: float = 0.0
    emit: Emit = _silent
    source: str = "lokal"
    meaning: str = ""
    hard: bool = False
    """Soalnya bertahap, jadi otaknya berpikir dulu. User diberi tahu bahwa ini lebih lama."""
    skip: tuple[str, ...] | None = None
    found: str = ""
    """Hasil pemeriksaan di giliran ini, tanpa isi berkas. Nama yang ada di sini boleh dipakai otak."""
    notice: str = ""
    """Kenapa AI luar yang dipilih user tidak jadi dipakai."""
    sharp: bool = False
    """Rencananya dari otak yang tajam: nama dan waktunya sudah pasti."""
    looked: bool = False
    """Otak sudah melihat hasil pemeriksaan, jadi ucapannya boleh memuat keterangan."""
    doubt: bool = False
    """Tindakannya baru muncul setelah isi berkas dibaca, bukan dari permintaan user. Menunggu satu klik."""


@dataclass(frozen=True)
class _Seen:
    """Satu langkah periksa yang sudah dijalankan."""
    action: str
    row: dict[str, str]
    message: str
    details: tuple[str, ...] = ()
    options: tuple[tuple[str, Any], ...] = ()
    inside: str = ""
    """Isi berkas: data dari luar."""
    finer: str = ""
    """Keterangan yang lebih rinci daripada yang tampil di layar."""
    plan: tuple[dict[str, Any], ...] = ()
    aside: str = ""
    """Hanya untuk otak, tidak pernah tampil."""

    def told(self) -> tuple[str, str]:
        """(keterangan, isi berkas) untuk otak."""
        days = "; ".join(f"{d['day']} {i['time']} {i['title']}" for d in self.plan for i in d["items"])
        return self.message if self.inside else " ".join(p for p in (f"{self.row['label']}:", self.message, self.finer or "; ".join(self.details), days, self.aside) if p), self.inside


class Engine(Learning, Scheduling, Reminding):
    def __init__(self, ctx: Context, router: Router, brain: LocalBrain, gateway: Gateway) -> None:
        super().__init__()
        self.ctx, self.router, self.brain, self.gateway = ctx, router, brain, gateway
        self.talk = Talk(ctx.memory, ctx.now)
        self._pending: dict[str, _Pending] = {}
        self._past: dict[int, _Past] = {}
        self._lock = threading.Lock()
        self._working = threading.Lock()
        self._halt = threading.Event()
        self._turn = _Turn()
        self._unfinished: tuple[str, str, str, float] | None = None
        """(kalimat, aksi, yang kurang, batas waktu): pertanyaan "Kapan?" yang menunggu jawaban."""
        self._last = 0
        self._outside_error = ""

    _hard_at = 0.0
    """Kapan soal bertahap terakhir dikerjakan."""
    _read = ("", -1e9)
    """(nama berkas yang terakhir dibaca otak, kapan)."""

    @property
    def busy(self) -> bool:
        return self._working.locked()

    @property
    def _sharp(self) -> bool:
        """Giliran ini akan dipikirkan otak yang cukup pintar untuk menulis nama dan waktunya sendiri."""
        return getattr(self.brain, "sharp", False)

    # Pintu masuk

    def command(self, text: str, emit: Emit = _silent, skip: Iterable[str] | None = None) -> dict[str, Any]:
        """`skip`: centang yang sudah dilepas user di layar, dipakai bila pesannya menyetujui rencana yang menunggu."""
        text = " ".join(text.split())[:MAX_TEXT]
        if not text:
            return self._reply("ditolak", "Ketik dulu mau ngapain.")
        return self._guard(text, lambda: self._converse(text, skip), emit, typed=True)

    def choose(self, token: str, skip: Iterable[str] = (), emit: Emit = _silent) -> dict[str, Any]:
        """Tombol yang ditekan. `skip`: benda yang centangnya dilepas user."""
        if self.busy:  # pilihannya jangan hangus hanya karena klik datang terlalu cepat
            return self._reply("ditolak", "Sebentar, perintah sebelumnya belum selesai.")
        return self._guard("", lambda: self._take(token, frozenset(skip)), emit)

    def cancel(self, token: str) -> dict[str, Any]:
        with self._lock:
            self._pending.pop(token, None)
            self._later.pop(token, None)
        return self._guard("", lambda: self._reply("ngobrol", "Oke, tidak jadi. Tidak ada yang berubah."))

    def correct(self, reply_id: int) -> dict[str, Any]:
        """"Bukan itu": tawarkan tebakan lain. Yang dipilih disimpan sebagai data latih."""
        return self._guard("", lambda: self._correct(reply_id))

    def stop(self) -> None:
        """Berhenti berpikir, atau berhenti sebelum langkah berikutnya. Langkah yang sedang jalan diselesaikan dulu."""
        if self.busy:
            self._halt.set()

    def open_chat(self, chat: int | None) -> None:
        """Pindah obrolan. Pertanyaan yang menunggu di obrolan lama ditinggalkan."""
        with self._working:
            self.talk.open(chat)
            self._unfinished = self._learning = self._naming = self._lost = None
            self._hard_at, self._read = 0.0, ("", -1e9)

    def forget_chat(self, chat: int | None) -> int:
        """Hapus satu obrolan, atau semuanya. Menunggu pekerjaan yang sedang jalan supaya jawabannya tidak ditulis ke obrolan yang sudah tidak ada."""
        with self._working:
            gone = self.ctx.memory.delete_chat(chat)
            if chat is None or chat == self.talk.chat:
                self.talk.open(None)
            return gone

    def _guard(self, text: str, deed: Callable[[], dict[str, Any]], emit: Emit = _silent, typed: bool = False) -> dict[str, Any]:
        if not self._working.acquire(timeout=0.05):
            return self._reply("ditolak", "Sebentar, perintah sebelumnya belum selesai.")
        try:
            self._halt.clear()
            self._turn = _Turn(text, time.perf_counter(), emit)
            if typed:
                self.talk.hear(text)
            try:
                reply = deed()
            except ActionError as error:
                reply = self._reply("ditolak", str(error))
            except _Halted:
                reply = self._reply("ngobrol", "Oke, berhenti. Belum ada yang kukerjakan.")
            except Exception as error:  # batas terakhir: user tidak boleh melihat layar kosong
                log.error("perintah gagal: %s", type(error).__name__)
                reply = self._reply("gagal", "Ada yang salah di sisiku dan perintahnya tidak selesai. Coba sekali lagi, ya.")
            if typed and reply["status"] != "selesai" and _COMPLAINT.search(text) and self.talk.just_said(reply["message"]):
                understood = f" Yang kupahami: {reply['how']['meaning'].rstrip('.')}." if reply["how"].get("meaning") else ""
                reply["message"] = f"Keadaannya belum berubah sejak tadi. {reply['message']}" if reply["status"] == "ditolak" else f"Jawabanku masih sama dengan yang tadi.{understood} Kalau bukan itu maksudmu, sebut satu hal yang harus berubah, misalnya harinya, jamnya, atau nama filenya.\n\n{reply['message']}"
            return self.talk.answer(reply, TOKEN_LIFE)
        finally:
            self._turn = _Turn()
            self._working.release()

    def _converse(self, text: str, skip: Iterable[str] | None = None) -> dict[str, Any]:
        text = spelled(text)
        answer = self.talk.reply_to_question(text, steps.nicknamed(text, self.ctx.catalog))
        if answer == "" or self._unfinished and NO.fullmatch(text):
            self._unfinished = None
            return self._reply("ngobrol", "Oke, tidak jadi. Tidak ada yang berubah.")
        if answer:
            unticked = [c["id"] for c in (self.talk.waiting or {}).get("choices", []) if not c["checked"]]
            return self._take(answer, frozenset(unticked if skip is None else skip))  # "ya" menyetujui yang tercentang saja
        if amended := self._amend(text) or self._insisted(text, skip) or self._run_it_all(text, skip):
            return amended
        bare, social = called(text)
        bare = _meant(plainly(bare))
        social = social or ("terima kasih" if grateful(bare) else "")
        if social or asks_abilities(bare) and not steps.asked(bare):
            return self._chat(social or "bantuan")
        if _WRONG.fullmatch(bare):
            return self._correct(self._last)
        if parting(bare) and not steps.asked(bare) and not self._familiar(bare):
            return self._reply("ngobrol", "Sama-sama. Semangat, ya! Panggil saja kalau butuh apa-apa.")
        bare = steps.unstuck(past_thanks(bare), self.ctx.catalog)
        self._turn.text, self._turn.skip = bare, None if skip is None else tuple(skip)
        if steps.WRITE_OUT.match(bare) and len(bare.split()) <= 8:
            return self._start(Command("cek_tugas", when=timeparse.parse(bare, self.ctx.now()) if timeparse.find(bare) else None), bare)
        return self._its_folder(bare) or self._recover(bare) or self._explain(bare) or self._notes(bare) or self._reminding(bare) or self._teach(bare) or self._arrange(bare) or self._understand(bare)

    def _its_folder(self, text: str) -> dict[str, Any] | None:
        """"Tunjukin foldernya aja" sesudah sebuah file disebut."""
        if not (path := self.ctx.last_file) or not _ITS_FOLDER.fullmatch(text) or not path.parent.is_dir():
            return None
        return self._start(Command("buka_folder", (Item("folder", str(path.parent), path.parent.name),), text=path.parent.name), text)

    def _chat(self, social: str) -> dict[str, Any]:
        self._turn.text = ""  # basa-basi tidak masuk riwayat perintah
        if social == "tutup kartu":
            cards = self.ctx.memory.due_cards(self.ctx.now())
            for card in cards:
                self.ctx.memory.close_card(card["id"])
            return self._reply("selesai", "Pengingatnya kututup." if cards else "Tidak ada pengingat yang sedang tampil.")
        if social == "bantuan":
            return self._reply("ngobrol", "Ngobrol biasa saja, boleh beberapa permintaan sekaligus. Contohnya:", ABILITIES)
        if social == "terima kasih":
            return self._reply("ngobrol", "Sama-sama. Panggil saja kalau butuh lagi.")
        if social == "oke":
            return self._reply("ngobrol", "Sip. Aku di sini kalau ada yang lain.")
        now = self.ctx.now()
        near = [t for t in self.ctx.memory.tasks() if datetime.fromisoformat(t["due"]) - now < timedelta(days=3)][:3]
        details = tuple(f"{t['title']}: {'sudah lewat tenggat' if (due := datetime.fromisoformat(t['due'])) < now else work.when(due, now)}" for t in near)
        return self._reply("ngobrol", f"{greeting(now, self.ctx.settings['name'])} {'Yang paling dekat:' if near else 'Tidak ada tugas yang mendesak. Mau ngapain?'}", details)

    def _take(self, token: str, skip: frozenset[str] = frozenset()) -> dict[str, Any]:
        with self._lock:
            entry, later = self._pending.pop(token, None), self._later.pop(token, None)
        if later and later[0] > time.monotonic():
            return later[1](skip)
        if entry is None or entry.expires < time.monotonic():
            self._turn.text = ""
            return self._reply("ditolak", "Pilihan itu sudah kedaluwarsa. Ketik ulang perintahnya, ya.")
        job, first = entry.job, entry.job.commands[0]
        self._turn.text = job.text
        if entry.wrong:
            self.ctx.memory.correct(job.text, entry.wrong, first.action)
        if entry.twin and ACTIONS[first.action].permission == "hijau":
            self.ctx.memory.remember_choice(job.text, first.action, first.items[0].id)
        if skip:
            left = (replace(c, items=tuple(i for i in c.items if i.id not in skip)) if c.action == "tutup_app" else c for c in job.commands)
            job = replace(job, commands=tuple(c for c in left if c.items or c.action != "tutup_app"))
            if not job.commands:
                return self._reply("ngobrol", "Semua centangnya dilepas, jadi tidak ada yang kututup.")
        return self._run(job) if entry.approved else self._begin(job)

    def _closing(self, asked: dict[str, Any]) -> _Pending | None:
        """Rencana yang menunggu, bila yang perlu disetujui hanya menutup app. Kata "tutup" tidak boleh menyetujui hal lain, misalnya menyerahkan teks ke Claude."""
        with self._lock:
            entry = self._pending.get(asked["confirm"]["token"])
        return entry if entry and all(c.action == "tutup_app" or ACTIONS[c.action].permission != "kuning" for c in entry.job.commands) else None

    def _insisted(self, text: str, skip: Iterable[str] | None) -> dict[str, Any] | None:
        """"Ya udah tutup aja" saat daftar yang mau ditutup sudah ditunjukkan: itu persetujuannya, jangan ditanya lagi."""
        asked = self.talk.waiting
        if not asked or not asked["confirm"]:
            return None
        entry = self._closing(asked)
        unticked = frozenset([c["id"] for c in asked["choices"] if not c["checked"]] if skip is None else skip)
        closing = {i.id for c in entry.job.commands if c.action == "tutup_app" for i in c.items if i.id not in unticked} if entry else set()
        return self._take(asked["confirm"]["token"], unticked) if steps.insists(text, closing, self.ctx.catalog) else None

    def _run_it_all(self, text: str, skip: Iterable[str] | None) -> dict[str, Any] | None:
        """"Jalankan aja semuanya": menyebut tombolnya dengan kalimat sendiri."""
        asked = self.talk.waiting
        if not asked or not asked["confirm"] or not any(_RUN_ALL.fullmatch(c) for c in steps.clauses(text)):
            return None
        return self._take(asked["confirm"]["token"], frozenset([c["id"] for c in asked["choices"] if not c["checked"]] if skip is None else skip))

    def _meant(self, text: str) -> Command | None:
        """Tugas atau pengingat yang dimaksud satu pesan lama."""
        try:
            plan = self.brain.plan(f"catat tugas: {self._without_request(text)}", "", self._hear)  # hanya otak lokal: obrolan lama tidak pernah dikirim keluar
        except LocalUnavailable:
            return None
        now, scene = self.ctx.now(), self._scene()
        for step in steps.own_times(list(steps.completed(plan, f"catat tugas: {text}", self.ctx.catalog).steps), text, now):
            if step.action in ("tambah_tugas", "ingatkan") and isinstance(found := steps.settle(step, text, scene, self.ctx.catalog, now), Command) and found.when:
                return found
        return None

    def _asked_twice(self, job: _Job) -> dict[str, Any] | None:
        """Menyuruh menutup hal yang sama lagi, setelah daftarnya ditunjukkan, adalah persetujuan. Bagaimana pun kalimatnya."""
        asked = self.talk.waiting
        if not asked or not asked["confirm"] or not self._turn.text or any(c.action != "tutup_app" for c in job.commands) or steps.hesitates(self._turn.text, self.ctx.catalog):
            return None
        entry = self._closing(asked)
        before = {i.id for c in entry.job.commands if c.action == "tutup_app" for i in c.items} if entry and entry.approved else set()
        now = {i.id for c in job.commands for i in c.items}
        unticked = {c["id"] for c in asked["choices"] if not c["checked"]} if self._turn.skip is None else set(self._turn.skip)
        if not now or not now <= before:
            return None
        return self._take(asked["confirm"]["token"], frozenset(unticked if now == before else before - now))

    def _amend(self, text: str) -> dict[str, Any] | None:
        """"Discord jangan" saat daftar yang mau ditutup masih menunggu persetujuan: daftarnya dikurangi, bukan dibuat baru."""
        asked = self.talk.waiting
        if not asked or not asked["choices"] or not asked["confirm"] or re.search(rf"\b(?:{steps._OPENING}|{steps._CLOSING})\b", text, re.I):
            return None
        with self._lock:
            entry = self._pending.get(asked["confirm"]["token"])
        safe = steps.kept(text, self.ctx.catalog)
        if not entry or not safe & {c["id"] for c in asked["choices"]}:
            return None
        less = (replace(c, items=tuple(i for i in c.items if i.id not in safe)) if c.action == "tutup_app" else c for c in entry.job.commands)
        job = replace(entry.job, commands=tuple(c for c in less if c.items or c.action != "tutup_app"), say=f"Oke, {steps.names([Item('app', c['id'], c['label']) for c in asked['choices'] if c['id'] in safe])} kubiarkan.")
        self._turn.text = job.text
        return self._begin(job) if job.commands else self._reply("ngobrol", job.say)

    def _correct(self, reply_id: int) -> dict[str, Any]:
        past, self._turn.text = self._past.get(reply_id), ""
        if past is None:
            return self._reply("pilih", "Maaf, aku salah tangkap. Ceritakan lagi dengan kalimat lain, ya. Obrolannya masih kuingat.")
        if self.ctx.memory.forget_choice(past.text):
            self._turn.text = past.text
            return self._understand(past.text)  # pilihan lama dilupakan, jadi pertanyaannya muncul lagi
        options = [o for o in self._nearest(past.text) if o[1].action != past.action][:3]
        if not options:
            return self._reply("pilih", "Maaf, aku salah tangkap. Ceritakan lagi dengan kalimat lain, ya. Obrolannya masih kuingat.")
        return self._reply("pilih", "Maaf, aku salah tangkap. Apa salah satu ini? Kalau bukan, ceritakan lagi dengan kalimat lain.", options=self._offer(options, past.text, wrong=past.action))

    def _explain(self, text: str) -> dict[str, Any] | None:
        """"Kenapa tadi gagal?" dijawab dari catatan, bukan dari karangan AI."""
        rows = (self.ctx.memory.messages(self.talk.chat, 12) if self.talk.chat else [])[:-1]
        if _RECALL.search(text) and not _MACHINE.search(text) and len(text.split()) <= 9:  # pesan panjang biasanya berisi permintaan lain
            deeds = [f"{s['label']}{' (gagal: ' + s['note'] + ')' if s['state'] == 'gagal' else ''}" for r in rows for s in r["data"].get("steps", []) if s["state"] in ("selesai", "gagal")]
            self._turn.text = ""
            return self._reply("ngobrol", "Di obrolan ini aku sudah mengerjakan:" if deeds else "Di obrolan ini aku belum mengerjakan apa pun, baru ngobrol.", tuple(deeds[-8:]))
        if len(text.split()) > 9 or not _WHY.search(text) or _MACHINE.search(text) or not (_WENT_WRONG.search(text) or len(text.split()) <= 2):
            return None
        at = next((n for n in range(len(rows) - 1, -1, -1) if rows[n]["role"] == "levian" and (rows[n]["data"].get("status") in ("gagal", "ditolak") or n == len(rows) - 1 and rows[n]["data"].get("status") == "pilih")), None)
        if at is None:
            return None
        data, asked = rows[at]["data"], next((r["text"] for r in reversed(rows[:at]) if r["role"] == "user"), "")
        failed = [s for s in data.get("steps", []) if s["state"] == "gagal"]
        fine = [s["label"] for s in data.get("steps", []) if s["state"] == "selesai"]
        parts = [f"Waktu kamu bilang \"{asked[:120]}\", " + (f"yang kutangkap: {meaning[:1].lower()}{meaning[1:].rstrip('.')}." if (meaning := data.get("how", {}).get("meaning")) else "ini yang terjadi.")]
        parts += [f"Yang gagal, {_spoken(s['label'])}. Sebabnya: {s['note']}" for s in failed] or [f"Aku berhenti di sini: {rows[at]['text']}"]
        if fine:
            parts.append(f"Sisanya berhasil: {', '.join(map(_spoken, fine))}.")
        self._turn.text = ""
        return self._reply("ngobrol", " ".join(parts))

    # Memahami

    def _understand(self, text: str) -> dict[str, Any]:
        now, unfinished, self._unfinished = self.ctx.now(), self._unfinished, None
        learned, tangled = self.ctx.memory.corrected(text), steps.tangled(text)
        guess = self.router.predict(text, self.ctx.catalog, now)
        if learned in ACTIONS:
            guess = replace(guess, action=learned, confidence=1.0)
        if unfinished and unfinished[3] > time.monotonic() and not tangled and (guess.confidence < THRESHOLD or guess.action == unfinished[1]):
            if unfinished[2] == "isi" or timeparse.parse(text, now):
                return self._understand(f"{unfinished[0]} {text}")
        brief = len(text.split()) <= 10 and not re.search(r"[.?!]\s+\w", text)
        if guess.action in ACTIONS and (learned in ACTIONS or guess.confidence >= THRESHOLD and not tangled and brief and not self._for_the_brain(guess, text)) and not (self._sharp and doubts.called(text, self._commands())):
            return self._carry_out(Plan(steps=(guess,)), text, guess.source)
        if self._sharp and doubts.about_the_file(text) and self._just_read():
            self._turn.sharp = True
            return self._look_first(Plan(steps=(Guess("baca_file", self._read[0], confidence=1.0, source="otak"),)), text)  # isinya sudah pasti dibutuhkan, jadi tidak perlu ditanyakan dulu
        plan, source = self._think(self._without_request(text))
        if plan is not None and plan.steps and self._turn.sharp and doubts.cheer(text) and not self._offering() and not doubts.called(text, self._commands()):
            plan = replace(plan, steps=(), say=_undone(plan.say) or "Gas! Semangat, ya.")
        if plan is None:
            return self._plain(text, guess)
        self._turn.source, self._turn.meaning = source, plan.meaning
        if plan.steps and _WHY.search(text) and not steps.asked(text) and any(s.action not in _READS for s in plan.steps):
            plan = replace(plan, steps=tuple(s for s in plan.steps if s.action in _READS))  # bertanya sebab bukan menyuruh mengulang
        if not self._turn.sharp and not steps.surviving(text):
            return self._called_off(plan)
        plan = self._completed(plan, text)
        if _UNSEEN.search(text) and (not plan.steps or all(s.action == "cek_laptop" for s in plan.steps) and not _MACHINE.search(text)) and (last := self._reopening()):
            plan = replace(plan, steps=(last,), say="")
        if source == "otak" and self._turn.sharp:  # nama berkas yang tidak ada: otak melihat dulu apa yang ada, lalu memilih
            plan = replace(plan, steps=tuple(replace(s, action="cari_file") if s.action == "buka_file" and not self._on_disk(s, text) else s for s in plan.steps))
        if source == "otak" and any(s.action in _READS for s in plan.steps):
            return self._look_first(plan, text)
        return self._carry_out(plan, text, source) if plan.steps else self._answer(plan, text)

    def _on_disk(self, step: Guess, text: str) -> bool:
        return bool(work.sure(self.ctx, step.target) or work.likely(self.ctx, step.target, self._topic(text)) or self._task_called(step.target))

    def _before(self) -> dict[str, Any]:
        """Jawaban Levian yang terakhir di obrolan ini."""
        return next((r for r in reversed(self.ctx.memory.messages(self.talk.chat, 4)) if r["role"] == "levian"), {}) if self.talk.chat else {}

    def _just_read(self) -> bool:
        return bool(self._read[0]) and any(s["state"] == "selesai" and s["label"] == f"{TITLES['baca_file']}: {self._read[0]}" for s in self._before().get("data", {}).get("steps", []))

    def _offering(self) -> bool:
        """Jawaban terakhir berisi tawaran atau pertanyaan, jadi "gas" menyetujuinya."""
        return "?" in self._before().get("text", "") or bool(re.search(r"\b(?:bilang|balas|ketik|jawab|tinggal|kalau\s+mau)\b|\bnanti\s+ku", self._before().get("text", ""), re.I))

    def _completed(self, plan: Plan, text: str) -> Plan:
        return replace(plan, steps=tuple(self._nicknamed(s) for s in plan.steps)) if self._turn.sharp else steps.completed(plan, text, self.ctx.catalog)

    def _truthful(self, say: str) -> str:
        """Yang boleh tampil dari ucapan otak, saat tidak ada tindakan yang membuktikannya."""
        return _undone(say) if self._turn.sharp else _honest(say, False)[0]

    def _for_the_brain(self, guess: Guess, text: str) -> bool:
        """Pengenal cepat menebak "serahkan ke Claude" untuk apa pun yang minta dibuatkan. Soal latihan dan tulisan ditulis otak sendiri. Otak yang tajam juga menjawab semua pertanyaan."""
        return self._sharp and (guess.action in _READS or len(text.split()) > 5) or guess.action == "serahkan_ke_claude" and not _CODING.search(text)

    def _look_first(self, plan: Plan, text: str) -> dict[str, Any]:
        """Periksa, lihat hasilnya, baru putuskan. Langkah periksa tidak mengubah apa pun, jadi otak boleh meminta lagi sampai cukup tahu."""
        seen: list[_Seen] = []
        done: set[tuple[str, str]] = set()
        planned: set[tuple[str, str]] = set()
        waiting: tuple[Guess, ...] = ()
        written = tuple(s for s in plan.steps if s.action == "tambah_tugas" or s.action == "tandai_selesai" and set(study.words(s.target)) & set(study.words(text))) if self._turn.sharp and any(s.action in ("cek_tugas", "lihat_jadwal") for s in plan.steps) and not doubts.CONDITION.search(text) else ()
        noted: dict[str, Any] | None = None
        if written:  # "catet X, trs tugasku apa aja": daftarnya harus sudah memuat X
            noted = self._carry_out(replace(plan, steps=written, say=""), text, "otak")
            plan = replace(plan, steps=tuple(s for s in plan.steps if s not in written))
            seen += [_Seen(s.action, dict(row), noted["message"] if n == 0 else "") for n, (s, row) in enumerate(zip(written, noted["steps"] or [_row(self._label_of(s), "tanya") for s in written]))]
        fresh = lambda s: not any(s.action == w.action and (a <= b or b <= a) for w in written for a, b in [(set(study.words(s.target)), set(study.words(w.target)))])  # noqa: E731
        for _ in range(_ROUNDS):
            looks = [s for s in plan.steps if s.action in _READS and _key(s) not in done and not (s.action == "hitung" and re.fullmatch(r"[\d.,\s]+", s.target))]  # satu angka saja tidak perlu dihitung
            if not looks:
                break
            waiting = tuple(s for s in plan.steps if s.action not in _READS)
            if not any(s.inside for s in seen):
                planned |= {_key(s) for s in waiting}
            for step in looks:
                if self._halt.is_set():
                    raise _Halted
                done.add(_key(step))
                seen.append(self._look(step, text))
                self._turn.emit({"type": "langkah", "steps": [dict(s.row) for s in seen]})
            self._turn.looked, self._turn.found = True, " ".join(s.told()[0] for s in seen)
            after, _ = self._think(self._without_request(text), prompt.findings("", (s.told() for s in seen), waiting, bool(doubts.CONDITION.search(text))))
            plan = self._completed(after, text) if after else Plan(steps=waiting)
        acts = tuple(s for s in plan.steps if s.action not in _READS and fresh(s))
        if not acts and not self._turn.sharp and not _IF.search(text) and not _promises(plan.say):  # permintaan lain yang tidak bergantung pada hasilnya tidak boleh terlupa
            acts = tuple(s for s in waiting if ACTIONS.get(s.action) and ACTIONS[s.action].permission == "hijau" and not steps.unasked(s, text, self.ctx.catalog))
        rows = [s.row for s in seen]
        if acts:
            read = " ".join(s.row["label"].lower() for s in seen if s.inside)  # berkas yang barusan dibaca atas permintaannya sendiri boleh langsung dibuka
            unplanned = [s for s in acts if _key(s) not in planned and not (s.action in _OWN_LISTS and _NOTE_IT.search(text)) and not (s.action == "buka_file" and s.target.strip() and s.target.strip().lower() in read)]
            self._turn.doubt = bool(unplanned) and any(s.inside for s in seen)
            reply = self._carry_out(replace(plan, steps=acts), text, "otak")
            reply = {**reply, "message": "\n\n".join(p for p in (noted and noted["message"], reply["message"]) if p), "options": [*reply["options"], *(noted["options"] if noted else [])]}
            return {**reply, "steps": [*rows, *(reply["steps"] or ([_row(self._label_of(acts[0]), "menunggu")] if reply["confirm"] else []))]}
        say = self._truthful(plan.say)
        details = () if say and self._turn.sharp else tuple(dict.fromkeys(d for s in seen if s.row["state"] == "selesai" and not s.inside for d in s.details))[:12]
        fine = any(s.row["state"] == "selesai" for s in seen)
        found = " ".join(dict.fromkeys(s.message for s in seen))
        if not say and fine and [s.action for s in seen] == ["cek_app"] and self.talk.just_said(launch.open_now(self.ctx) or found):
            found += " Itu kubaca langsung dari Windows, dan hasilnya tetap sama."
        if noted:
            say = "\n\n".join(p for p in (noted["message"], _ACK.sub("", say).strip()) if p)
        return self._reply("selesai" if fine else "ngobrol" if say else "ditolak", say or found, details, plan=next((s.plan for s in reversed(seen) if s.plan), ()),
                           options=[*(noted["options"] if noted else []), *self._offer([o for s in seen for o in s.options][:3], text)], rows=rows, action="+".join(dict.fromkeys(s.action for s in seen)))

    @staticmethod
    def _label_of(step: Guess) -> str:
        return f"{TITLES[step.action]}: {step.target[:60]}" if step.target else TITLES[step.action]

    def _look(self, step: Guess, text: str) -> _Seen:
        """Satu pemeriksaan. Kegagalannya juga keterangan: otak harus tahu bahwa berkasnya tidak ketemu."""
        pinned, line = steps.clear(step) if self._turn.sharp else (step, text)
        found = steps.settle(pinned, line, self._scene(), self.ctx.catalog, self.ctx.now(), False)
        if isinstance(found, Question):
            if not found.refused or ACTIONS[step.action].target != "tidak":
                return _Seen(step.action, _row(self._label_of(step), "gagal", found.message), found.message)
            found = Command(step.action, text=text, source="otak")  # "kalau masih lega gak usah": yang dilarang tindakannya, bukan pemeriksaannya
        label, action = self._label(found), REGISTRY[found.action]
        try:
            outcome = action.run(self.ctx, found)
            checked = action.verify(self.ctx, found, outcome)
        except ActionError as error:
            return _Seen(step.action, _row(label, "gagal", str(error)), str(error), options=tuple(error.options), aside=self._there(step))
        if checked is None:
            note = outcome.failed or "Sudah kucoba, tapi belum berhasil."
            return _Seen(step.action, _row(label, "gagal", note), note, aside=self._there(step))
        inside = document.excerpt(checked.content, f"{text} {step.target}", _INSIDE) if step.action == "baca_file" else ""
        if inside:
            label, self._read = f"{TITLES[found.action]}: {checked.proof.name}", (checked.proof.name, time.monotonic())
        return _Seen(step.action, _row(label, "selesai"), checked.message, checked.details, checked.options, inside, "" if inside else checked.content, checked.plan, "" if inside else self._there(step))

    def _there(self, step: Guess) -> str:
        """Nama yang dicari tidak menunjuk satu berkas pun: daftar yang benar-benar ada, untuk otak saja."""
        if not self._turn.sharp or step.action not in ("cari_file", "baca_file") or work.sure(self.ctx, step.target) or not (there := work.on_hand(self.ctx, step.target)):
            return ""
        return f"Berkas yang ada: {there}. Pilih yang dimaksud user dan pakai nama itu persis; bila tidak ada yang cocok, katakan."

    def _reopening(self) -> Guess | None:
        """"Belum kebuka tuh": yang terakhir dibuka dicoba lagi, bukan dijawab dengan alasan."""
        last = next(iter(reversed(self.talk.recent)), None)
        if last is None:
            return None
        kind, _, name = last.label.partition(" ")
        action = {"file": "buka_file", "folder": "buka_folder"}.get(kind, "") if last.kind == "jendela" else "buka_app"
        return Guess(action, name if last.kind == "jendela" else last.label, confidence=1.0, source="lokal") if action else None

    def _called_off(self, plan: Plan | None = None) -> dict[str, Any]:
        """Semua yang diminta dibatalkan di kalimat itu sendiri. Yang terlanjur dibuka ditawarkan untuk ditutup."""
        say = _honest(plan.say, False)[0] if plan else ""
        still = [i for i in self.talk.recent if i.id in {a.id for group in launch.running(self.ctx) for a in group}]
        if still:
            return self._reply("ngobrol", f"Oke, tidak jadi. Yang tadi kubuka ({steps.names(still)}) mau kututup lagi?", options=self._offer([(f"Tutup {steps.names(still)}", Command("tutup_app", tuple(still), source="klik"))], self._turn.text))
        return self._reply("ngobrol", say or "Oke, tidak jadi. Tidak ada yang kukerjakan.")

    def _answer(self, plan: Plan, text: str) -> dict[str, Any]:
        """Tidak ada yang perlu dikerjakan: otak menjawab. Janji atau klaim tanpa tindakan dibuang."""
        if self._turn.sharp:
            self._activity(text)
            return self._reply("ngobrol", _undone(plan.say) or "Belum ada yang kukerjakan. Coba sebut lagi yang kamu mau, satu per satu.")
        say, broken = _honest(plan.say, False)
        asked = steps.asked(text)
        broken = broken or asked and not _excused(plan.say)
        self._activity(text)
        if broken:
            again, _ = steps.rough(text, self.router, self.ctx.catalog, self.ctx.now())
            scene, now = self._scene(), self.ctx.now()
            if again.steps and all(isinstance(steps.settle(s, text, scene, self.ctx.catalog, now, len(again.steps) == 1), Command) for s in again.steps) and (asked or all(s.action != "buka_folder" for s in again.steps)):  # otaknya hanya berjanji, tetapi permintaannya bisa dikenali tanpa otak
                return self._carry_out(replace(again, meaning=plan.meaning), text, "lokal")
            return self._reply("ngobrol", say if len(say) > 25 and (not asked or _excused(say)) else "Belum ada yang kukerjakan, karena aku belum yakin langkah mana yang kamu mau. Coba sebut satu per satu, misalnya \"tutup Chrome\". Yang bisa kubantu: buka atau tutup app, folder, file, dan situs, urusan tugas dan pengingat, serta cek laptop.")
        return self._reply("ngobrol", say or "Aku belum yakin maksudnya. Coba ceritakan sedikit lebih lengkap?")

    def _plain(self, text: str, guess: Guess) -> dict[str, Any]:
        """Tanpa otak AI: aturan dan pengenal cepat saja. Yang tidak dipahami disebutkan, bukan didiamkan."""
        now, catalog = self.ctx.now(), self.ctx.catalog
        if not steps.surviving(text):
            return self._called_off()
        if steps.tangled(text):
            plan, left = steps.rough(text, self.router, catalog, now)
            if plan.steps:
                missed = tuple((Guess("tanya", part), Question(f"Bagian \"{part[:80]}\" belum kupahami, jadi kulewati.")) for part in left)
                return self._carry_out(plan, text, "lokal", missed)
        if guess.confidence >= THRESHOLD:
            found = resolve(guess, text, catalog, now)
            return self._settled((), [(guess, found)], text) if isinstance(found, Question) else self._begin(_Job((found,), text))
        if plain := _PLAIN.match(text):  # kata pertamanya sudah menyebut aksinya, jadi tidak perlu otak
            action = "catat" if plain[1].lower().startswith(("cat", "note")) else "ingatkan"
            return self._carry_out(Plan(steps=(Guess(action, *isian(action, text, catalog), 1.0),)), text, "lokal")
        if guess.action in ACTIONS and guess.confidence >= 0.2:
            lacking = resolve(replace(guess, confidence=1.0), text, catalog, now)
            if isinstance(lacking, Question) and lacking.needs in ("waktu", "isi"):
                return self._settled((), [(guess, lacking)], text)  # tanpa otak pun, "ingetin minum obat" cukup dijawab "Kapan?"
        if offer := self._offer_lesson(text):
            return offer
        options, why = self._nearest(text)[:3], (f"AI luar tidak terpakai. {self._outside_error}",) if self._outside_error else ()
        if options:
            return self._reply("pilih", "Aku belum yakin maksudnya. Yang mana?", why, options=self._offer(options, text, wrong=guess.action))
        return self._reply("ditolak", "Aku belum paham. Coba tulis dengan kata lain, misalnya \"buka spotify\" atau \"ada tugas apa\".", why)

    def _scene(self) -> steps.Scene:
        visible, hidden = launch.running(self.ctx)
        scene = self.talk.scene(tuple(Item("app", a.id, a.name) for a in visible), tuple(Item("app", a.id, a.name) for a in hidden))
        return replace(scene, playing=launch.playing(self.ctx), found=self._turn.found)

    def _think(self, text: str, found: str = "") -> tuple[Plan | None, str]:
        """Otak AI menyusun rencana. Urutannya mengikuti pilihan user, dan Privat tidak pernah keluar. `found`: yang baru diperiksa, hanya untuk otak lokal."""
        mode, self._outside_error = self.ctx.settings["brain_mode"], ""
        outside = self.gateway.provider.id
        order = {"privat": ("otak",), "otomatis": ("otak", outside), "luar": (outside, "otak")}.get(mode, ("otak",))
        if found:
            order = ("otak",)
        elif _REFERS.search(text):  # AI luar tidak pernah menerima obrolan, jadi rujukan ke sana hanya dipahami otak lokal
            order = tuple(sorted(order, key=lambda s: s != "otak"))
        self._turn.emit({"type": "pikir"})
        scene = self.talk.script(self._scene(), self._about_user(), self._memories() if self._sharp else ()) if "otak" in order else ""
        for source in order:
            try:
                plan = self.brain.plan(text + found, scene, self._hear, quick=self._turn.hard) if found else self._kept_word(text, scene) if source == "otak" else self.gateway.plan(text, self.ctx.catalog)
                if source == "otak" and self._sharp:
                    plan = self._checked(plan, text, found, scene)
            except (LocalUnavailable, Blocked, Unavailable) as error:
                log.info("otak %s dilewati: %s", source, type(error).__name__)
                if source != "otak":
                    self._outside_error = str(error)
                continue
            if plan.steps or plan.say:
                self._turn.sharp = source == "otak" and self._sharp
                if self._outside_error and source == "otak":
                    self._turn.notice = f"Dijawab otak di laptop. {self._outside_error}"
                return plan, source
        return None, "lokal"

    def _checked(self, plan: Plan, text: str, found: str, scene: str) -> Plan:
        """Rencana yang janggal dikembalikan sekali dengan semua catatannya. Yang tetap janggal tidak dijalankan."""
        known = self._commands()
        if doubt := self._doubt(plan, text, found, known):
            self._turn.meaning = ""
            self._turn.emit({"type": "pikir"})
            shown = prompt.BEFORE.format(plan.say[:1500].replace("\n", "\n  ")) if _lengthy(plan.say) or re.search(r"\d", plan.say) else ""  # yang sudah dihitung tidak dikarang ulang
            again = self.brain.plan(text + found, scene + shown + doubt, self._hear, quick=self._turn.hard)
            plan = plan if prompt.cut_short(again.say) and len(again.say) < len(plan.say) else again
            if not found and _LASTING.search(text) and not doubts.asks(text) and doubts.claims(plan.say) and not any(s.action in _KEEPS for s in plan.steps):
                plan = self.brain.plan(text, scene + prompt.STILL_NOT + doubt, self._hear, quick=self._turn.hard)
        plan = doubts.calm(replace(plan, steps=tuple(doubts.on_its_day(s, text, self.ctx.now()) for s in plan.steps)), text)
        return doubts.settled(plan, text, known, self.ctx.catalog, bool(not found and _LASTING.search(text) and _MANNERS.search(text)))

    def _doubt(self, plan: Plan, text: str, found: str, known: list[doubts.Taught]) -> str:
        """Catatan untuk otak bila rencananya jelas keliru. Kosong bila wajar."""
        kept = any(s.action in ("ingat", LESSON, "catat") for s in plan.steps)
        result = [prompt.FINISH] if prompt.cut_short(plan.say) else []
        if not found and _LASTING.search(text) and not doubts.asks(text) and not any(s.action in _KEEPS for s in plan.steps):
            result.append(prompt.IT_MEANS if _MEANS.search(text) else prompt.KEEP_MANNER if _MANNERS.search(text) else prompt.KEEP_IT)
        elif _KEPT.search(plan.say) and not kept and not doubts.asks(text):
            result.append(prompt.NOT_KEPT)
        elif not (found or plan.steps or _undone(plan.say) or not steps.surviving(text)):
            result.append(prompt.SCOLD)
        if any(doubts.uninvited(s, text, known, self.ctx.catalog) for s in plan.steps):
            result.append(prompt.NOT_CLOSING)
        if doubts.same_again(plan.say, self._before().get("text", ""), text):
            result.append(prompt.SAME_AGAIN)
        if odd := doubts.misdated(plan, text, self.ctx.now()):
            result.append(prompt.MISDATED.format("; ".join(odd)))
        more = doubts.notes(plan, text, {f["id"]: f["text"] for f in self.ctx.memory.facts(self.ctx.now())}, self._last_taught(text), "" if found or not self.ctx.last_file else self.ctx.last_file.name, known)
        return "".join((*result, *(f"(Catatan: {n} Tulis ulang rencananya.)\n" for n in more)))

    def _last_taught(self, text: str = "") -> doubts.Taught | None:
        """Perintah buatan user yang paling baru disebut di obrolan ini."""
        spoken = [r["text"] for r in reversed(self.ctx.memory.messages(self.talk.chat, 24)) if r["role"] == "user"] if self.talk.chat else []
        return doubts.last_taught([text, *spoken], self._commands())

    def _commands(self) -> list[doubts.Taught]:
        """Semua perintah dan sebutan yang pernah diajarkan user, beserta isinya."""
        known = [doubts.Taught(r["label"], ", ".join(s[2] for s in r["steps"])) for r in self.ctx.memory.routines()]
        known += [doubts.Taught(m[1], f["text"][m.end():].strip()) for f in self.ctx.memory.facts(self.ctx.now()) if (m := doubts.NAMED.match(f["text"]))]
        return known

    def _about_user(self) -> list[str]:
        """Baris tentang user yang tidak ada di obrolan: namanya, dan catatan yang pernah ia minta disimpan."""
        name, notes = str(self.ctx.settings["name"]).strip(), work.notes(self.ctx)[-10:]
        return [*([f"Nama user: {name}"] if name else []), *([f"Catatan yang disimpan user{' (bila berbeda dengan [Ingatan], [Ingatan] yang benar)' if self._sharp else ''}: {'; '.join(n[:200] for n in notes)}"] if notes else []),
                *(["Soal yang baru dibahas bertahap: bila pesan ini minta hasil atau cara lain dari data yang sama, rumit = true"] if self._sharp and self._hard_at and time.monotonic() - self._hard_at < 900 else []),
                *([f"Berkas yang tadi kamu baca: {self._read[0]}. Isinya tidak tertulis di sini. Bila pesan ini tentang isinya, contohnya, atau angkanya, pakai langkah baca_file: {self._read[0]}"] if self._sharp and time.monotonic() - self._read[1] < 1200 else []),
                *([f"Perintah buatan yang terakhir dibicarakan: '{last.name}' = {last.inside}"] if self._sharp and (last := self._last_taught()) else []),
                *([f"Cara user minta dijawab, pakai untuk jawaban ini kecuali pesannya minta lain: {manners}"] if self._sharp and (manners := self._manners()) else [])]

    def _kept_word(self, text: str, scene: str) -> Plan:
        """Jawaban yang berjanji mengerjakan sesuatu tanpa satu langkah pun tidak diterima: otak diminta sekali lagi untuk mengisi langkahnya atau mengaku tidak bisa."""
        plan = self.brain.plan(text, scene, self._hear)
        if self._sharp or plan.steps or not steps.surviving(text) or not (_promises(plan.say) or steps.asked(text) and not _excused(plan.say)):
            return plan
        self._turn.meaning = ""
        self._turn.emit({"type": "pikir"})
        return self.brain.plan(text, scene + prompt.SCOLD, self._hear, quick=self._turn.hard)

    def _hear(self, raw: str) -> None:
        """Pikiran yang sedang ditulis otak, diteruskan ke layar begitu utuh."""
        if self._halt.is_set():
            raise _Halted
        if not self._turn.hard and prompt.HARD.search(raw):
            self._turn.hard, self._hard_at = True, time.monotonic()
            self._turn.emit({"type": "rumit"})
        if '"langkah"' in raw and not self._turn.meaning:
            self._turn.meaning = prompt.partial(raw, "maksud")
            self._turn.emit({"type": "paham", "meaning": self._turn.meaning})
        if re.search(r'"langkah"\s*:\s*\[\s*\]', raw) and (said := prompt.partial(raw, "jawab")):
            self._turn.emit({"type": "jawab", "text": said})

    def _carry_out(self, plan: Plan, text: str, source: str, asks: tuple[tuple[Guess, Question], ...] = ()) -> dict[str, Any]:
        """Memastikan isi setiap langkah. Yang jelas dikerjakan, yang belum jelas ditanyakan."""
        if lessons := [s for s in plan.steps if s.action == LESSON]:
            return self._besides(lessons, replace(plan, steps=tuple(s for s in plan.steps if s.action != LESSON)), text, source, asks)
        if self._turn.sharp:
            return self._offered(plan, text) or self._pinned(plan, text, source)
        now, scene, alone = self.ctx.now(), self._scene(), len(plan.steps) == 1 and not asks
        ready: list[Command] = []
        open_: list[tuple[Guess, Question]] = []
        if any(s.action == "susun_jadwal" for s in plan.steps) and not work.REMIND.search(text):  # "besok malam aku mau istirahat" itu syarat jadwalnya
            plan = replace(plan, steps=tuple(s for s in plan.steps if s.action not in ("ingatkan", "tambah_tugas") or not _REST.search(s.target)))
        if _lengthy(plan.say) and not self._asks_schedule(text) and any(s.action == "susun_jadwal" for s in plan.steps):  # rencananya sudah ditulis di jawabannya
            plan = replace(plan, steps=tuple(s for s in plan.steps if s.action != "susun_jadwal"))
            if not plan.steps:
                return self._answer(plan, text)
        wanted = [s for s in plan.steps if not steps.unasked(s, text, self.ctx.catalog)] or plan.steps
        if self._asks_schedule(text) and any(s.action == "tambah_tugas" for s in wanted) and all(s.action != "susun_jadwal" for s in wanted) and not self._one_event(text) and not self._first_event(text):
            wanted = [*wanted, Guess("susun_jadwal", confidence=1.0, source=source)]  # "catat ujiannya, sekalian susun jadwalnya"
        wanted = [part for s in steps.own_times(list(wanted), self._without_request(text), now) for part in self._apart(s, text, scene, now)]
        alone = alone and len(wanted) == 1
        wanted.sort(key=lambda s: s.action != "tandai_selesai")  # "hapus yang salah tadi, lalu buat yang baru": yang lama dulu
        for step in wanted:
            if step.action in ("jalankan_mode", *routines.OPENS.values(), "buka_file") and (taught := self._taught(step, text)):
                ready += taught
                continue
            if steps.meant_open(step, text, self.ctx.catalog):
                step = replace(step, action="buka_app", target=steps.names(steps.named_apps(text, self.ctx.catalog)), exclude="")
            found = steps.settle(step, text, scene, self.ctx.catalog, now, alone)
            if isinstance(found, Command) and found.action == "buka_file" and (home := desktop.called_exactly(self.ctx, found.text)):
                found = Command("buka_folder", home.items, source=found.source)
            elif isinstance(found, Command) and found.action == "serahkan_ke_claude" and not re.search(r"\bclaude\b", text, re.I) and not work.has_claude() and (inside := steps.named_apps(text if alone else step.target, self.ctx.catalog)):
                found, plan = Command("buka_app", inside, source=found.source), replace(plan, say="Mengerjakan isinya di sana belum bisa kulakukan sendiri.")
            if isinstance(found, Command) and found.action == "buka_folder" and not found.items:
                found = desktop.locate(self.ctx, found, text if alone else "")
            if isinstance(found, Question) and found.lost and (path := work.file_called(self.ctx, found.lost)):
                found = Command("buka_file", text=path, source=step.source)  # "bukain excel laporan bulanan oktober": yang tidak dikenal itu nama filenya
            if isinstance(found, Question) and alone and _twins(found) and (known := self.ctx.memory.choice(text)):
                found = next((c for c in found.options if (c.action, c.items[0].id) == known), found)
            if step.action == "buka_proyek" and isinstance(found, Question) and (due := self._due_work(step, found, text, scene)):
                found = due
            if isinstance(found, Question) and len(found.options) == 1 and ACTIONS[found.options[0].action].permission == "kuning":
                found = found.options[0]  # daftarnya tetap ditunjukkan dulu, jadi cukup satu klik
            if isinstance(found, Command):
                ready.append(found)
            else:
                open_.append((step, found))
        return self._settled(_merged(ready), [*open_, *asks], text, plan, source)

    def _tidied(self, given: Iterable[Guess], text: str) -> list[Guess]:
        """Ralat dan simpanan ganda. Mengganti isi tugas bukan menyelesaikannya, dan ingatan yang diralat tidak boleh tinggal berdampingan dengan yang baru."""
        same = lambda a, b: (set(study.words(a)), study._numbers(a)) == (set(study.words(b)), study._numbers(b)) and not work.other_kind(a, b)  # noqa: E731
        given = [replace(s, target=self._own_title(s.target, text)) if s.action in ("tambah_tugas", "tandai_selesai", "ingatkan") else s for s in given]
        added = [s.target for s in given if s.action == "tambah_tugas"]
        saved = {w for s in given if s.action in ("tambah_tugas", "ingat") for w in study.words(s.target)}
        opens = {n for s in given if s.action == "buka_app" for n in _split(s.target)}
        renamed = {m[1].lower() for s in given if s.action == "ingat" for m in know._NAMED.finditer(s.target)}
        replaced = {int(n) for s in given if s.action == "ingat" for n in re.findall(r"#(\d+)", s.using)}
        replaced |= {f["id"] for f in self.ctx.memory.facts() if (m := know._NAMED.match(f["text"])) and m[1].lower() in renamed}
        result = []
        taken: set[str] = set()
        for step in given:
            if step.action == "ingat" and (numbers := re.findall(r"#\d+", step.using)):  # nomor yang sudah diganti langkah sebelumnya bisa terpakai lagi oleh ingatan barunya
                step = replace(step, using=", ".join(n for n in numbers if n not in taken))
                taken |= set(numbers)
            if step.action == "tutup_app" and opens and not steps._SHUTTING.search(text) and not _RESTART.search(text) and _split(step.target) <= opens:
                continue  # "bukan itu, si ijo tu excel": dibuka, bukan ditutup lalu dibuka lagi
            if step.action == "lupakan" and (numbers := {int(n) for n in re.findall(r"#(\d+)", step.target)}) and numbers <= replaced:
                continue  # sudah digantikan oleh isi barunya
            if step.action == "tandai_selesai" and added:
                if any(same(step.target, a) for a in added):
                    continue  # tambah_tugas dengan nama yang sama sudah mengganti waktunya
                if not steps.finished(text):
                    step = replace(step, where="coret")
            if step.action == "catat" and saved and not _NOTEBOOK.search(text) and (words := set(study.words(step.target))) and len(words & saved) >= 0.6 * len(words):
                continue
            if step.action == "ingat" and "#" not in step.using and not know._NAMED.match(step.target) and _AMENDS.search(text) and (old := self._amended(step.target)) and f"#{old}" not in taken:
                step = replace(step, using=f"#{old}")
            result.append(step)
        return result

    def _own_title(self, name: str, text: str) -> str:
        """Judul tugas yang sudah tercatat. Otak sering ikut menyalin mata kuliahnya, "Presentasi (manpro)", sehingga ralatnya menjadi tugas kedua."""
        words = lambda title: set(re.findall(r"\w+", title.lower()))  # noqa: E731  # "tugas" dan "laporan" di sini justru pembedanya
        tasks, wanted = self.ctx.memory.tasks(), words(name)
        if exact := next((t["title"] for t in tasks if t["course"] and name.strip().lower() == f"{t['title']} ({t['course']})".lower()), None):
            return exact
        near = [t["title"] for t in tasks if (have := words(t["title"]) - words(t["course"] or "")) and wanted - words(t["course"] or "") == have]
        return near[0] if len(near) == 1 and _AMENDS.search(text) else name

    def _task_called(self, name: str) -> str:
        """Tugas yang disebut, lengkap dengan mata kuliahnya, supaya berkasnya dicari di tempat yang benar."""
        wanted = set(study.words(name))
        fit = [t for t in self.ctx.memory.tasks() if wanted and wanted <= set(study.words(f"{t['title']} {t['course'] or ''}"))]
        return f"{fit[0]['title']} ({fit[0]['course']})" if len(fit) == 1 and fit[0]["course"] else ""

    def _topic(self, text: str) -> str:
        """Pesan ini dan beberapa ucapan sebelumnya, untuk menebak "filenya" yang mana."""
        rows = self.ctx.memory.messages(self.talk.chat, 5) if self.talk.chat else []
        return " ".join([text, *(r["text"][:600] for r in rows)])

    def _amended(self, new: str) -> int | None:
        """Nomor ingatan yang isinya sama kecuali satu hal: "di lab 3" dan "di lab 2"."""
        words = lambda text: {w for w, _, _ in tokens(text)}  # noqa: E731
        fresh = words(know.spelled(new))
        if (same := next((f["id"] for f in reversed(self.ctx.memory.facts()) if doubts.same_list(f["text"], new)), None)):
            return same  # "Kelompok Manpro: ..." yang baru menggantikan daftar lamanya
        return next((f["id"] for f in reversed(self.ctx.memory.facts()) if len(fresh ^ words(f["text"])) <= 2 and len(fresh & words(f["text"])) >= 3), None)

    def _offered(self, plan: Plan, text: str) -> dict[str, Any] | None:
        """User baru bercerita mau main sebentar: menyiapkannya ditawarkan lewat satu tombol, tidak langsung dibukakan."""
        if not doubts.only_a_story(plan, text):
            return None
        step, line = steps.clear(plan.steps[0])
        found = steps.settle(step, line, self._scene(), self.ctx.catalog, self.ctx.now(), True)
        if isinstance(found, Question):
            return None
        return self._reply("ngobrol", f"{next((s for s in re.split(r'(?<=[.!?])\s+', _undone(plan.say)) if not re.search(r'siap|buka|jalan', s, re.I)), '')} Mau kusiapkan mode {steps.names(found.items)}?".strip(), options=self._offer([(self._label(found), found)], text))

    def _pinned(self, plan: Plan, text: str, source: str) -> dict[str, Any]:
        """Langkah otak yang tajam: tiap langkah berdiri sendiri. Yang diperiksa hanya bendanya ada atau tidak; izin tetap diurus `_begin`."""
        ready: list[Command] = []
        open_: list[tuple[Guess, Question]] = []
        scene = lambda: replace(self._scene(), found="")  # noqa: E731  # namanya sudah pasti, jadi tidak disaring lagi dengan hasil pemeriksaan
        for given in self._tidied(plan.steps, text):
            step, line = steps.clear(given)
            if step.action == "buka_file" and (likely := work.likely(self.ctx, step.target, self._topic(text))):
                ready.append(Command("buka_file", text=likely, source=source))
                continue
            if step.action == "buka_proyek" and (path := work.told_file(self.ctx, step.target) or work.likely(self.ctx, f"materi {step.target}", text)):
                ready.append(Command("buka_file", text=path, source=source))
                continue
            if step.action == "tandai_selesai" and step.where == "coret":
                ready.append(Command("tandai_selesai", text=step.target, source=source, where="coret"))
                continue
            if step.action in ("jalankan_mode", *routines.OPENS.values()) and (taught := self._taught(step, line)):
                ready += taught
                continue
            found = steps.settle(step, line, scene(), self.ctx.catalog, self.ctx.now(), True)
            if isinstance(found, Command) and found.action == "buka_folder" and not found.items:
                found = desktop.locate(self.ctx, found, line)
            if step.action == "buka_folder" and not _FOLDER.search(text) and (not isinstance(found, Command) or desktop.empty(Path(found.items[0].id))) and (inside := work.only_file(self.ctx, step.target)):
                found = Command("buka_file", text=inside, source=source)  # yang dimaksud filenya, bukan folder kosong yang kebetulan senama
            if isinstance(found, Question) and found.lost and (path := work.file_called(self.ctx, found.lost)):
                found = Command("buka_file", text=path, source=source)
            if isinstance(found, Question) and step.action == "buka_app" and len(found.options) > 1 and len({o.action for o in found.options}) > 1:
                ready += found.options  # "Claude, LMS": satu app dan satu situs, dua-duanya diminta
                continue
            if isinstance(found, Question) and found.lost and (task := self._task_called(found.lost)):
                found = Command("buka_file", text=task, source=source)  # "bukain erd-nya": yang disebut nama tugasnya
            if isinstance(found, Question) and len(found.options) == 1:
                found = found.options[0]  # yang berisiko tetap menunggu persetujuan di `_begin`
            if isinstance(found, Command):
                ready.append(found)
            else:
                open_.append((step, found))
        return self._settled(_merged(ready), open_, text, plan, source)

    def _besides(self, lessons: list[Guess], rest: Plan, text: str, source: str, asks: tuple[tuple[Guess, Question], ...]) -> dict[str, Any]:
        """"Simpan mode nugas isinya X, sekarang buka Y": Y dikerjakan dulu, lalu ajarannya ditunjukkan untuk disetujui."""
        first = self._carry_out(rest, text, source, asks) if rest.steps else None
        if self._turn.sharp:  # langsung tersimpan tanpa persetujuan, jadi tidak perlu menunggu langkah lainnya
            taught = [self._understood(s, text) for s in lessons]
            replies = [*([{**first, "message": _once(first["message"], [t["message"] for t in taught])[0]}] if first else []), *taught]
            if first is None and (rest_said := _ACK.sub("", _undone(rest.say)).strip()) and len(rest_said.split()) > 3:
                replies.append({"message": f"\n\n{rest_said}", "options": []})  # "inget ya ...; oh iya kuisku kapan": pertanyaannya ikut dijawab
            return {**replies[0], "message": " ".join(r["message"] for r in replies if r["message"]), "options": [o for r in replies for o in r["options"]]}
        lesson = lessons[0]
        if first is None:
            return self._understood(lesson, text)
        if first["confirm"]:
            return {**first, "message": f"{first['message']} Soal \"{lesson.target}\", ajari lagi setelah ini, ya."}
        then = self._understood(lesson, text)
        asked = then["message"].replace(" ini?", f" {' dan '.join(filter(None, (', '.join(then['details'][:-1]), then['details'][-1])))}?") if then["confirm"] else then["message"]
        return {**then, "message": f"{first['message']} {asked}", "details": first["details"], "steps": first["steps"], "plan": first["plan"], "options": [*first["options"], *then["options"]]}

    def _apart(self, step: Guess, text: str, scene: steps.Scene, now: datetime) -> list[Guess]:
        """Satu nama yang tidak dikenal tidak boleh menahan nama lain yang jelas ada."""
        if "," not in step.target or step.action not in ("buka_app", "buka_situs", "main_game"):
            return [step]
        found = steps.settle(step, text, scene, self.ctx.catalog, now, True)
        return [replace(step, target=p.strip()) for p in step.target.split(",") if p.strip()] if isinstance(found, Question) and found.lost else [step]

    def _due_work(self, step: Guess, found: Question, text: str, scene: steps.Scene) -> Command | Question | None:
        """"Temenin nugas" tanpa menyebut yang mana: tawarkan yang tenggatnya paling dekat, bukan tebakan."""
        named = [i for c in found.options for i in c.items if steps._mentioned(i, f"{text} {scene.said}", self.ctx.catalog)]
        soonest = _SOONEST.search(text)
        if not soonest and (named or not found.options and not _VAGUE_WORK.fullmatch(step.target.strip())):
            return None
        now, courses = self.ctx.now(), {e.id: e for e in self.ctx.catalog.matkul}
        near = [t for t in sorted(self.ctx.memory.tasks(), key=lambda t: t["due"]) if t["course"] in courses and datetime.fromisoformat(t["due"]) > now][:3]
        if not near:
            return Question("Mau ngerjain yang mana? Sebut mata kuliah atau proyeknya, nanti bahannya kubukakan.", needs="nama")
        chosen = dict.fromkeys(t["course"] for t in near)
        if soonest:
            return Command("buka_proyek", (Item("matkul", near[0]["course"], courses[near[0]["course"]].label),), source=step.source)
        return Question(f"Yang paling dekat {near[0]['title']}, {work.when(datetime.fromisoformat(near[0]['due']), now)}. Mau kubukakan bahan yang mana?",
                        tuple(Command("buka_proyek", (Item("matkul", c, courses[c].label),), source="klik") for c in chosen))

    def _settled(self, ready: tuple[Command, ...], asks: list[tuple[Guess, Question]], text: str, plan: Plan = Plan(), source: str = "lokal") -> dict[str, Any]:
        if ready:
            say = _undone(plan.say) if self._turn.sharp else _honest(plan.say, not self._turn.looked, tuple(c.action for c in ready))[0]
            return self._begin(_Job(ready, text, plan.meaning, say, source, tuple(asks), tuple(_open_row(*a) for a in asks)))
        step, question = asks[0]
        self._miss(asks)
        self._turn.source = source
        if len(asks) == 1 and not question.options and not question.needs and not question.refused and source == "lokal" and (offer := self._offer_lesson(text)):
            return offer
        message, options = self._ask(asks, text)
        return self._reply("ditolak" if all(q.refused for _, q in asks) else "pilih", message, options=options)

    def _ask(self, asks: Iterable[tuple[Guess, Question]], text: str) -> tuple[str, list[dict[str, str]]]:
        """(kalimat tanya, tombol pilihannya). Jawaban yang tinggal melengkapi waktu atau isi disambung ke langkahnya."""
        asks = list(asks)
        options: list[dict[str, str]] = []
        for step, question in asks:
            if question.options and not options:
                options = self._offer([(self._dated(c) if len({o.when for o in question.options}) > 1 else self._label(c), c) for c in question.options[:5]], text, twin=len(asks) == 1 and _twins(question))
            elif question.needs in ("waktu", "isi"):
                again = text if len(asks) == 1 and not steps.tangled(text) else f"{_AGAIN.get(step.action, '')} {step.target}".strip()
                self._unfinished = (again, step.action, question.needs, time.monotonic() + TOKEN_LIFE)
        return " ".join(dict.fromkeys(q.message for _, q in asks)), options

    def _nearest(self, text: str) -> list[tuple[str, Command]]:
        """Tebakan terdekat yang isinya sudah pasti. Yang belum pasti tidak ditawarkan."""
        now, result = self.ctx.now(), []
        if not self.router.ready:
            return []
        chances, _ = self.router.proba(text, self.ctx.catalog)
        for index in chances.argsort()[::-1][:6]:
            if chances[index] < 0.04:
                break
            action = self.router.labels[index]
            guess = Guess(action, *isian(action, text, self.ctx.catalog))
            found = resolve(guess, text, self.ctx.catalog, now)
            if isinstance(found, Command) and found.action in REGISTRY:
                result.append((self._label(found), found))
        return result

    @staticmethod
    def _dated(cmd: Command) -> str:
        return f"{work._DAYS[cmd.when.weekday()]}, {cmd.when.day} {work._MONTHS[cmd.when.month - 1]}" if cmd.when else TITLES[cmd.action]

    @staticmethod
    def _label(cmd: Command) -> str:
        what = ", ".join(i.label for i in cmd.items) or ("" if ACTIONS[cmd.action].target == "tidak" else Path(cmd.text).name if cmd.action == "buka_file" else cmd.text)
        if cmd.items and cmd.items[0].kind == "folder":
            what = f"{what} ({Path(cmd.items[0].id).parent.name})"  # tiga "Laporan Akhir" harus bisa dibedakan
        place = f" di {cmd.using.label}" if cmd.using else ""
        return f"{TITLES[cmd.action]}: {what[:60]}{'…' if len(what) > 60 else ''}{place}" if what else TITLES[cmd.action]

    def _offer(self, options: Iterable[tuple[str, Command | _Job]], text: str, approved: bool = False, wrong: str = "", twin: bool = False) -> list[dict[str, str]]:
        result = []
        with self._lock:
            now = time.monotonic()
            self._pending = {k: v for k, v in self._pending.items() if v.expires > now}
            for label, thing in options:
                token = secrets.token_urlsafe(18)
                job = thing if isinstance(thing, _Job) else _Job((thing,), text, source=thing.source)
                self._pending[token] = _Pending(job, approved, now + TOKEN_LIFE, wrong, twin)
                result.append({"label": label, "token": token})
        return result

    # Menjalankan

    def _file_first(self, command: Command, text: str) -> Command:
        """"Buka logo.ai": file di laptop ini didahulukan daripada alamat situs yang kebetulan sama bentuknya."""
        if command.action == "cari_web" and len(command.text.split()) == 1 and not re.search(r"\b(?:google|internet|web\w*|situs)\b", text, re.I) and (path := work.file_called(self.ctx, command.text)):
            return Command("buka_file", text=path, source=command.source)
        name = command.items[0].label if command.action == "buka_situs" and len(command.items) == 1 else ""
        if Path(name).suffix not in study.SEEN or re.search(r"\b(?:situs|web\w*|https?)\b", text, re.I) or not work.has_file(self.ctx, name):
            return command
        name, app = steps.opened_with(name, text, self.ctx.catalog)
        return Command("buka_file", text=name, using=app, source=command.source)

    def _begin(self, job: _Job) -> dict[str, Any]:
        """Satu persetujuan untuk seluruh rencana bila ada langkah yang menutup atau menyerahkan sesuatu."""
        self._turn.source, self._turn.meaning = job.source, job.meaning
        job = replace(job, commands=tuple(self._file_first(c, job.text) for c in job.commands))
        for command in job.commands:
            if command.action != "jalankan_mode" or self._knows(command):
                continue
            label, mode = command.items[0].label, command
            if not steps.names_mode(job.text, self.ctx.catalog) and (own := routines.words(routines.wanted(job.text) or job.text)) and len(own) <= 4:  # "mau mulai ngedit" bukan "ngoding", walaupun otak mengira begitu
                label, mode = routines.wanted(job.text) or " ".join(sorted(own, key=job.text.lower().find)), None
            if len(job.commands) == 1 and not job.asks and not job.rows:
                return self._ask_habit(label, mode)
            named = tuple(i for c in job.commands if c.action in ("buka_app", "buka_situs", "buka_folder") for i in c.items if i.kind in routines.OPENS)
            if named and not _PREPARE.search(job.text):  # "buka illustrator sama spotify, mau nugas nih": isinya sudah disebut sendiri
                reply, key = self._begin(replace(job, commands=tuple(c for c in job.commands if c is not command))), routines.key(mode) if mode else routines.phrase_key(label)
                return {**reply, "options": [*reply["options"], self._button(f"Ingat untuk \"{label}\"", lambda _, k=key, n=label, i=named: self._learn(k, n, i))]} if reply["status"] == "selesai" else reply
            self._learning = (label, time.monotonic() + TOKEN_LIFE, mode)
            job = replace(job, commands=tuple(c for c in job.commands if c is not command), rows=(*job.rows, _row(self._label(command), "lewat", f"Untuk \"{label}\" aku belum tahu apa yang kamu buka. Sebut saja appnya, nanti kuingat.")))
        if len(job.commands) > 1 and any(c.action == "susun_jadwal" for c in job.commands):
            return self._then_arrange(job)
        if any(c.action == "susun_jadwal" for c in job.commands):  # usul lama tidak boleh bisa dipakai lagi setelah ada yang baru
            with self._lock:
                self._pending = {t: e for t, e in self._pending.items() if not any('"blocks"' in c.text for c in e.job.commands)}
        if _SOMEDAY.search(job.text) and job.commands and all(c.action in {*routines.OPENS.values(), "buka_file"} for c in job.commands):
            return self._reply("ngobrol", "Bisa. Nanti tinggal bilang saja, langsung kubukakan.", options=self._offer([("Buka sekarang saja", replace(job, source="klik"))], job.text))
        if again := self._asked_twice(job):
            return again
        previews: list[Preview] = []
        commands: list[Command] = []
        rows = list(job.rows)
        for command in job.commands:
            if ACTIONS[command.action].permission == "kuning":
                try:
                    preview = REGISTRY[command.action].preview(self.ctx, command)
                except ActionError as error:
                    if len(job.commands) == 1 and not job.asks:
                        if not (self._turn.sharp and _lengthy(job.say)):
                            raise
                        return self._reply("ngobrol", f"{error}\n\n{job.say}", rows=[*rows, _row(self._label(command), "lewat", str(error))])
                    rows.append(_row(self._label(command), "lewat", str(error)))
                    continue
                previews.append(preview)
                command = preview.command
            commands.append(command)
        job = replace(job, commands=tuple(commands), rows=tuple(rows))
        if not commands or not previews and not self._unsure(job):
            return self._run(job)
        if not previews and len(commands) == 1:
            return self._reply("pilih", f"{job.say} Ini berasal dari isi berkas yang kubaca, jadi kutanya dulu. Kujalankan?".strip() if self._turn.doubt else "Maksudmu ini?", options=self._offer([(self._label(commands[0]), job)], job.text, approved=True))
        rest = [c for c in commands if ACTIONS[c.action].permission == "hijau"]
        parts = [job.say, *(p.message for p in previews)]
        if rest and previews:
            parts.append(f"Lalu {', '.join(_spoken(self._label(c)) for c in rest)}.")
        elif rest:
            parts.append("Kutangkap begini. Lanjut?")
        label = previews[0].label if len(commands) == 1 else "Jalankan semuanya"
        plan = next((p.plan for p in previews if p.plan), ())
        shown = [*(_row(self._label(c), "menunggu") for c in commands), *rows] if len(commands) + len(rows) > 1 else []
        return self._reply("konfirmasi", " ".join(p for p in parts if p), tuple(d for p in previews for d in p.details), confirm=self._offer([(label, job)], job.text, approved=True)[0],
                           choices=[c for p in previews for c in p.choices], rows=shown, action=_actions(commands), plan=plan)

    def _start(self, command: Command, text: str) -> dict[str, Any]:
        return self._begin(_Job((command,), text))

    def _then_arrange(self, job: _Job) -> dict[str, Any]:
        """Jadwal disusun paling akhir, supaya tugas yang baru dicatat di pesan yang sama ikut terhitung."""
        said = self._sorted(self._turn.text)[1]  # dibaca sebelum tugasnya tercatat; tenggat tugas baru bukan syarat jadwal
        first = self._begin(replace(job, commands=tuple(c for c in job.commands if c.action != "susun_jadwal"), asks=(), rows=()))
        if first["confirm"]:
            return {**first, "message": f"{first['message']} Setelah itu minta lagi jadwalnya, ya."}
        try:
            then = self._begin(_Job((Command("susun_jadwal", text=said),), job.text, asks=job.asks, rows=job.rows))
        except ActionError as error:
            return {**first, "message": f"{first['message']} {error}"}
        return {**then, "message": f"{first['message']} {then['message']}", "steps": [*first["steps"], *then["steps"]]}

    def _unsure(self, job: _Job) -> bool:
        """Tindakan yang diputuskan AI luar, atau yang baru muncul setelah membaca isi berkas, menunggu satu klik."""
        return (job.source in PROVIDERS or self._turn.doubt) and any(c.action not in _READS for c in job.commands)

    def _run(self, job: _Job) -> dict[str, Any]:
        """Setiap langkah dijalankan lalu diperiksa. Satu yang gagal tidak menghentikan yang lain, dan sebabnya selalu disebut."""
        self._turn.source, self._turn.meaning = job.source, job.meaning
        commands = list(job.commands)
        if job.habits:
            for command in job.commands:
                extra = self.ctx.memory.routine(routines.key(command)) if command.action in routines.ATTACHABLE else None
                if extra and command.action == "jalankan_mode" and not launch.knows_mode(self.ctx, command.items[0].id):
                    commands.remove(command)  # isinya hanya yang diajarkan user
                commands += routines.commands(Item(*s) for s in extra["steps"]) if extra else []
        commands.sort(key=lambda c: c.action == "kunci_layar")
        skipped = list(job.rows)
        rows = [_row(self._label(c), "menunggu") for c in commands]
        done: list[str] = []
        failed: list[str] = []
        unsure = False
        details: list[str] = []
        plan: tuple[dict[str, Any], ...] = ()
        options: list[tuple[str, Command | _Job]] = []
        again: list[Command] = []
        refused = False
        opened: list[Item] = []
        closed: set[str] = set()
        shown = _announcer(self._turn.emit, skipped, rows)
        for command, row in zip(commands, rows):
            if self._halt.is_set():
                row.update(state="lewat", note="Kamu menghentikannya.")
                continue
            row["state"] = "jalan"
            shown()
            action = REGISTRY[command.action]
            try:
                outcome = action.run(self.ctx, command)
                checked = action.verify(self.ctx, command, outcome)
            except ActionError as error:
                row.update(state="gagal", note=str(error))
                refused = len(rows) == 1 and not skipped
                options += error.options
                failed.append(str(error) if len(rows) == 1 else f"{self._label(command)}: {error}")
                shown()
                continue
            details += (checked or outcome).details
            plan = (checked or outcome).plan or plan
            if checked is None:
                row.update(state="gagal", note=outcome.failed or "Sudah kucoba, tapi belum berhasil.")
                failed.append(row["note"] if len(rows) == 1 else f"{self._label(command)}: {row['note']}")
                again.append(command)
            else:
                asks_back = checked.proof is None and bool(checked.options) and checked.message.rstrip().endswith("?")  # belum ada yang terjadi
                row.update(state="gagal" if checked.partial else "tanya" if asks_back else "selesai", note=checked.message if checked.partial else "")
                (failed if checked.partial else done).append(checked.message)
                unsure = unsure or asks_back
                options += [(f"{label}: {c.text[:40]}", c) if label == "Jangan diingat" and sum(o.action == "ingat" for o in commands) > 1 else (label, c) for label, c in checked.options]
                opened += _opened(command, outcome.proof)
                self._noted = (outcome.proof[0], time.monotonic()) if command.action == "tambah_tugas" else self._noted
                closed |= {i.id for i in command.items} if command.action == "tutup_app" else set()
            shown()
        self.talk.remember(opened, closed)
        self._did = [*self._did[-20:], *((time.monotonic(), i) for c, r in zip(commands, rows) if r["state"] == "selesai" and c.action in routines.OPENS.values() for i in c.items if i.kind in routines.OPENS)]
        if [c.action for c in commands] == ["cek_app"] and done and self.talk.just_said(launch.open_now(self.ctx) or done[0]):
            done[0] = f"{done[0]} Itu kubaca langsung dari Windows, dan hasilnya tetap sama."
        halted = self._halt.is_set()
        if again and ACTIONS[again[0].action].permission == "hijau":
            options.append(("Coba lagi", _Job(tuple(again), job.text, job.meaning, source="klik", habits=False)))
        skipped_notes = [r["note"] for r in skipped if r["note"] and r["state"] == "lewat"]
        question, choices = self._ask(job.asks, job.text) if job.asks else ("", [])
        say = job.say if done and not failed and not skipped_notes and not (unsure and not re.search(r"\d", job.say)) or _excused(job.say) or _lengthy(job.say) else ""  # "siap, sudah" di samping kegagalan hanya membingungkan
        done = list(dict.fromkeys(done))
        open_end = [d for d in done if len(done) + len(failed) > 1 and d.rstrip().endswith("?")]  # pertanyaan paling akhir, supaya jelas ditunggu
        done = [d for d in done if d not in open_end]
        if self._turn.sharp:
            say, done = _once(say, done)
        after = f"\n\n{say}" if "\n" in say else say
        if self._turn.sharp and say and not _lengthy(say):  # laporan dulu, baru komentarnya
            say = ""
        else:
            after = ""
        parts = [f"{say}\n\n" if "\n" in say or self._turn.sharp and say else say, *skipped_notes, *done, *failed, after, *open_end, "Sisanya kuhentikan." if halted else "", question]
        asks = bool(question) or len(rows) == 1 and options and done and done[0].endswith("?")
        status = "ditolak" if refused else "gagal" if failed else "pilih" if asks else "selesai"
        return self._reply(status, " ".join(p for p in parts if p), tuple(details), options=choices or [*self._offer(options[:3], job.text), *self._found(opened)],
                           rows=[*rows, *skipped], action=_actions(commands), plan=plan)

    def _run_items(self, commands: tuple[Command, ...]) -> dict[str, Any]:
        return self._run(_Job(commands, self._turn.text, "Rutinitas yang pernah kamu ajarkan.", source="klik", habits=False))

    def _reply(self, status: str, message: str, details: tuple[str, ...] = (), *, options: list[dict[str, str]] | None = None, confirm: dict[str, str] | None = None,
               choices: Iterable[Choice] = (), rows: list[dict[str, str]] | None = None, action: str = "", plan: Iterable[dict[str, Any]] = ()) -> dict[str, Any]:
        turn = self._turn
        ms = int(1000 * (time.perf_counter() - turn.started)) if turn.started else 0
        reply_id = self.ctx.memory.log(turn.text, action, status, turn.source, ms) if turn.text else 0
        if turn.text and action:
            self._past[reply_id], self._last = _Past(turn.text, action), reply_id
            for old in sorted(self._past)[:-20]:
                del self._past[old]
        return {"id": reply_id, "status": status, "message": message, "details": list(details), "options": options or [], "confirm": confirm,
                "choices": [{"id": c.id, "label": c.label, "note": c.note, "checked": c.checked} for c in choices], "steps": [dict(r) for r in rows or []], "plan": list(plan),
                "how": {"meaning": turn.meaning, "source": turn.source, "ms": ms} if turn.text else {}, "source": turn.source, "ms": ms, "notice": turn.notice,
                "can_correct": bool(turn.text and action and turn.source != "klik")}


def _key(step: Guess) -> tuple[str, str]:
    return step.action, step.target.strip().lower()


def _row(label: str, state: str, note: str = "") -> dict[str, str]:
    return {"label": label, "state": state, "note": note}


def _spoken(label: str) -> str:
    """"Buka app: Notepad" menjadi "buka Notepad", supaya enak dibaca di tengah kalimat."""
    return re.sub(r"^(\w+) app: ", r"\1 ", label[:1].lower() + label[1:]).replace(": ", " ", 1)


def _open_row(step: Guess, question: Question) -> dict[str, str]:
    """Bagian permintaan yang belum bisa jalan tetap terlihat di daftar, beserta sebabnya."""
    answerable = question.options or question.needs
    return _row(f"{TITLES[step.action]}: {step.target[:60]}" if step.target else TITLES[step.action], "tanya" if answerable else "gagal", question.message)


def _announcer(emit: Emit, skipped: list[dict[str, str]], rows: list[dict[str, str]]) -> Callable[[], None]:
    return lambda: emit({"type": "langkah", "steps": [dict(r) for r in (*rows, *skipped)]})


def _actions(commands: Iterable[Command]) -> str:
    return "+".join(dict.fromkeys(c.action for c in commands))


def _twins(question: Question) -> bool:
    """Pilihannya beberapa benda bernama mirip, jadi jawabannya layak diingat."""
    return len(question.options) > 1 and all(len(c.items) == 1 and c.items[0].kind != "mode" for c in question.options)


def _merged(commands: list[Command]) -> tuple[Command, ...]:
    """Langkah sejenis yang berurutan menjadi satu, supaya ditutup atau dibuka bersamaan."""
    result: list[Command] = []
    for command in commands:
        if result and command.action == result[-1].action and command.action in ("buka_app", "tutup_app", "kecilkan"):
            result[-1] = replace(result[-1], items=tuple(dict.fromkeys((*result[-1].items, *command.items))))
        elif command not in result and not (command.action in ("cek_laptop", "cek_app", "status_git") and any(c.action == command.action for c in result)):
            result.append(command)
    return tuple(result)


def _opened(command: Command, proof: Any) -> list[Item]:
    """Yang barusan dibuka, supaya "tutup yang tadi" atau "tutup pdf-nya" punya arti."""
    if command.action == "buka_app":
        return list(command.items)
    if command.action == "main_game":
        return [Item("jendela", i.label, i.label) for i in command.items]
    if command.action == "buka_file" and proof:
        return [Item("jendela", Path(proof[0]).stem, f"file {proof[0]}")]
    if command.action == "buka_folder" and proof and proof[1] is None:
        return [Item("jendela", proof[0], f"folder {proof[0]}")]
    if command.action == "jalankan_mode" and proof and proof[0] == "apps":
        return [Item("app", a.id, a.name) for a in proof[1]]
    return []


_ITEM = re.compile(r"\s*(?:\d{1,2}[.)]|[-*•])\s")


_DID = re.compile(rf"(?<!yang )(?<!yg )\b(?:sudah|udah|telah)\s+ku(?:tutup|buka)\w*|(?<!yang )(?<!yg )\b{_SELF}\s+(?:juga\s+)?(?:sudah|udah|telah|barusan)\s+(?:juga\s+)?(?:me|nge?)?(?:n?tutup|m?buka)\w*", re.I)
"""Mengaku sudah membuka atau menutup. Kata lunak di belakangnya ("supaya kamu bisa fokus") tidak mengubahnya."""


def _undone(say: str) -> str:
    """Ucapan otak yang tajam tanpa kalimat yang mengaku atau berjanji bertindak. Menyebut keadaan ("sudah terpasang") dan tawaran tetap boleh."""
    return "\n".join(line if _ITEM.match(line) and not re.search(r"\b(?:sudah|udah|telah)\b", line, re.I) else " ".join(s for s in re.split(r"(?<=[.!?])\s+", line) if not _DID.search(s) and (not _DEED.search(_RECALLS.sub(" ", s)) or _SOFT.search(_RECALLS.sub(" ", s)))) for line in say.strip().split("\n")).strip()


_ACK = re.compile(r"[^.!?\n]*\bku(?:ingat|simpan|catat|lupakan)\b[^.!?\n]*[.!?]?[ ]*", re.I)
_BARE_ACKS = frozenset({"Kuingat.", "Oke, ini kulupakan.", "Oke, itu kulupakan."})


def _once(say: str, done: list[str]) -> tuple[str, list[str]]:
    """Satu hal dikonfirmasi satu kali: laporan yang tidak memuat rincian mengalah pada ucapan otak, selain itu sebaliknya."""
    if not _ACK.search(say):
        return say, done
    if any(d in _BARE_ACKS for d in done):
        return say, [d for d in done if d not in _BARE_ACKS]
    if any(re.match(r"Kuingat|Kuperbarui|Dicatat", d) for d in done):
        say = _ACK.sub(lambda m: "" if len(m[0].split()) <= 8 else m[0], say).strip()
    return say, done


def _split(names: str) -> set[str]:
    return {n.strip().lower() for n in names.split(",") if n.strip()}


def _lengthy(say: str) -> bool:
    """Sepanjang ini berarti ada penjelasan atau tulisan yang diminta, bukan sekadar sapaan di samping tindakan."""
    return len(say.split()) > 18


def _excused(say: str) -> bool:
    """Ada alasannya, pertanyaan balik, atau penjelasan sungguhan; bukan sekadar "oke, dibuka"."""
    return bool(_CANNOT.search(say) or _WHICH.search(say) or len(say.split()) > 12 and not _DONE.search(say) and not re.search(rf"\b(?:di|ter|ku){_VERBS}", say, re.I))


def _promises(say: str, short: bool | None = None) -> bool:
    """`short`: jawabannya pendek, jadi "Chrome ditutup." adalah pengakuan, bukan penjelasan pengetahuan."""
    short = len(say.split()) <= 12 if short is None else short
    return any((_HANDS_ON.search(s) or re.search(rf"^\W*{_VERBS}\w*\b.*\bsekarang\W*$", s, re.I)) and not _IF_ASKED.search(s)
               or _CHANGED.search(s) and (_ENTRY.search(s) or _OKAY.match(s))
               or _PASSIVE.search(s) and (short or _OKAY.match(s)) and not _SOFT.search(s) for s in re.split(r"(?<=[.!?])\s+", say))


def _honest(say: str, working: bool, doing: tuple[str, ...] = ()) -> tuple[str, bool]:
    """(ucapan otak yang boleh tampil, ada yang dibuang). Hasil hanya boleh diklaim oleh pemeriksaan, bukan oleh otak."""
    sentences = re.split(r"(?<=[.!?])\s+", say.strip())  # "21.00" dan "catatan.md" tetap utuh
    if working and _lengthy(say):  # yang dibuang hanya klaim dan janji
        working = False
    if working:
        denied = "|".join(re.escape(TITLES[a].split()[0].lower()) for a in doing) or "$^"
        limits = [s for s in sentences if _UNABLE.search(s) and not _DONE.search(s) and not re.search(rf"\bbisa\s+(?:mem|me|ku|di)?(?:{denied})", s, re.I)][:1]
        if limits:  # bagian yang memang tidak bisa dikerjakan tetap harus disebut
            return limits[0][:200], len(sentences) > 1
        kept = [s for s in sentences if len(s.split()) <= 9 and not _FACT.search(s) and not _DONE.search(s) and not _OWN_DEED.search(s) and (_CHEER.search(s) or not re.search(rf"\b(?:di|ku|ter)?{_VERBS}", s, re.I)) and not s.endswith("?")][:2]
        return " ".join(kept)[:160], len(kept) < len(sentences)
    short = len(say.split()) <= 12
    kept = [s for s in sentences if (bare := _RECALLS.sub(" ", s)) is not None and not _WROTE.search(bare) and not _promises(bare, short) and (not _PROMISE.search(bare) or _SOFT.search(bare))]
    return (say.strip(), False) if len(kept) == len(sentences) else (" ".join(s.strip() for s in kept), True)
