"""Basa-basi yang tidak butuh otak: sapaan, terima kasih, bantuan, dan memanggil namanya."""

from __future__ import annotations

import re
from datetime import datetime

_HI = r"hai+|halo+|hallo|hello|hei|hey|hi|oi|yo|eh|oke?|(?:selamat )?(?:pagi|siang|sore|malam)"
_NAME = re.compile(rf"^(?:(?:{_HI})[\s,]+)?(?:levian|lev)\b[\s,:!.?]*", re.I)
_NAME_LAST = re.compile(r"(,?)\s*\blevian[\s!.?]*$", re.I)
_HELLO = re.compile(rf"(?:{_HI})(?:\s+(?:juga|semua|bro))*[\s!.?]*", re.I)
_ACK = re.compile(r"(?:oke?|okay|sip+|mantap+|nice|good|bagus|keren|siap)(?:\s+(?:deh|lah|banget|bgt|bro|jiwa|juga))*[\s!.]*", re.I)
_HELP = re.compile(r"(?:(?:kamu|lu|lo|elu|levian)\s+)?(?:tuh\s+|itu\s+)?(?:bisa|bs)\s+(?:ngapain|apa)(?:\s+(?:aja|saja|sih|emang))*[\s!.?]*|help|bantuan|cara (?:pakai|pake)(?:nya)?(?:\s+gimana)?[\s!.?]*|(?:gimana )cara (?:pakai|pake)(?:nya)?[\s!.?]*", re.I)
_CLOSE_CARD = re.compile(r"(?:tolong\s+)?(?:tutup|matiin|hilangkan|ilangin)\s+(?:kartu|pengingat|notif(?:ikasi)?)(?:nya)?(?:\s+(?:itu|dong|ya))*[\s!.]*", re.I)
_THANKS = re.compile(r"(?:(?:oke?|sip|wah|mantap)[\s,]+)?(?:makasih|makasi|terima ?kasih|thanks|thank you|thx|tq|suwun|nuhun)(?:\s+(?:ya+|yak|banyak|banget|bgt|bro))*[\s!.?]*", re.I)
_PARTING = re.compile(r"\b(?:makasih|makasi|terima ?kasih|thanks|thank you|thx|tq|suwun|nuhun|sip+|mantap)\b.*\b(?:mau|lanjut|balik|cabut|pamit|off)\b(?:(?!\b(?:buka|tutup|tolong|bisa)).)*\b(?:dulu|dlu)\b(?:\s+(?:ya+|yak|deh|nih|lev|levian))*(?:[\s,.]*(?:jangan|jgn)\s+(?:di)?ganggu\b[^?]*)?\W*$", re.I | re.S)
_GRATEFUL = re.compile(r"^\W*(?:(?:oke?|sip|wah|mantap|baik(?:lah)?|nah)[\s,]+)*(?:makasih|makasi|terima ?kasih|thanks|thank you|thx|tq|suwun|nuhun)\b(?:[\s,]+(?:ya+|yak|banyak|banget|bgt|bro|sekali|atas|buat|untuk|udah|sudah|telah|di\w*bantu\w*|(?:mem)?bantu\w*|pertolongan\w*|kerja\s?sama\w*|levian|lev|anda|kamu|semua\w*|jawaban\w*|informasi\w*|info(?:nya)?|segala\w*|saudara\w*|bapak|pak|ibu|bu|kak|mas|mbak|asisten\w*|hari ini|kembali|lagi))*\W*(?:semoga\b[^?]*)?$", re.I)
_FOR_WHAT = re.compile(r"^\W*(?:(?:oke?|sip|wah|mantap|baik(?:lah)?|nah)[\s,]+)*(?:makasih|terima ?kasih|thanks|thank you)\b(?:\s+(?:ya+|banyak|banget|sekali))*\s+(?:atas|buat|untuk)\s+([^,?!\n]{3,80})[\s.!]*$", re.I)
_SMA = re.compile(r"(\w+\s+)sma(?=\s+[a-z]{2,})")
_SCHOOL = frozenset("anak siswa siswi guru murid kelas jaman zaman masa materi soal sekolah di ke dari lulusan alumni teman temen reuni".split())
_THANKS_FIRST = re.compile(r"^\W*(?:(?:oke?|sip|wah|mantap|baik(?:lah)?|nah|alhamdulillah)[\s,]+)*(?:makasih|terima ?kasih|thanks|thank you)\b[^,.!?\n]{0,60}[,.!]+\s*(?:(?:sekarang|nah|oh ya|oiya|terus|lalu)[\s,]+(?=(?:tolong|mohon|coba|bisa|boleh)\b))?"
                           r"(?=.*\b(?:tolong|mohon|minta|coba|bisakah)\b|(?:(?:sekarang|lalu|terus|sekalian)\s+)?(?:buka|tutup|cari|catat|ing[ae]t|jadwal|cek|lihat|liat|tampil|putar|bikin|susun|hapus|coret|atur|kunci)(?:in|kan)?\s+\S)", re.I | re.S)
_BIDS = re.compile(r"[.;]\s+\w|\b(?:tolong|mohon|bisa|sekarang|lalu|terus|buka|tutup|cari|catat|ing[ae]t|jadwalkan|cek|tampil|hapus|coret|putar)(?:in|kan)?\b", re.I)
_ABLE = re.compile(r"\b(?:bisa|bs)\s+(?:bantu(?:in|an)?|ngapain|ngelakuin|lakuin|apa(?:an)?)(?:\s+(?:gue|gw|gua|aku|saya|apa|apaan|ngapain))*\s+(?:aja|saja)\b", re.I)
_FORMAL = [(re.compile(rf"\b{a}(?=(?:kan)?\b)", re.I), b) for a, b in {
    "membuka": "buka", "melihat": "lihat", "menutup": "tutup", "mencari": "cari", "mengingat": "ingat", "mencatat": "catat", "menjadwal": "jadwal", "menjalan": "jalan", "menyala": "nyala", "memutar": "putar", "memati": "mati",
    "mengecek": "cek", "mengunci": "kunci", "menampil": "tampil", "memain": "main", "menambah": "tambah", "menyusun": "susun", "mengatur": "atur", "menghapus": "hapus", "menyimpan": "simpan",
    "mengecil": "kecil", "merapi": "rapi", "memasang": "pasang", "membatal": "batal"}.items()]
_COURTEOUS = re.compile(r"\b(?:(?:mohon|minta|butuh|perlu)\s+)?(?:bantuan(?:nya|mu)?|tolong|bantu(?:in)?)\s+(?:(?:saya|aku|gue|gw|levian|kamu|anda)\s+)*(?:untuk|buat|agar|supaya)\s+(?=(?:di)?(?:buka|tutup|cari|catat|ingat|inget|jadwal|cek|lihat|liat|tampil|putar|bikin|susun|hapus|atur|kunci)\w*)", re.I)
_ASKING = re.compile(r"\b(?:tolong|mohon|bantu\w*|bisa(?:kah)?|dapat(?:kah)?|boleh(?:kah)?|minta|ingin|mau|untuk|silakan|coba|perlu)\b(?:(?!\bcara|[.!?\n]).){0,60}$", re.I)


_SHORT = {short: full for row in (
    "bka buka", "bkain bukain", "bkin bikin", "bkn bukan", "blg bilang", "blng bilang", "blm belum", "blom belum", "bsk besok", "bs bisa", "bsa bisa", "bgt banget", "bngt banget", "cb coba", "cba coba", "cri cari", "criin cariin",
    "dgn dengan", "dlu dulu", "dl deadline", "gmn gimana", "gmna gimana", "hrs harus", "ingtin ingetin", "ingtkan ingatkan", "jd jadi", "jdi jadi", "jdwl jadwal", "jdwlin jadwalin", "jdwalin jadwalin", "jgn jangan", "jgan jangan",
    "klo kalau", "klw kalau", "klu kalau", "kmrn kemarin", "knp kenapa", "knpa kenapa", "krjain kerjain", "ngrjain ngerjain", "krn karena", "krna karena", "lgsg langsung", "lgsng langsung", "lngsng langsung", "mlm malam", "mggu minggu",
    "mnta minta", "msh masih", "mksd maksud", "nti nanti", "ntr nanti", "pke pake", "sblm sebelum", "stlh setelah", "sdh sudah", "udh udah", "skrg sekarang", "skrng sekarang", "skg sekarang", "sklian sekalian", "skalian sekalian",
    "sm sama", "smua semua", "smw semua", "sy saya", "tdk tidak", "mksh makasih", "mksih makasih", "makasi makasih", "mkasih makasih", "tlp telepon", "telp telepon", "tlpn telepon", "tlpon telepon", "td tadi", "tdi tadi", "tgs tugas", "tlg tolong", "tlong tolong", "tp tapi", "tpi tapi", "trs terus", "trus terus", "ttup tutup", "utk untuk", "yg yang", "yng yang",
) for short, full in (row.split(),)}
_SHORT |= {"jm": "jam", "ampe": "sampai", "ampek": "sampai", "smpe": "sampai", "smpai": "sampai", "sampek": "sampai", "pgi": "pagi", "bknny": "bukannya", "bknnya": "bukannya", "jdwlnya": "jadwalnya", "jdwlny": "jadwalnya", "byk": "banyak", "bnyk": "banyak", "bkak": "buka", "dblg": "dibilang", "wengi": "malam", "bengi": "malam", "sesuk": "besok", "mengko": "nanti"}
_SPELL = re.compile(rf"[\"'“‘][^\"'“”‘’]*[\"'”’]|(?<![\w.@/\\-])(?:{'|'.join(sorted(_SHORT, key=len, reverse=True))})(?![\w@/\\-]|\.\w)", re.I)


_ONES = "satu dua tiga empat lima enam tujuh delapan sembilan".split()
_SAID = {w: n for n, w in enumerate(_ONES, 1)} | {"sepuluh": 10, "sebelas": 11} | {f"{w} belas": n for n, w in enumerate(_ONES[1:], 12)} | {"dua puluh": 20, "tiga puluh": 30, "tiga puluh satu": 31} | {f"dua puluh {w}": n for n, w in enumerate(_ONES, 21)}
_SAID_CLOCK = re.compile(rf"\b((?:(?<!\d )(?<!{' )(?<!'.join((*_ONES, 'beberapa'))} )jam|pukul|pkl|tanggal|tgl)\s+(?:setengah\s+)?)({'|'.join(sorted(_SAID, key=len, reverse=True))})\b(?!-)", re.I)
_NYA = re.compile(r"\b(jadwal|tugas|file|jam|hari|waktu|tenggat|nama|lagu|folder|aplikasi|laptop|isi|kata|maksud|harus|bukan)ny\b", re.I)
_NUMBERED = re.compile(rf"\b((?:bab|modul|kelas|semester|pertemuan|minggu ke|bagian|versi|lampiran)\s+)({'|'.join(sorted(_SAID, key=len, reverse=True))})\b(?!-|\s+(?:orang|kali|hari|jam|menit|file|folder))", re.I)
_TASK = re.compile(r"\btasks?\b(?!\s*(?:manager|bar|scheduler|view))", re.I)
_STUCK = re.compile(r"^(\W*levian)(?=(?:tolong|mohon|coba|buka|tutup|cari|catat|ingat|inget|jadwal|cek|lihat|liat|tampil|putar|puter|bikin|buat|susun|bantu)[a-z]*\b)", re.I)
_COMMON = ("tolong bantu bantuin besok sekarang kemarin nanti malam siang sore senin selasa rabu kamis jumat sabtu minggu hari tanggal setengah sebelum setelah sampai mulai selesai belum sudah jadwal jadwalin jadwalkan tugas kumpul dikumpul "
           "catat catatin catatkan ingetin ingatkan kerjain ngerjain tutup tutupin bukain bukakan cariin carikan lihat tampilin tampilkan matiin nyalain hapus ganti pindah pindahin geser libur istirahat semua yang dengan kalau karena terus langsung "
           "lebar jangan bukan maksud sama minta malah tanya nanya berubah gimana kenapa sekalian dulu lagi banget aplikasi dalam").split()


_HALF_PAST = re.compile(r"(?<!jam )(?<!pukul )(?<!pkl )\bsetengah\s+(?=(?:[1-9]|1[0-2])\b(?![.,:]\d)(?!\s*(?:soal|halaman|lembar|porsi|buah|orang|kali|persen|%|kg|kilo|gram|liter|meter|km|juta|ribu|bab|slide|paket|biji|botol|gelas|sendok)))", re.I)


def _bones(word: str) -> str:
    """Pola singkatan sebuah kata: huruf hidupnya boleh hilang, "ng" boleh tinggal "g", huruf kembar boleh satu."""
    return re.sub(r"[aiueo]", lambda m: f"{m[0]}?", re.sub(r"([a-z])\1", r"\1\1?", re.sub(r"ng", "n?g", word)))


_BONES = [(w, re.compile(_bones(w)), set(zip(w, w[1:], strict=False))) for w in _COMMON]
_TOKEN = re.compile(r"[\"'“‘][^\"'“”‘’]*[\"'”’]|(?<![\w.@/\\-])[a-z]{3,}(?![\w@/\\-]|\.\w)")


def _longhand(token: str) -> str:
    """"tlng" itu tolong, "stgh" itu setengah. Hanya bila huruf hidup di antara dua huruf mati benar-benar hilang dan cuma satu kata yang cocok."""
    token = token if token == "www" else re.sub(r"([a-z])\1{2,}", r"\1", token)  # "yaaa", "dooong"
    pairs = {(a, b) for a, b in zip(token, token[1:], strict=False) if a not in "aiueo" and b not in "aiueo"}
    fits = {w for w, bones, own in _BONES if token not in _COMMON and token[0] == w[0] and pairs - own and bones.fullmatch(token)}
    return fits.pop() if len(fits) == 1 else token


_FROM = re.compile(r"\bdr(?=\s+(?:jam|jm|pukul|pkl|pagi|siang|sore|malam|malem|mlm|tadi|kemarin|besok|\d))", re.I)


def spelled(text: str) -> str:
    """Singkatan chat ditulis lengkap di pintu masuk, supaya semua aturan sesudahnya membaca hal yang sama. Nama file, alamat, dan yang dikutip tidak disentuh."""
    text = re.sub(r"(?<![\w.'/-])(?<!\d )(?<!drive )(?<!disk )g(?=\s+[a-z])", "gak", text)  # "g kebuka" itu "gak kebuka"; "drive g" dan "500 g" bukan
    text = _TASK.sub("tugas", _STUCK.sub(r"\1 ", _NYA.sub(r"\1nya", text)))
    text = _SAID_CLOCK.sub(lambda m: f"{m[1]}{_SAID[' '.join(m[2].lower().split())]}", _FROM.sub("dari", text))  # "pukul delapan"
    text = re.sub(r"\b([a-z]{4,})keun\b", r"\1kan", text)  # "tuliskeun" itu tuliskan
    text = _SMA.sub(lambda m: m[0] if m[1].strip().lower() in _SCHOOL else f"{m[1]}sama", text)  # "excel sma spotify", bukan "anak sma"
    text = _NUMBERED.sub(lambda m: f"{m[1]}{_SAID[' '.join(m[2].lower().split())]}", text)  # "bab dua" ditulis Bab2 di nama foldernya
    text = _SPELL.sub(lambda m: _SHORT.get(m[0].lower(), m[0]) if not (m[0].isupper() and len(m[0]) > 1 and not text.isupper()) else m[0], text)
    return _HALF_PAST.sub("jam setengah ", _TOKEN.sub(lambda m: _longhand(m[0]), text))  # "setengah 5" tanpa kata jam tetap jam


def plainly(text: str) -> str:
    """"Apakah Anda bisa membukakan Excel" menjadi "... bukakan Excel". Bentuk baku hanya diubah bila ia permintaan, bukan cerita."""
    for formal, plain in _FORMAL:
        text = formal.sub(lambda m: plain if _ASKING.search(text[:m.start()]) else m[0], text)  # noqa: B023
    return _COURTEOUS.sub("tolong ", text)  # "mohon bantuannya untuk buka ...": permintaannya sendiri, bukan alasan


def parting(text: str) -> bool:
    """"Makasih lev, mau lanjut ngerjain laporan dulu ya": pamit, bukan minta dibukakan."""
    return bool(_PARTING.search(text))


def grateful(text: str) -> bool:
    """Hanya berterima kasih, sepanjang apa pun: "terima kasih banyak atas bantuan Levian, semoga harinya menyenangkan"."""
    for_what = _FOR_WHAT.match(text)
    return bool(_GRATEFUL.match(text) or for_what and not _BIDS.search(for_what[1]))


def past_thanks(text: str) -> str:
    """"Terima kasih banyak, sekarang tolong jadwalkan kelas": yang dikerjakan hanya sesudah terima kasihnya."""
    return _THANKS_FIRST.sub("", text)


def asks_abilities(text: str) -> bool:
    return bool(_ABLE.search(text))


ABILITIES = (
    "Beberapa hal sekaligus: \"tutup yang lain, sisain chrome, terus buka folder skripsi di vscode\"",
    "App dan jendela: \"buka spotify sama discord\", \"app apa aja yang jalan?\", \"kecilin semua\"",
    "Main dan mode: \"mau main\", \"mode ngoding\", \"seperti kemarin\"",
    "Tugas: \"laporan dikumpul Jumat jam 23.59\", \"tugasku apa aja?\", \"lanjut tugas manpro\"",
    "Jadwal: \"jadwalin semua tugasku, malam ini aku libur\", \"besok aku ngapain aja?\"",
    "File dan folder: \"cari file laporan\", \"buka ppt kelompok kemarin\", \"rapikan downloads\"",
    "Laptop: \"kok ngelag?\", \"sisa disk berapa\", \"volume 30\", \"kunci layar\"",
    "Tanya-tanya: \"WBS itu apa?\", \"kenapa tadi gagal?\"",
    "Diajari: \"kalau aku mau nonton, buka chrome sama netflix.com\"",
)


def called(text: str) -> tuple[str, str]:
    """(perintah tanpa panggilan nama, jenis basa-basi). "Levian, buka spotify" sama dengan "buka spotify"."""
    rest = _NAME.sub("", text, count=1)
    last = _NAME_LAST.search(rest)
    bare = rest[:last.start()] if last else rest
    for kind, pattern in (("oke", _ACK), ("sapaan", _HELLO), ("bantuan", _HELP), ("tutup kartu", _CLOSE_CARD), ("terima kasih", _THANKS)):
        if pattern.fullmatch(bare):
            return bare, kind
    if not bare:
        return bare, "sapaan"
    return (bare if last and last[1] else rest), ""


def greeting(now: datetime, name: str) -> str:
    part = "Pagi" if 4 <= now.hour < 11 else "Siang" if 11 <= now.hour < 15 else "Sore" if 15 <= now.hour < 18 else "Malam"
    return f"{part}, {name}." if name else f"Selamat {part.lower()}."
