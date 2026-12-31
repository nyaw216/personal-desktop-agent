"""Rutinitas yang diajarkan user: "kalau aku mau nonton, buka chrome sama spotify". Aturan pasti, tanpa AI, dan isinya hanya membuka sesuatu."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from levian.config import safe_url
from levian.contracts import Catalog, Command, Item
from levian.router.resolve import PENGISI, SAMBUNG, UMUM, match, tokens
from levian.sources import study

OPENS = {"app": "buka_app", "situs": "buka_situs", "matkul": "buka_proyek", "proyek": "buka_proyek", "game": "main_game", "folder": "buka_folder", "file": "buka_file"}
ATTACHABLE = frozenset({*OPENS.values(), "jalankan_mode"})
"""Perintah bawaan yang boleh ditempeli langkah tambahan. Menutup, memindah, dan menyerahkan ke AI tidak termasuk."""

_VERB = r"(?:buka(?:in|kan)?|open|jalan(?:in|kan)|nyala(?:in|kan)|hidup(?:in|kan)|siap(?:in|kan)|putar|puter)"
_WHEN = re.compile(r"^(?:(?:oke?|eh|nah|mulai|sekarang|nanti|besok-besok|lain kali|tolong|ingat|inget|catat)[\s,]+)*(?:kalau|kalo|klo|kl|tiap(?: kali)?|setiap(?: kali)?|misal(?:nya)?(?: kalau| kalo)?)\s+(.+)$", re.I)
_LEAD = re.compile(r"^(?:(?:nanti|aku|gw|gue|saya|bilang|minta|ketik|nulis|suruh|nyuruh|ngomong|perintah)\s+)*", re.I)
_TEACH = re.compile(r"^(?:ajarin|ajari|rutinitas(?: baru)?)\s*[:,]?\s*(.+?)\s*(?:=|:|\bartinya\b|\bberarti\b|\bitu\b)\s*(.+)$", re.I)
_FORGET = re.compile(r"^(?:tolong\s+)?(?:lupain|lupakan|hapus\s+rutinitas)\s+(?:(?:rutinitas|yang|soal|tentang)\s+)*(.+)$", re.I)
_LIST = re.compile(r"\b(?:apa (?:aja|saja)|daftar|lihat|liat)\b.*\b(?:rutinitas|ajarin|ajarkan|ajari)\b|\b(?:rutinitas(?:ku)?|di\s?ajar(?:i|in|kan)|kuajar(?:i|in|kan))\b.*\bapa (?:aja|saja)\b|^rutinitas(?:ku)?$", re.I)
_WANT = re.compile(r"^(?:(?:aku|gw|gue|saya)\s+)?(?:lagi\s+)?(?:mau|mo|pengen|pgn|pingin|ingin|waktunya|saatnya)\s+(.+)$", re.I)
_SAYS = re.compile(r"\b(?:kalau|kalo|klo|tiap|setiap|pas|saat|waktu)\s+(?:kali\s+)?(?:nanti\s+)?(?:aku|gw|gue|saya)\s+(?:bilang|ketik|ngomong|nulis|tulis|sebut|panggil)\b", re.I)
_MEANS = re.compile(rf"[\"'“‘](\w[^\"'“”‘’]*)[\"'”’]\s*(?:(?:itu|artinya|berarti|maksudnya|kamu|lu|lo|tolong|buat|untuk|langsung)\s+|[=:,]\s*)+({_VERB}\b.*?)(?=[.!?](?:\s|$)|$)", re.I)
"""Nama kegiatannya ditulis dalam tanda kutip: "'mulai ngedit' itu buka fl studio sama chrome"."""
_PURPOSE = re.compile(r"\b(?:buat|untuk|biar|supaya)\b.*$", re.I)
_NOT_TEACHING = re.compile(r"\b(?:ingat(?:kan|in)|inget(?:in|kan)|diingat(?:kan|in)|diinget(?:in|kan)|jangan|tanpa|kok|kenapa|knp|gimana)\b", re.I)
"""Pengingat, larangan, dan keluhan yang kebetulan diawali "kalau"."""
_FALLBACK = re.compile(r"^\W*(?:(?:memang|emang|ternyata|masih|kamu|lu|lo|itu|semisal)\s+)*(?:(?:tidak|tdk|gak?|gk|nggak|ngga|belum|blm)\s*(?:bisa|jadi|mau|nemu|ketemu|jalan|berhasil|sanggup|boleh|kebuka|perlu)|gabisa|gajadi|gagal|error|(?:be)?gitu|bisa)\b", re.I)
"""Syarat seperti "kalau tidak bisa": lanjutan permintaan, bukan nama kegiatan."""
_SKIP = r"(?:(?:gak?|gk|nggak|ngga|tidak|tdk)\s*(?:usah|perlu)|jangan|jgn|tanpa)"
_NO_NEED = re.compile(rf"\b{_SKIP}\b(?:\s+(?:di)?(?:buka(?:in|kan)?|nyala(?:in|kan)|jalan(?:in|kan)|pake|pakai))?", re.I)
_NO_NEED_WHEN = re.compile(rf"^(.+?)(?:nya)?\s+{_SKIP}(?:\s+(?:di)?(?:buka(?:in|kan)?|nyala(?:in|kan)|jalan(?:in|kan)))?(?:\s+(?:lagi|ya|dong|deh))*\s+(?:kalau|kalo|klo|pas|saat|waktu|tiap|setiap)\s+(.+)$", re.I)
_CLOSE = {"tutup", "tutupin", "close"}
_FILE = re.compile(rf"\.(?:{study.NAMED}|js|ts|app)$", re.I)
_URL = re.compile(r"(?<!@)\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(/[\w./-]*)?(?![\w@])", re.I)
_EMPTY = frozenset("aku gw gue saya kamu mau mo pengen pgn pingin ingin lagi dong donk ya yak nih ni deh yuk ayo sekarang tolong lakuin ngelakuin bentar dulu ah aja waktunya saatnya bisa ada buat untuk lev levian makasih makasi thanks thx sip oke ok".split())
_GLUE = PENGISI - {"tutup", "close"} | SAMBUNG | UMUM | frozenset("juga terus trus lalu habis abis itu langsung sekalian plus kamu tolong maka situs web website halaman ya yaa yah dong deh nih app aplikasi".split())


@dataclass(frozen=True)
class Lesson:
    phrase: str
    """Kegiatan seperti yang ditulis user."""
    steps: tuple[Item, ...]
    unknown: str = ""
    """Kata di bagian langkah yang tidak dikenali. Bila terisi, pelajaran ini belum boleh disimpan."""
    adds: bool = False
    """"Juga": menambah langkah, bukan mengganti."""


def words(phrase: str) -> tuple[str, ...]:
    """Inti kegiatannya, supaya "aku mau nonton anime dong" sama dengan "nonton anime"."""
    return tuple(sorted({t for t, _, _ in tokens(phrase)} - _EMPTY - {",", "&", "+"}))


def addresses(text: str) -> list[tuple[int, Item]]:
    """Alamat situs yang ditulis sendiri oleh user, beserta letaknya."""
    found = []
    for m in _URL.finditer(text):
        address = f"https://{m[1].lower()}{m[2] or ''}"
        if safe_url(address) and not (_FILE.search(m[1]) and not m[2] and "://" not in m[0]):  # "catatan.md" itu file, bukan situs
            found.append((m.start(), Item("situs", address.removeprefix("https://").rstrip("/"), m[1].lower().removeprefix("www."))))
    return found


_FOLDER = re.compile(r"\b(?:folder|direktori)\s+(.+?)(?=\s*(?:[,&+.!]|\b(?:sama|dan|terus|trus|lalu|plus|juga|ya|dong)\b|$))", re.I)
_NAMED_FILE = re.compile(rf"(?:\b(?:file|berkas|dokumen)\s+)?(?<!\S)([^\s,\"'“”‘’]+\.(?:{study.NAMED}))(?!\w)", re.I)
Finder = Callable[..., Item | None]
"""Nama folder, atau file bila argumen keduanya "file", menjadi benda yang benar-benar ada."""


def steps_in(text: str, catalog: Catalog, folder: Finder | None = None) -> tuple[tuple[Item, ...], str]:
    """(benda yang dibuka, kata yang tidak dikenali)."""
    found = addresses(text)
    for m in list(_NAMED_FILE.finditer(text)) if folder else ():
        if file := folder(m[1], "file"):
            found.append((m.start(), file))
            text = text[:m.start()] + " " * len(m[0]) + text[m.end():]
    text = _URL.sub(lambda m: " " * len(m[0]), text)
    for m in list(_FOLDER.finditer(text)) if folder else ():
        if place := folder(m[1]):
            found.append((m.start(), place))
            text = text[:m.start()] + " " * len(m[0]) + text[m.end():]
    spans = match(text, [(k, e) for k in OPENS if k not in ("folder", "file") for e in catalog.of(k)])
    unclear = [text[s:e] for s, e, same in spans if len(same) > 1]
    found += [(s, Item(same[0][0], same[0][1].id, same[0][1].label)) for s, _, same in spans if len(same) == 1]
    rest = [w for w, a, b in tokens(text) if not any(s <= a and b <= e for s, e, _ in spans) and w not in _GLUE and not re.fullmatch(_VERB, w)]
    return tuple(dict.fromkeys(i for _, i in sorted(found, key=lambda f: f[0]))), " ".join(unclear or rest)


def read(text: str, catalog: Catalog, folder: Finder | None = None) -> Lesson | None:
    """Kalimat yang mengajari, atau None bila ini perintah biasa."""
    if len(parts := re.split(r"(?<=[.!?])\s+", text)) > 1 and (said := next((p for p in parts if _SAYS.search(p)), "")):
        text = re.sub(r"^.*?\b(?=(?:kalau|kalo|klo|tiap|setiap)\b)", "", said, flags=re.I)  # ajarannya hanya di kalimat itu, sisanya pembuka
    if _NOT_TEACHING.search(text):
        return None
    if (m := _MEANS.search(text)) and steps_in(m[2], catalog, folder)[0]:
        phrase, rest = m[1], m[2]
    elif m := _TEACH.match(text):
        phrase, rest = m[1], m[2]
    elif m := _WHEN.match(text):
        body = _LEAD.sub("", m[1])
        if _FALLBACK.match(body):
            return None
        # kata "buka" pertama setelah kegiatannya disebut: "minta buka tugas manpro | buka whatsapp juga"
        cut = next((v for v in re.finditer(rf"\b{_VERB}\b", body, re.I) if words(re.sub(rf"\b{_VERB}\b", " ", body[:v.start()], flags=re.I))), None)
        if cut is None:
            return None
        phrase, rest = body[:cut.start()], body[cut.start():]
    else:
        return None
    phrase = (q[1] if (q := re.search(r"[\"'“‘](\w[^\"'“”‘’]*)[\"'”’]", phrase)) else phrase).strip(" ,:.\"'")
    if not words(phrase):
        return None
    steps, unknown = steps_in(rest, catalog, folder)
    if steps and unknown:
        unknown = steps_in(_PURPOSE.sub("", rest), catalog, folder)[1]  # "... buat cari referensi" alasannya, bukan nama app
    return Lesson(wanted(phrase) or phrase, steps, unknown, bool(re.search(r"\bjuga\b|\bsekalian\b|\btambah", rest, re.I)))


_PACKED = re.compile(r"\b(?:paket|mode|rutinitas|shortcut|perintah|kegiatan)\b(?:\s+(?:kerja(?:an)?|app|aplikasi|baru))?\s+(?:(?:pas|buat|untuk|kalau|kalo|namanya|bernama)\s+)*[\"'“‘]?([\w +-]{2,40}?)[\"'”’]?\s*[?.,:;]*\s*(?:yang\s+|yg\s+)?(?:isinya|isi|berisi)\b(?!\s*(?:apa|mana))", re.I)


def packed(text: str) -> tuple[str, str] | None:
    """(nama kegiatan, isinya) dari "bikin paket pas mau gambar, isinya photoshop sama illustrator"."""
    m = _PACKED.search(text)
    if not m or not words(m[1]):
        return None
    return (wanted(m[1]) or m[1]).strip(), re.split(r"[.,;!?]|\b(?:tapi|biar|supaya|soalnya)\b", text[m.end():])[0].strip()


_ASKS_INSIDE = re.compile(r"\b(?:isi(?:nya)?|buka|dibuka|bukain|berisi|muat)\b[^.?!]{0,25}\b(?:apa(?:an)?|mana)\b|\b(?:apa(?:an)?)\s+(?:aja\s+|saja\s+)?(?:isi(?:nya)?|yang\s+(?:di)?buka)\b", re.I)


def asks_inside(text: str) -> bool:
    """"Paket ngedit isinya apa aja?": bertanya, bukan menyuruh membuka."""
    return bool(_ASKS_INSIDE.search(text))


def short_for(word: str, label: str) -> bool:
    """"ps" untuk Photoshop, "ilstr" untuk Illustrator: hurufnya berurutan di salah satu kata namanya, atau inisialnya."""
    word, parts = word.lower(), re.findall(r"[a-z]+", label.lower())
    if len(word) < 2 or word in _GLUE:
        return False

    def runs(part: str) -> bool:
        left = iter(part)
        return part[0] == word[0] and all(c in left for c in word)
    return any(runs(p) for p in parts) or word == "".join(p[0] for p in parts)


def without(text: str, catalog: Catalog) -> Lesson | None:
    """"Kalau main ga usah buka spotify" atau "spotify ga usah kalau main": benda yang tidak lagi ikut dibuka."""
    if m := _WHEN.match(text):
        body = _LEAD.sub("", m[1])
        cut = _NO_NEED.search(body)
        phrase, rest = (body[:cut.start()], body[cut.end():]) if cut else ("", "")
    elif m := _NO_NEED_WHEN.match(text):
        phrase, rest = m[2], m[1]
    else:
        return None
    phrase = phrase.strip(" ,:.\"'")
    steps, unknown = steps_in(rest, catalog)
    return Lesson(wanted(phrase) or phrase, steps) if words(phrase) and steps and not unknown else None


def forget(text: str) -> str | None:
    m = _FORGET.match(text)
    return m[1].strip(" ,.\"'") if m else None


def asks_for_list(text: str) -> bool:
    return bool(_LIST.search(text))


def wanted(text: str) -> str | None:
    """"Aku mau nonton anime" → "nonton anime"."""
    m = _WANT.match(text)
    phrase = re.sub(r"^(?:(?:lakuin|ngelakuin)\s+)+", "", m[1], flags=re.I).strip(" ,.!?\"'") if m else ""
    return phrase if words(phrase) else None


def phrase_key(phrase: str) -> str:
    return "=" + " ".join(words(phrase))


def shown(row: dict[str, Any]) -> str:
    """Isi rutinitas untuk dibaca user. "Juga": ditambahkan ke perintah yang memang sudah jalan."""
    return ("" if row["key"].startswith("=") else "juga ") + ", ".join(s[2] for s in row["steps"])


def key(command: Command) -> str:
    return f"{command.action}:{','.join(sorted(i.id for i in command.items))}"


def commands(steps: Iterable[Item]) -> list[Command]:
    """App dan situs dibuka bersamaan; game paling akhir karena ia mengambil layar."""
    groups: dict[str, list[Item]] = {}
    for item in steps:
        groups.setdefault(OPENS[item.kind], []).append(item)
    result = []
    for action in ("buka_app", "buka_situs", "buka_folder", "buka_proyek", "buka_file", "main_game"):
        items = groups.get(action, [])
        if action == "buka_file":
            result += [Command(action, text=i.id, source="klik") for i in items]
            continue
        result += [Command(action, tuple(items), source="klik")] if items and action in ("buka_app", "buka_situs") else [Command(action, (i,), text=i.label if action == "buka_folder" else "", source="klik") for i in items]
    return result
