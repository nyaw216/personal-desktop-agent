"""Bagian mesin yang mengurus pengingat: melihat, membatalkan, dan mengaku bahwa Levian tidak membuka apa pun sendiri di kemudian hari."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from levian import routines
from levian.actions import work
from levian.actions.base import Context
from levian.contracts import Command
from levian.router import timeparse
from levian.router.resolve import PENGISI
from levian.sources import study

_ALARM = r"(?:pengingat|reminder|alarm)(?:ku|nya)?"
_STOP = re.compile(rf"\b(?:batal\w*|hapus\w*|stop|ber?hentii?n?|udahan|jangan|jgn|(?:gak?|gk|nggak|ngga|tidak|tdk)\s*(?:usah|perlu)|matiin|matikan|cabut|copot)\b.*\b(?:{_ALARM}|(?:di|ku)?ing[ae]t(?:in|kan)|(?:di|ku)?ingetin)\b", re.I)
_FORGETTING = re.compile(r"\b(?:jangan|jgn|jan)\s+(?:sampai\s+|sampe\s+)?lupa\b", re.I)
_SHOW = re.compile(rf"\b{_ALARM}\b.*\b(?:apa|berapa|mana)\b|\b(?:apa|berapa|daftar|list|lihat|liat|cek|tampilkan|tampilin|show)\b.*\b{_ALARM}\b|^{_ALARM}\W*$", re.I)
_SETS = re.compile(r"\b(?:pasang|buat|bikin|set|tambah|setel|kasih)(?:in|kan)?\b", re.I)
_NOISE = PENGISI | set("batalin batalkan batal hapus hapusin stop berhenti berenti udahan jangan jgn gausah usah perlu ga gak nggak matiin matikan cabut copot pengingat pengingatnya pengingatku reminder alarm ingetin ingatkan ingatin "
                       "diingetin diingatkan kuingatkan kuingetin lagi lg soal buat untuk tentang yang semua semuanya udah tolong dong ya itu tadi aku saya gw gue".split())
_VERB = re.compile(rf"\b{routines._VERB}\b", re.I)


class Reminding:
    ctx: Context
    _turn: Any
    _start: Callable[..., dict[str, Any]]
    _reply: Callable[..., dict[str, Any]]
    _offer: Callable[..., list[dict[str, str]]]

    def _reminding(self, text: str) -> dict[str, Any] | None:
        """None bila pesannya bukan soal pengingat yang sudah ada."""
        if later := self._not_by_itself(text):
            return later
        if _SHOW.search(text) and not _SETS.search(text) and not _STOP.search(text) and not timeparse.find(text):
            return self._start(Command("cek_tugas", text="pengingat"), text)
        if not _STOP.search(text) or _FORGETTING.search(text):
            return None
        rows = self.ctx.memory.reminders(self.ctx.now())
        wanted = {w.removesuffix("nya") for w in (*study.words(text), *re.findall(r"\w+", text.lower()))} - _NOISE
        hit = [r for r in rows if wanted & set(re.findall(r"\w+", r["title"].lower()))]
        named = bool(re.search(rf"\b{_ALARM}\b", text, re.I))
        if not hit and (wanted and not named or timeparse.find(text)):
            return None  # "ga usah diingetin, kuisnya udah": bukan soal pengingat yang terpasang
        if not rows:
            return self._reply("selesai", "Tidak ada pengingat yang menunggu, jadi tidak ada yang perlu dibatalkan.")
        some = hit or rows
        cancel = [(work.reminder_row(self.ctx, r), Command("tandai_selesai", text=str(r["id"]), source="klik", where="pengingat")) for r in some]
        if len(some) == 1 and (hit or not wanted):
            return self._start(cancel[0][1], text)
        return self._reply("pilih", "Yang mana yang kubatalkan?" if hit or not wanted else "Pengingat itu tidak ada. Maksudmu salah satu ini?", options=self._offer(cancel[:5], text))

    def _not_by_itself(self, text: str) -> dict[str, Any] | None:
        """"Tiap jam 8 pagi buka excel": Levian tidak membuka apa pun tanpa diminta saat itu, tetapi bisa mengingatkan."""
        verb = _VERB.search(text)
        if not verb or work.REMIND.search(text) or not (again := timeparse.every(text, self.ctx.now())):
            return None
        spans = [(a, b) for a, b, *_ in timeparse.find(text)] + [timeparse.repeats(text)[:2]]  # type: ignore[index]
        left = "".join(c if not any(a <= n < b for a, b in spans) else " " for n, c in enumerate(text))
        lead = {w for w in re.findall(r"\w+", left[:verb.start()].lower())} - _NOISE - {"kalau", "kalo", "mulai", "jam", "pukul"}
        if lead:
            return None  # "tiap mau nonton, buka chrome": mengajari rutinitas
        what = " ".join(left[verb.start():].split()).strip(" ,.")
        remind = Command("ingatkan", text=what, when=again[1], source="klik", every=again[0])
        return self._reply("pilih", f"Membuka sesuatu sendiri pada jam tertentu belum bisa kulakukan. Kalau mau, kuingatkan {work.how_often(again[0], again[1])}: {what}.", options=self._offer([("Ya, ingatkan saja", remind)], text))
