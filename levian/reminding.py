"""Bagian mesin yang mengurus ingatan user: pengingat, catatan, dan tugas yang katanya sudah disuruh catat tetapi tidak ada."""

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
from levian.talk import Talk

_ALARM = r"(?:pengingat|reminder|alarm)(?:ku|nya)?"
_REMINDING = rf"(?:{_ALARM}|(?:di|ku)?ing[ae]t(?:in|kan))"
_STOP = re.compile(rf"\b(?:batal\w*|hapus\w*|stop|ber?hentii?n?|udahan|matiin|matikan|cabut|copot)\b[^.?!;]*\b{_REMINDING}\b|\b(?:jangan|jgn|(?:gak?|gk|nggak|ngga|tidak|tdk)\s*(?:usah|perlu))\s+(?:(?!cek|coba|lihat|liat|periksa)\w+\s+){{0,2}}{_REMINDING}\b", re.I)
"""Pembatalan harus menunjuk pengingatnya di kalimat yang sama: "jangan ngaco dong. coba cek pengingatku" bukan pembatalan."""
_FORGETTING = re.compile(r"\b(?:jangan|jgn|jan)\s+(?:sampai\s+|sampe\s+)?lupa\b", re.I)
_SHOW = re.compile(rf"\b{_ALARM}\b.*\b(?:apa|berapa|mana)\b|\b(?:apa|berapa|daftar|list|lihat|liat|cek|tampilkan|tampilin|show)\b.*\b{_ALARM}\b|^{_ALARM}\W*$", re.I)
_SETS = re.compile(r"\b(?:pasang|buat|bikin|set|tambah|setel|kasih)(?:in|kan)?\b", re.I)
_NOISE = PENGISI | set("batalin batalkan batal hapus hapusin stop berhenti berenti udahan jangan jgn gausah usah perlu ga gak nggak matiin matikan cabut copot pengingat pengingatnya pengingatku reminder alarm ingetin ingatkan ingatin "
                       "diingetin diingatkan kuingatkan kuingetin lagi lg soal buat untuk tentang yang semua semuanya udah tolong dong ya itu tadi aku saya gw gue".split())
_LOOK = r"(?:cek|periksa|lihat|liat|buka|baca|tampil|tunjuk|cari|kasih\s+liat)(?:in|kan)?"
_NOTES = re.compile(rf"\b{_LOOK}\b.*\bcatatan(?:ku|mu|nya)?\b|\bcatatan(?:ku|mu|nya)?\b.*\b(?:apa|mana)\b|\b(?:apa|mana)\b.*\bcatatan(?:ku|mu)\b", re.I)
_NOTE_NOISE = _NOISE | set("cek periksa lihat liat buka bukain baca bacain tampilkan tampilin tunjukin cari cariin catatan catatanku catatanmu catatannya isi isinya apa aja saja mana lu lo kamu levian coba kan td tadi udah udh sudah dh pernah kasih "
                           "ada semua mu ku gue gw biar inget ingat gimana sih lah kok perintah file folder documents".split())
_SAID_BEFORE = re.compile(r"\b(?:tadi|td|kan|udah|udh|dah|sudah|telah|baru\s+saja|barusan|sebelumnya)\b[^.?!]{0,45}\b(?:di|ku|me|men|mem)?(?:suruh|minta|instruksi\w*|bilang|catat|catet|catetin|catatin|jadwal(?:in|kan)|masuk(?:in|kan)|tambah(?:in|kan)|pesan)\b", re.I)
_LOST = re.compile(r"\b(?:kok|masa|masak|kenapa|knp|mengapa|mana|ilang|hilang|lupa|kosong|gaada|(?:gak?|nggak|ngga|tidak|tdk|belum|blm)\s+(?:ada|muncul|ke?catat|tercatat|kesimpen|tersimpan|masuk)|(?:cek|periksa|cari|lihat|liat)\w*\s+(?:lagi|kembali|ulang))\b", re.I)
_PLANNING = re.compile(r"\b(?:belum|blm|gak?|nggak|tidak)\s+(?:di|ke|ter)?jadwal(?:in|kan)\b", re.I)
"""Yang ditagih penyusunan jadwalnya, bukan catatannya."""
_KEPT_THING = re.compile(r"\b(?:tugas|jadwal|agenda|acara|pengingat|deadline|tenggat|catat|catet)\w*", re.I)
_VERB = re.compile(rf"\b{routines._VERB}\b", re.I)


class Reminding:
    ctx: Context
    _turn: Any
    _start: Callable[..., dict[str, Any]]
    _reply: Callable[..., dict[str, Any]]
    _offer: Callable[..., list[dict[str, str]]]
    _meant: Callable[[str], Command | None]
    talk: Talk

    def _recover(self, text: str) -> dict[str, Any] | None:
        """"Tadi kan udah kusuruh catat, kok kosong?": cari pesan yang dimaksud, akui kalau belum masuk, dan tawarkan mencatatnya. None bila bukan teguran seperti itu."""
        if _PLANNING.search(text) or not (_SAID_BEFORE.search(text) and _LOST.search(text) and _KEPT_THING.search(text)):
            return None
        now, memory = self.ctx.now(), self.ctx.memory
        kept = [set(study.words(r["title"])) for r in (*memory.tasks(), *memory.reminders(now))]
        before = [m["text"] for m in memory.messages(self.talk.chat, 24) if m["role"] == "user" and m["text"] != text] if self.talk.chat else []
        for said in (*reversed(before), text):
            if not (at := timeparse.parse(said, now)) or at <= now or not timeparse.find(said) or not (_KEPT_THING.search(said) or work.REMIND.search(said)):
                continue
            words = set(study.words(said))
            if any(k and len(k & words) * 2 >= len(k) for k in kept):
                return self._start(Command("cek_tugas"), text)  # ternyata ada; daftarnya sekalian memuat pengingat
            if found := self._meant(said):
                return self._reply("pilih", "Maaf, yang itu belum masuk ke daftar tugasku. Ini yang kutangkap dari pesanmu. Kucatat sekarang?", options=self._offer([(f"Catat {found.text}, {work.when(found.when, now)}", found)], text))
        return None

    def _notes(self, text: str) -> dict[str, Any] | None:
        """"Cek catatan soal wifi": isi catatan yang pernah dititipkan ke Levian. None bila yang dimaksud berkas milik user sendiri."""
        if not _NOTES.search(text) or work.REMIND.search(text) and not re.search(r"\bcatatan", text, re.I):
            return None
        lines = work.notes(self.ctx)
        wanted = {w.removesuffix("nya") for w in re.findall(r"\w+", text.lower())} - _NOTE_NOISE
        hit = [n for n in lines if wanted & set(re.findall(r"\w+", n.lower()))] if wanted else lines
        if not hit:
            return None if wanted or re.search(r"\bfile\b", text, re.I) else self._reply("ngobrol", "Belum ada catatan. Bilang saja, misalnya \"catat ide lomba: aplikasi kasir\".")
        return self._reply("selesai", f"{len(hit)} catatan{' yang cocok' if wanted else ''}{', ini yang terbaru' if len(hit) > 8 else ''}.", tuple(reversed(hit[-8:])))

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
