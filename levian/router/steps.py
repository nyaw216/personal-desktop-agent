"""Memastikan setiap langkah rencana sebelum dijalankan. Otak boleh salah; di sini batasnya:

- yang disuruh disisakan tidak pernah masuk daftar tutup,
- yang dilarang atau dibatalkan tidak dibuka,
- benda yang tidak disebut di pesan atau obrolan menunggu satu klik.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from levian.contracts import ACTIONS, BRAIN_ONLY, LESSON, Catalog, Command, Guess, Item, Plan, Question
from levian.planner import WORKING, begins, is_event, kind
from levian.routines import OPENS, addresses, packed
from levian.sources import study

from . import timeparse
from .resolve import _BROWSER as _BROWSER_NAME, _HAPUS, _LARANG, HARUS_JADI, PENGISI, SAMBUNG, THRESHOLD, _disebut, match, resolve, through, tokens


@dataclass(frozen=True)
class Scene:
    """Keadaan laptop dan obrolan saat pesan datang. Tidak pernah dikirim ke AI luar."""
    visible: tuple[Item, ...] = ()
    hidden: tuple[Item, ...] = ()
    """Jalan di latar, tanpa jendela."""
    recent: tuple[Item, ...] = ()
    """Yang terakhir dibuka Levian di obrolan ini."""
    said: str = ""
    """Obrolan sebelumnya, dari user dan Levian."""
    playing: str = ""
    found: str = ""
    """Yang baru saja diperiksa di giliran ini."""


FREE = frozenset({"buka_folder", "cek_app", "atur_suara", "cari_web", "kunci_layar", "putar_lagu"})
_THEN = r"\b(?:lalu|trus|terus|trs|abis itu|habis itu|abistu|kemudian|setelah itu|then)\b"
_OPENING = r"(?:di)?(?:buka(?:in|kan|kin)?|open|nyala(?:in|kan)|jalan(?:in|kan)|idup(?:in|kan)|hidup(?:in|kan)|bukak(?:no|ke)?|start|launch|puter|putar)"
_CLOSING = r"(?:di)?(?:tut+u?p(?:in|kan|no)?|close|kill|mati(?:in|kan)|exit|quit|bersih(?:in|kan)|singkir(?:in|kan)|beres(?:in|kan)|udahin|stop)"
_VERB = rf"(?:{_OPENING}|{_CLOSING}|lanjut(?:in|kan)?|cari(?:in|kan)?|cek|ing[ae]t(?:in|kan)|catat|catet|main(?:in|kan)?|kecil(?:in|kan)|minimize|rapi(?:in|kan)|kunci(?:in)?|pasang|bikin(?:in)?)"
_BREAK = re.compile(rf"\s*(?:{_THEN}|\b(?:tapi|tp|but|sekalian)\b|[;.!?](?=\s|$))\s*|\s*,\s*|\s+(?=\b(?:dan|sama|and)\s+(?:(?:tolong|juga|langsung)\s+)*{_VERB}\b)", re.I)
_KEEP = re.compile(r"\b(?:(?:cuma|cuman|cm|hanya|only)\s+(?:butuh|perlu|pak?e|pakai|need)|kecuali|kcuali|selain|slain|sisa(?:in|kan|kanlah)|tersisa|biar(?:in|kan)|tinggal(?:in|kan)|pertahan(?:in|kan)|except|besides|keep|leave|jangan|jgn|jngn|jan|(?:ga|gak|nggak|gk)\s?usah|tetep|tetap)\b", re.I)
_REST = re.compile(r"\b(?:lain(?:nya|nnya)?|laen(?:nya)?|sisa(?:nya)?|rest|others?)\b", re.I)
_WIDE = re.compile(r"\b(?:semua(?:nya)?|smua(?:nya)?|sem?uanya|kabeh|all|everything|lain(?:nya|nnya)?|laen(?:nya)?|sisa(?:nya|in|kan)?|rest|others?|kecuali|selain|except|background|latar(?:\s+belakang)?|(?:gak?|nggak|tidak|ga)\s+(?:ke|di)?pak[ae]i?|yang nyala|bersihin|aja yang)\b", re.I)
_ALL = re.compile(r"\b(?:semua(?:nya)?|smua|all|everything|lain(?:nya)?|sisa(?:nya)?|app|aplikasi|background)\b|^\*?$", re.I)
_POINT = re.compile(r"\b(?:tadi|td|barusan|itu|tsb|tersebut|lagi|juga|jg|those|them|it)\b|\w{3,}nya\b", re.I)
_DONE = re.compile(r"\b(?:udah|udh|sudah|sdh|dah|wis|telah|barusan|selesai|slesai|kelar|beres|rampung|done|finish(?:ed)?|coret|centang|tandai|tamat|lunas)\b|\b(?:ku|di|ter)(?:kumpul|setor|submit|kirim)\w*", re.I)
_CODE = re.compile(r"\b(?:kode|coding|fungsi|script|skrip|program|query|website|aplikasi baru|bug|error|laporan|makalah|ringkas\w*|riset)\b", re.I)
SOUNDS = (("berikutnya", r"\bberikut|\bnext|\bskip|\blewat|\bganti lagu"), ("sebelumnya", r"\bsebelum|\bprev|\bmundur|\bulang"), ("jeda", r"\bjeda|\bpause|\bstop|\bhenti|\bberhenti"),
          ("lanjut", r"\blanjut|\bplay|\bputar|\bresume"), ("bunyikan", r"\bbunyi|\bunmute|\bnyalain suara"), ("senyap", r"\bsenyap|\bmute|\bdiam|\bbisu|\bsilent"),
          ("naik", r"\bnaik|\bgede|\bbesar|\bkeras|\bkenceng|\btambah|\bup\b|\blouder"), ("turun", r"\bturun|\bkecil|\bpelan|\bkurang|\bdown\b|\blower"))
_AMENDED = re.compile(r"\b(?:eh|kekecilan|kegedean|kebesaran|kekencengan|kepelanan|kurang|terlalu|lagi|dikit|sedikit)\b", re.I)
_FILE_NAME = re.compile(rf"((?:[\w-]+\s+){{0,4}}[\w-]+)\.({study.NAMED})\b", re.I)
_REMIND = re.compile(r"\b(?:ing[ae]t\w*|remind\w*|pengingat|alarm|timer|bangun\w*|colek\w*|panggil\w*|catat\w*|catet\w*|note)\b", re.I)
_LISTED = re.compile(r"\b(?:tugas|kuis|tenggat|deadline|dobel|duplikat|daftar)\w*\b", re.I)
_DOCUMENT = re.compile(r"\b(?:pdf|file|dokumen|ppt|slide|game)(?:nya)?\b", re.I)
_FOLDER_WINDOW = re.compile(r"\b(?:(?:sub)?folder|direktori|explorer)", re.I)
_CLOSE_FOLDER = re.compile(rf"\b{_CLOSING}\b(?:(?!\b(?:{_OPENING}|di|ke|dan|{_THEN[2:-2]})\b)[^,.;]){{0,40}}\b(?:(?:sub)?folder|direktori|explorer)", re.I)
_FOLDER = re.compile(r"\b(?:folder|direkt?o?r[iey]*|direketori|directory|dir)(?:nya)?\b", re.I)
_FOLDER_NOISE = PENGISI | SAMBUNG | set("di ke pake pakai pakek dengan lewat dalam dalem isi namanya bernama folder direktori direketori directory folderku in with using aku mau dong tuh".split())


_WHY_ASKED = re.compile(r"\b(?:kenapa|knp|napa|ngapa|kok|gimana|cara)\b", re.I)
_ORDER = re.compile(rf"\b(?!di)(?:{_OPENING}|{_CLOSING}|cari(?:in|kan)|catat(?:in|kan)?|ing[ae]t(?:in|kan)|kecil(?:in|kan)|pasang(?:in|kan)?)\b", re.I)
_TOLD = re.compile(r"\b(?:udah|udh|sudah|sdh|telah|tadi|td|kemar[ie]n|kmrn|pas|waktu|habis|abis|kalau|kalo|klo|makasih|thanks|trims|jangan|jgn|mau|bisa(?:nya)?\s+(?:kamu|lu|lo)?\s*apa)\b", re.I)
_ASKS_HOW = re.compile(r"\b(?:lagi|sedang|udah|sudah|pernah)\s+(?:buka|tutup|cari)\s+(?:apa|file apa|app apa)\b|\b(?:gimana|cara(?:nya)?|pak[ae]i? apa|apa sih|apa itu|kenapa|knp|kok|berapa|brp|kapan)\b", re.I)
_BROWSER = re.compile(r"\b(?:chrome|edge|firefox|brave|opera|browser)\b", re.I)
_SITE_WORD = re.compile(r"\b(?:situs|website|web|halaman|laman)(?:nya)?\b", re.I)
_PURPOSE = re.compile(r"\b(?:biar|supaya|agar|buat|untuk|soalnya|karena|krn|demi|sambil|gara-gara|karna)\b", re.I)
_SAFE_TO_LEAVE = re.compile(r"(?=.*\baman\b)(?=.*\b\w*(?:mati(?:in|kan)|cabut|shutdown|sleep)\b)(?=.*\b(?:laptop|komputer|pc)(?:nya|ku)?\b)", re.I | re.S)
WRITE_OUT = re.compile(r"^\W*(?:(?:tolong|coba|dong|lev|levian)\W+)*(?:tulis|sebut|list|tampil|jabar|bacain?)(?:in|kan)?\s+(?:(?:semua|seluruh|daftar|list|apa aja)\s+)+(?:tugas|agenda|deadline|kerjaan)(?:ku|nya)?\b(?!.*\b(?:di|ke)\s+(?:notepad|word|excel|catatan|file))", re.I)
_ASKS_TASKS = re.compile(r"\b(?:cek|list|daftar|li(?:h)?at|tampil\w*|apa|mana|berapa|sisa)\b", re.I)
_OPEN_A_FILE = re.compile(rf"\b{_OPENING}\s+(?:(?:itu|dong|aja|yang|yg|dulu|satu)\s+)*((?:file|berkas|dokumen|slide|ppt|pptx|powerpoint|pdf|docx?|xlsx?)\b(?!\s+explorer)[^,.;!?]*)", re.I)
_WISH = re.compile(r"\b(?:aku|gue|gw|saya)\s+(?:lagi\s+|udah\s+)?(?:mau|mo|pengen|pgn|ingin|butuh|ngantuk|capek)\b", re.I)
_ANYWAY = re.compile(r"\b(?:ya\s*(?:udah|sudah|wis|wes)|yaudah|yawes)(?:lah|deh)?\b", re.I)
_PAST = re.compile(r"\b(?:udah|udh|sudah|sdh|telah|tadi|td|kemar[ie]n|kmrn|pas|waktu|habis|abis|makasih|kasih|thanks|trims)\b", re.I)
_TAIL = re.compile(r"\b(?:aja|saja|deh|dong|yuk)\b", re.I)
_DENIED = re.compile(r"\bbukan(?:nya)?\b", re.I)
_SHUT = re.compile(r"\b(?:tut+u?p(?:in|kan|no)?|close)\b", re.I)
_SEARCH = re.compile(r"\b(?:cari(?:in|kan)?|nyari|temu(?:in|kan)|find|search)\b", re.I)
_TIDY = re.compile(r"\b(?:rapi|rapih|beres|bersih)(?:in|kan)\b", re.I)
_SHUTTING = re.compile(rf"\b(?:{_CLOSING}|udahan|sudahi|kelar|selesai|beres|keluar|berhenti|hentikan|gang+u\w*|berat|lag|lemot|lelet|tidur|istirahat|pulang)\b", re.I)
_PRESS = re.compile(rf"(?:(?:iya+|ya+|oke?|udah|udh|sudah|langsung|tolong|tlg|cepet(?:an)?|buruan)\s+)*(?:{_CLOSING}|klik|pencet|tekan|jalan(?:in|kan)|lakukan|lakuin)\b", re.I)
_HURRY = PENGISI | SAMBUNG | set("buruan cepetan cepet cepat sekarang semua semuanya aja saja iya ya oke ok udah udh sudah langsung klik pencet tekan tombol tombolnya appnya aplikasinya app apps aplikasi tolong tlg itu yang".split())
_ONE_SOUND = re.compile(r"\b(?:hanya|cuma|cuman|khusus)\b.*\b(?:musik|lagu|app|aplikasi|game|spotify|discord)\w*|\b(?:musik|lagu|app|aplikasi|game|spotify|discord)(?:nya)?\s+(?:aja|saja|doang)\b|\byang\s+lain(?:nya)?\s+(?:jangan|biarin|tetap|tetep)", re.I)
_DICTATED = re.compile(r"(?:.*\b)?(?:tulis|ketik|isi)(?:kan|in|nya)?(?:\s+(?:langsung\s+)?(?:di|ke)\s+(?:dalam\s+)?[\w ]{2,25}?)?\s*:\s*(?:[\"'“‘](?=.+[\"'”’]))?(.{3,}?)(?:[\"'”’]\s*(?:di\s+(?:situ|sana)\b.*)?)?$", re.I | re.S)
_EDITOR = re.compile(r"\b(?:excel|word|notepad\+*|onenote|docs|sheets?|sticky notes|notion|spreadsheet)", re.I)
_NEW_NOTE = re.compile(r"\b(?:buat|bikin)(?:in|kan)?\s+(?:(?:aku|saya|gue|gw|satu|sebuah)\s+)*catatan\b.*?\b(?:(?:ber)?judul(?:nya)?|(?:ber)?isi(?:nya)?|tentang|soal|bahwa)\b\W*(.{3,})", re.I)
_BARE_FILE = PENGISI | SAMBUNG | set("file berkas dokumen slide ppt pptx powerpoint pdf doc docx xls xlsx nya filenya di".split())
_EMPTY = (PENGISI | SAMBUNG | set("oke ok eh yaudah yaudahlah ah wes udah jadinya".split())) - set("buka bukain open tutup close app aplikasi tadi itu lagi".split())


def clauses(text: str) -> list[str]:
    parts: list[str] = []
    for part in _BREAK.split(text):
        turn = _ANYWAY.search(part or "")
        if turn and not _PAST.search(part[:turn.start()]):  # keluhan, "ya udah", lalu perintah; "makasih ya udah ..." bukan
            parts += [part[:turn.start()], part[turn.end():]]
        else:
            parts.append(part or "")
    return [c for part in parts if (c := part.strip(" ,.;!?"))]


def orders(text: str) -> list[str]:
    """Bagian yang menyuruh saja, tanpa yang dibatalkan, dibantah ("bukan ..."), diceritakan ("tadi ..."), atau alasannya ("soalnya ...")."""
    live = []
    for part in clauses(surviving(text)):
        part = _PURPOSE.split(_DENIED.split(part)[0])[0].strip()
        verb = re.search(rf"\b{_VERB}\b", part, re.I)
        if part and not (verb and _PAST.search(part[:verb.start()])):
            live.append(part)
    return live


def _names(text: str, catalog: Catalog, *kinds: str) -> dict[tuple[str, str], Item]:
    return {(k, e.id): Item(k, e.id, e.label) for _, _, same in match(text, [(k, e) for k in kinds for e in catalog.of(k)]) for k, e in same}


def kept(text: str, catalog: Catalog) -> set[str]:
    """App yang disuruh dibiarkan. Aturan pasti, dipakai di atas jawaban otak mana pun."""
    found: set[str] = set()
    for keep in _KEEP.finditer(text):
        rest = text[keep.end():]
        verb = re.match(rf"\s*(?:di)?({_VERB})\b", rest, re.I)
        if verb:
            if re.fullmatch(_OPENING, verb[1], re.I):
                continue  # "jangan buka discord" bukan soal menutup
            rest = rest[verb.end():]
        stop = re.search(rf"{_THEN}|\b(?:tapi|tp|but)\b|\b{_VERB}\b|\b(?:yang|yg|sisa|the)\s*(?:lain|laen|rest|nya)|\bsisanya\b|[.;!?]", rest, re.I)
        after = _names(rest[:stop.start()] if stop else rest, catalog, "app")
        if not after and not _REST.search(re.split(r"[,;.!?]", rest)[0]):
            before = re.split(rf"{_THEN}|[;.!?]|\b(?:tapi|tp|but)\b", text[:keep.start()], flags=re.I)[-1]
            asked = list(re.finditer(rf"\b{_VERB}\b", before, re.I))
            before = before[asked[-1].end():] if asked else before
            before = before.split(",")[-1] if asked or not re.search(r"\bsama|\bdan|&|\+", before) else before  # "tutup discord sama steam, chrome jangan"
            after = {} if re.search(rf"\b{_CLOSING}\s*$|\b{_CLOSING}\b[^,]*$", text[:keep.start()], re.I) else _names(before, catalog, "app")
        found |= {i for _, i in after}
    named = [e.label.lower() for e in catalog.app if e.id in found]
    return found | {e.id for e in catalog.app if any(e.label.lower().startswith(n + " ") for n in named)}  # "sisain antigravity" juga melindungi Antigravity IDE


def barred(text: str, catalog: Catalog) -> set[tuple[str, str]]:
    """Benda yang dilarang atau batal dibuka."""
    found: set[tuple[str, str]] = set()
    for ban in _LARANG.finditer(text):
        verb = re.match(rf"\s*(?:di)?({_VERB})\b", text[ban.end():], re.I)
        if verb and re.fullmatch(_CLOSING, verb[1], re.I):
            continue
        rest = text[ban.end():][verb.end() if verb else 0:]
        stop = re.search(rf"{_THEN}|[,;.!?]|\b(?:tapi|tp|but)\b|\b{_VERB}\b|{_PURPOSE.pattern}|{_WISH.pattern}", rest, re.I)
        names = _names(rest[:stop.start()] if stop else rest, catalog, "app", "game", "situs")
        if not names and not verb:
            names = _names(re.split(rf"[,;.]|{_THEN}|\b(?:tapi|tp|but)\b", text[:ban.start()], flags=re.I)[-1], catalog, "app", "game", "situs") if re.search(r"\b(?:tapi|tp|but)\b|,", text[:ban.start()]) else {}
        found |= set(names)
    return found


def _content(text: str) -> list[str]:
    return [t for t, _, _ in tokens(text) if t not in _EMPTY]


_JOT = re.compile(rf"\b(?:catat|catet|ing[ae]t|note)\w*|{HARUS_JADI.pattern}", re.I)


def untimed(title: str) -> str:
    """"backup data besok jam 9" → "backup data". Waktunya sudah disimpan sendiri."""
    for a, b in reversed(timeparse.groups(title)):
        title = f"{title[:a]} {title[b:]}"
    bare = re.sub(r"^\W*(?:deadline|tenggat|dl)\b\W*|(?:\W|\b(?:pada|di|jam|sampai|untuk|buat|hari|tanggal|tgl)\b)+$", "", " ".join(title.split()), flags=re.I)
    return bare.strip(" ,.:") or title.strip()


def names_mode(text: str, catalog: Catalog) -> bool:
    return bool(match(text, [("mode", e) for e in catalog.mode]))


def surviving(text: str) -> str:
    """Pesan tanpa bagian yang dibatalkan. Batal yang berdiri sendiri ikut menarik bagian sebelumnya."""
    parts, cancelled = [], False
    for part in clauses(text):
        ban = _LARANG.search(part)
        if not ban:
            parts.append(part)
            continue
        cancelled = True
        order = _ORDER.search(part)
        ends = [e for e in _TAIL.finditer(part, 0, ban.start()) if order and order.end() <= e.start()]
        if ends and _content(part[ends[-1].end():ban.start()]):  # "buka chrome aja deh, mabar batalin dulu" walaupun tanpa koma
            parts.append(part[:ends[-1].end()].strip())
        elif not _content(part[:ban.start()] + " " + part[ban.end():]) and parts:
            parts.pop()
    rest = ", ".join(p for p in parts if _content(p))
    return rest if cancelled else text


def asked(text: str) -> bool:
    """Jelas menyuruh, bukan bercerita, melarang, atau bertanya caranya."""
    return any((verb := _ORDER.search(part)) and not _ASKS_HOW.search(part) and not _TOLD.search(part[:verb.start()]) for part in clauses(surviving(text)))


def insists(text: str, waiting: set[str], catalog: Catalog) -> bool:
    """Mengulang perintah menutup yang sedang menunggu persetujuan: "ya udah tutup aja buruan". Nama lain, larangan, atau pertanyaan bukan persetujuan."""
    if not waiting or "?" in text or _LARANG.search(text) or kept(text, catalog):
        return False
    said = [_WISH.split(_PURPOSE.split(p)[0])[0] for p in clauses(text) if _PRESS.match(p)]
    if len(said) != 1:
        return False
    named = _names(said[0], catalog, "app")
    spoken = {w for i in named.values() for w, _, _ in tokens(i.label)}
    left = [w for w, _, _ in tokens(said[0]) if w not in _HURRY | spoken and not re.fullmatch(_CLOSING, w, re.I) and not _names(w, catalog, "app")]
    return not left and (not named or {i for _, i in named} == waiting)


def hesitates(text: str, catalog: Catalog) -> bool:
    """Pesan yang bertanya, melarang, atau mengecualikan. Bukan pengulangan perintah."""
    return text.rstrip().endswith("?") or bool(_LARANG.search(text)) or bool(kept(text, catalog))


def finished(text: str) -> bool:
    """User bilang ada yang sudah beres."""
    return bool(_DONE.search(text))


CLOSE_IT = re.compile(r"\b(?:(?:me)?nutup\w*|tutup(?:en|ono)|paten(?:i|ono|ana))\b|(?:^|[.,;!?]\s*)ttp\s+(?!ka?ya?k?\b|sama\b|biar)\w", re.I)
"""Menutup dalam bentuk yang tidak dikenal `_CLOSING`: "nutup steam", "pateni discord", "ttp discord"."""
_STAYS = re.compile(r"\b(?:(?:yang|yg|sing|sg)\s+)?(?:lain|laen|liyan|sisa)\w*\s+(?:(?:ya|sih|itu|mah)\s+)?(?:tetap|tetep|tetp|ttp|ttep|kayak|kyk|kaya|sama|biar\w*)\b", re.I)
""""Sisanya tetap": yang lain justru tidak disentuh."""


def unasked(step: Guess, text: str, catalog: Catalog) -> bool:
    """Menutup app yang tidak disebut, di pesan yang sama sekali tidak bicara soal menutup."""
    calm = _STAYS.sub(" ", text)
    if CLOSE_IT.search(calm):
        return False
    if calm != text and step.action == "tutup_app" and not _SHUTTING.search(calm):
        return True
    return step.action == "tutup_app" and not (step.exclude or _SHUTTING.search(text) or _WIDE.search(text) or kept(text, catalog)) and not any(_mentioned(i, text, catalog) for i in _listed(step.target, catalog)[0])


def _site(step: Guess, text: str) -> Item | None:
    """Alamat yang ditulis user untuk langkah ini. Alamat karangan otak tidak pernah dipakai."""
    written = [i for _, i in addresses(text)]
    named = [i for i in written if i.label in step.target.lower()]
    alone = len(written) == 1 and (step.action == "buka_situs" or step.action == "buka_app" and _BROWSER.search(step.target))
    return named[0] if named else written[0] if alone else None


def _mentioned(item: Item, text: str, catalog: Catalog) -> bool:
    if item.kind == "jendela":
        return True  # hanya dikenali dari nama yang disebut atau dari yang tadi dibuka
    entry = next((e for e in catalog.of(item.kind) if e.id == item.id), None)
    return entry is None or _disebut(text, entry)


def names(items: Any) -> str:
    labels = [i.label for i in items]
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " dan " + labels[-1] if labels else ""


def _that_window(piece: str, windows: list[Item]) -> Item | None:
    """Jendela yang tadi dibuka Levian: "pdf-nya", "file nielsen", "folder materi"."""
    said = [w for w, _, _ in tokens(piece.replace("_", " ")) if w not in PENGISI | SAMBUNG and w not in ("jendela", "window", "kebuka", "terbuka", "dibuka", "tadinya")]
    hits = [i for i in windows if said and all(any(w == n or len(w) > 3 and n.startswith(w[:-3] if w.endswith("nya") else w) for n, _, _ in tokens(i.label.replace("_", " "))) for w in said)]
    return hits[-1] if hits else None


_SETTING = re.compile(r"\b(?:setel|sett?ing|pengatur|ms-settings)\w*", re.I)


def _listed(target: str, catalog: Catalog, recent: tuple[Item, ...] = ()) -> tuple[list[Item], list[str]]:
    """(app yang dikenali, potongan yang tidak dikenali)."""
    found: dict[str, Item] = {}
    unknown = []
    folders = next((e for e in catalog.app if e.label == "File Explorer"), None)
    windows = [i for i in recent if i.kind == "jendela"]
    for piece in re.split(r",|&|\+|\b(?:sama|dan|and)\b", target):
        if window := _that_window(piece, windows):
            found[window.id] = window
            continue
        if folders and _FOLDER_WINDOW.search(piece):
            found[folders.id] = Item("app", folders.id, folders.label)
            continue
        if not piece.strip() or _ALL.search(piece):
            continue
        hits = _names(piece, catalog, "app") or {(("app", e.id)): Item("app", e.id, e.label) for e in catalog.app if _disebut(piece, e)}
        if not _SETTING.search(piece):  # "subnetting" bukan "setting": halaman setelan hanya dimaksud bila disebut
            hits = {k: i for k, i in hits.items() if not i.id.startswith("ms-settings")}
        if hits:
            found |= {i.id: i for i in hits.values()}
        else:
            unknown.append(piece.strip()[:40])
    return list(found.values()), unknown


_GRIPE = re.compile(r"\b(?:(?:tadi|kok|kenapa)\s+)*malah\s+(?:(?:nawar\w*|mau|minta|jadi|nanya|di)\s+)*(?:di|me)?n?(?:utup|tutup|tanya|nanya)\w*", re.I)
_OPENISH = re.compile(r"\bb[uiy]?k+a+(?!n(?:nya)?\b)\w*", re.I)
_SHUTS = re.compile(rf"{_SHUTTING.pattern}|\b(?:me)?nutup\w*|\bttp\b", re.I)


def meant_open(step: Guess, text: str, catalog: Catalog) -> bool:
    """"Udah dibilang buka excel, malah nawar nutup": otak memilih menutup, padahal yang disuruh hanya membuka."""
    said = _GRIPE.sub(" ", text)
    return step.action == "tutup_app" and step.source != "lokal" and bool(_OPENISH.search(said)) and not _SHUTS.search(said) and not _WIDE.search(said) and bool(_names(said, catalog, "app"))


def unstuck(text: str, catalog: Catalog) -> str:
    """"Bukaexcel" menjadi "buka excel", hanya bila sisanya memang nama app atau game."""
    def split(m: re.Match[str]) -> str:
        known = any(s == 0 for s, _, _ in match(m[2], [(k, e) for k in ("app", "game") for e in catalog.of(k)]))
        return f"{'tutup' if m[1].lower().startswith('t') else 'buka'} {m[2]}" if known else m[0]
    return re.sub(r"\b(b[uiy]?ka(?:in)?|tutup(?:in)?)([a-z]{4,})\b", split, text, flags=re.I)


def _group(step: Guess, text: str, scene: Scene, catalog: Catalog) -> Command | Question:
    """Menutup atau mengecilkan: nama yang disebut, yang tadi dibuka, atau semua kecuali beberapa."""
    closing = step.action == "tutup_app"
    if closing and _HAPUS.search(text) and not re.search(rf"\b{_CLOSING}\b", text, re.I):
        return Question("Menghapus atau mencopot app belum bisa kulakukan. Kalau mau kututup saja, bilang \"tutup\" lalu nama appnya.", refused=True)
    keep_items, unknown = _listed(step.exclude, catalog)
    if unknown:
        return Question(f"Yang mau disisakan, \"{unknown[0]}\", tidak kukenal di laptop ini, jadi belum ada yang kututup. Sebut lagi nama appnya?", needs="nama")
    safe = kept(text, catalog) | {i.id for i in keep_items}
    running = {i.id: i for i in (*scene.visible, *(scene.hidden if closing else ()))}
    named, missing = _listed(step.target, catalog, scene.recent)
    if _WIDE.search(text) and named and all(i.id in safe for i in named):
        named = []  # otak menaruh nama yang sama di "tutup" dan "kecuali"; yang berlaku "semua kecuali"
    doc = next((i for i in reversed(scene.recent) if i.kind == "jendela"), None)
    if doc and _DOCUMENT.search(text) and all(not _mentioned(i, text, catalog) for i in named if i.kind == "app") and not any(i.kind == "jendela" for i in named) and not _KEEP.search(text):
        named, missing = [doc], []  # "tutup pdf-nya": app pembacanya boleh tidak dikenal
    if scene.found and not _ALL.search(step.target) and (picked := [i for i in named if i.id not in safe and _mentioned(i, scene.found, catalog)]):
        return Command(step.action, tuple(picked), source=step.source)  # dipilih setelah melihat hasilnya: "tutup yang paling berat, tapi jangan chrome" bukan "semua kecuali chrome"
    if missing and not named and closing and _CLOSE_FOLDER.search(text):
        return Question(f"Folder \"{missing[0]}\" sepertinya tidak sedang terbuka. Kalau yang dimaksud semua jendela folder, bilang \"tutup file explorer\".", needs="nama")
    if missing and not named:
        return Question(f"Aku tidak menemukan \"{missing[0]}\" di laptop ini. Coba sebut nama appnya seperti di Start Menu.", needs="nama")
    if closing and not any(i.label == "File Explorer" for i in named) and _CLOSE_FOLDER.search(text) and all(not _mentioned(i, text, catalog) for i in named) and not any(i.kind == "jendela" for i in named):
        named, missing = _listed("folder", catalog, scene.recent)  # "tutup semua jendela folder" bukan "tutup semua app"
    fresh = [i for i in named if _mentioned(i, text, catalog) or i.label == "File Explorer" and _FOLDER_WINDOW.search(text)]
    pointing, recent = bool(_POINT.search(text)), {i.id: i for i in scene.recent}
    wide = bool(_WIDE.search(text) or safe)
    others = re.search(r"\b(?:semua|smua|lain(?:nya|nnya)?|laen(?:nya)?|others?|everything|background|latar)\b", text, re.I)  # "sisanya" saja masih bisa berarti sisa dari yang tadi
    back = recent and not others and (re.search(r"\b(?:tadi|td|barusan|itu|tsb|tersebut|those|them)\b", text, re.I) or named and {i.id for i in named} <= set(recent))
    if back and all(i.id in safe for i in fresh):
        some = [i for i in named if i.id in recent and i.id not in safe]
        apps_only = re.search(r"\b(?:app|apps|aplikasi)\b", text, re.I) and any(i.kind == "app" for i in recent.values())
        chosen = [i for i in recent.values() if i.kind == "app" or not apps_only] if not some or _REST.search(text) or re.search(r"\b(?:app|apps|aplikasi)\b", text, re.I) else some  # "yang buat musik tadi" hanya satu
    elif not fresh and wide and (not named or _REST.search(text) or safe):
        chosen = list(running.values())
    elif named:
        chosen = [i for i in named if i in fresh or i.id in safe or wide and i.id in running or pointing and (i.id in recent or _mentioned(i, scene.said, catalog))]
        if not chosen:
            return Question("Maksudmu ini?", (Command(step.action, tuple(named), source=step.source),))
    elif recent and not wide:
        return Question("Yang tadi kubuka?", (Command(step.action, tuple(recent.values()), source=step.source),))
    else:
        return Question("App yang mana? Sebut namanya, atau bilang \"semua kecuali ...\".")
    chosen = [i for i in chosen if i.id not in safe]
    if not chosen:
        return Question(f"{names(keep_items) or 'Yang kamu sebut'} kubiarkan, dan tidak ada app lain yang sedang terbuka." if wide else "App itu kamu minta dibiarkan, jadi tidak kusentuh. Yang mau ditutup yang mana?", refused=True)
    return Command(step.action, tuple(chosen), source=step.source)


def _free(step: Guess, text: str, catalog: Catalog) -> Command | Question:
    target = step.target.strip()
    if step.action == "buka_folder":
        app = next(iter(_names(step.using, catalog, "app").values()), None) if step.using else None
        app = app if app and (step.source == "lokal" or _mentioned(app, text, catalog)) else None  # app pembuka karangan otak tidak dipakai
        target, where = (target, step.where.strip()) if _folder_words(target) else (step.where.strip(), "")
        if not _folder_words(target):
            return Question("Folder yang mana? Sebut namanya.", needs="isi")
        return Command(step.action, text=target, where=where, using=app, source=step.source)
    if step.action == "atur_suara":  # kata user lebih dipercaya daripada terjemahan otak: "skip" bukan "lanjut"
        heard = [k for k, pattern in SOUNDS if re.search(pattern, text, re.I)]
        meant = [k for k, pattern in SOUNDS if re.search(pattern, target, re.I)]
        exact = re.search(r"\b(?:volume|vol|suara)\w*\D{0,20}?(\d{1,3})\b|\b(\d{1,3})\s*(?:%|persen)", text, re.I)
        if exact and not re.search(r"\d", target) and not re.search(r"\d\s*%?\s*(?:lagi|poin)|\bsebanyak\b", text, re.I):
            target = exact[1] or exact[2]  # "kecilkan ke 20" berarti 20, bukan turun sedikit
        if exact and (after := [k for k, pattern in SOUNDS if k in ("naik", "turun") and _AMENDED.search(text, exact.end()) and re.search(pattern, text[exact.end():], re.I)]):
            target = str(max(0, min(100, int(exact[1] or exact[2]) + (10 if after[-1] == "naik" else -10))))  # "volume 30, eh kekecilan, naikin dikit": koreksinya dihitung dari 30
        if heard and not set(heard) & set(meant) and not re.search(r"\d", target):
            target = heard[0]
    if ACTIONS[step.action].target == "wajib" and not target:
        return Question("Apa yang mau dicari?" if step.action in ("cari_web", "putar_lagu") else "Volumenya mau diapakan? Misalnya \"kecilin\", \"senyapkan\", atau \"30 persen\".", needs="isi")
    single = None
    if step.action == "atur_suara" and not any(re.search(p, target, re.I) for k, p in SOUNDS if k in ("berikutnya", "sebelumnya", "jeda", "lanjut")):
        owner = _names(text, catalog, "app")
        only = bool(_ONE_SOUND.search(text))
        single = next((i for i in owner.values() if only or any(w in text.lower() for w, _, _ in tokens(i.label) if len(w) > 2)), None)
        if only and not single:
            return Question("Volume app yang mana? Sebut namanya, misalnya \"kecilin volume spotify\".", needs="isi")
    if step.action == "cari_web":
        target, single = through(target, catalog)[0].strip() or target, through(text, catalog)[1] or _through_step(step, catalog)
    return Command(step.action, text=target, source=step.source, using=single)


def _through_step(step: Guess, catalog: Catalog) -> Item | None:
    """Browser yang diminta dibuka di pesan yang sama: "buka edge dan cari resep"."""
    if not _BROWSER_NAME.fullmatch(step.using.strip()):
        return None
    return next(iter(_names(step.using, catalog, "app").values()), None) or Item("app", "", step.using.strip().title())


_OPENER = re.compile(r"\b(?:(?:meng)?gunakan|gunain|memakai|makai|pakai|pake|pakek|lewat|via|dengan|using|with|di|in)\s+(?:app\s+|aplikasi\s+)?", re.I)


def opened_with(target: str, text: str, catalog: Catalog) -> tuple[str, Item | None]:
    """("logo.ai", Illustrator) dari "buka logo.ai pake illustrator"."""
    for m in _OPENER.finditer(text):
        same = next((e for s, _, e in match(text[m.end():], [("app", a) for a in catalog.app]) if s == 0), None)
        if same:
            app, inside = same[0][1], next((x for x in _OPENER.finditer(target) if match(target[x.end():], [("app", same[0][1])])), None)
            return (target[:inside.start()].strip(" ,") or target) if inside else target, Item("app", app.id, app.label)
    return target, None


def _folder_words(text: str) -> list[str]:
    return [t for t, _, _ in tokens(text) if t not in _FOLDER_NOISE]


def own_times(wanted: list[Guess], text: str, now: datetime) -> list[Guess]:
    """Waktu tugas diambil dari pesannya, bukan dari salinan otak: otak kecil kadang mencampur tanggal tugas lain di obrolan."""
    spans, tails, low = [], [], text.lower()
    for s in timeparse.moments(text):
        a, b = s[0]
        if spans and re.search(r"\b(?:sampai|sampe|smp|hingga)\s*$", text[:a], re.I) and timeparse.has_clock(text[a:b]):
            tails[-1] = f" sampai {text[a:b]}"  # "jam 9 aku riset, sampai jam 12"
        else:
            spans.append(s)
            tails.append("")
    if len(spans) == 1:  # "jam 7 malem" yang disalin otak menjadi "jam 7"
        said = timeparse.parse(" ".join(text[a:b] for a, b in spans[0]), now)
        wanted = [replace(s, time=" ".join(text[a:b] for a, b in spans[0])) if said and s.action in ("ingatkan", "tambah_tugas") and s.source != "lokal" and s.time and (own := timeparse.parse(s.time, now)) and abs((own - said).total_seconds()) == 43_200 else s for s in wanted]
    noted = [n for n, s in enumerate(wanted) if s.action == "tambah_tugas" and s.source != "lokal"]
    where: dict[int, tuple[int, int]] = {}
    for n in noted:
        found = [(m.start(), m.end()) for w in dict.fromkeys(_content(wanted[n].target.lower())) for m in re.finditer(rf"(?<!\w){re.escape(w)}", low)]
        if found:
            where[n] = (min(found)[0], max(found)[1])
    if where and len(where) < len(noted):  # tugas yang tidak disebut di pesan ini adalah sisa obrolan sebelumnya
        lost = set(noted) - set(where)
        wanted, where = [s for n, s in enumerate(wanted) if n not in lost], {n - sum(x < n for x in lost): at for n, at in where.items()}
    if not spans or not where:
        return wanted
    ordered, result = sorted(where, key=lambda n: where[n]), list(wanted)
    for place, n in enumerate(ordered):
        if len(spans) == len(ordered):
            at = place
        else:
            at = next((i for i, s in enumerate(spans) if s[0][0] >= where[n][0]), len(spans) - 1)
        span = spans[at]
        start = span[0][0]
        ahead = re.search(r"\b(?:setiap|tiap|saban|hari kerja)\b[^,.;]{0,25}$", text[:start], re.I)  # "tiap senin jam 8": kata "tiap" bagian dari waktunya
        result[n] = replace(result[n], time=" ".join(text[ahead.start() if ahead and a == start else a:b] for a, b in span) + tails[at])
    return result


_MAKE = re.compile(r"\b(?:bikin|buat|tulis|susun)(?:in|kan|ken)\b", re.I)


_POLITE = re.compile(r"^\W*(?:(?:tolong|mohon|tlg|untuk|please|pls|plis|maaf|permisi|bantuan(?:nya)?(?:\s+(?:levian|kamu|anda))?|bantu\s+(?:saya|aku|gue|gw)|minta tolong|(?:ibu|bapak|bunda|saya|aku|gue|gw)\s+(?:untuk|buat|agar|supaya))\b\W*)+", re.I)
_ENTRY = re.compile(r"\b(?:tugas|kuis|tenggat|deadline|dobel|duplikat|daftar|catatan|acara|agenda|sesi|kegiatan|jadwal)\w*\b", re.I)
_AS_EVENT = re.compile(r"\b(?:acara|agenda|(?:di|men)?jadwal\w*)\b", re.I)
_LATEST = re.compile(r"\b(?:tadi|barusan|terakhir|tersebut|keliru|salah|itu)\b", re.I)
_OPEN_WHAT = re.compile(rf"^\W*(?:(?:tolong|coba|eh|oke?|sekarang|terus|bisa|mohon|dong)\W+)*{_OPENING}\s+(.+)", re.I)


_GATHERING = re.compile(r"\b(?:jadwal|acara|agenda)\s+(?:ng)?kumpul(?:an)?\b", re.I)
"""Orangnya yang berkumpul, bukan tugasnya yang dikumpulkan."""


def _as_event(name: str, text: str, alone: bool) -> bool:
    """Diminta sebagai acara atau jadwal pada satu jam: "buatkan acara baru untuk menyusun khotbah pukul 8"."""
    parts = [text] if alone else [p for p in re.split(r"[,.;]\s|\b(?:lalu|terus|dan|kemudian)\b", text) if set(study.words(name)) & set(study.words(p))]
    return any(_AS_EVENT.search(p) and timeparse.has_clock(p) and not _DUE.search(_GATHERING.sub(" ", p)) for p in parts)


def _agreed(found: Command, text: str, now: datetime) -> Command | Question:
    """"Jumat tanggal 2" padahal tanggal 2 itu Sabtu: ditanyakan, kecuali user sudah menolak salah satunya."""
    if not found.when or not (odd := timeparse.clash(text, now)):
        return found
    named, dated, insists = odd
    by_name, by_date = (replace(found, when=datetime.combine(d, found.when.time())) for d in (named, dated))
    if insists:
        return replace(by_name, where=f"{found.where} nama {(dated - named).days}".strip())
    if by_name.when <= now:  # type: ignore[operator]
        return by_date
    day = "Senin Selasa Rabu Kamis Jumat Sabtu Minggu".split()
    return Question(f"Tanggal {dated.day} itu hari {day[dated.weekday()]}, bukan {day[named.weekday()]}. Yang benar yang mana?", (by_name, by_date))


def _as_written(target: str, text: str) -> str:
    """Judul seperti ditulis user. Otak kecil kadang menggandakan huruf saat menyalin: "riiset" untuk "riset"."""
    single = lambda w: re.sub(r"(\w)\1+", r"\1", w.lower())  # noqa: E731
    said = {single(w): w for w in re.findall(r"\w+", text)}
    return re.sub(r"\w+", lambda m: w if (w := said.get(single(m[0]))) and len(w) < len(m[0]) else m[0], target)


_MONTH_NAMES = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember")
_CLEAR = {"buka_app": "buka {0}", "tutup_app": "tutup {0}{1}", "kecilkan": "kecilkan {0}{1}", "main_game": "main {0}", "buka_proyek": "lanjut {0}", "buka_situs": "buka situs {0}", "ingatkan": "ingatkan {0} {2}", "tambah_tugas": "catat tugas {0} {2}",
          "tandai_selesai": "tugas {0} sudah selesai", "cek_tugas": "cek tugas {0} {2}", "lihat_jadwal": "lihat jadwal {2}", "buka_folder": "buka folder {0}{3}{4}", "buka_file": "buka file {0}{4}", "cari_file": "cari file {0}",
          "cari_web": "cari di internet {0}", "putar_lagu": "putar lagu {0}", "atur_suara": "volume {0}", "jalankan_mode": "mode {0}", "catat": "catat {0}"}


def clear(step: Guess) -> tuple[Guess, str]:
    """Langkah dari otak yang tajam sebagai satu kalimat perintah yang tidak ambigu. Kalimat asli user tidak ditafsirkan ulang oleh pola."""
    time = re.sub(r"\b\d{4}-(\d{2})-(\d{2})(?:T|\s*)", lambda m: f"{int(m[2])} {_MONTH_NAMES[(int(m[1]) - 1) % 12]} ", step.time)
    time = re.sub(r"(\b[A-Za-z]+) 20\d\d\b", r"\1", time).strip()
    time = re.sub(r"(?<!jam )(?<![\d.:])(\d{1,2}[.:]\d{2})\b", r"jam \1", time)
    line = _CLEAR.get(step.action, "{0}").format(step.target, f" kecuali {step.exclude}" if step.exclude else "", time, f" di {step.where}" if step.where else "", f" pakai {step.using}" if step.using else "")
    return replace(step, time=time), " ".join(line.split())


def settle(step: Guess, text: str, scene: Scene, catalog: Catalog, now: datetime, alone: bool = True) -> Command | Question:
    """Satu langkah rencana menjadi perintah pasti, atau pertanyaan. `alone`: satu-satunya langkah, jadi seluruh pesan miliknya."""
    if step.action in ("tutup_app", "kecilkan"):
        return _group(step, text, scene, catalog)
    if step.action in BRAIN_ONLY:
        until = timeparse.parse(step.time, now) if step.action == "ingat" and step.time else None
        return Command(step.action, text=step.target.strip(), source=step.source, where=step.using, when=until and until.replace(hour=23, minute=59, second=0)) if step.target.strip() else Question("Yang mana? Sebut namanya, ya.", needs="isi")
    if step.action == "serahkan_ke_claude" and _HAPUS.search(text) and (not _CODE.search(text) or re.search(rf"{_HAPUS.pattern}\W+(?:\w+\W+){{0,3}}?(?:file|folder|direktori|dokumen|foto|gambar|isi|semua)", text, re.I)):
        return Question("Menghapus atau mencopot sesuatu belum bisa kulakukan, dan tidak kuserahkan ke siapa pun. Untuk app, buka Setelan Windows lalu Apps. Untuk file, bukakan foldernya bisa kubantu.", refused=True)
    if step.action == "serahkan_ke_claude" and not re.search(r"\bclaude\b", text, re.I) and (ai := _names(text, catalog, "situs")):
        return Command("buka_situs", tuple(ai.values()), source=step.source)  # "bantu kerjain pake chatgpt"
    if step.action == "tandai_selesai" and _HAPUS.search(text) and _ENTRY.search(text):
        name = " ".join(w for w in re.sub(r"(?i)\b(?:tugas|catatan|daftar|acara|agenda|sesi|jadwal|yang|semua|seluruh|ada|saja|aja)(?:nya)?\b", " ", step.target).split() if not _LATEST.fullmatch(w))
        named = name or ("semua" if re.search(r"\b(?:semua|seluruh)(?:nya)?\b", text, re.I) else "terakhir" if _LATEST.search(f"{step.target} {text}") else step.target)
        return Command("tandai_selesai", text=named, source=step.source, where="coret")
    if step.action == "tandai_selesai" and step.source != "lokal" and not _DONE.search(text):
        return Question("Mengumpulkan tugas harus kamu sendiri. Kalau sudah, bilang saja, nanti kutandai selesai.", refused=True)
    if step.action in ("buka_situs", "buka_app", "cari_web") and (site := _site(step, text)):
        return Command("buka_situs", (site,), source=step.source, using=through(text, catalog)[1] or _through_step(step, catalog))
    if step.action in ("tambah_tugas", "ingatkan", "catat"):
        step = replace(step, target=_POLITE.sub("", _as_written(step.target, text)) or step.target)
    if step.action in ("tambah_tugas", "ingatkan") and _MAKE.search(text) and not timeparse.find(text) and not timeparse.repeats(text) and not _REMIND.search(text) and not _LISTED.search(text):
        step = replace(step, action="serahkan_ke_claude", target=text.strip(), time="")  # "bikinin laporan bulanan" minta dibuatkan, bukan dicatat
    if step.action == "lihat_jadwal" and step.source != "lokal" and re.search(r"\btugas", text, re.I) and not re.search(r"\bjadwal|\bagenda", text, re.I):
        step = replace(step, action="cek_tugas", target="")
    if step.action in ("catat", "tambah_tugas", "tulis_ke_app") and WRITE_OUT.match(text):
        step = replace(step, action="cek_tugas", target="", time="")  # "tulis semua tugas besok" minta ditunjukkan daftarnya
    if step.action == "tambah_tugas" and not timeparse.find(text) and _ASKS_TASKS.search(text) and not _REMIND.search(text):
        step = replace(step, action="cek_tugas", target="", time="")
    if step.source != "lokal" and step.action in ("tambah_tugas", "ingatkan") and not timeparse.find(text) and not timeparse.repeats(text) and not _REMIND.search(text):
        if alone and (what := _OPEN_WHAT.match(text)) and (name := " ".join(w for w, _, _ in tokens(what[1]) if w not in PENGISI)):
            return settle(Guess("buka_file", name, source=step.source), text, scene, catalog, now, alone)  # "buka draf bab baru" sesudah minta diingatkan soal draf itu
        return Question("Belum ada yang kucatat, karena tidak ada waktunya di pesanmu. Kalau mau dicatat atau diingatkan, sebut kapan.")  # waktu karangan otak tidak pernah dipakai
    if step.action == "cek_app" and alone:
        return Command(step.action, tuple(_names(text, catalog, "app").values()), source=step.source)  # "Word jalan nggak?" dijawab untuk Word dulu
    if step.action in FREE:
        if alone and step.action == "buka_folder" and len(said := _names(text, catalog, "matkul", "proyek")) == 1 and (guessed := _names(step.where, catalog, "matkul", "proyek")) and not set(guessed) & set(said):
            step = replace(step, where=next(iter(said.values())).label)  # tempat yang disebut user mengalahkan yang diingat otak
        return _free(step, text, catalog)
    if step.action == "ingatkan" and step.source != "lokal" and timeparse.has_clock(step.time) and timeparse.parse(text, now) and not timeparse.has_clock(text):
        step = replace(step, time="")  # harinya disebut, jamnya karangan otak
    own = surviving(text) if alone else " ".join(p for p in (step.target, step.time) if p) or text
    banned = barred(text, catalog)
    found = resolve(step, own or text, catalog, now)
    if isinstance(found, Command) and found.action in ("tambah_tugas", "ingatkan") and not found.every and not timeparse.has_clock(f"{step.time} {own or text}"):
        found = replace(found, where="hari")  # hanya harinya yang disebut
    if isinstance(found, Command) and found.action in ("tambah_tugas", "ingatkan") and not found.every and isinstance(found := _agreed(found, text if alone else own or text, now), Question):
        return found
    if isinstance(found, Command) and found.action == "tambah_tugas" and _as_event(found.text, text, alone) and not kind(found.text) and not is_event(found.text, found.lasts):
        found = replace(found, text=f"{'acara' if re.search(r'\bacara\b', text, re.I) else 'sesi' if WORKING.match(found.text) else 'jadwal'} {found.text}")  # diminta sebagai acara, jadi terjadi pada jamnya
    if isinstance(found, Command) and found.action == "catat" and (into := re.search(r"\b(?:di|ke|dalam|pakai|pake)\s+(?:app\s+|aplikasi\s+)?(.{3,30})", text, re.I)):
        app = next((i for s, _, same in match(into[1], [("app", e) for e in catalog.app]) if s == 0 for i in [Item("app", same[0][1].id, same[0][1].label)]), None)
        found = replace(found, using=app)
    if isinstance(found, Command) and found.action == "catat":
        return replace(found, where=step.where if step.where == "ketik" else "")
    if isinstance(found, Command) and found.action == "buka_file":
        name, app = opened_with(found.text, text, catalog)
        app = None if app and app.label == "File Explorer" else app  # tempat file, bukan pembukanya
        return replace(found, text=name, using=app)
    if isinstance(found, Command) and banned & {(i.kind, i.id) for i in found.items}:
        left = tuple(i for i in found.items if (i.kind, i.id) not in banned)
        if not left:
            return Question(f"Oke, {names(found.items)} tidak kubuka.", refused=True)
        found = replace(found, items=left)
    if isinstance(found, Command) and step.source != "lokal":
        strange = [i for i in found.items if i.kind != "mode" and not _mentioned(i, f"{text} {scene.found}", catalog) and not (_POINT.search(text) and _mentioned(i, scene.said, catalog))]
        if strange and found.action != "cek_tugas" and not alone:
            return Question("Maksudmu ini?", (found,))
    if step.action == "buka_situs" and isinstance(found, Question) and not found.options and not found.refused:
        wanted = step.target if step.target.lower() in text.lower() else " ".join(w for w in _content(own or text) if not re.fullmatch(_VERB, w))
        wanted = " ".join(_POINT.sub(" ", _SITE_WORD.sub(" ", wanted)).split())
        if len(wanted) > 2:
            return Command("cari_web", text=through(wanted, catalog)[0].strip() or wanted, source=step.source, using=through(text, catalog)[1] or _through_step(step, catalog))  # alamatnya tidak ditulis, jadi dicarikan
    if isinstance(found, Command) and found.action == "buka_situs" and not found.using and (app := _through_step(step, catalog)):
        found = replace(found, using=app)
    if isinstance(found, Question) and len(found.options) == 1 and found.message == "Maksudmu ini?" and _POINT.search(text) and all(_mentioned(i, scene.said, catalog) for i in found.options[0].items):
        return found.options[0]  # "buka yang tadi": namanya ada di obrolan sebelumnya
    return found


def _file(live: list[str], text: str, planned: bool, foldered: bool) -> str:
    """File yang diminta dibuka: "buka nielsen.pdf", "buka file laporan akhir di folder jarkom" yang oleh otak dikira folder, atau hanya nama berakhiran .pdf."""
    for part in live:
        verb = re.search(rf"\b{_OPENING}\b", part, re.I)
        rest = part[verb.end():] if verb else ""
        if (name := _FILE_NAME.search(rest)) and not _FOLDER.search(rest[:name.end()]):
            return _file_name(name)
        if verb and foldered and (file := _OPEN_A_FILE.search(part)) and not re.search(r"(?:\bsama|\bdan|&|\+)\s+folder", part, re.I) and any(w not in _BARE_FILE for w, _, _ in tokens(file[1])):
            return file[1].strip()
    if not planned and len(text.split()) <= 5 and not re.search(rf"\b{_VERB}\b", text, re.I) and (name := _FILE_NAME.search(text)):
        return _file_name(name)
    return ""


def _file_name(found: re.Match[str]) -> str:
    return " ".join(w for w, _, _ in tokens(found[0]) if w not in PENGISI | SAMBUNG and w not in ("file", "slide", "dokumen", found[2].lower())) + f".{found[2].lower()}"


_PLAY = re.compile(r"\b(?:play|(?:di)?(?:puter|putar|setel)(?:in|kan|lah)?)\s+(?!film|video|youtube)(.+)", re.I)
_LOUDNESS = re.compile("|".join(p for k, p in SOUNDS if k in ("naik", "turun", "senyap", "jeda", "berikutnya", "sebelumnya")) + r"|\bvol|\bsuara|\d\s*(?:%|persen)", re.I)
_PLAY_NOISE = re.compile(r"\b(?:lagu(?:nya)?|musik(?:nya)?|playlist(?:nya)?|dongs?|donk|ya+|yak|nih|sih|deh|aja|juga|sekarang|yang|di spotify|biar\b.*|buat\b.*|supaya\b.*)\b|[.!?,]+", re.I)
_ASKED_AT_START = re.compile(r"\b(?:ing[ae]t(?:in|kan)|colek(?:in)?|bangunin|panggil(?:in)?|kabar(?:in|i))\b", re.I)
_DUE = re.compile(r"\b(?:deadline|tenggat|due|(?:di|ke)?kumpul\w*|ngumpul\w*|submit)\b", re.I)


_LOCK = re.compile(r"kunci|\block|gembok|\bwin(?:dows)?\W*l\b", re.I)


def completed(plan: Plan, text: str, catalog: Catalog) -> Plan:
    """Permintaan yang jelas tertulis ("... sekalian tutup steam") tetapi terlewat oleh otak ditambahkan kembali."""
    if not _LOCK.search(text):  # "mau ngurus pasien dulu" bukan minta layarnya dikunci
        plan = replace(plan, steps=tuple(s for s in plan.steps if s.action != "kunci_layar" or s.source == "lokal"))
    if not plan.steps and _SAFE_TO_LEAVE.search(text):  # soal pekerjaan yang bisa hilang diperiksa, bukan dikira-kira
        return replace(plan, steps=(Guess("status_git", source="otak"),), say="")
    if all(s.action in OPENS.values() for s in plan.steps) and (lesson := packed(text)):  # "bikin paket pas mau gambar, isinya X sama Y" mengajari, bukan minta dibukakan
        return replace(plan, steps=(Guess(LESSON, lesson[0], using=", ".join(s.target for s in plan.steps) or lesson[1], source="otak"),), say="")
    if not plan.steps and _DICTATED.match(text):  # "ketik: ..." di app lain tidak bisa, jadi isinya disimpan supaya tinggal disalin
        return replace(plan, steps=(Guess("catat", _DICTATED.match(text)[1].strip(" .\"'"), where="ketik", source="otak"),), say="")  # type: ignore[index]
    if any(s.action == "buka_app" for s in plan.steps) and not any(s.action in ("catat", "tambah_tugas", "ingatkan") for s in plan.steps) and (note := _DICTATED.search(text)):
        plan = replace(plan, steps=(Guess("catat", note[1].strip(" .\"'"), source="otak"), *plan.steps), say="")  # menulis di dalam app lain tidak bisa, jadi isinya disimpan di catatan Levian
    if any(s.action == "buka_app" and _EDITOR.search(s.target) for s in plan.steps) and not re.search(r"\bcatatan\b", text, re.I):  # "buka excel, catat stok masuk"
        plan = replace(plan, steps=tuple(replace(s, where="ketik") if s.action == "catat" else s for s in plan.steps))
    covered = {i for s in plan.steps for field in (s.target, s.exclude, s.using) for _, i in _names(field, catalog, "app")}
    live, source = orders(text), plan.steps[0].source if plan.steps else "otak"
    # bagian yang memang meminta foldernya sendiri dibuka, bukan sekadar menyebut letak file
    apart = [p for p in live if (verb := re.search(rf"\b{_OPENING}\b", p, re.I)) and (home := _FOLDER.search(p, verb.end())) and not re.search(r"\b(?:di|dalam|dari)\W*$", p[:home.start()], re.I)]
    if not any(s.action in ("buka_file", "cari_file") for s in plan.steps) and (file := _file(live, text, bool(plan.steps), any(s.action == "buka_folder" for s in plan.steps))) and not any(s.target.lower().endswith(Path(file).suffix or "/") for s in plan.steps):
        plan = replace(plan, steps=(*(s for s in plan.steps if s.action != "buka_folder" or apart), Guess("buka_file", file, source=source)), say="")  # nama berakhiran .pptx selalu file, walaupun foldernya ikut disebut
    if not any(s.action in ("buka_file", "cari_file") for s in plan.steps) and (lost := next((n for p in live if (verb := _SEARCH.search(p)) and (n := _FILE_NAME.search(p, verb.end()))), None)):
        plan = replace(plan, steps=(*plan.steps, Guess("cari_file", _file_name(lost), source=source)), say="")
    if not plan.steps and (note := next((m for part in re.split(r"(?<=[.!?])\s+", surviving(text)) if (m := _NEW_NOTE.search(part)) and not _ASKS_HOW.search(part) and not _PAST.search(part[:m.start()])), None)):
        plan = replace(plan, steps=(Guess("catat", note[1].strip(" .!'\""), source=source),), say="")  # catatan yang hanya ditulis di obrolan belum tersimpan di mana pun
    if _HAPUS.search(text) and _ENTRY.search(text):  # "hapus seluruh catatan, lalu buat acara baru": mencoret daftar, bukan menulis catatan kosong
        plan = replace(plan, steps=tuple(replace(s, action="tandai_selesai") if s.action == "catat" and (not _content(s.target) or _HAPUS.search(s.target) or _ENTRY.sub("", s.target).strip().lower() in ("", "semua", "seluruh")) else s for s in plan.steps))
    if _TIDY.search(text) and re.search(r"\bdownloads?\b|\bunduhan\b", text, re.I):
        plan = replace(plan, steps=tuple(replace(s, action="rapikan_downloads", target="", where="") if s.action == "buka_folder" and re.search(r"download|unduhan", s.target, re.I) else s for s in plan.steps))
    if not plan.steps and any(_SHUT.search(p) and _CLOSE_FOLDER.search(p) and not _KEEP.search(p) for p in live):
        plan = replace(plan, steps=(Guess("tutup_app", "folder", source=source),), say="")
    if _JOT.search(text) and timeparse.find(text):  # "besok jam 2 harus udah kelar": tenggat baru, bukan laporan selesai
        plan = replace(plan, steps=tuple(replace(s, action="tambah_tugas", target=untimed(s.target)) if s.action == "tandai_selesai" and s.source != "lokal" and not _HAPUS.search(text) else s for s in plan.steps))
    if not re.search(r"\bcatatan\b", text, re.I):  # yang punya waktu harus muncul di daftar tugas dan diingatkan, bukan tenggelam di catatan
        plan = replace(plan, steps=tuple(replace(s, action="tambah_tugas", target=untimed(s.target)) if s.action == "catat" and s.source != "lokal" and timeparse.find(s.target if len(plan.steps) > 1 else f"{s.target}, {text}") else s for s in plan.steps))
    if _ASKED_AT_START.search(text) and not _DUE.search(text) and not any(s.action == "ingatkan" for s in plan.steps):  # "jam 8 mau lanjut nulis, ingetin pas waktunya"
        plan = replace(plan, steps=tuple(replace(s, action="ingatkan") if s.action == "tambah_tugas" and begins(s.target) else s for s in plan.steps))
    plan = _one_browser(plan)
    if any(s.action == "atur_suara" and s.source != "lokal" for s in plan.steps) and not _LOUDNESS.search(text) and (play := next((m for p in clauses(surviving(text)) if (m := _PLAY.search(p))), None)):
        song = " ".join(_PLAY_NOISE.sub(" ", play[1]).split())  # "setelin lagu X": menyetel lagu, bukan volumenya
        player = next((i for i in _names(text, catalog, "app").values()), None)
        instead = Guess("putar_lagu", song, source="otak") if len(song) > 2 and not _names(song, catalog, "app") else Guess("buka_app", player.label, source="otak") if player and re.search(r"\b(?:lagu|musik|playlist)", text, re.I) else None
        plan = replace(plan, steps=tuple(instead if instead and s.action == "atur_suara" else s for s in plan.steps))
    if plan.steps and not any(s.action in ("putar_lagu", "atur_suara") for s in plan.steps):
        song = next((" ".join(_PLAY_NOISE.sub(" ", m[1]).split()) for p in clauses(surviving(text)) if (m := _PLAY.search(p))), "")
        if len(song) > 2 and not _names(song, catalog, "app", "game", "situs"):
            plan = replace(plan, steps=(*plan.steps, Guess("putar_lagu", song, source=plan.steps[0].source)))
    if any(s.action == "tutup_app" and _ALL.search(s.target) for s in plan.steps) or _WHY_ASKED.search(text) and not asked(text):
        return plan
    safe, banned, extra = kept(text, catalog), {i for _, i in barred(text, catalog)}, []
    for part in live:
        found = [i for i in _names(part, catalog, "app").values() if i.id not in covered | safe | banned]
        verb = re.match(rf"(?:(?:tolong|tlg|sekalian|juga|terus|trus|sama|dan|coba|abis itu|eh|oke?|langsung|woy|woi|oi|hei|hey|hai|halo|lev|levian|bro)\s+)*({_OPENING}|{_CLOSING})\b", part, re.I)
        if found and verb and not _FOLDER.search(part):
            extra.append(Guess("tutup_app" if re.fullmatch(_CLOSING, verb[1], re.I) else "buka_app", ", ".join(i.label for i in found), source=plan.steps[0].source if plan.steps else "otak"))
    return replace(plan, steps=(*plan.steps, *extra), say="") if extra else plan


def _one_browser(plan: Plan) -> Plan:
    """"Buka edge dan cari resep": Edge yang mencarinya, bukan dibuka sendiri lalu dicari di browser lain."""
    opened = next((s for s in plan.steps if s.action == "buka_app" and s.source != "lokal" and _BROWSER_NAME.fullmatch(s.target.strip()) and s.target.strip().lower() not in ("browser", "web")), None)
    if not opened or not any(s.action in ("cari_web", "buka_situs") for s in plan.steps):
        return plan
    return replace(plan, steps=tuple(replace(s, using=opened.target.strip()) if s.action in ("cari_web", "buka_situs") else s for s in plan.steps if s is not opened))


def tangled(text: str) -> bool:
    """Kalimat yang tidak boleh diputuskan pengenal cepat: lebih dari satu permintaan, merujuk ke obrolan, melarang, atau mengecualikan."""
    return bool(_LARANG.search(text) or _KEEP.search(text) or _FOLDER.search(text) or re.search(_THEN, text, re.I)
                or re.search(r"\b(?:tadi|barusan|itu|semua(?:nya)?|sisa(?:nya)?|lain(?:nya)?|background|kenapa|knp|gagal|bukan|maksud(?:nya|ku)?)\b", text, re.I)
                or len(re.findall(rf"\b{_VERB}\b", text, re.I)) > 1)


def rough(text: str, router: Any, catalog: Catalog, now: datetime) -> tuple[Plan, list[str]]:
    """Rencana tanpa otak AI: pesan dipecah, tiap bagian dikenali aturan atau pengenal cepat. Juga mengembalikan bagian yang tidak dipahami."""
    result: list[Guess] = []
    left: list[str] = []
    parts = clauses(surviving(text))
    whole = kept(text, catalog)
    for part in parts:
        words = _content(part)
        listing = bool(_names(part, catalog, "app")) and all(w in {t for n in _names(part, catalog, "app").values() for t, _, _ in tokens(n.label)} or _names(w, catalog, "app") for w in words)
        if _FOLDER.search(part):
            app = next(iter(_names(part, catalog, "app").values()), None)
            words = [w for w in _folder_words(part) if not (app and _names(w, catalog, "app")) and not re.fullmatch(_VERB, w)]
            result.append(Guess("buka_folder", " ".join(words), using=app.label if app else ""))
        elif re.search(rf"\b{_CLOSING}\b", part, re.I) and (_WIDE.search(part) or _POINT.search(part) or _names(part, catalog, "app")):
            named = [i for i in _names(part, catalog, "app").values() if i.id not in whole]
            result.append(Guess("tutup_app", ", ".join(i.label for i in named) or "semua"))
        elif listing and result and result[-1].action in ("tutup_app", "buka_app") and not whole & {i for _, i in _names(part, catalog, "app")}:
            result[-1] = replace(result[-1], target=f"{result[-1].target}, {part}")  # "buka chrome, spotify, discord"
        else:
            guess = router.predict(part, catalog, now)
            if guess.confidence >= THRESHOLD and guess.action in ACTIONS:
                result.append(replace(guess, target=guess.target or part, source="lokal"))
            elif words and not whole and not re.match(r"(?:(?:aku|gw|gue|saya|soalnya|karena|biar|buat)\b\s*)+(?:lagi\s+)?(?:mau|mo|pengen|pgn|ingin|lagi|butuh|\w+)", part, re.I):
                left.append(part)
    return Plan(steps=tuple(result)), left


def named_apps(text: str, catalog: Catalog) -> tuple[Item, ...]:
    return tuple(_names(text, catalog, "app").values())


def nicknamed(text: str, catalog: Catalog) -> list[str]:
    """Nama resmi benda yang disebut di jawaban pendek seperti "yang imk". Kosong bila pesannya perintah."""
    if len(text.split()) > 6 or re.search(rf"\b{_VERB}\b", text, re.I):
        return []
    return [i.label for i in _names(text, catalog, "matkul", "proyek", "app", "game").values()]
