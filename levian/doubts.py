"""Memeriksa rencana otak tajam sebelum dijalankan. Yang janggal dikembalikan kepadanya sekali, dengan catatan yang menyebut persis apa yang kurang."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from typing import NamedTuple

from levian.contracts import LESSON, Catalog, Guess, Plan
from levian.router import steps, timeparse

NAMED = re.compile(r"[\"'“‘]([^\"'”’]{1,40})[\"'”’]\s*(?:=|artinya\b|berarti\b|adalah\b)", re.I)
"""Ingatan berbentuk 'sebutan' = artinya."""
_HEAD = re.compile(r"^([^:=\"']{4,60}):\s")
_SWAP = re.compile(r"\b([\w+#.-]{2,30}?)(?:\s*-?\s*(?:nya|ne|e))?\s+(?:(?:tak|di|mau|tolong)\s*)?ganti(?:in|en|kan|nen|no)?\s+(?:(?:jadi|dadi|sama|sm|karo|pake|pakai|ke|dg|dengan|ambek|mbek)\s+)*([\w+#.-]{2,30})\b", re.I)
_CALLED = re.compile(r"\b(?:di)?(?:sebut|nyebut|panggil|manggil|juluk\w*)\w*\s+(si\s+\w+)|\b(si\s+\w+)\s+(?:itu|tu|tuh|iku|ki|kuwi|artine|artinya|maksud\w*|=)(?=\s)(?!\s+(?:apa|opo|siapa|sapa|sopo|yang|yg|sing)\b)", re.I)
_TELLS = re.compile(r"\b(?:bukan|bkn|udu|dudu|maksud\w*|arti\w*|(?:bi|ngomo?)\w*ng|blg|skrg|sekarang|saiki|sebut\w*|nyebut)\b", re.I)
_QUIZ = re.compile(r"\b(?:kuis|quiz|ujian|uts|uas|tes|test)\w*", re.I)
_STUDY = re.compile(r"\b(?:belajar|blajar|sinau|latihan|review|materi|catat\w*|catet\w*|persiapan|paham\w*|mudeng)\b", re.I)
_CHANGES = re.compile(r"\b(?:oper|(?:di)?ganti\w*|(?:di)?tukar\w*|(?:di)?tuker\w*|ijol\w*|(?:di)?pindah\w*|(?:di)?geser\w*|(?:di)?ubah\w*|dimajuin|dimajukan|ngilang|keluar|mundur|diundur|batal|(?:skrg|sekarang|saiki)\s+(?:jd|jadi|dadi|aku|gw|gue)|(?:jd|jadi|dadi)\s+(?:bagian|tugas|punya)\w*)\b", re.I)
"""Yang dulu diceritakan sekarang berubah."""
_STAY_OPEN = re.compile(r"\b(\w{2,}?)(?:-?(?:nya|ne|e))?\s+(?:ga|gak|gk|nggak|ora|ra|jangan|jgn|ojo)\s?(?:usah|perlu)?\s+(?:di)?tutup\w*", re.I)
_REVISES = re.compile(r"\b(?:revisi|ralat|ubah|(?:ga|gak|gk|nggak|ora|ra)\s?(?:usah|perlu)\s+(?:ikut|di\w+)|(?:ga|gak|nggak|ora)\s+ikut\s+lagi)\b", re.I)
_CLAIMS = re.compile(r"\b(?:sudah|udah|barusan)?\s*ku(?:update|perbarui|ubah|ganti|revisi|catat|ingat|simpan)\w*", re.I)
_OPEN_IT = re.compile(r"\bbuk(?:a(?:in|kan|en|no)?|akin)\b", re.I)
CONDITION = re.compile(r"\b(?:kalau|kalo|kalu|klo|klu|jika|bila|nek|lek|lamun|if)\b", re.I)
_NO_OPEN = re.compile(r"\b(?:jangan|jgn|ojo|(?:ga|gak|gk|nggak|ora|ra)\s?(?:usah|perlu|jadi|sido)|cara(?:nya)?|gimana|piye|(?:aku|gw|gue|saya|udah|udh|sudah|wis|tadi|kalau|kalo|klo|nek)\s+(?:\w+\s+){0,3})\s*buk\w*", re.I)
_OPENS = frozenset({"buka_app", "buka_file", "buka_folder", "buka_situs", "buka_proyek", "jalankan_mode", "main_game", "putar_lagu", "cari_file", "baca_file", "cari_web"})
_LISTS = frozenset({"tambah_tugas", "ingatkan", "tandai_selesai", "catat"})
_COMMAND = re.compile(r"\b(?:sandi|perintah|mode|paket|kode|sebutan|rutinitas)\w*", re.I)
_ASKS = re.compile(r"\?|\b(?:apa|opo|siapa|sapa|sopo|ngapain|kenapa|gimana|piye)\b", re.I)
_MISSING = re.compile(r"\b(?:tidak|nggak|gak|ga|enggak)\s+(?:ada|nemu\w*|menemukan|ketemu|kutemukan|tercantum|disebut\w*)\b[^.!?]*\b(?:catat\w*|berkas|file\w*|dokumen|materi|pdf)|\b(?:tidak|nggak|gak|ga|enggak|belum)\s+(?:tahu|tau|punya\s+(?:akses|info\w*|catatan)|bisa\s+(?:hitung|kuhitung|menghitung))|\b(?:catat\w*|berkas|file\w*|dokumen|materi|pdf)\b[^.!?]*\b(?:tidak|nggak|gak|ga|enggak)\s+(?:ada|nemu\w*|menemukan|tercantum|disebut\w*)", re.I)
_CLOSES = re.compile(rf"\b{steps._CLOSING}\b|{steps.CLOSE_IT.pattern}", re.I)
_WANTS = re.compile(r"\b(?:mode|siap(?:in|kan|no)?|gas+|yuk|yok|ayo|kuy|sikat|bukain|buka|jalanin|nyala(?:in|kan))\b", re.I)
_HOPES = re.compile(r"\b(?:mau|mo|pengen|pgn|pingin|ingin|arep|dong)\b", re.I)
_DAYS = ("senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu")
_MONTHS = ("jan", "feb", "mar", "apr", "mei", "jun", "jul", "agu", "sep", "okt", "nov", "des")
_DATED = re.compile(rf"\b({'|'.join(_DAYS)})(?:,|\s+tanggal)?\s+(\d{{1,2}})\s+({'|'.join(_MONTHS)})\w*(?:\s+(\d{{4}}))?", re.I)
_BEFORE = re.compile(r"\b(?:sebelum\w*|sblm\w*|sesudah\w*|setelah\w*|durung\w*|kemarin\w*|lebih awal|h\s?(?:-|min(?:us)?)\s?\d)\b", re.I)
_MIDNIGHT = re.compile(r"\b(?:tengah malam|tengah malem|midnight|0?0[.:]00|24[.:]00|jam 12|jam 24)\b", re.I)
_TEACHES = re.compile(r"\b(?:art(?:i|ine|inya)|maksud(?:e|nya)|(?:kalau|kalo|klo|nek|tiap|setiap)\s+(?:aku|gw|gue|saya)?\s*(?:blg|bilang|ngomong|ngetik|nulis))\b", re.I)
_LEFT_OPEN = re.compile(r"\b(?:jangan|jgn|ojo|(?:ga|gak|gk|nggak|ora|ra)\s?(?:usah|perlu|jadi|sido))\s+(?:di)?tutup\w*|\btutup\w*\s+(?:jangan|jgn)\b", re.I)
_FOCUS = re.compile(r"\b(?:fokus|konsen\w*|(?:peng|meng|ng)?ganggu\w*|distra\w*)\b", re.I)
_FUN = re.compile(r"steam|discord|whatsapp|telegram|epic games|riot|\bea\b|ubisoft|battle\.net|roblox|minecraft|tiktok|instagram|facebook|netflix|youtube|\bline\b|twitter", re.I)
"""Yang mengganggu saat mau fokus. Browser, musik, dan app kerja tidak termasuk."""
_TOP_RESULT = re.compile(r"\bhasil\w*\s+(?:pencarian\w*\s+)?(?:yang\s+|yg\s+)?(?:paling\s+|ter)?(?:atas|pertama)\w*|\bteratas\b", re.I)
_BLIND = re.compile(r"\b(?:tidak|tak|nggak|gak|ga|enggak|belum)\s+(?:bisa|dapat|tahu|tau)\b", re.I)
_NONE = re.compile(r"\b(?:tidak|tak|nggak|gak|ga|enggak|belum)\s+(?:ada|ketemu|nemu\w*|menemukan|kutemukan|bisa)\b", re.I)
_PLAYING = re.compile(r"\b(?:ku|aku\s+|tak\s*)(?:puter|putar|setel|play|nyala)\w*", re.I)
_RESTYLE = re.compile(r"\b(?:\w*santai\w*|kaku\w*|\w*pendek\w*|\w*singkat\w*|\w*ringkas\w*|formal\w*|sopan\w*|lebay|\w*luwes\w*|halus\w*|gaul\w*)\b", re.I)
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
    return steps.unasked(step, text, catalog) and not _tidying(text) and not ((mine := called(text, known)) and _CLOSES.search(mine.inside))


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


_LEAVES = re.compile(r"\b(\w{3,})\s+(?:\w+\s+){0,2}?(?:(?:di)?pindah\w*|keluar|cabut|mundur|ngilang|(?:di)?ganti\w*|resign|ora melu|ga(?:k)? ikut)\b", re.I)
_QUOTED = re.compile(r"\b(?:(?:tak|ku|aku|saya|gw|gue|kita)\s*(?:sebut|nyebut|panggil|manggil)\w*|(?:sebut|panggil)\s+(?:aja|saja|ae|wae)|(?:di)?juluk\w*|(?:di)?namain|tak\s?jenengi)\s+[\"'“‘]([^\"'”’]{2,30})[\"'”’]", re.I)
_SKIPPED = re.compile(r"([\w.]{3,})(?:\s?-?\s?(?:nya|ne|e))?\s+(?:(?:di)?skip|(?:di)?lewat(?:i|in|kan)|(?:ga|gak|gk|nggak|ora|ra)\s?usah|jangan|jgn|ojo)(?:\s+(?:dulu|dl|dlu|sek|sik|ya|yo|aja|wae|deh))*\s*(?=$|[,.;!?]|\b(?:lg|lagi|soal\w*|mergo|karena|krn)\b)|\b(?:tanpa|kecuali|skip)\s+([\w.]{3,})", re.I)
"""Nama yang diminta tidak ikut dibuka: "spotify ne skip", "tanpa spotify"."""


def _forgotten(new: Guess, old: dict[int, str], text: str) -> list[str]:
    """Orang di daftar lama yang hilang dari isi barunya, padahal ia tidak disebut pergi."""
    replaced = [t for n, t in old.items() if f"#{n}" in re.findall(r"#\d+", new.using) or same_list(t, new.target)]
    gone, fresh = {m[1].lower() for m in _LEAVES.finditer(text)}, new.target.lower()
    people = [n for t in replaced if heading(t) for n in re.findall(r"\b[A-Z][a-z]{2,}\b", t.split(":", 1)[1])]
    return [n for n in dict.fromkeys(people) if n.lower() not in fresh and n.lower() not in gone and n.lower() in text.lower()]


def without_skipped(plan: Plan, text: str) -> Plan:
    """"Gas, tapi spotify-nya skip": perintah buatannya dijalankan tanpa yang dilewati."""
    out = {(m[1] or m[2]).lower() for m in _SKIPPED.finditer(text)}
    if not out or not any(s.action in ("buka_app", "buka_situs") for s in plan.steps):
        return plan
    steps_left = []
    for step in plan.steps:
        if step.action in ("buka_app", "buka_situs"):
            kept = [n for n in (p.strip() for p in step.target.split(",")) if not out & set(re.findall(r"\w+", n.lower()))]
            step = replace(step, target=", ".join(kept))
            if not kept:
                continue
        steps_left.append(step)
    return replace(plan, steps=tuple(steps_left))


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


def on_its_day(step: Guess, text: str, now: datetime) -> Guess:
    """Hari yang disebut user mengalahkan tanggal hitungan otak, yang kadang meleset satu hari. Jam 00.00 yang tidak pernah disebut dibuang."""
    if step.action not in ("tambah_tugas", "ingatkan") or not (m := re.match(r"(\d{4}-\d\d-\d\d)(.*)$", step.time.strip())):
        return step
    try:
        wrote = date.fromisoformat(m[1])
    except ValueError:
        return step
    clock = "" if re.fullmatch(r"[T\s]*00[.:]00(?::00)?", m[2]) and not _MIDNIGHT.search(text) else m[2]
    said = timeparse.days(timeparse.NAMED_NOT.sub(" ", text), now)
    near = [d for d in said if abs((d - wrote).days) == 1 and (step.action != "ingatkan" or d < wrote)]  # diingatkan sehari sebelumnya itu wajar, sesudahnya tidak
    day = near[0] if wrote not in said and len(near) == 1 and not _BEFORE.search(text) else wrote
    return step if day == wrote and clock == m[2] else replace(step, time=f"{day}{clock}")


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def misdated(plan: Plan, text: str, now: datetime) -> list[str]:
    """Nama hari dan tanggal yang tidak cocok, di langkah maupun di jawabannya."""
    shown = lambda d: f"{_DAYS[d.weekday()].title()} = {d.day} {_MONTHS[d.month - 1].title()}"  # noqa: E731
    result = [f"{shown(date.fromisoformat(fixed.time[:10]))}, bukan {s.time[8:10].lstrip('0')}" for s in plan.steps if (fixed := on_its_day(s, text, now)).time[:10] != s.time.strip()[:10]]
    for m in _DATED.finditer(plan.say):
        day = next((d for y in ((int(m[4]),) if m[4] else (now.year - 1, now.year, now.year + 1)) if (d := _date(y, _MONTHS.index(m[3].lower()) + 1, int(m[2]))) and (m[4] or d >= now.date() - timedelta(days=60))), None)
        if day and _DAYS[day.weekday()] != m[1].lower() and m[0].lower() not in text.lower():
            result.append(f"{shown(day)}, jadi \"{m[0]}\" keliru")
    return list(dict.fromkeys(result))


def same_again(say: str, before: str, text: str) -> bool:
    """Diminta mengubah gaya tulisannya, tetapi yang ditulis hampir sama dengan sebelumnya."""
    new, old = re.findall(r"\w+", say.lower()), re.findall(r"\w+", before.lower())
    return bool(_RESTYLE.search(text)) and min(len(new), len(old)) > 15 and SequenceMatcher(None, new, old, autojunk=False).ratio() > 0.55


_GO = re.compile(r"\W*(?:(?:iy[aoe]+|y[ao]+h?|ok[ei]*|sip+|siap|mantap|gas+|lanjut|yuk|yok|ayo|kuy|cus+|lev|levian)\W*)+", re.I)
_ABOUT_IT = re.compile(r"\b(?:conto\w*|cat[ae]tan\w*|isi(?:nya|ne)?|bagian\w*|poin\w*|nomor|rumus\w*|itung\w*|hitung\w*|jelas\w*|jelentreh\w*|rinci\w*|detail\w*|maksud\w*|ringkas\w*|halaman|bab|soal\w*)\b", re.I)


def cheer(text: str) -> bool:
    """"Iyo gas": semangat atau persetujuan, tanpa permintaan sendiri."""
    return bool(_GO.fullmatch(text))


def about_the_file(text: str) -> bool:
    """Menyambung berkas yang barusan dibaca: contohnya, rumusnya, nomor duanya."""
    return bool(_ABOUT_IT.search(text)) and not any(p.search(text) for p in (_OPEN_IT, _OTHER_NAME, _NOTES_IT))


_OTHER_NAME = re.compile(r"\.\w{2,4}\b|\b(?:file|berkas|catatan|catetan|slide|modul|ppt|pdf)\s+(?!itu|tadi|nya|ini|kui|iku|mau)\w{3,}", re.I)
"""Menyebut berkas lain."""
_NOTES_IT = re.compile(r"\b(?:(?:ku|di)?ing[ae]t(?:in|kan|no)|cat[ae]t(?:in|kan|en|no)?)\b", re.I)


def _closes_something(text: str) -> bool:
    bare = _LEFT_OPEN.sub(" ", text)
    return bool(_CLOSES.search(bare))


def _tidying(text: str) -> bool:
    """Bukan menyuruh menutup app tertentu, tetapi mau fokus atau hanya menyebut yang jangan ditutup."""
    return not _closes_something(text) and bool(_FOCUS.search(text) or _LEFT_OPEN.search(text))


def calm(plan: Plan, text: str) -> Plan:
    """"Mau fokus, atur laptopku": yang boleh diusulkan untuk ditutup hanya pengganggunya, bukan browser, musik, atau app yang barusan dibuka untuk tugasnya."""
    if not _tidying(text) or not any(s.action == "tutup_app" for s in plan.steps):
        return plan
    kept = []
    for step in plan.steps:
        if step.action == "tutup_app":
            apps, said = [p.strip() for p in step.target.split(",")], set(_flat(text).split())
            named = [n for n in apps if not _LEFT_OPEN.search(text) and set(_flat(n).split()) - {"microsoft", "google", "code"} & said]
            step = replace(step, target=", ".join(n for n in (p.strip() for p in step.target.split(",")) if _FUN.search(n) and not named or n in named))
            if not step.target:
                continue
        kept.append(step)
    return replace(plan, steps=tuple(kept))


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
        if step.action == "ingat" and (missed := _forgotten(step, facts, text)):
            result.append(f"Tidak ada di isi barunya padahal masih anggota: {', '.join(missed)}. Tulis semua orangnya dalam satu ingatan, dengan bagian terbarunya.")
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
    named = {m[1].strip().lower(): m[0] for t in facts.values() if (m := NAMED.match(t))}
    renamed = [m[1] for m in _QUOTED.finditer(text) if not _ASKS.search(text)] + [n for n in named if re.search(rf"\b{re.escape(n)}\b(?:\s+(?:itu|tu|ki))?\s+(?:skrg|sekarang|saiki)\s+(?:buat|untuk|utk|jadi|jd|dadi|nggo|artinya|=)\b", text, re.I)]
    if left := [n for n in dict.fromkeys(renamed) if not any(s.action in ("ingat", LESSON) and n.lower() in f"{s.target} {s.using}".lower() for s in plan.steps)]:
        result.append(f"User memberi arti untuk sebutan '{left[0]}', tetapi belum tersimpan. Pakai langkah ingat (bukan catat), bentuk: '{left[0]}' = nama lengkap bendanya. Jangan membukanya bila tidak diminta.")
    if _OPEN_IT.search(_NO_OPEN.sub(" ", text)) and not saving and plan.say and "?" not in plan.say and not _NONE.search(plan.say) and not any(s.action in _OPENS for s in plan.steps):
        asked = next((c for c in steps.clauses(text) if _OPEN_IT.search(c)), text)
        result.append(f"User minta dibukakan sesuatu di bagian ini: '{asked.strip()[:120]}'. Belum ada langkahnya. "
                      + ("Permintaannya bersyarat: tambahkan langkah bukanya hanya bila syaratnya terpenuhi. Bila tidak terpenuhi, langkah tetap kosong dan sebutkan alasannya." if CONDITION.search(text)
                         else "Yang tadi dibatalkan boleh ia minta lagi. Tambahkan langkah bukanya; jawabanmu yang lain dipertahankan."))
    if saving and _TEACHES.search(text) and _closes_something(text) and not any(_CLOSES.search(_content(s)) for s in saving):
        result.append("Bagian yang ditutup belum ikut tersimpan. Tulis isinya utuh per kelompok, misalnya: buka Word, Chrome; tutup Discord.")
    if any(s.action == "cari_web" for s in plan.steps) and _TOP_RESULT.search(plan.say) and not _BLIND.search(plan.say):
        result.append("Kamu hanya membuka halaman pencariannya dan tidak bisa melihat hasilnya. Jangan menyebut judul atau isi hasil apa pun; katakan itu terus terang, lalu lanjutkan bagian lainnya.")
    if read and not any(s.action in ("baca_file", "cari_file") for s in plan.steps) and _MISSING.search(plan.say):
        result.append(f"Isi berkas {read} yang kamu baca tadi tidak ikut tertulis di sini, jadi jangan menyimpulkan tidak ada. Pakai langkah baca_file: {read}, lalu jawab dari isinya.")
    if any(s.action == "jalankan_mode" and _QUIZ.search(s.target) for s in plan.steps) and (not _QUIZ.search(text) or _STUDY.search(text)):
        result.append("Mode kuis hanya untuk saat MENGERJAKAN kuis, bukan ini. Kalau user mau belajar: baca_file catatan mata kuliahnya dan buka materinya. Kalau ia menyebut mata kuliah setelah mengajari atau memanggil sebuah perintah, jalankan isi perintah itu untuk mata kuliah tersebut.")
    return result


def settled(plan: Plan, text: str, known: Iterable[Taught], catalog: Catalog, manner: bool = False) -> Plan:
    """Yang tetap janggal sesudah diingatkan tidak dijalankan: menutup yang tidak diminta, dan perintah yang tidak pernah disebut. `manner`: pesannya hanya mengatur cara menjawab."""
    plan = without_skipped(plan, text)
    revising = any(_saves(s) for s in plan.steps) and not _CLOSES.search(text)
    kept = tuple(s for s in plan.steps if not (s.action == "tutup_app" and (revising or uninvited(s, text, known, catalog)) or s.action == "jalankan_mode" and not s.target.strip() and plan.say or _stranger(s, text, known) or manner and s.action in ("buka_app", "buka_situs", "jalankan_mode") and not _OPEN_IT.search(text)))
    say = plan.say
    if _PLAYING.search(say) and any(s.action == "buka_app" for s in kept) and not any(s.action == "putar_lagu" for s in kept):  # membuka pemutarnya belum berarti lagunya jalan
        say = " ".join(s for s in re.split(r"(?<=[.!?])\s+", say) if not _PLAYING.search(s))
    return plan if len(kept) == len(plan.steps) and say == plan.say else replace(plan, steps=kept, say=say)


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
