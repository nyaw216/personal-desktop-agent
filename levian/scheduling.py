"""Bagian mesin yang mengenali obrolan soal jadwal: minta dijadwalkan, mengubah usulnya, atau bertanya hari ini mengerjakan apa."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from levian import planner
from levian.actions import agenda
from levian.actions.base import Context
from levian.contracts import Command
from levian.router import timeparse
from levian.router.resolve import PENGISI
from levian.sources import study
from levian.talk import Talk

_PLAN_WORD = r"(?:jadwal|agenda|timeline|time ?table|rencana|planning|plan)"
_ALREADY = re.compile(r"\b(?:(?:yang|yg|udah|udh|sudah|telah|pernah|barusan|tadi|saya|aku|gue|gw|kamu|anda|lu|lo)\s+)+(?:di|ku|kau)?jadwal(?:in|kan)\b", re.I)
"""Jadwal yang sudah dibuat: "tugas yang telah saya jadwalkan"."""
_ARRANGE = re.compile(rf"\b(?:di|men)?jadwal(?:in|kan)\b|\b(?:susun|atur|bikin|buat|membuat|menyusun|mengatur|merancang|rancang|rapi|tata|ubah|ganti|geser|revisi|perbarui|update)(?:in|kan)?\b(?:\s+\w+){{0,3}}?\s+{_PLAN_WORD}(?:ku|nya)?\b|\breschedule\b|\b(?:di)?(?:atur|susun|bagi)(?:in|kan)?\s+ulang\b|\b(?:enak|baik|mending|bagus|harus|sebaik)(?:nya)?\b.{{0,30}}\b(?:di|ke|ku)?(?:kerja|garap)\w*\b.{{0,12}}\bkapan\b|\bkapan\b.{{0,20}}\b(?:enak|baik|sebaik|harus)(?:nya)?\b.{{0,20}}\b(?:di|ke|ku)?(?:nger|ker|gar)\w+|\b(?:bagi|atur)(?:in|kan)?\s+waktu(?:ku|nya)?\b|\bjadwal\w*\s+ulang\b", re.I)
_MINE = r"\b(?:jadwal(?:ku|nya)|jadwal(?=\s*(?:$|[?.!,]|(?:ada|aku|gue|gw|saya|hari|minggu ini|besok|lusa|malam|malem|senin|selasa|rabu|kamis|jum'?at|sabtu|dong|ya|sih|apa|gimana|ke ?depan|sekarang|tugas|belajar|ngerjain|pengerjaan|(?:kegiatan|acara|agenda)(?:ku|nya)?|(?:ibu|bapak|bunda|ayah)\s+(?:hari|minggu|besok|lusa|senin|selasa|rabu|kamis|jum'?at|sabtu))\b)))"
_SHOW = re.compile(rf"\b(?:lihat|liat|tampil(?:in|kan)|cek|gimana|apa|mana|show|tunjuk(?:in|kan)|buka(?:in)?)\b.*{_MINE}|^\s*{_MINE}|{_MINE}.*\b(?:apa|gimana|mana)\b|"
                   r"\b(?:hari ini|malam ini|malem ini|besok|sekarang|abis ini|habis ini)\b.*\b(?:ngerjain|kerjain|garap|belajar)\b.*\b(?:apa|mana)\b|\b(?:ngerjain|kerjain|garap)\s+(?:yang )?(?:apa|mana)\b.*\b(?:hari ini|malam ini|malem ini|besok|sekarang|dulu)\b", re.I)
_OPINION = re.compile(r"\b(?:me?nurut\w*|mending\w*|sebaik\w*|enak(?:nya|e)?|bagus(?:nya|e)|saran\w*|cape[kq]?|bingung|pusing)\b", re.I)
_PARTS = re.compile(r"[,;.\n]+(?=\s|$)|\b(?:terus|trus|trs|tolong|sekalian|dan tolong)\b", re.I)
_PAPER = re.compile(r"\b(?:gantt|tabel|excel|word|pdf|file|spreadsheet|folder|di google|di internet|kereta|bola|bus|pesawat|film|bioskop|sholat|salat|imsak(?:iyah)?)\b|\b(?:di|dalam|dari)\s+(?:dokumen|berkas)\b", re.I)
"""Jadwal yang bukan pembagian waktu user: dokumen, jadwal bola, jadwal kereta."""
_IDEA = re.compile(r"\b(?:rencana|planning|plan)(?:ku|nya)?\b", re.I)
_RECORDED = re.compile(r"\b(?:tugas\w*|deadline|tenggat|(?:di|ter)?jadwal\w*|agenda\w*|timeline|kerjaan\w*|minggu ini|hari ini|besok|malam ini)\b", re.I)
"""Rencana yang membagi waktu tugas yang tercatat. "Rencana biar lulus dengan nilai A" minta dipikirkan, bukan dijadwalkan."""
_ACCEPT = re.compile(r"(?:(?:oke?|ya+|sip+|nah|gas|udah)[\s,]+)*(?:pak[ae]i?|simp[ae]n|save|terapkan|cocok|mantap|pas|bagus|deal|fix)(?:in|kan)?(?:[\s,]+(?:itu|ini|yang|jadwal(?:nya)?|aja|dong|deh|ya|banget|udah|tuh|semua(?:nya)?))*[\s.!]*", re.I)
_ADDS = re.compile(r"\b(?:di)?(?:tambah|catat|catet|masuk|tulis|ingat|inget|input)(?:in|kan)?\b|\b(?:buka|tutup)(?:in|kan)?\b", re.I)
_DUE = re.compile(r"\b(?:deadline|dl|tenggat|due|(?:di|ke)?kumpul\w*|ngumpul\w*)\b", re.I)
_EXAM = re.compile(r"\b(?:ujian|uts|uas|kuis|quiz|rapat|meeting|sidang)\b", re.I)
_WHY_SO = re.compile(r"\b(?:kenapa|knp|knapa|napa|kok|why|dari mana)\b[^.?!\n]*\b(?:lama|berat|banyak|cepe?t|dikit|segitu|sebentar|jam|duluan|didahulukan)\b", re.I)
_WHY_THERE = re.compile(r"\b(?:kenapa|knp|knapa|napa|kok|why|alasan\w*)\b(?![^.?!]*\b(?:judul|nama)(?:nya)?\b)[^.?!\n]*(?:\b(?:di|ke|na|ku)?taro?h?\b|\b(?:di|ku)?jadwal\w*|\b(?:di)?geser|\bbukan(?:nya)?\b|\b(?:hari|malam|malem|pagi|siang|sore|besok|lusa|senin|selasa|rabu|kamis|jum'?at|sabtu|minggu)\b)", re.I)
_DOING = re.compile(r"\b(?:hari ini|malam ini|malem ini|besok|lusa|sekarang|(?:abis|habis) ini|senin|selasa|rabu|kamis|jum'?at|sabtu|minggu)\b.*\b(?:ngapain|sibuk|ada apa(?:an)?|(?:agenda|acara|kegiatan)(?:ku|nya)? apa|apa (?:aja )?(?:agenda|acara|kegiatan)\w*)\b", re.I)
_ALL = re.compile(r"\b(?:semua(?:nya)?|tugas(?:ku|nya)?|agenda(?:ku|nya)?|belajar(?:ku)?|kerjaan(?:ku)?|deadline|itu|tadi|ulang)\b", re.I)
_FRESH = re.compile(r"\b(?:dari (?:nol|awal)|ulang semua(?:nya)?|reset)\b", re.I)
_NOT_DONE = re.compile(r"\b(?:belum|belom|blm|gak?|nggak|tidak)\s+(?:sempat |sempet |jadi |ke|ku|aku |di)*(?:kerja(?:in|kan)?|sentuh|mulai|garap|belajar)\w*\b|\b(?:skip|kelewat|terlewat|bolong)\b", re.I)
_OTHER = re.compile(r"\b(?:buka|tutup|cari|main|cek|putar|puter|matiin|kunci|hapus|coret|judul|nama)(?:in|kan|nya)?\b|\?\s*$", re.I)

_ELSE = re.compile(rf"\b(?:kok|kenapa)\s+(?:malah|jadi)\b|\b(?:buka|tutup|cari|main|putar|puter|play|matiin|kunci|catat|simp[ae]n)(?:in|kan)?\b(?!\s+(?:\w+\s+)?{_PLAN_WORD})|\bcek(?:in)?\s+(?:\w+\s+)?tugas", re.I)
"""Permintaan lain di pesan yang sama. Kalau ada, seluruh pesannya dibaca otak, supaya tidak ada yang tertelan."""

_NO_NAME = set("semua semuanya agenda agendaku kegiatan kegiatanku aktivitas kerjaan kerjaanku tugasku tugasnya jadwal mulai sampai sampe hari buat bantu bantuannya coba bisa gak nggak bikin oke deh saya anda kamu levian selamat malam pagi "
               "siang sore mohon tolong terima kasih makasih halo hai yaudah belajar ngerjain kerjain ngerjainnya mengerjakan pengerjaan besok lusa apakah melakukannya sekarang nanti ulang lagi lanjut".split())
"""Kata di sekitar permintaan jadwal yang bukan nama acaranya."""


_CALLED = re.compile(r"[\"'“‘](\w[^\"'“”‘’]{2,60})[\"'”’]")
_CHATTER = re.compile(r"\b(?:maaf|mohon|maksud\w*|bantuan\w*|tersebut|acara|sebagai|bukan|makasih|makasi|terima ?kasih|thanks|thank you|thx|nah|nih|oke?|sip+|mantap|levian|lev|halo|hai|eh|target(?:nya)?|selesai|kelar|beres|harus|udah|sudah|jadi|(?:di)?kumpul\w*|deadline(?:nya)?|tenggat(?:nya)?|dl)\b", re.I)


def _on_paper(text: str) -> bool:
    """"Jadwal piket di excel" itu berkas; "jadwal ngerjain laporan di excel" tetap pembagian waktu."""
    return bool(_PAPER.search(re.split(r"\b(?:ngerja|kerja|mengerja|garap|menggarap|nulis|menulis|revisi|nyusun|menyusun)\w*\s+(?!jadwal)", text, maxsplit=1, flags=re.I)[0]))


def _subject(text: str) -> str:
    """Nama pekerjaannya saja: "Nah, sekarang" dan "targetnya besok pagi selesai" tidak menyebut pekerjaan apa pun."""
    for a, b, *_ in sorted(timeparse.find(text), reverse=True):
        text = f"{text[:a]} {text[b:]}"
    left = _CHATTER.sub(" ", _ARRANGE.sub(" ", text))
    return " ".join(w for w in re.findall(r"[\w'./-]+", left) if w.lower() not in PENGISI | _NO_NAME | {"buat", "untuk", "ya", "itu"})


_FOR = re.compile(r"\b(?:buat|untuk|utk)\s+([^,.;:!?\n]+)", re.I)
_RUDE = set("goblok goblog gblg gblk tolol bego budek bodoh anjir anjing anjay njir bangsat tai kampret sialan pliss plis please pls cepet cepetan cepat ngerti fix banget bgt manual persis tepat pokoknya dari sampai mulai pada di hari jam ga gak nggak "
            "tidak set usul otomatis lagi dong ya deh aja saja tolong mohon".split())
_SET = re.compile(r"\b(?:set|setting|pasang|blok|plot|manual)\b", re.I)
_WINDOW = re.compile(r"\b(?:(?:ga|gak|nggak|tidak|ngga)?\s*bisa(?:nya)?|kosong|free|luang|senggang|sempat|sempet|cuma|cuman|hanya|libur\w*|sibuk|kecuali|selain|tiap|setiap|maks\w*|semua(?:nya)?|jangan taruh)\b", re.I)
"""Jam yang menjadi syarat, bukan jam yang sudah pasti."""
_THAT_ONE = re.compile(r"\b(?:acara|tugas|agenda|jadwal|kegiatan|sesi|tenggat|deadline|catatan)(?:nya)?\s+(?:tersebut|itu|tadi|barusan)\b|\b(?:tenggat|deadline|waktu|jam|tanggal|hari)nya\b", re.I)
_FIXES = re.compile(r"\b(?:maksud\w*|bukan|salah|(?:se)?harusnya|mestinya|(?:di)?ubah|(?:di)?ganti|perbaiki|(?:di)?pindah\w*|(?:di)?geser|undur|mundur\w*|maju\w*|revisi|ralat|koreksi|betulkan|benerin)\b", re.I)
_ANOTHER = re.compile(r"\b(?:hapus\w*|coret|batal\w*|baru|tambah\w*|catat|sekalian|terus|kemudian)\b", re.I)


def _deed(text: str) -> str:
    """Pekerjaan yang jamnya disebut, tanpa jam, basa-basi, dan umpatannya. Kosong bila pesannya hanya menyebut jam."""
    for a, b, *_ in sorted(timeparse.find(text), reverse=True):
        text = f"{text[:a]}, {text[b:]}"
    parts = [p for p in re.split(r"[,.;:!?\n]+", _ARRANGE.sub(" , ", text)) if p.strip()]
    for pattern, group in ((planner.WORKING, 0), (_FOR, 1)):
        for part in parts:
            words = m[group].split() if (m := pattern.search(part)) else []
            while words and words[-1].lower() in PENGISI | _RUDE | {"buat", "untuk", "nya"}:
                words.pop()
            if len(words) > (0 if group else 1):
                said = " ".join(words)
                return said.lower() if said.isupper() else said
    return ""


class Scheduling:
    ctx: Context
    talk: Talk
    _lock: Any
    _pending: dict[str, Any]
    _turn: Any
    _start: Callable[[Command, str], dict[str, Any]]
    _take: Callable[..., dict[str, Any]]
    _reply: Callable[..., dict[str, Any]]
    _noted: tuple[int, float] = (0, 0.0)
    """Tugas atau acara yang terakhir dicatat di obrolan ini, dan kapan."""

    def _draft(self) -> tuple[str, Command] | None:
        """(token, usul) jadwal yang belum disetujui. Tetap hidup walaupun user bertanya hal lain dulu."""
        with self._lock:
            waiting = [(t, c) for t, e in self._pending.items() if e.expires > time.monotonic() for c in e.job.commands if c.action == "susun_jadwal" and '"blocks"' in c.text]
        return waiting[-1] if waiting else None

    def _why_so(self, draft: Command, text: str) -> dict[str, Any] | None:
        """"Kok skripsi lama banget?": alasan perkiraannya, dari hitungan yang benar-benar dipakai."""
        if not _WHY_SO.search(text):
            return None
        reasons = json.loads(draft.text)["why"]
        row = agenda._mentioned(self.ctx, text, self.ctx.memory.tasks())
        lines = [reasons[str(row["id"])]] if row and str(row["id"]) in reasons else list(reasons.values())
        return self._reply("ngobrol", "Itu perkiraanku dari jenis tugasnya, bukan hitungan pasti.\n" + "\n".join(lines) + "\nKalau meleset, sebut lamanya, misalnya \"cukup 2 jam\". Jadwalnya langsung kusesuaikan. Kalau sudah cocok, bilang \"oke\".")

    def _arrange(self, text: str) -> dict[str, Any] | None:
        """Menyusun, mengubah, atau menunjukkan jadwal. None bila pesannya bukan soal itu."""
        now, memory = self.ctx.now(), self.ctx.memory
        draft = self._draft()
        if draft and _ACCEPT.fullmatch(text):
            return self._take(draft[0])
        if draft and (told := self._why_so(draft[1], text)):
            return told
        if _WHY_THERE.search(text) and (told := agenda.why_there(self.ctx, draft[1] if draft else None, text)):
            return self._reply("ngobrol", told + (" Kalau usulnya sudah cocok, bilang \"oke\"." if draft else ""))
        if _on_paper(text):
            return None
        if fixed := self._moved(text) or self._fixed(text, bool(draft)):
            return self._start(fixed, text)
        text = self._due_aside(text)
        if draft and not _OTHER.search(text) and self._wish(text):
            return self._start(Command("susun_jadwal", text=agenda.said_after(draft[1], text)), text)
        if one := self._asked_when(text):
            return self._start(one, text)
        if _ELSE.search(text):
            return None
        if self._asks_schedule(text) and not _ADDS.search(text) and not self._one_event(text) and not self._new_work(text) and not self._first_event(text):
            return self._start(Command("susun_jadwal", text=agenda.said_after(Command("susun_jadwal"), text, fresh=bool(_FRESH.search(text)))), text)
        if (_SHOW.search(text) or self._busy(text)) and not (self._sharp and (len(text.split()) > 6 or _OPINION.search(text))):  # otak yang tajam memilihkan, bukan hanya menunjukkan daftar
            day = timeparse.parse(text, now) if any(kind in ("relatif", "hari", "tgl", "bulan") for _, _, kind, _ in timeparse.find(text)) else now if re.search(r"\b(?:malam|malem|sore|siang|pagi) ini|\bsekarang|\b(?:abis|habis) ini", text, re.I) else None
            return self._start(Command("lihat_jadwal", when=day), text)
        ahead = [b for b in memory.blocks() if b["end"] > now.isoformat()]
        if ahead and not _OTHER.search(text) and not _ADDS.search(text) and len(text.split()) <= 14 and planner.mentions_time(text):  # "malam ini aku libur deh" padahal malam ini ada sesi
            off = self._wish(text).rules.off
            if any(datetime.fromisoformat(b["start"]) < end and start < datetime.fromisoformat(b["end"]) for b in ahead for start, end in off):
                return self._start(Command("susun_jadwal", text=agenda.said_after(Command("susun_jadwal"), text)), text)
        if memory.blocks() and _NOT_DONE.search(text) and not _OTHER.search(text) and len(text.split()) <= 12 and memory.drop_past_blocks(now, now - timedelta(days=3)):
            return self._start(Command("susun_jadwal", text=agenda.said_after(Command("susun_jadwal"), "")), text)
        return None

    def _newest(self) -> dict[str, Any] | None:
        """Yang dicatat setengah jam terakhir, tempat ralat "acara tersebut" dan "tenggatnya" menunjuk."""
        return next((t for t in self.ctx.memory.tasks() if t["id"] == self._noted[0]), None) if time.monotonic() - self._noted[1] < 1800 else None

    def _moved(self, text: str) -> Command | None:
        """"Maksud saya acara tersebut tanggal 1 pukul 8, bukan tugas dengan tenggat tanggal 3": yang barusan dicatat diralat, bukan dibuat lagi."""
        if not _THAT_ONE.search(text) or not _FIXES.search(text) or _ANOTHER.search(text) or not (row := self._newest()):
            return None
        said, now = timeparse.NAMED_NOT.sub(" ", text), self.ctx.now()
        when = timeparse.parse(said, now)
        other = agenda._mentioned(self.ctx, said, self.ctx.memory.tasks())
        if not when or when <= now or other and other["id"] != row["id"] or len(timeparse.moments(said)) > 1 or planner.lasting(said):
            return None
        event = planner.is_event(row["title"], row["lasts"])
        title = f"sesi {row['title']}" if not event and re.search(r"\bacara\b|\bbukan\s+(?:sebagai\s+)?(?:tugas|tenggat|deadline)", text, re.I) else row["title"]
        if not timeparse.has_clock(said):
            old = datetime.fromisoformat(row["due"])
            when = when.replace(hour=old.hour, minute=old.minute)
        if odd := timeparse.clash(text, now):
            when = datetime.combine(odd[0] if odd[2] else odd[1], when.time())
        return Command("tambah_tugas", text=title, when=when, lasts=row["lasts"], where=f"ganti {row['id']}") if when > now else None

    def _fixed(self, text: str, drafted: bool) -> Command | None:
        """"Jadwal ngerjain revit dari jam 8 malam sampai jam 3 pagi": jamnya sudah ditentukan user, jadi dicatat persis begitu, bukan dibagi-bagi."""
        lasts, asks, row, told = planner.lasting(text), self._asks_schedule(text), self._newest(), timeparse.NAMED_NOT.sub(" ", text)
        session = bool(row and planner.is_event(row["title"], row["lasts"]))
        if _WINDOW.search(told) or _ADDS.search(told) or _DUE.search(told) or not (asks or lasts and (drafted or session or _SET.search(text))):
            return None
        now, name = self.ctx.now(), _deed(told)
        when = timeparse.parse(text, now) if timeparse.has_clock(text) else None
        if not when or when <= now or not lasts and len(timeparse.moments(text)) > 1:
            return None
        work = [t for t in self.ctx.memory.tasks() if t["due"] > now.isoformat() and not planner.is_event(t["title"], t["lasts"])]
        if work and (agenda._mentioned(self.ctx, text, work) or not name) and not _SET.search(text):
            return None  # tugas yang sudah tercatat dibagi waktunya oleh penyusun jadwal
        again = row if row and session and lasts and (not name or _FIXES.search(text) or drafted or _SET.search(text) or set(study.words(name)) == set(study.words(row["title"].removeprefix("sesi ")))) else None
        if not name and not again:
            return None
        title = again["title"] if again and not name else name if planner.is_event(name) else f"sesi {name}"
        return Command("tambah_tugas", text=title, when=when, lasts=lasts, where=f"ganti {again['id']}" if again else "")

    def _due_aside(self, text: str) -> str:
        """"Jadwalin draf orasi buat besok jam 7" padahal tenggatnya memang itu: yang diulang tenggatnya, bukan syarat jam kerja."""
        for part in filter(None, map(str.strip, _PARTS.split(text))):
            row, at = agenda._mentioned(self.ctx, part, self.ctx.memory.tasks()), timeparse.parse(part, self.ctx.now()) if timeparse.has_clock(part) else None
            if row and at and at.isoformat(timespec="minutes") == row["due"][:16]:
                bare = part
                for a, b, *_ in sorted(timeparse.find(part), reverse=True):
                    bare = f"{bare[:a].rstrip()} {bare[b:].lstrip()}"
                text = text.replace(part, re.sub(r"\s+(?:buat|untuk|pada|di)\s*$", "", bare.strip()))
        return text

    def _busy(self, text: str) -> bool:
        """"Besok aku ngapain aja?" padahal hari itu memang ada isinya. Tanpa isi, itu obrolan biasa."""
        if not _DOING.search(text):
            return False
        days = {d.isoformat() for d in timeparse.days(text, self.ctx.now())} or {self.ctx.now().date().isoformat()}
        return any(b["start"][:10] in days and b["end"] > self.ctx.now().isoformat() for b in self.ctx.memory.blocks()) or any(t["due"][:10] in days and planner.is_event(t["title"], t["lasts"]) for t in self.ctx.memory.tasks())

    def _new_work(self, text: str) -> str:
        """Bagian pesan yang menyebut tugas baru beserta tenggatnya, tanpa permintaan jadwal dan syaratnya. Kosong bila tidak ada."""
        return self._sorted(text)[0]

    def _sorted(self, text: str) -> tuple[str, str]:
        """(tugas baru, permintaan dan syarat jadwal) dari satu pesan."""
        now, kept, rest, fresh = self.ctx.now(), [], [], []
        for part in filter(None, map(str.strip, _PARTS.split(text))):
            days, asks = timeparse.days(part, now), bool(_ARRANGE.search(part))
            known = agenda._mentioned(self.ctx, part, self.ctx.memory.tasks())
            new = bool(timeparse.find(part)) and bool(_DUE.search(part) or not asks and (planner.kind(part) or _EXAM.search(part))) and not (known and any(d.isoformat() == known["due"][:10] for d in days))
            if not asks and planner.read(part, now):
                new = False
            if not known and asks and timeparse.find(part) and (called := _CALLED.search(part)):  # "buat ulang jadwal ngerjain 'Draf Orasi' buat besok jam 7"
                part, new = f"{called[1]} {' '.join(part[a:b] for a, b, *_ in timeparse.find(part))}", True
            fresh += [part] if new else []
            (kept if new or not asks and not planner.read(part, now) else rest).append(part)
        if not fresh or not any(map(_subject, [*kept, *rest])):  # "acara tersebut tanggal 1, bukan tanggal 3" tidak menyebut tugas baru
            return "", text
        named = [p for p in kept if timeparse.find(p) or _subject(p) and not re.match(r"\W*(?:hapus|batal|buang|coret)", p, re.I)] if any(map(_subject, fresh)) else []
        if not named and (what := next((s for p in rest if _ARRANGE.search(p) and (s := _subject(p))), "")):  # "jadwal buat draf orasi, targetnya besok pagi"
            named = [what, *(p for p in kept if timeparse.find(p))]
        return ", ".join(named or kept), ", ".join(rest)

    def _without_request(self, text: str) -> str:
        """Tugas baru dan permintaan menjadwalkan di satu pesan: otak cukup membaca tugasnya, jadwalnya diurus di sini."""
        if not self._asks_schedule(text):
            return text
        if new := self._new_work(text):
            return f"catat {new}"
        if not self._first_event(text):
            return text
        timed = " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if timeparse.find(s))  # salam dan terima kasih di sekitarnya bukan bagian acaranya
        session = "sesi " if re.search(r"\b(?:ngerja|mengerja|garap|menggarap|nulis|menulis|belajar|revisi)\w*", timed or text, re.I) else ""  # terjadi pada jamnya, bukan tenggat
        return f"catat acara {session}{' '.join(re.sub(rf'(?:{_ARRANGE.pattern})(?:\s+(?:buat|untuk)\b)?', ' ', timed if self._first_event(timed) else text, flags=re.I).split())}"

    def _first_event(self, text: str) -> bool:
        """"Bikin jadwal besok, jam 9 sampai 12 riset" padahal belum ada tugas: yang dimaksud satu acara, bukan membagi waktu."""
        if re.search(r"\b(?:semua(?:nya)?|seluruh(?:nya)?|tugasku|tugas(?:-tugas)?\s+(?:yang|saya|aku|gue|gw))\b", text, re.I):
            return False
        if (rules := planner.read(text, self.ctx.now())).off or rules.weekly:
            return False  # "malam ini mau istirahat" itu syarat, bukan acara
        busy = [t for t in self.ctx.memory.tasks() if t["due"] > self.ctx.now().isoformat() and not planner.is_event(t["title"], t["lasts"])]
        spare = re.sub(r"\W+", " ", "".join(c if not any(a <= n < b for a, b, *_ in timeparse.find(text)) else " " for n, c in enumerate(_ARRANGE.sub(lambda m: " " * len(m[0]), text))))
        return not busy and timeparse.has_clock(text) and bool(set(study.words(spare)) - PENGISI - _NO_NAME) and not self._new_work(text)

    def _asked_when(self, text: str) -> Command | None:
        """"Tubes sisop kukerjain kapan aja?" setelah jadwalnya ada."""
        if not re.search(r"\bkapan\b", text, re.I) or not re.search(r"\b\w*(?:kerja|garap|jadwal|sesi)\w*\b", text, re.I):
            return None
        rows = [t for t in self.ctx.memory.tasks() if any(b["task"] == t["id"] and b["end"] > self.ctx.now().isoformat() for b in self.ctx.memory.blocks())]
        row = agenda._mentioned(self.ctx, text, rows)
        return Command("lihat_jadwal", text=str(row["id"])) if row else None

    def _wish(self, text: str) -> agenda.Wish:
        self._turn.emit({"type": "pikir"})
        return agenda.understand(self.ctx, text)

    @staticmethod
    def _asks_schedule(text: str) -> bool:
        return bool(_ARRANGE.search(_ALREADY.sub(" ", text))) and not _on_paper(text) and not (_IDEA.search(text) and not _RECORDED.search(text))

    @staticmethod
    def _one_event(text: str) -> bool:
        """"Jadwalin meeting sama Budi besok jam 3" mencatat satu acara, bukan membagi waktu."""
        return planner.is_event(re.sub(r"jadwal\w*", "", text, flags=re.I)) and timeparse.has_clock(text) and not _ALL.search(text)
