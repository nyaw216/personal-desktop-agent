"""Mencocokkan tebakan mesin dengan benda nyata di katalog. Ragu = bertanya, tidak menebak."""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from levian import planner
from levian.contracts import ACTIONS, MODES, Catalog, Command, Entry, Guess, Item, Question

from . import timeparse

# Dipilih lewat validasi silang di data latih (levian/router/train.py).
THRESHOLD = 0.5

MAKS_TOKEN = 120
_KATA = re.compile(r"\w+(?:'\w+)?", re.UNICODE)
SAMBUNG = {"sama", "sm", "ama", "dan", "and", "&", "+", ",", "plus", "serta", "n"}
PENGISI = set("""aku gw gue saya ku dong donk deh ya yak nih ni sih lah kah aja ajah doang dulu dl bentar sebentar
juga jg sekalian sekali yang yg itu ini tadi tolong tlg pls plis please bro min cuy bgt banget buka bukain open
tutup close app aplikasi nya the mau pengen pgn lagi lg""".split())
# Kata sehari-hari yang sendirian tidak pernah dianggap nama, walaupun ada folder atau app yang namanya mirip.
UMUM = set("""tugas tugasku kuis ujian file file2 berkas dokumen gambar foto riset new baru test tes print lag proyek project
nonton kuliah kelas kampus catatan laptop komputer folder data kerja game main lagi mana apa
kalau kalo klo karena karna krn jika kalian kapan mas mba mbak bang kak pak pintu""".split())
_KERJA = {"buka", "bukain", "open", "tutup", "close", "matiin", "jalanin", "nyalain"}
_LARANG = re.compile(r"\b((?:j+a+n+g+a+n+|jgn|jngn|jgan)(?!\s+(?:lupa|lp|sampai|sampe|ampe|smp|smpe|kasih|biarin|lama|nanya|banyak|ribet|khawatir|berubah|ngaco|ngawur|salah|bawel|cerewet))|(?:ga|gak|g|nggak|ngga|gk|tidak|tdk)\s?(?:usah|perlu)(?!\s+(?:pak[ae]i?\s+)?(?:lama|banyak|nanya|tanya|ribet|repot|basa|mikir|buru|nunggu|khawatir))|(?:ga|gak|gk)\s?jadi|batal(?:in|kan)?)\b", re.I)
# Aksi yang kata "jangan"-nya bisa jadi bagian dari isi.
_ISI_BEBAS = {"catat", "ingatkan", "tambah_tugas", "serahkan_ke_claude"}
# Menghapus tidak pernah termasuk kemampuan Levian, apa pun tebakan mesinnya.
_HAPUS = re.compile(r"\b(hapus(in)?|delete|uninstall|format)\b", re.I)
_HILANG = "Aku tidak menemukan \"{}\" di laptop ini. Cek ejaan namanya, atau mungkin belum terpasang."
_PEMBUAT = {"microsoft", "ms", "google", "adobe", "apple", "windows"}
"""Nama pembuat tidak membedakan app: Microsoft Word bukan Microsoft Excel."""
_PENYAKIT = re.compile(r"\bgame|gaming|ngegame|mabar", re.I)


def tokens(text: str) -> list[tuple[str, int, int]]:
    """(kata huruf kecil, awal, akhir); koma dan & ikut jadi token karena menyambung nama app."""
    pola = r"\w+(?:'\w+)?|[,&+]"
    return [(m[0].lower(), m.start(), m.end()) for m in re.finditer(pola, text)][:MAKS_TOKEN]


def _mirip(kata: str, alias: str) -> float:
    """1.0 persis, <1 salah ketik yang masih wajar, 0 bukan."""
    if kata == alias:
        return 1.0
    n = len(alias)
    if n < 4 or not kata or kata[0] != alias[0] or abs(len(kata) - n) > 2 or kata in PENGISI:
        return 0.0
    r = SequenceMatcher(None, kata, alias).ratio()
    return r * 0.99 if r >= (0.8 if n < 7 else 0.83) else 0.0


def match(text: str, entries: list[tuple[str, Entry]]):
    """Cari alias di dalam kalimat.

    Hasil: daftar (awal, akhir, [(jenis, Entry), ...]) urut posisi. Lebih dari satu calon = ambigu.
    """
    tok = tokens(text)
    calon = []  # (skor, panjang, i, j, jenis, entry)
    for jenis, e in entries:
        for alias in {e.label.lower(), *(a.lower() for a in e.aliases)}:
            kata = _KATA.findall(alias)
            if not kata:
                continue
            rapat = "".join(kata)
            for n in {len(kata), 1}:
                for i in range(len(tok) - n + 1):
                    potong = "".join(t[0] for t in tok[i:i + n])
                    skor = 0.0 if jenis != "mode" and potong in UMUM else _mirip(potong, rapat)
                    if skor:
                        calon.append((skor, len(rapat), i, i + n, jenis, e))
    calon.sort(key=lambda c: (-c[0], -c[1], c[2]))
    pakai: dict[tuple[int, int], tuple[float, list]] = {}
    for skor, _, i, j, jenis, e in calon:
        if (i, j) in pakai:
            terbaik, isi = pakai[i, j]
            if skor >= terbaik - 0.02 and all(x.id != e.id or k != jenis for k, x in isi):
                isi.append((jenis, e))
        elif not any(i < b and a < j for a, b in pakai):
            pakai[i, j] = (skor, [(jenis, e)])

    if not pakai:  # judul setengah: "monster hunter" cocok dengan awal beberapa alias
        for n in (3, 2, 1):
            for i in range(len(tok) - n + 1):
                awal = [t[0] for t in tok[i:i + n]]
                if len("".join(awal)) < 5 or UMUM.issuperset(awal):
                    continue
                kena = {(k, e.id): (k, e) for k, e in entries for a in e.aliases
                        if _KATA.findall(a.lower())[:n] == awal and len(_KATA.findall(a)) > n}
                if len(kena) > 1:
                    return [(tok[i][1], tok[i + n - 1][2], list(kena.values()))]
    return [(tok[i][1], tok[j - 1][2], _tepat(text, tok[i][1], tok[j - 1][2], isi)) for (i, j), (_, isi) in sorted(pakai.items())]


def _tepat(text: str, awal: int, akhir: int, isi: list) -> list:
    """Notepad dan Notepad++ sama setelah tanda bacanya hilang: menangkan yang namanya persis seperti yang ditulis."""
    tertulis = re.match(r"\S*", text[akhir:])[0].rstrip("?!.,") if len(isi) > 1 else ""
    persis = [x for x in isi if x[1].label.lower() == text[awal:akhir].lower() + tertulis]
    return persis if len(isi) > 1 and len(persis) == 1 else isi


_BUKAN_NAMA = set("jelaskan jelasin terangin folder foldernya file filenya berkas berkasnya situs situsnya website web lalu kemudian terus trus lihat liat tampilkan tampilin bantu kasih cek cari catat ingetin ingatkan jadwalkan jadwalin simpan".split())
"""Setelah "dan", kata ini memulai permintaan lain atau menyebut jenis benda, jadi bukan nama yang tidak ditemukan."""


def _asing(text: str, hasil) -> str | None:
    """Nama tak dikenal yang disambung ke nama yang dikenal: "chrome sama photoshop", "buka photoshop dan chrome"."""
    tok = [t[0] for t in tokens(text)]
    kena = {k for k, (_, a, b) in enumerate(tokens(text)) for s, e, _ in hasil if a >= s and b <= e}
    lewati = PENGISI | SAMBUNG | _BUKAN_NAMA
    for k, kata in enumerate(tok):
        if kata not in SAMBUNG:
            continue
        if k - 1 in kena and k + 1 < len(tok) and k + 1 not in kena and tok[k + 1] not in lewati:
            # koma juga memisahkan anak kalimat ("exit zoom, udah kelar"): curigai hanya bila berbentuk daftar
            if kata != "," or k + 2 == len(tok) or tok[k + 2] in SAMBUNG:
                return tok[k + 1]
        # sebelum nama hanya dicurigai bila diapit kata kerja: di posisi lain biasanya keluhan biasa
        if k + 1 in kena and k >= 2 and tok[k - 2] in _KERJA and k - 1 not in kena and tok[k - 1] not in lewati:
            return tok[k - 1]
    return None


def _kalimat(text: str, pool: list[tuple[str, Entry]]) -> str:
    """Kalimat yang menyebut bendanya. Pesan panjang juga berisi cerita dan permintaan lain."""
    return next((s for s in re.split(r"[.!?;\n]+(?=\s|$)", text) if match(s, pool)), text)


def _pool(catalog: Catalog, *jenis: str) -> list[tuple[str, Entry]]:
    return [(j, e) for j in jenis for e in catalog.of(j)]


def _item(jenis: str, e: Entry) -> Item:
    return Item(jenis, e.id, e.label)


HARUS_JADI = re.compile(r"\b(?:harus|mesti|wajib|kudu)\s+(?:(?:udah|sudah|udh|dah)\s+)?(?:kelar|selesai|beres|jadi|rampung|dikumpul\w*|disetor\w*)\b", re.I)
"""Tenggat, bukan laporan selesai: "besok jam 2 harus udah kelar"."""


def resolve(guess: Guess, text: str, catalog: Catalog, now: datetime) -> Command | Question:
    action = guess.action
    if action == "tidak_bisa":
        return Question("Itu belum bisa kulakukan. Aku bisa buka app, game, dan situs, lanjut tugas, catat tenggat, mengingatkan, cari file, dan cek laptop.", refused=True)
    if action not in ACTIONS:
        return _tawarkan(text, catalog, guess.source)
    if action in _BUKA:
        text, guess = _ralat(text, guess, catalog)
    if action in ("tambah_tugas", "status_git") and _SUDAH.search(HARUS_JADI.sub(" ", text)):
        action, guess = "tandai_selesai", replace(guess, action="tandai_selesai", target=guess.target or text)
    if action not in _ISI_BEBAS | {"susun_jadwal"} and _LARANG.search(text) and not (action == "tandai_selesai" and _SUDAH.search(text)):
        return Question("Oke, tidak kujalankan apa-apa.", refused=True)
    if action not in _ISI_BEBAS | {"tandai_selesai", "buka_file", "cari_file"} and _HAPUS.search(text):
        return Question("Menghapus belum bisa kulakukan.", refused=True)
    if action == "tandai_selesai" and _SETOR.search(text) and not re.search(r"\b(?:udah|udh|uda|dah|sudah|sdh|telah|tadi|barusan)\b", text, re.I):
        return Question("Mengumpulkan tugas harus kamu sendiri. Setelah terkumpul, bilang saja \"sudah kukumpul\" dan kutandai selesai.", refused=True)
    lewat, pembuka = through(text, catalog)
    if action not in _BUKA or lewat == text or not match(lewat, _pool(catalog, "situs")):
        pembuka = None
    else:  # "gemini di browser": browsernya cara membuka, bukan app kedua
        text, guess = lewat, replace(guess, target=", ".join(p.strip() for p in through(guess.target, catalog)[0].split(",") if p.strip() and not _BROWSER.fullmatch(p.strip())))
    guess = _luruskan(guess, text, catalog)
    hasil = _isi(guess, guess.action, text, catalog, now)
    if pembuka:
        hasil = replace(hasil, using=pembuka) if isinstance(hasil, Command) and hasil.action == "buka_situs" else hasil
    if isinstance(hasil, Command) and hasil.action in _BUKA | {"tutup_app"}:
        hasil = _pastikan(hasil, text, catalog)
    if guess.source == "lokal" and guess.confidence < THRESHOLD and isinstance(hasil, Command):
        return Question("Aku belum yakin. Maksudmu ini?", (hasil,))
    return hasil


_DOKUMEN = re.compile(r"\b(?:ppt|slide|pdf|file|dokumen|makalah|proposal|modul|materi|docx?|word)(?:nya|ku)?\b", re.I)
_PENUNJUK = re.compile(r"\b(?:kelompok|kemarin|kmrn|kemaren|bab|pertemuan|pert|minggu|tugas|terakhir|barusan)\b", re.I)
_SETOR = re.compile(r"\b(?:submit(?:in|kan)|kumpul(?:in|kan)|upload(?:in|kan)|setor(?:in|kan)|serah(?:in|kan))\b", re.I)
"""Bentuk menyuruh. "sudah kukumpul" dan "dah disubmit" tidak termasuk."""
_BROWSER = re.compile(r"(?:google\s+)?chrome|krom|(?:microsoft\s+)?edge|(?:mozilla\s+)?firefox|mozilla|brave|opera(?:\s+gx)?|vivaldi|browser|web", re.I)
_LEWAT_BROWSER = re.compile(rf"\b(?:di|lewat|pakai|pake|pakek|gunakan|gunain|menggunakan|via|dengan|in|on|using)\s+(?:(?:browser|app|aplikasi)\s+(?={_BROWSER.pattern}))?({_BROWSER.pattern})(?:nya)?(?:\s+(?:aja|saja))?\b", re.I)
_BUKAN_ITU = re.compile(r"\b(?:bukan(?:nya)?|jangan|jgn|kenapa|knp|kok|malah|masih|ga|gak|nggak|tidak)\b[^,.;!?]*$", re.I)
"""Browser yang disebut untuk ditolak: "bukan di chrome", "kenapa buka di chrome"."""


def through(text: str, catalog: Catalog) -> tuple[str, Item | None]:
    """("buka youtube", Edge) dari "buka youtube di edge". Item tanpa id: browser itu tidak ada di laptop ini."""
    semua = list(_LEWAT_BROWSER.finditer(text))
    if not semua:
        return text, None
    kena = next((m for m in reversed(semua) if not _BUKAN_ITU.search(text[:m.start()])), semua[-1])
    nama = kena[1].lower()
    app = next((_item(k, e) for _, _, isi in match(nama, _pool(catalog, "app")) for k, e in isi), None)
    return f"{text[:kena.start()]} {text[kena.end():]}", None if nama in ("browser", "web") else app or Item("app", "", nama.title())


_BUKA = {"buka_app", "main_game", "buka_situs", "buka_proyek"}


def _satu(text: str, catalog: Catalog, *jenis: str) -> tuple[str, Entry] | None:
    """Satu-satunya benda sejenis yang disebut, atau None."""
    isi = {(k, e.id): (k, e) for _, _, sama in match(text, _pool(catalog, *jenis)) for k, e in sama}
    return next(iter(isi.values())) if len(isi) == 1 else None


_AKSI = {"app": "buka_app", "situs": "buka_situs", "game": "main_game", "matkul": "buka_proyek", "proyek": "buka_proyek"}
_SUDAH = re.compile(r"\b(?:udah|udh|uda|dah|sudah|sdh|telah)\s+(?:(?!mau|hampir|harus|waktu|dekat|deket)\w+\s+)?(?:ku|di|ke)?(?:upload|kumpul|submit|setor|kirim|kelar|beres|selesai|ya\b)", re.I)
_SAJA = re.compile(r"\b(?:aja|ajah|aj|saja)\b", re.I)
_MENUTUP = re.compile(r"\b(?:di|ke)?(?:tut+u?p|ttp|close|klos|mati|kill|exit|keluar|quit|stop|udah|sudah|bungkus|bubar|singkir|end|hilang|ilang|cabut|kelar|selesai|berhenti|brenti|off|beres|minggir|usir|diem|diam)", re.I)


_PENDEK = frozenset("dr tp yg dg dgn jg jd sm sy sd tb td kl bs bg lg gw gk gt hp pc tv km kg gb mb pm wk pt cv rt rw nb wa ya dl ny kk".split())
"""Dua huruf yang di chat berarti kata lain, jadi tidak pernah dianggap singkatan nama app."""


def _disebut(text: str, item: Entry) -> bool:
    """Apakah nama itu benar ada di kalimat, walau salah ketik parah ("yutub") atau disingkat ("vsc")."""
    if match(text, [("app", item)]):
        return True
    kata = [t for t, _, _ in tokens(text) if t not in PENGISI | UMUM]
    kata = [t for t in kata if t not in _PEMBUAT] or kata
    calon = kata + [a + b for a, b in zip(kata, kata[1:])]
    for alias in {item.label.lower(), *(a.lower() for a in item.aliases)}:
        bagian = _KATA.findall(alias)
        bagian = [b for b in bagian if b.lower() not in _PEMBUAT] or bagian
        rapat = "".join(bagian)
        for k in calon:
            if len(bagian) > 1 and k == "".join(b[0] for b in bagian):
                return True
            if (len(k) >= 3 or len(k) == 2 and k not in _PENDEK) and k[0] == rapat[0] and not re.search(r"[aiueo\d]", k) and _urut(k, rapat):
                return True  # singkatan huruf mati: "cmd" untuk Command Prompt
            if len(k) >= 3 and k[0] == rapat[0] and (SequenceMatcher(None, k, rapat).ratio() >= (0.65 if len(rapat) > 4 else 0.8) or len(k) * 3 >= len(rapat) and _urut(k, rapat)):
                return True
    return False


def _urut(pendek: str, panjang: str) -> bool:
    sisa = iter(panjang)
    return all(huruf in sisa for huruf in pendek)


def _ralat(text: str, guess: Guess, catalog: Catalog) -> tuple[str, Guess]:
    """"buka spotify, eh ga usah, claude aja": yang setelah ralat yang berlaku."""
    batal = [m for m in _LARANG.finditer(text) if not m[0].lower().startswith("j")]
    sisa = text[batal[-1].end():] if batal else ""
    if _SAJA.search(sisa) and match(sisa, _pool(catalog, *_AKSI)):
        return sisa, replace(guess, target="")
    return text, guess


def _pastikan(cmd: Command, text: str, catalog: Catalog) -> Command | Question:
    """Yang akan dibuka atau ditutup harus disebut di kalimatnya. Tebakan yang tidak disebut menunggu satu klik."""
    if cmd.action == "tutup_app" and not _MENUTUP.search(text):
        return Question("Mau dibuka atau ditutup?", (Command("buka_app", cmd.items, source=cmd.source), cmd))
    if cmd.source == "lokal":
        return cmd
    isi = {(k, e.id): e for k in _AKSI for e in catalog.of(k)}
    asing = [i for i in cmd.items if (i.kind, i.id) in isi and not _disebut(text, isi[i.kind, i.id])]
    if not asing:
        return cmd
    if cmd.action in _BUKA and (benda := _satu(text, catalog, *_AKSI)):
        return Command(_AKSI[benda[0]], (_item(*benda),), source=cmd.source)
    return Question("Maksudmu ini?", (cmd,))


def _tawarkan(text: str, catalog: Catalog, source: str) -> Question:
    """Tidak jelas mau apa, tetapi bendanya disebut: tawarkan membukanya, daripada hanya bertanya balik."""
    benda = {(k, e.id): (k, e) for k in _AKSI for e in catalog.of(k) if source != "lokal" and _disebut(text, e)}
    if 1 <= len(benda) <= 3 and not _LARANG.search(text):
        if len(benda) == 1 and _MENUTUP.search(text) and next(iter(benda))[0] == "app":  # "udahan ah discordnya"
            item = (_item(*next(iter(benda.values()))),)
            return Question("Mau ditutup atau dibuka?", (Command("tutup_app", item, source=source), Command("buka_app", item, source=source)))
        return Question("Aku belum yakin. Maksudmu ini?", tuple(Command(_AKSI[k], (_item(k, e),), source=source) for k, e in benda.values()))
    return Question("Maksudnya yang mana? Coba sebut nama app, game, atau tugasnya.")


def _luruskan(guess: Guess, text: str, catalog: Catalog) -> Guess:
    """Aksi yang jenis bendanya tidak cocok dipindahkan ke aksi untuk benda itu. Hanya antar aksi yang membuka."""
    action, sumber = guess.action, guess.target.strip() or text
    if action == "jalankan_mode" and (benda := _satu(text, catalog, "game", "matkul", "proyek")):
        return replace(guess, action="main_game" if benda[0] == "game" else "buka_proyek", target=benda[1].label)  # "ngoding kasirku" menyebut proyeknya
    if action == "status_git" and re.search(r"\brepo", text, re.I) and (benda := _satu(text, catalog, "situs")):
        return replace(guess, action="buka_situs", target=benda[1].label)
    if action in _BUKA:
        if guess.source != "lokal" and guess.target.strip() and len(text.split()) > 10:
            text = guess.target  # pesan panjang berisi beberapa hal; yang berlaku bagian yang ditunjuk otak
        kuliah = _satu(text, catalog, "matkul")
        if kuliah and _DOKUMEN.search(text) and (action != "buka_proyek" or re.search(r"\bbuka", text, re.I)):
            kata = [t for t, _, _ in tokens(text) if t not in PENGISI | SAMBUNG and t not in {"bukain", "bukakan", "ppt", "slide", "pdf", "file"}]
            return replace(guess, action="buka_file", target=" ".join(kata))
        if action == "buka_app" and _DOKUMEN.search(text) and _PENUNJUK.search(text) and len(match(text, _pool(catalog, "app"))) == 1:
            return replace(guess, action="buka_file", target=" ".join(t for t, _, _ in tokens(text) if t not in PENGISI | SAMBUNG))  # "ppt kelompok 4" itu file, bukan PowerPoint
        lain = ("app", "situs", "game") if action == "buka_proyek" else ("matkul", "proyek")
        punya = ("matkul", "proyek") if action == "buka_proyek" else ("app", "game", "situs")
        if not match(sumber, _pool(catalog, *punya)) and (benda := _satu(sumber, catalog, *lain)):
            return replace(guess, action={"app": "buka_app", "situs": "buka_situs", "game": "main_game"}.get(benda[0], "buka_proyek"), target=benda[1].label)
    return guess


def _isi(guess: Guess, action: str, text: str, catalog: Catalog, now: datetime) -> Command | Question:
    spec = ACTIONS[action]
    kirim = guess.source
    target = guess.target.strip()

    if action == "jalankan_mode":
        pool = _pool(catalog, "mode")
        hasil = match(target, pool) or match(text, pool)
        mode = {e.id: _item(k, e) for _, _, isi in hasil for k, e in isi}
        if len(mode) == 1:
            return Command(action, tuple(mode.values()), source=kirim)
        return Question("Mau mode apa?", tuple(Command(action, (i,), source=kirim) for i in mode.values())) if mode else Question(f"Mau mode apa? Yang ada: {', '.join(MODES)}.", needs="mode")

    if action in ("buka_app", "main_game", "buka_situs", "tutup_app", "buka_proyek"):
        jenis = {"tutup_app": ("app",), "buka_proyek": ("matkul", "proyek")}.get(action, ("app", "game", "situs"))
        pool = _pool(catalog, *jenis)
        sumber = target or text
        if target:
            kena, awal = match(target, pool), 0
            for sela in [*re.finditer(r",|&|\+|\b(?:sama|sm|ama|dan|and)\b", target), None]:
                akhir = sela.start() if sela else len(target)
                bagian, dari = target[awal:akhir], awal
                awal = sela.end() if sela else akhir
                if bagian.strip() and not any(s < akhir and dari < e for s, e, _ in kena):  # "Interaksi Manusia dan Komputer" itu satu nama
                    dekat = [(k, e) for k, e in pool if _disebut(bagian, e)]
                    if 1 <= len(dekat) <= 3:
                        return Question(f"Aku tidak menemukan \"{bagian.strip()[:40]}\". Maksudmu ini?", tuple(Command(action if action == "tutup_app" else _AKSI[k], (_item(k, e),), source=kirim) for k, e in dekat), lost=bagian.strip()[:40])
                    return Question(_HILANG.format(bagian.strip()[:40]), needs="nama", lost=bagian.strip()[:40])
        hasil = match(sumber, pool)
        if not hasil:
            if action == "main_game" and not target and _PENYAKIT.search(text):
                return _isi(guess, "jalankan_mode", text, catalog, now)
            return Question("Yang mana? Aku tidak menemukan namanya di laptop ini.")
        # Otak yang sudah menyebut semua bendanya tidak perlu dicurigai lagi: "yutub sama netflix" -> "YouTube, Netflix".
        if (guess.source == "lokal" or "," not in target) and (x := _asing(dekat := text if guess.source == "lokal" else _kalimat(text, pool), match(dekat, pool))):
            return Question(_HILANG.format(x[:40]), needs="nama", lost=x[:40])

        def jadikan(k: str) -> str:
            if action in ("tutup_app", "buka_proyek"):
                return action
            return {"app": "buka_app", "game": "main_game", "situs": "buka_situs"}[k]

        for _, _, isi in hasil:
            if len(isi) > 1 and len({e.label.lower() for _, e in isi}) > 1:
                return Question("Yang mana?", tuple(Command(jadikan(k), (_item(k, e),), source=kirim) for k, e in isi))
        hasil = [(a, b, sorted(isi, key=lambda x: x[0] != "game")) for a, b, isi in hasil]  # Valorant sebagai app dan sebagai game itu benda yang sama
        items = tuple(dict.fromkeys(_item(*isi[0]) for _, _, isi in hasil))
        aksi = {jadikan(i.kind) for i in items}
        satu_saja = aksi & {"main_game", "buka_proyek"}
        if len(aksi) > 1 or (satu_saja and len(items) > 1):
            return Question("Satu-satu ya, yang mana dulu?", tuple(Command(jadikan(i.kind), (i,), source=kirim) for i in items))
        return Command(aksi.pop(), items, source=kirim)

    if action == "cek_tugas":
        hasil = match(text, _pool(catalog, "matkul"))
        items = tuple(dict.fromkeys(_item(*isi[0]) for _, _, isi in hasil if len(isi) == 1))
        said = f"{guess.time}, {text}"  # otak kadang hanya menyalin waktu pertama
        times = [t for t in (timeparse.parse(said[s:e], now) for s, e, *_ in timeparse.find(said)) if t]
        if re.search(r"\b(?:minggu|pekan)\s+ini\b", said, re.I):
            times.append(now + timedelta(days=6 - now.weekday()))
        last = max(times, default=None)  # "besok atau lusa": sampai yang paling akhir
        if last and re.search(r"\bhari\s+(?:se(?:telah|sudah)|berikut)nya\b", said, re.I):
            last += timedelta(days=1)
        return Command(action, items, when=last, source=kirim)

    if action == "lihat_jadwal":
        return Command(action, when=timeparse.parse(guess.time, now) or timeparse.parse(text, now) if timeparse.find(f"{guess.time} {text}") else None, source=kirim)
    if spec.target == "tidak":
        return Command(action, text=text if action in ("cek_laptop", "susun_jadwal") else "", source=kirim)  # pertanyaannya menentukan angka mana yang disebut dulu

    if action == "serahkan_ke_claude":
        target = target or text.strip()
    ulang = timeparse.every(guess.time, now) or timeparse.every(text, now) if action in ("ingatkan", "tambah_tugas") else None
    if ulang:
        if kena := timeparse.repeats(target):
            target = f"{target[:kena[0]]} {target[kena[1]:]}"
        target = " ".join(re.sub(r"(?i)\b(?:setiap|tiap|saban)\s*$|^\s*(?:setiap|tiap|saban)\b", " ", target).split())
    if not any(k not in PENGISI for k in _KATA.findall(target.lower())):
        return Question("Isinya apa? Tulis saja.", needs="isi")
    if ulang:  # tenggat hanya sekali, jadi yang berulang selalu berupa pengingat
        return Command("ingatkan", text=target, when=ulang[1], source=kirim, every=ulang[0])
    when = None
    if spec.time == "wajib":
        when = _waktu(guess.time, text, now, akhir_hari=action == "tambah_tugas")
        if when is None or when <= now:
            return Question("Kapan? Jawab saja, misalnya \"besok jam 8\".", needs="waktu")
    return Command(action, text=target, when=when, source=kirim, lasts=planner.lasting(f"{guess.time}, {text}") if action == "tambah_tugas" else 0)


def _waktu(time: str, text: str, now: datetime, akhir_hari: bool) -> datetime | None:
    try:
        return datetime.fromisoformat(time.strip()).replace(tzinfo=None)  # otak boleh menjawab ISO
    except ValueError:
        pass
    sumber = time if timeparse.parse(time, now) else text
    hasil = timeparse.parse(sumber, now)
    if hasil and akhir_hari and not timeparse.has_clock(sumber):
        hasil = hasil.replace(hour=23, minute=59)
    return hasil
