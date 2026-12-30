"""Satu kalimat masuk, satu jawaban jujur keluar."""

from __future__ import annotations

import logging
import secrets
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from nyala.actions import REGISTRY
from nyala.actions.base import ActionError, Context, Outcome
from nyala.brain.local import LocalBrain, LocalUnavailable
from nyala.contracts import ACTIONS, LABELS, Command, Guess, Question
from nyala.privacy.gateway import Blocked, Gateway, Unavailable
from nyala.router.classifier import Router, isian
from nyala.router.resolve import THRESHOLD, resolve

log = logging.getLogger("nyala")
MAX_TEXT = 500
_TOKEN_LIFE = 300

TITLES = {
    "buka_app": "Buka app", "tutup_app": "Tutup app", "jalankan_mode": "Siapkan mode", "main_game": "Main game", "buka_proyek": "Lanjut kuliah atau proyek",
    "buka_file": "Buka file", "buka_situs": "Buka situs", "cek_tugas": "Lihat tugas", "tambah_tugas": "Catat tugas baru", "tandai_selesai": "Tandai tugas selesai",
    "cek_laptop": "Periksa laptop", "ingatkan": "Pasang pengingat", "catat": "Simpan catatan", "cari_file": "Cari file", "status_git": "Cek yang belum disimpan",
    "rapikan_downloads": "Rapikan Downloads", "serahkan_ke_claude": "Serahkan ke Claude Code",
}


@dataclass
class _Pending:
    command: Command
    text: str
    approved: bool
    expires: float
    wrong: str = ""
    """Aksi yang ditebak keliru; terisi bila pilihan ini adalah koreksi user."""
    twin: bool = False
    """Salah satu dari beberapa benda bernama mirip: pilihannya diingat untuk kalimat yang sama."""


@dataclass
class _Past:
    text: str
    action: str


class Engine:
    def __init__(self, ctx: Context, router: Router, brain: LocalBrain, gateway: Gateway) -> None:
        self.ctx, self.router, self.brain, self.gateway = ctx, router, brain, gateway
        self._pending: dict[str, _Pending] = {}
        self._past: dict[int, _Past] = {}
        self._lock = threading.Lock()
        self._working = threading.Lock()

    @property
    def busy(self) -> bool:
        return self._working.locked()

    # Pintu masuk

    def command(self, text: str) -> dict[str, Any]:
        text = " ".join(text.split())[:MAX_TEXT]
        if not text:
            return self._reply("ditolak", "Ketik dulu mau ngapain.")
        return self._guard(text, lambda started: self._understand(text, started))

    def choose(self, token: str) -> dict[str, Any]:
        with self._lock:
            entry = self._pending.pop(token, None)
        if entry is None or entry.expires < time.monotonic():
            return self._reply("ditolak", "Pilihan itu sudah kedaluwarsa. Ketik ulang perintahnya, ya.")
        if entry.wrong:
            self.ctx.memory.correct(entry.text, entry.wrong, entry.command.action)
        if entry.twin and ACTIONS[entry.command.action].permission == "hijau":
            self.ctx.memory.remember_choice(entry.text, entry.command.action, entry.command.items[0].id)
        return self._guard(entry.text, lambda started: self._execute(entry.command, entry.text, started, entry.approved))

    def cancel(self, token: str) -> dict[str, Any]:
        with self._lock:
            self._pending.pop(token, None)
        return self._reply("ditolak", "Oke, tidak jadi.")

    def correct(self, reply_id: int) -> dict[str, Any]:
        """"Bukan itu": tawarkan tebakan lain. Yang dipilih disimpan sebagai data latih."""
        past = self._past.get(reply_id)
        if past is None:
            return self._reply("ditolak", "Jawaban itu sudah terlalu lama. Ketik ulang perintahnya, ya.")
        if self.ctx.memory.forget_choice(past.text):
            return self.command(past.text)  # pilihan lama dilupakan, jadi pertanyaannya muncul lagi
        options = [o for o in self._nearest(past.text) if o[1].action != past.action][:3]
        if not options:
            return self._reply("pilih", "Maaf, salah tangkap. Coba tulis dengan kata lain.")
        return self._reply("pilih", "Maaf, salah tangkap. Maksudmu yang mana?", options=self._offer(options, past.text, wrong=past.action))

    # Memahami

    def _guard(self, text: str, work: Any) -> dict[str, Any]:
        started = time.perf_counter()
        if not self._working.acquire(timeout=0.05):
            return self._reply("ditolak", "Sebentar, perintah sebelumnya belum selesai.")
        try:
            return work(started)
        except ActionError as error:
            return self._reply("ditolak", str(error), text=text, started=started)
        except Exception as error:  # batas terakhir: user tidak boleh melihat layar kosong
            log.error("perintah gagal: %s", type(error).__name__)
            return self._reply("gagal", "Ada yang salah di sisiku dan perintahnya tidak selesai. Coba sekali lagi.", text=text, started=started)
        finally:
            self._working.release()

    def _understand(self, text: str, started: float) -> dict[str, Any]:
        now = self.ctx.now()
        learned = self.ctx.memory.corrected(text)
        guess = self.router.predict(text, self.ctx.catalog, now)
        if learned in ACTIONS:
            guess = replace(guess, action=learned, confidence=1.0)
        if guess.confidence >= THRESHOLD:
            return self._act_on(resolve(guess, text, self.ctx.catalog, now), text, started, guess)
        better = self._think(text)
        if better is not None:
            return self._act_on(resolve(better, text, self.ctx.catalog, now), text, started, better)
        options = self._nearest(text)[:3]
        if options:
            return self._reply("pilih", "Aku belum yakin maksudnya. Yang mana?", options=self._offer(options, text, wrong=guess.action), text=text, started=started, source=guess.source)
        return self._reply("ditolak", "Aku belum paham. Coba tulis dengan kata lain, misalnya \"buka spotify\" atau \"ada tugas apa\".", text=text, started=started)

    def _think(self, text: str) -> Guess | None:
        """Otak AI untuk kalimat yang tidak dikenali. Urutannya mengikuti pilihan user, dan Privat tidak pernah keluar."""
        mode = self.ctx.settings["brain_mode"]
        order = {"privat": ("otak",), "otomatis": ("otak", "haiku"), "haiku": ("haiku", "otak")}[mode]
        for source in order:
            for _ in range(2 if source == "otak" else 1):
                try:
                    answer = self.brain.understand(text) if source == "otak" else self.gateway.understand(text, self.ctx.catalog)
                except (LocalUnavailable, Blocked, Unavailable) as error:
                    log.info("otak %s dilewati: %s", source, type(error).__name__)
                    break
                if answer["aksi"] in LABELS:
                    return Guess(answer["aksi"], answer["target"][:MAX_TEXT], answer["waktu"][:100], 1.0, source)
        return None

    def _act_on(self, found: Command | Question, text: str, started: float, guess: Guess) -> dict[str, Any]:
        if isinstance(found, Command):
            return self._execute(found, text, started, approved=False)
        if found.options:
            twin = len(found.options) > 1 and all(len(c.items) == 1 and c.items[0].kind != "mode" for c in found.options)
            if twin and (known := self.ctx.memory.choice(text)):
                again = next((c for c in found.options if (c.action, c.items[0].id) == known), None)
                if again:
                    return self._execute(again, text, started, approved=False)
            options = [(self._label(c), c) for c in found.options[:3]]
            return self._reply("pilih", found.message, options=self._offer(options, text, twin=twin), text=text, started=started, source=guess.source)
        return self._reply("ditolak" if found.refused else "pilih", found.message, text=text, started=started, source=guess.source)

    def _nearest(self, text: str) -> list[tuple[str, Command]]:
        """Tebakan terdekat yang isinya sudah pasti. Yang belum pasti tidak ditawarkan."""
        now, result = self.ctx.now(), []
        if not self.router.ready:
            return []
        chances, _ = self.router.proba(text, self.ctx.catalog)
        for index in chances.argsort()[::-1][:6]:
            if chances[index] < 0.04:
                break
            action = self.router.labels[index]
            guess = Guess(action, *isian(action, text, self.ctx.catalog))
            found = resolve(guess, text, self.ctx.catalog, now)
            if isinstance(found, Command) and found.action in REGISTRY:
                result.append((self._label(found), found))
        return result

    @staticmethod
    def _label(cmd: Command) -> str:
        what = ", ".join(i.label for i in cmd.items) or cmd.text
        return f"{TITLES[cmd.action]}: {what[:60]}" if what else TITLES[cmd.action]

    def _offer(self, options: list[tuple[str, Command]] | tuple[tuple[str, Command], ...], text: str, approved: bool = False, wrong: str = "", twin: bool = False) -> list[dict[str, str]]:
        result = []
        with self._lock:
            now = time.monotonic()
            self._pending = {k: v for k, v in self._pending.items() if v.expires > now}
            for label, command in options:
                token = secrets.token_urlsafe(18)
                self._pending[token] = _Pending(command, text, approved, now + _TOKEN_LIFE, wrong, twin)
                result.append({"label": label, "token": token})
        return result

    # Menjalankan

    def _execute(self, cmd: Command, text: str, started: float, approved: bool) -> dict[str, Any]:
        action = REGISTRY[cmd.action]
        if ACTIONS[cmd.action].permission == "kuning" and not approved:
            preview = action.preview(self.ctx, cmd)
            token = self._offer([(preview.label, preview.command)], text, approved=True)[0]
            return self._reply("konfirmasi", preview.message, preview.details, confirm=token, text=text, started=started, source=cmd.source, action=cmd.action)
        outcome = action.run(self.ctx, cmd)
        checked = action.verify(self.ctx, cmd, outcome)
        if checked is None:
            message = outcome.failed or "Sudah kucoba, tapi belum berhasil."
            return self._reply("gagal", message, outcome.details, text=text, started=started, source=cmd.source, action=cmd.action)
        return self._reply("selesai", checked.message, checked.details, options=self._offer(checked.options, text), text=text, started=started, source=cmd.source, action=cmd.action)

    def _reply(self, status: str, message: str, details: tuple[str, ...] = (), *, options: list[dict[str, str]] | None = None, confirm: dict[str, str] | None = None,
               text: str = "", started: float | None = None, source: str = "lokal", action: str = "") -> dict[str, Any]:
        ms = int(1000 * (time.perf_counter() - started)) if started else 0
        reply_id = self.ctx.memory.log(text, action, status, source, ms) if text else 0
        if text and action:
            self._past[reply_id] = _Past(text, action)
            for old in sorted(self._past)[:-20]:
                del self._past[old]
        return {"id": reply_id, "status": status, "message": message, "details": list(details), "options": options or [], "confirm": confirm, "source": source, "ms": ms,
                "can_correct": bool(text and action and source != "klik")}


def greeting(now: datetime, name: str) -> str:
    part = "Pagi" if 4 <= now.hour < 11 else "Siang" if 11 <= now.hour < 15 else "Sore" if 15 <= now.hour < 18 else "Malam"
    return f"{part}, {name}." if name else f"Selamat {part.lower()}."
