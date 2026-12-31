"""Memeriksa rencana otak tajam sebelum dijalankan. Yang janggal dikembalikan kepadanya sekali, dengan catatan yang menyebut persis apa yang kurang."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import NamedTuple

from levian.contracts import LESSON, Catalog, Guess, Plan
from levian.router import steps

NAMED = re.compile(r"[\"'“‘]([^\"'”’]{1,40})[\"'”’]\s*(?:=|artinya\b|berarti\b|adalah\b)", re.I)
"""Ingatan berbentuk 'sebutan' = artinya."""
_HEAD = re.compile(r"^([^:=\"']{4,60}):\s")
_SWAP = re.compile(r"\b([\w+#.-]{2,30}?)(?:\s*-?\s*(?:nya|ne|e))?\s+(?:(?:tak|di|mau|tolong)\s*)?ganti(?:in|en|kan|nen|no)?\s+(?:(?:jadi|dadi|sama|sm|karo|pake|pakai|ke|dg|dengan|ambek|mbek)\s+)*([\w+#.-]{2,30})\b", re.I)
_CALLED = re.compile(r"\b(?:di)?(?:sebut|nyebut|panggil|manggil|juluk\w*)\w*\s+(si\s+\w+)|\b(si\s+\w+)\s+(?:itu|tu|tuh|iku|ki|kuwi|artine|artinya|maksud\w*|=)(?=\s)(?!\s+(?:apa|opo|siapa|sapa|sopo|yang|yg|sing)\b)", re.I)
_TELLS = re.compile(r"\b(?:bukan|bkn|udu|dudu|maksud\w*|arti\w*|(?:bi|ngomo?)\w*ng|blg|skrg|sekarang|saiki|sebut\w*|nyebut)\b", re.I)
_QUIZ = re.compile(r"\b(?:kuis|quiz|ujian|uts|uas|tes|test)\w*", re.I)
_STUDY = re.compile(r"\b(?:belajar|blajar|sinau|latihan|review|materi|catat\w*|catet\w*|persiapan|paham\w*|mudeng)\b", re.I)
_CHANGES = re.compile(r"\b(?:oper|ganti\w*|tukar\w*|tuker\w*|ijol\w*|pindah\w*|ngilang|keluar|mundur|diundur|batal|(?:skrg|sekarang|saiki)\s+(?:jd|jadi|dadi|aku|gw|gue)|(?:jd|jadi|dadi)\s+(?:bagian|tugas|punya)\w*)\b", re.I)
"""Yang dulu diceritakan sekarang berubah."""
_STAY_OPEN = re.compile(r"\b(\w{2,}?)(?:-?(?:nya|ne|e))?\s+(?:ga|gak|gk|nggak|ora|ra|jangan|jgn|ojo)\s?(?:usah|perlu)?\s+(?:di)?tutup\w*", re.I)
_REVISES = re.compile(r"\b(?:revisi|ralat|ubah|(?:ga|gak|gk|nggak|ora|ra)\s?(?:usah|perlu)\s+(?:ikut|di\w+)|(?:ga|gak|nggak|ora)\s+ikut\s+lagi)\b", re.I)
_CLAIMS = re.compile(r"\b(?:sudah|udah|barusan)?\s*ku(?:update|perbarui|ubah|ganti|revisi|catat|ingat|simpan)\w*", re.I)
_OPEN_IT = re.compile(r"\bbuk(?:a(?:in|kan|en|no)?|akin)\b", re.I)
_NO_OPEN = re.compile(r"\b(?:jangan|jgn|ojo|(?:ga|gak|gk|nggak|ora|ra)\s?(?:usah|perlu|jadi|sido)|cara(?:nya)?|gimana|piye|(?:aku|gw|gue|saya|udah|udh|sudah|wis|tadi|kalau|kalo|klo|nek)\s+(?:\w+\s+){0,3})\s*buk\w*", re.I)
_OPENS = frozenset({"buka_app", "buka_file", "buka_folder", "buka_situs", "buka_proyek", "jalankan_mode", "main_game", "putar_lagu", "cari_file", "baca_file", "cari_web"})
_LISTS = frozenset({"tambah_tugas", "ingatkan", "tandai_selesai", "catat"})
_COMMAND = re.compile(r"\b(?:sandi|perintah|mode|paket|kode|sebutan|rutinitas)\w*", re.I)
_ASKS = re.compile(r"\?|\b(?:apa|opo|siapa|sapa|sopo|ngapain|kenapa|gimana|piye)\b", re.I)
_MISSING = re.compile(r"\b(?:tidak|nggak|gak|ga|enggak)\s+(?:ada|nemu\w*|menemukan|ketemu|kutemukan|tercantum|disebut\w*)\b[^.!?]*\b(?:catat\w*|berkas|file\w*|dokumen|materi|pdf)|\b(?:tidak|nggak|gak|ga|enggak|belum)\s+(?:tahu|tau|punya\s+(?:akses|info\w*|catatan)|bisa\s+(?:hitung|kuhitung|menghitung))|\b(?:catat\w*|berkas|file\w*|dokumen|materi|pdf)\b[^.!?]*\b(?:tidak|nggak|gak|ga|enggak)\s+(?:ada|nemu\w*|menemukan|tercantum|disebut\w*)", re.I)
_CLOSES = re.compile(rf"\b{steps._CLOSING}\b|{steps.CLOSE_IT.pattern}", re.I)
_WANTS = re.compile(r"\b(?:mode|siap(?:in|kan|no)?|gas+|yuk|yok|ayo|kuy|sikat|bukain|buka|jalanin|nyala(?:in|kan))\b", re.I)
_HOPES = re.compile(r"\b(?:mau|mo|pengen|pgn|pingin|ingin|arep|dong)\b", re.I)
_VENTS = re.compile(r"\b(?:pusing|mumet|cape[kq]?|capai|suntuk|bosen|bosan|stres+|kesel|lelah|penat)\b", re.I)


class Taught(NamedTuple):
    """Perintah buatan user yang terakhir dibicarakan, dan isinya sekarang."""
    name: str
    inside: str


def _flat(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _said(name: str, text: str) -> bool:
    words = set(re.findall(r"\w+", name.lower())) - {"mode", "perintah", "paket", "kalau", "aku", "dan"}
    return not words or any(w in text.lower() for w in words)


def _saves(step: Guess) -> bool:
    return step.action == LESSON or step.action == "ingat" and bool(NAMED.search(step.target))


def _content(step: Guess) -> str:
    return step.using if step.action == LESSON else step.target


def heading(fact: str) -> str:
    """"Kelompok Manpro" dari "Kelompok Manpro: Dimas (WBS), ...". Kosong bila bukan daftar."""
    return m[1].strip().lower() if (m := _HEAD.match(fact)) else ""


def same_list(old: str, new: str) -> bool:
    """Daftar yang sama dalam versi baru: judulnya sama dan isinya masih berbagi. "Preferensi: ..." yang isinya hal lain adalah ingatan lain."""
    body = lambda fact: {w for w in _flat(fact.split(":", 1)[1]).split() if len(w) > 2}  # noqa: E731
    return bool(heading(old)) and heading(old) == heading(new) and len(body(old) & body(new)) >= 2


def _stranger(step: Guess, text: str, known: Iterable[Taught]) -> bool:
    """Perintah yang namanya tidak disebut di pesan ini dan belum pernah diajarkan."""
    return step.action == LESSON and not _said(step.target, text) and not any(_flat(step.target) == _flat(k.name) for k in known)


def called(text: str, known: Iterable[Taught]) -> Taught | None:
    """Perintah buatan yang disebut di pesan ini sendiri."""
    return last_taught([text], known)


def uninvited(step: Guess, text: str, known: Iterable[Taught], catalog: Catalog) -> bool:
    """Menutup app yang tidak diminta. Menutup yang memang bagian dari perintah buatannya bukan itu."""
    return steps.unasked(step, text, catalog) and not ((mine := called(text, known)) and _CLOSES.search(mine.inside))


def _dropped(new: Guess, old: dict[int, str], text: str) -> list[str]:
    """Bagian daftar lama yang tidak disinggung pesan ini, tetapi hilang atau berubah di isi barunya."""
    numbers = {int(n) for n in re.findall(r"#(\d+)", new.using)}
    replaced = [t for n, t in old.items() if n in numbers or same_list(t, new.target)]
    said, fresh = _flat(text).split(), _flat(new.target)
    parts = [p.strip(" .") for t in replaced if heading(t) for p in re.split(r"[,;]|\bdan\b", t.split(":", 1)[1])]
    return [p for p in parts if _flat(p) and _flat(p) not in fresh and not any(len(w) > 2 and any(s.startswith(w) for s in said) for w in _flat(p).split())]


def asks(text: str) -> bool:
    """Bertanya tentang ajarannya, bukan mengajari: "kalau aku bilang kebut, biasanya kamu ngapain?"."""
    return bool(re.search(r"\bngapain\b|\b(?:apa|opo)(?:\s+(?:aja|saja|sih|to|ya|yang|yg))?\s*\?*\s*$|\bisi(?:nya|ne)\s+(?:apa|opo)\b", text, re.I))


def _outdated(plan: Plan, facts: dict[int, str]) -> list[int]:
    """Ingatan yang membahas hal yang sama dengan yang mau disimpan, tetapi tidak ikut diganti."""
    words = lambda t: {w for w in _flat(t).split() if len(w) > 3}  # noqa: E731
    new = [s for s in plan.steps if s.action == "ingat" and not NAMED.search(s.target)]
    if not new or any("#" in s.using for s in new):
        return []
    return [n for n, t in facts.items() if not NAMED.match(t) and any(len(words(t) & words(s.target)) >= 2 for s in new)][-4:]


def _about(last: Taught, text: str) -> bool:
    """Yang direvisi memang perintah buatan itu, bukan tugas atau hal lain."""
    said = set(_flat(text).split())
    return bool(_COMMAND.search(text)) or _said(last.name, text) or any(set(_flat(i).split()) & said for i in re.split(r"[,;]", last.inside))


def claims(say: str) -> bool:
    """Mengaku sudah menyimpan atau mengubah sesuatu."""
    return bool(_CLAIMS.search(say))


def notes(plan: Plan, text: str, facts: dict[int, str], last: Taught | None, read: str = "", known: Iterable[Taught] = ()) -> list[str]:
    """Catatan untuk otak tentang ajaran, sebutan, dan mode. `read`: berkas yang terakhir dibaca, bila isinya belum dilihat lagi untuk pesan ini. Kosong bila rencananya wajar."""
    result, saving = [], [s for s in plan.steps if _saves(s)]
    swap = next((m for m in _SWAP.finditer(text) if last and m[1].lower() in last.inside.lower()), None)
    strange = [s for s in saving if _stranger(s, text, known) or last and s.action == LESSON and not _said(s.target, text) and not _said(s.target, last.name)]
    if last and (swap or strange or _REVISES.search(text) and _about(last, text) and not any(s.action in _OPENS | _LISTS for s in plan.steps)) and not any(_said(last.name, _flat(s.target)) and (not swap or swap[2].lower() in _content(s).lower() and swap[1].lower() not in _content(s).lower()) for s in saving):
        change = f"{swap[1]} diganti {swap[2]}, selebihnya sama. " if swap else ""
        result.append(f"Yang sedang diubah user adalah perintah buatannya '{last.name}', yang sekarang isinya: {last.inside}. {change}Simpan lagi '{last.name}' dengan isi barunya yang utuh, jangan mengubah perintah atau mode lain.")
    elif strange:
        result.append(f"Pesan ini tidak menyebut perintah bernama '{strange[0].target}', jadi jangan disimpan. Kalau yang diminta soal cara menjawab atau fakta lain, pakai langkah ingat dengan aturan utuhnya.")
    for step in plan.steps:
        if step.action == "ingat" and (lost := _dropped(step, facts, text)):
            result.append(f"Bagian ini tidak disinggung user, jadi harus tetap tertulis persis sama di isi barunya: {'; '.join(lost[:6])}. Orang baru hanya mewarisi bagian orang yang ia gantikan.")
    if _CHANGES.search(text) and (old := _outdated(plan, facts)):
        result.append(f"Ingatan lama tentang hal yang sama: {'; '.join(f'#{n} {facts[n]}' for n in old)}. Yang isinya sudah tidak berlaku harus diganti: tulis keadaan barunya yang utuh dengan isian dengan: nomor lamanya. Yang masih benar biarkan.")
    for out in _STAY_OPEN.finditer(text):
        if any(re.search(rf"\bbuka\b[^;]*\b{re.escape(out[1])}\b", _content(s), re.I) for s in saving) and not (last and re.search(rf"\bbuka\b[^;]*\b{re.escape(out[1])}\b", last.inside, re.I)):
            result.append(f"{out[1]} tidak usah ditutup artinya dihapus dari bagian tutup saja. Jangan memindahkannya ke bagian buka.")
    known = _flat(" ".join((*facts.values(), *(f"{s.target} {s.using}" for s in plan.steps if s.action in ("ingat", LESSON)))))
    fresh = _flat(" ".join(f"{s.target} {s.using}" for s in plan.steps if s.action in ("ingat", LESSON)))
    if not _ASKS.search(text) and (missing := [n for m in _CALLED.finditer(text) if (m[1] or _TELLS.search(text)) and (n := _flat(m[1] or m[2])) not in (fresh if m[1] else known)]):
        result.append(f"User memberi tahu arti sebutan yang belum tersimpan: {', '.join(dict.fromkeys(missing))}. Tambahkan satu langkah ingat untuk masing-masing, bentuk: 'sebutannya' = artinya.")
    if _OPEN_IT.search(_NO_OPEN.sub(" ", text)) and not saving and plan.say and "?" not in plan.say and not any(s.action in _OPENS for s in plan.steps):
        asked = next((c for c in steps.clauses(text) if _OPEN_IT.search(c)), text)
        result.append(f"User minta dibukakan sesuatu di bagian ini: '{asked.strip()[:120]}'. Belum ada langkahnya. Yang tadi dibatalkan boleh ia minta lagi. Tambahkan langkah bukanya; jawabanmu yang lain dipertahankan.")
    if read and not any(s.action in ("baca_file", "cari_file") for s in plan.steps) and _MISSING.search(plan.say):
        result.append(f"Isi berkas {read} yang kamu baca tadi tidak ikut tertulis di sini, jadi jangan menyimpulkan tidak ada. Pakai langkah baca_file: {read}, lalu jawab dari isinya.")
    if any(s.action == "jalankan_mode" and _QUIZ.search(s.target) for s in plan.steps) and (not _QUIZ.search(text) or _STUDY.search(text)):
        result.append("Mode kuis hanya untuk saat MENGERJAKAN kuis, bukan ini. Kalau user mau belajar: baca_file catatan mata kuliahnya dan buka materinya. Kalau ia menyebut mata kuliah setelah mengajari atau memanggil sebuah perintah, jalankan isi perintah itu untuk mata kuliah tersebut.")
    return result


def settled(plan: Plan, text: str, known: Iterable[Taught], catalog: Catalog, manner: bool = False) -> Plan:
    """Yang tetap janggal sesudah diingatkan tidak dijalankan: menutup yang tidak diminta, dan perintah yang tidak pernah disebut. `manner`: pesannya hanya mengatur cara menjawab."""
    revising = any(_saves(s) for s in plan.steps) and not _CLOSES.search(text)
    kept = tuple(s for s in plan.steps if not (s.action == "tutup_app" and (revising or uninvited(s, text, known, catalog)) or s.action == "jalankan_mode" and not s.target.strip() and plan.say or _stranger(s, text, known) or manner and s.action in ("buka_app", "buka_situs", "jalankan_mode") and not _OPEN_IT.search(text)))
    return plan if len(kept) == len(plan.steps) else replace(plan, steps=kept)


def only_a_story(plan: Plan, text: str) -> bool:
    """"Mumet habis kuis, dolanan sebentar ah": bercerita, belum meminta apa pun. Menyiapkannya cukup ditawarkan."""
    if _HOPES.search(text) and not _VENTS.search(text):
        return False
    return bool(plan.steps) and all(s.action == "jalankan_mode" and s.target.strip() for s in plan.steps) and len(text.split()) > 4 and not _WANTS.search(text) and not steps.asked(text)


def last_taught(spoken: Iterable[str], known: Iterable[Taught]) -> Taught | None:
    """Perintah buatan yang paling baru disebut. `spoken`: ucapan user dari yang terbaru."""
    known = sorted(known, key=lambda k: -len(k.name))
    for text in spoken:
        said = f" {_flat(text)} "
        if hit := next((k for k in known if (bare := " ".join(w for w in _flat(k.name).split() if w != "mode")) and f" {bare} " in said), None):
            return hit
    return None
