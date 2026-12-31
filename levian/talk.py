"""Ingatan satu obrolan: apa yang sudah diucapkan, apa yang tadi dibuka, dan pertanyaan mana yang masih menunggu jawaban."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Any

from levian.actions.work import _MONTHS
from levian.contracts import Item
from levian.memory.db import Memory
from levian.router.steps import Scene, names
from levian.router.timeparse import NAMED_NOT

_QUIET_HOURS = 3
_FRESH_SECONDS = 600
"""Setelah jam segini tidak ada kabar, pesan berikutnya memulai obrolan baru."""
_KEEP = ("id", "status", "steps", "details", "plan", "how", "source", "ms", "opened", "notice")
YES = re.compile(r"(?:ya+|iya+|iyo+|y|yes|yoi|yup|yep|oke?|okay|sip+|gas+|gaskeun|boleh|lanjut(?:in|kan)?|setuju|betul|bener|silakan|jalanin|kerjakan|kerjain|do it|sure)(?:[\s,]+(?:ya|dong|deh|aja|lah|ingat|lanjut(?:in|kan)?|gas|boleh|betul|bener|sekarang|semua(?:nya)?|tutup))*[\s.!]*", re.I)
NO = re.compile(r"(?:g|ga+|gak|ngga+k?|engga+k?|nggak|tidak|jangan|batal(?:in|kan)?|no|nope|cancel)(?:[\s,]+(?:jadi|usah|dulu|deh|dong|ah|aja))*[\s.!]*", re.I)
_DATED = re.compile(r"(?:Senin|Selasa|Rabu|Kamis|Jumat|Sabtu|Minggu), \d")
_DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_ORDER = {w: n for n, group in enumerate((("pertama", "satu", "atas"), ("kedua", "dua"), ("ketiga", "tiga"))) for w in group}


def day_month(moment: datetime) -> str:
    return f"{moment.day} {_MONTHS[moment.month - 1]}"


def full_day(moment: datetime) -> str:
    return f"{_DAYS[moment.weekday()]} {day_month(moment)}"


def _exact(moment: datetime, now: datetime) -> str:
    """"Jumat 1 Jan 23.59 (besok, 29 jam lagi)": hari dan sisa waktunya sudah dihitung, jadi otak tidak perlu menebak."""
    days, hours = (moment.date() - now.date()).days, (moment - now).total_seconds() / 3600
    left = f"{hours * 60:.0f} menit lagi" if 0 <= hours < 1 else f"{hours:.0f} jam lagi" if 0 <= hours < 48 else f"{days} hari lagi" if hours > 0 else "sudah lewat"
    return f"{full_day(moment)} {'akhir hari' if f'{moment:%H%M}' == '2359' else f'{moment:%H.%M}'} ({'hari ini, ' if days == 0 else 'besok, ' if days == 1 else ''}{left})"


class Talk:
    def __init__(self, memory: Memory, now: Callable[[], datetime]) -> None:
        self._memory, self._now = memory, now
        self.chat: int | None = None
        self.recent: tuple[Item, ...] = ()
        self.waiting: dict[str, Any] | None = None
        """Balasan terakhir yang masih punya tombol. Boleh dijawab dengan mengetik."""
        self._deadline = self._opened_at = 0.0
        latest = next(iter(memory.chats(1)), None)
        if latest and datetime.fromisoformat(latest["at"]) > now() - timedelta(hours=_QUIET_HOURS):
            self.open(latest["id"])

    def open(self, chat: int | None) -> None:
        self.chat, self.waiting, self.recent = chat, None, ()
        for row in self._memory.messages(chat) if chat else ():
            if "opened" in row["data"]:
                self.recent = tuple(Item(*i) for i in row["data"]["opened"])

    def hear(self, text: str, role: str = "user") -> None:
        """Mencatat ucapan user, dan memulai obrolan baru bila yang lama sudah lama ditinggal atau sudah dihapus."""
        rows = self._memory.messages(self.chat, 1) if self.chat else []
        if not rows or datetime.fromisoformat(rows[0]["at"]) < self._now() - timedelta(hours=_QUIET_HOURS):
            self.open(None)
            self.chat = self._memory.new_chat(text, self._now())
        self._memory.say(self.chat or 0, role, text, now=self._now())

    def remember(self, opened: list[Item], closed: set[str]) -> None:
        """Arti "yang tadi": yang baru saja dibuka, ditambah yang dibuka beberapa menit sebelumnya, dikurangi yang sudah ditutup."""
        if opened:
            before = self.recent if time.monotonic() - self._opened_at < _FRESH_SECONDS else ()
            self.recent, self._opened_at = tuple(dict.fromkeys((*before, *opened))), time.monotonic()
        self.recent = tuple(i for i in self.recent if i.id not in closed)

    def answer(self, reply: dict[str, Any], life: float) -> dict[str, Any]:
        if self.chat:
            self._memory.say(self.chat, "levian", reply["message"], {k: reply[k] for k in _KEEP if reply.get(k)} | {"opened": [(i.kind, i.id, i.label) for i in self.recent]}, self._now())
        self.waiting = reply if reply["confirm"] or reply["options"] else None
        self._deadline = time.monotonic() + life
        return {**reply, "chat": self.chat}

    def asking(self) -> dict[str, Any] | None:
        """Pertanyaan yang tombolnya masih berlaku."""
        return self.waiting if time.monotonic() < self._deadline else None

    def reply_to_question(self, text: str, known: Iterable[str] = ()) -> str | None:
        """Token tombol yang dimaksud ketikan user, "" bila ia membatalkan, None bila ini pesan baru.

        `known`: nama resmi yang disebut lewat julukan ("yang imk"), kosong bila pesannya sebuah perintah."""
        asked = self.asking()
        if not asked:
            return None
        options = asked["options"]
        offered = asked["status"] != "selesai" or asked["message"].rstrip().endswith("?")  # "oke" sesudah "Kuingat." bukan menekan "Jangan diingat"
        only = asked["confirm"] or (options[0] if len(options) == 1 and offered else None)
        if NO.fullmatch(text):
            return ""
        if only and YES.fullmatch(text):
            return only["token"]
        if not options:
            return None
        if len(options) > 1 and all(_DATED.match(o["label"]) for o in options):  # "Jumat, bukan Sabtu" menjawab pilihan hari
            meant = NAMED_NOT.sub(" ", text).lower()
            if len(hits := [o for o in options if re.search(rf"\b{o['label'].split(',')[0].lower()}\b", meant)]) == 1:
                return hits[0]["token"]
        words = re.findall(r"\w+", text.lower())
        said = [w for w in words if w not in {"yang", "yg", "nomor", "no", "aja", "deh", "dong", "itu", "ke", "saja", "pilih", "si", "nya"}]
        if len(said) == 1:
            place = int(said[0]) - 1 if said[0].isdigit() else _ORDER.get(said[0], -1) if not said[0] == "terakhir" else len(options) - 1
            if 0 <= place < len(options):
                return options[place]["token"]
        named = [o for o in options if any(k.lower() in o["label"].lower() for k in known)]
        if len(named) == 1 and len(options) > 1:
            return named[0]["token"]
        hits = [o for o in options if said and all(w in o["label"].lower() for w in said)]
        return hits[0]["token"] if len(hits) == 1 and len(options) > 1 else None

    def just_said(self, message: str) -> bool:
        """Jawaban Levian sebelum ini memuat hal yang sama."""
        last = next((r["text"] for r in reversed(self._memory.messages(self.chat, 4) if self.chat else []) if r["role"] == "levian"), "")
        return bool(message) and message in last

    def scene(self, visible: tuple[Item, ...], hidden: tuple[Item, ...]) -> Scene:
        rows = self._memory.messages(self.chat, 9) if self.chat else []
        return Scene(visible, hidden, self.recent, " \n".join(r["text"] for r in rows[:-1]))

    def script(self, scene: Scene, known: Iterable[str] = (), memories: Iterable[str] = ()) -> str:
        """Keadaan dan obrolan untuk otak lokal. Tidak pernah dipakai untuk AI luar. `known`: baris tambahan tentang user. `memories`: ingatan lengkap untuk otak tajam, pengganti ringkasannya."""
        memories = list(memories)
        now = self._now()
        days = "; ".join(f"{full_day(day)} = {day:%Y-%m-%d}" for n in range(1, 11) if (day := now + timedelta(days=n)))
        lines = [f"[Keadaan]\nSekarang: {_DAYS[now.weekday()]} {now:%Y-%m-%d %H.%M}. Hari berikutnya: {days}", *known, f"App terbuka: {', '.join(i.label for i in scene.visible) or 'tidak ada'}"]
        if scene.hidden:
            lines.append(f"Di latar: {', '.join(i.label for i in scene.hidden[:12])}")
        if scene.playing:
            lines.append(f"Sedang diputar di Spotify: {scene.playing}")
        if scene.recent:
            lines.append(f"Tadi Levian membuka: {', '.join(i.label for i in scene.recent)}")
        taught = [f"{r['label']} ({', '.join(s[2] for s in r['steps'][:5])})" for r in self._memory.routines() if r["key"].startswith("=")]
        if taught and not memories:
            lines.append(f"Kegiatan yang diajarkan user: {'; '.join(taught[-12:])}")
        tasks = self._memory.tasks()
        near = [f"{t['title']}{f' ({t['course']})' if t['course'] else ''} {_exact(datetime.fromisoformat(t['due']), now)}" for t in tasks[:8]]
        lines.append(f"Tugas tercatat: {'; '.join(near) or 'tidak ada'}{f'; dan {len(tasks) - 8} lagi' if len(tasks) > 8 else ''}. (LMS belum terhubung, jadi yang hanya ada di sana tidak terlihat.)")
        if cards := self._memory.reminders(now)[:5]:
            lines.append(f"Pengingat terpasang: {'; '.join(f'{c['title']} {_exact(datetime.fromisoformat(c['at']), now)}' for c in cards)}")
        if not memories and (facts := self._memory.facts(now)[-40:]):
            lines.append(f"Yang kuingat tentang user: {'; '.join(f['text'].rstrip('.') for f in facts)}"[:4000])
        titles = {t["id"]: t["title"] for t in tasks}
        planned = [f"{b['start'][8:10]}/{b['start'][5:7]} {b['start'][11:16].replace(':', '.')} {titles[b['task']]}" for b in self._memory.blocks() if b["end"] > now.isoformat() and b["task"] in titles]
        if planned:
            lines.append(f"Jadwal mengerjakan tugas: {'; '.join(planned[:6])}")
        talked = self._said(memories)
        if self.waiting and (self.waiting["confirm"] or self.waiting["status"] != "selesai" or self.waiting["message"].rstrip().endswith("?")):
            talked.append(f"(Levian masih menunggu jawaban: {', '.join(o['label'] for o in self.waiting['options']) or names([Item('app', '', s['label']) for s in self.waiting['steps']]) or self.waiting['message'][:120]})")
        # Untuk otak tajam yang besar dan lambat membaca: yang jarang berubah di depan, supaya yang dibaca ulang tiap pesan hanya ekornya.
        return "\n".join([*memories, *talked, *lines] if memories else [*lines, *talked]) + "\n"

    def _said(self, whole: list[str]) -> list[str]:
        """Obrolan sejauh ini. `whole` (otak tajam): awal jendelanya hanya bergeser sekali tiap beberapa pesan."""
        rows = (self._memory.messages(self.chat, 400 if whole else 13) if self.chat else [])[:-1]
        rows = [r for r in (rows[max(0, len(rows) - 6) // 8 * 8:] if whole else rows) if not r["data"].get("lupa")]
        lines = ["[Obrolan]"] if rows else []
        if rows:
            for n, row in enumerate(rows):
                room = 1600 if whole or n >= len(rows) - 2 else 700  # "yang nomor dua tadi" menunjuk isi jawaban terakhir
                notes = [f"{s['label']} {'gagal: ' + s['note'] if s['state'] == 'gagal' else s['state']}" for s in row["data"].get("steps", []) if s["state"] in ("gagal", "selesai")]
                planned = [f"{d['day']} {i['time']} {i['title']}" for d in row["data"].get("plan", []) for i in d["items"]][:6]
                shown = "; ".join((*planned, *row["data"].get("details", [])[:5], *notes))
                lines.append(f"{'Levian' if row['role'] == 'levian' else 'User'}: {row['text'][:room].replace(chr(10), chr(10) + '  ')}" + (f" ({shown[:300]})" if shown else ""))
        return lines
