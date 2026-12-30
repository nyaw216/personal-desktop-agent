"""Satu kalimat masuk, satu jawaban jujur keluar."""

from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from levian import routines
from levian.actions import REGISTRY, work
from levian.actions.base import ActionError, Context, Outcome
from levian.brain.local import LocalBrain, LocalUnavailable
from levian.contracts import ACTIONS, LABELS, Command, Guess, Item, Question
from levian.privacy import red
from levian.privacy.gateway import Blocked, Gateway, Unavailable
from levian.privacy.providers import ALL as PROVIDERS
from levian.router import timeparse
from levian.router.classifier import Router, isian
from levian.router.resolve import THRESHOLD, resolve

log = logging.getLogger("levian")
# AI luar belum terbukti salah jalannya di bawah 2% (docs/HASIL_UJI.md), jadi selain membaca, ia menunggu satu klik.
_READS = frozenset({"cek_tugas", "cek_laptop", "status_git", "cari_file"})
_HI = r"hai+|halo+|hallo|hello|hei|hey|hi|oi|yo|eh|oke?|(?:selamat )?(?:pagi|siang|sore|malam)"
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
class _Lesson:
    key: str
    label: str
    steps: tuple[Item, ...]
    expires: float
    run: bool
    """Langsung dijalankan setelah disimpan: user mengajarkannya di tengah kegiatan."""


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
        self._lessons: dict[str, _Lesson] = {}
        self._learning: tuple[str, float] | None = None
        self._unfinished: tuple[str, str, str, float] | None = None
        """(kalimat, aksi, yang kurang, batas waktu): pertanyaan "Kapan?" yang menunggu jawaban."""
        self._outside_error = ""

    @property
    def busy(self) -> bool:
        return self._working.locked()

    # Pintu masuk

    def command(self, text: str) -> dict[str, Any]:
        text = " ".join(text.split())[:MAX_TEXT]
        if not text:
            return self._reply("ditolak", "Ketik dulu mau ngapain.")
        text, social = called(text)
        if social:
            return self._chat(social)
        return self._guard(text, lambda started: self._teach(text, started) or self._understand(text, started))

    def _chat(self, social: str) -> dict[str, Any]:
        if social == "tutup kartu":
            cards = self.ctx.memory.due_cards(self.ctx.now())
            for card in cards:
                self.ctx.memory.close_card(card["id"])
            return self._reply("selesai", "Pengingatnya kututup." if cards else "Tidak ada pengingat yang sedang tampil.")
        if social == "bantuan":
            return self._reply("selesai", "Ketik seperti ngobrol. Yang bisa kulakukan:", _ABILITIES)
        if social == "terima kasih":
            return self._reply("selesai", "Sama-sama. Panggil saja kalau butuh lagi.")
        now = self.ctx.now()
        near = [t for t in self.ctx.memory.tasks() if datetime.fromisoformat(t["due"]) - now < timedelta(days=3)][:3]
        details = tuple(f"{t['title']}: {'sudah lewat tenggat' if (due := datetime.fromisoformat(t['due'])) < now else work.when(due, now)}" for t in near)
        return self._reply("selesai", f"{greeting(now, self.ctx.settings['name'])} {'Yang paling dekat:' if near else 'Tidak ada tugas yang mendesak. Mau ngapain?'}", details)

    def choose(self, token: str) -> dict[str, Any]:
        if self.busy:  # pilihannya jangan hangus hanya karena klik datang terlalu cepat
            return self._reply("ditolak", "Sebentar, perintah sebelumnya belum selesai.")
        with self._lock:
            entry, lesson = self._pending.pop(token, None), self._lessons.pop(token, None)
        if lesson and lesson.expires > time.monotonic():
            return self._guard(lesson.label, lambda started: self._learn(lesson, started))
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
            self._lessons.pop(token, None)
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

    # Rutinitas yang diajarkan user

    def _teach(self, text: str, started: float) -> dict[str, Any] | None:
        """Mengajari, melupakan, atau menjalankan rutinitas. None bila ini perintah biasa."""
        rows, learning, self._learning = self.ctx.memory.routines(), self._learning, None
        if routines.asks_for_list(text):
            details = tuple(f"{r['label']}: {routines.shown(r)}" for r in rows)
            message = f"Ada {len(rows)} rutinitas yang kuingat." if rows else "Belum ada. Ajari aku, misalnya \"kalau aku mau nonton, buka chrome sama spotify\"."
            return self._reply("selesai", message, details, text=text, started=started)
        if (phrase := routines.forget(text)) and (row := self._routine_for(phrase, rows)):
            self.ctx.memory.delete_routine(row["id"])
            return self._reply("selesai", f"Oke, rutinitas \"{row['label']}\" kulupakan.", text=text, started=started)
        if lesson := routines.read(text, self.ctx.catalog):
            return self._propose(lesson, text, started, run=False)
        if learning and learning[1] > time.monotonic() and not _OTHER_DEED.match(text):
            steps, unknown = routines.steps_in(text, self.ctx.catalog)
            if steps:
                self._learning = learning if unknown else None  # satu nama meleset: user cukup menyebut ulang
                return self._propose(routines.Lesson(learning[0], steps, unknown), text, started, run=True)
        if row := next((r for r in rows if r["key"] == routines.phrase_key(text)), None):
            return self._run_routine(row, text, started)
        return None

    def _routine_for(self, phrase: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
        built_in = self._built_in(phrase)
        keys = {routines.phrase_key(phrase), routines.key(built_in) if built_in else ""}
        return next((r for r in rows if r["key"] in keys), None)

    def _built_in(self, phrase: str) -> Command | None:
        """Perintah yang sudah dipahami tanpa diajari, kalau ada."""
        now = self.ctx.now()
        guess = self.router.predict(phrase, self.ctx.catalog, now)
        found = resolve(guess, phrase, self.ctx.catalog, now) if guess.confidence >= THRESHOLD else None
        return found if isinstance(found, Command) else None

    def _propose(self, lesson: routines.Lesson, text: str, started: float, run: bool) -> dict[str, Any]:
        """Tunjukkan dulu yang ditangkap. Tidak ada yang disimpan tanpa klik."""
        if lesson.unknown or not lesson.steps:
            if {"tutup", "tutupin", "close"} & set(lesson.unknown.lower().split()):
                return self._reply("ditolak", "Rutinitas baru bisa membuka sesuatu, belum bisa menutup. Sebut yang dibuka saja.", text=text, started=started)
            missing = f"Aku belum nemu \"{lesson.unknown[:40]}\" di laptop ini." if lesson.unknown else "Yang harus dibuka apa saja?"
            return self._reply("pilih", f"{missing} Sebut nama app, game, atau mata kuliahnya. Untuk situs, tulis alamatnya, misalnya netflix.com.", text=text, started=started)
        if red.find(lesson.phrase):
            return self._reply("ditolak", "Kalimat itu memuat data pribadi, jadi tidak kusimpan. Coba nama yang lebih pendek.", started=started)
        built_in = self._built_in(lesson.phrase)
        if built_in and built_in.action not in routines.ATTACHABLE:
            return self._reply("ditolak", f"\"{lesson.phrase}\" sudah punya arti sendiri ({TITLES[built_in.action].lower()}). Pakai nama lain, ya.", text=text, started=started)
        key = routines.key(built_in) if built_in else routines.phrase_key(lesson.phrase)
        old = self.ctx.memory.routine(key)
        steps = lesson.steps
        if old and lesson.adds:
            steps = tuple(dict.fromkeys((*(Item(*s) for s in old["steps"]), *steps)))
        if built_in:
            steps = tuple(i for i in steps if i not in built_in.items)
            if not steps:
                return self._reply("ditolak", "Itu memang sudah kubuka setiap kali kamu minta.", text=text, started=started)
        label = old["label"] if old else lesson.phrase
        token = secrets.token_urlsafe(18)
        with self._lock:
            now = time.monotonic()
            self._lessons = {k: v for k, v in self._lessons.items() if v.expires > now}
            self._lessons[token] = _Lesson(key, label, steps, now + _TOKEN_LIFE, run)
        usual = ", ".join(i.label for i in built_in.items) if built_in else ""
        what = f"Setiap \"{label}\", selain {usual or 'yang biasa'}, aku juga buka ini?" if built_in else f"Setiap \"{label}\", aku buka ini?"
        once = []
        if run:  # yang diketik mungkin perintah biasa, bukan jawaban
            with self._lock:
                self._lessons[single := secrets.token_urlsafe(18)] = _Lesson("", label, steps, now + _TOKEN_LIFE, run)
            once = [{"label": "Buka sekali ini saja", "token": single}]
        return self._reply("konfirmasi", what, tuple(i.label for i in steps), options=once, confirm={"label": "Ingat dan buka" if run else "Ya, ingat", "token": token}, text=text, started=started)

    def _learn(self, lesson: _Lesson, started: float) -> dict[str, Any]:
        if not lesson.key:
            return self._run_routine({"steps": [(i.kind, i.id, i.label) for i in lesson.steps]}, lesson.label, started)
        known = self.ctx.settings["sites"]
        fresh = {i.id: f"https://{i.id}" for i in lesson.steps if i.kind == "situs" and i.id not in known}
        if fresh:
            self.ctx.settings.update(sites={**known, **fresh})
        self.ctx.memory.save_routine(lesson.key, lesson.label, [(i.kind, i.id, i.label) for i in lesson.steps])
        if lesson.run:
            return self._run_routine(self.ctx.memory.routine(lesson.key) or {}, lesson.label, started)
        return self._reply("selesai", f"Kuingat. Bilang saja \"{lesson.label}\". Kalau berubah pikiran: \"lupain {lesson.label}\".", text=lesson.label, started=started)

    def _run_routine(self, row: dict[str, Any], text: str, started: float) -> dict[str, Any]:
        done, failed = self._run_steps(row["steps"])
        return self._reply("gagal" if failed else "selesai", " ".join((*done, *failed)), text=text, started=started)

    def _run_steps(self, steps: list[list[str]]) -> tuple[list[str], list[str]]:
        """Kalimat hasil yang sudah diperiksa, dan kalimat untuk yang gagal. Satu langkah gagal tidak menghentikan yang lain."""
        done: list[str] = []
        failed: list[str] = []
        for command in routines.commands(Item(*s) for s in steps):
            action, what = REGISTRY[command.action], ", ".join(i.label for i in command.items)
            try:
                outcome = action.run(self.ctx, command)
                checked = action.verify(self.ctx, command, outcome)
            except ActionError as error:
                failed.append(f"{what}: {error}")
                continue
            if checked:
                done.append(checked.message)
            else:
                failed.append(f"{what} belum berhasil dibuka.")
        return done, failed

    def _offer_lesson(self, text: str, started: float) -> dict[str, Any] | None:
        """Kegiatan yang belum dikenal: tawarkan untuk diajari."""
        phrase = routines.wanted(text)
        if not phrase or red.find(phrase) or _DEED.search(phrase):
            return None
        self._learning = (phrase, time.monotonic() + _TOKEN_LIFE)
        return self._reply("pilih", f"Aku belum tahu \"{phrase[:60]}\" itu perlu apa. Sebut yang harus kubuka, misalnya \"chrome, spotify, netflix.com\", nanti kuingat.", text=text, started=started)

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
        now, unfinished, self._unfinished = self.ctx.now(), self._unfinished, None
        learned = self.ctx.memory.corrected(text)
        guess = self.router.predict(text, self.ctx.catalog, now)
        if learned in ACTIONS:
            guess = replace(guess, action=learned, confidence=1.0)
        if unfinished and unfinished[3] > time.monotonic() and (guess.confidence < THRESHOLD or guess.action == unfinished[1]):
            if unfinished[2] == "isi" or timeparse.parse(text, now):
                return self._understand(f"{unfinished[0]} {text}", started)
        if guess.confidence >= THRESHOLD:
            return self._act_on(resolve(guess, text, self.ctx.catalog, now), text, started, guess)
        better = self._think(text)
        if better is not None:
            return self._act_on(resolve(better, text, self.ctx.catalog, now), text, started, better)
        if plain := _PLAIN.match(text):  # kata pertamanya sudah menyebut aksinya, jadi tidak perlu otak
            action = "catat" if plain[1].lower().startswith(("cat", "note")) else "ingatkan"
            return self._act_on(resolve(Guess(action, *isian(action, text, self.ctx.catalog), 1.0), text, self.ctx.catalog, now), text, started, guess)
        if guess.action in ACTIONS and guess.confidence >= 0.2:
            lacking = resolve(replace(guess, confidence=1.0), text, self.ctx.catalog, now)
            if isinstance(lacking, Question) and lacking.needs in ("waktu", "isi"):
                return self._act_on(lacking, text, started, guess)  # tanpa otak pun, "ingetin minum obat" cukup dijawab "Kapan?"
        if offer := self._offer_lesson(text, started):
            return offer
        options, why = self._nearest(text)[:3], (f"AI luar tidak terpakai. {self._outside_error}",) if self._outside_error else ()
        if options:
            return self._reply("pilih", "Aku belum yakin maksudnya. Yang mana?", why, options=self._offer(options, text, wrong=guess.action), text=text, started=started, source=guess.source)
        return self._reply("ditolak", "Aku belum paham. Coba tulis dengan kata lain, misalnya \"buka spotify\" atau \"ada tugas apa\".", why, text=text, started=started)

    def _think(self, text: str) -> Guess | None:
        """Otak AI untuk kalimat yang tidak dikenali. Urutannya mengikuti pilihan user, dan Privat tidak pernah keluar."""
        mode, self._outside_error = self.ctx.settings["brain_mode"], ""
        outside = self.gateway.provider.id
        order = {"privat": ("otak",), "otomatis": ("otak", outside), "luar": (outside, "otak")}.get(mode, ("otak",))
        for source in order:
            for _ in range(2 if source == "otak" else 1):
                try:
                    answer = self.brain.understand(text) if source == "otak" else self.gateway.understand(text, self.ctx.catalog)
                except (LocalUnavailable, Blocked, Unavailable) as error:
                    log.info("otak %s dilewati: %s", source, type(error).__name__)
                    if source != "otak":
                        self._outside_error = str(error)
                    break
                if answer["aksi"] in LABELS:
                    return Guess(answer["aksi"], answer["target"][:MAX_TEXT], answer["waktu"][:100], 1.0, source)
        return None

    def _act_on(self, found: Command | Question, text: str, started: float, guess: Guess) -> dict[str, Any]:
        if isinstance(found, Command):
            if guess.source in PROVIDERS and ACTIONS[found.action].permission == "hijau" and found.action not in _READS:
                return self._reply("pilih", "Maksudmu ini?", options=self._offer([(self._label(found), found)], text), text=text, started=started, source=guess.source)
            return self._execute(found, text, started, approved=False)
        if found.options:
            twin = len(found.options) > 1 and all(len(c.items) == 1 and c.items[0].kind != "mode" for c in found.options)
            if twin and (known := self.ctx.memory.choice(text)):
                again = next((c for c in found.options if (c.action, c.items[0].id) == known), None)
                if again:
                    return self._execute(again, text, started, approved=False)
            options = [(self._label(c), c) for c in found.options[:3]]
            return self._reply("pilih", found.message, options=self._offer(options, text, twin=twin), text=text, started=started, source=guess.source)
        if found.needs in ("waktu", "isi"):
            self._unfinished = (text, guess.action, found.needs, time.monotonic() + _TOKEN_LIFE)
        elif not found.refused and not found.needs and (offer := self._offer_lesson(text, started)):
            return offer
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
        what = ", ".join(i.label for i in cmd.items) or ("" if cmd.action == "cek_laptop" else cmd.text)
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
        extra = self.ctx.memory.routine(routines.key(cmd)) if cmd.action in routines.ATTACHABLE else None
        try:
            outcome = action.run(self.ctx, cmd)
            checked = action.verify(self.ctx, cmd, outcome)
        except ActionError as error:
            if not extra:
                raise
            outcome, checked = Outcome("", failed=str(error)), None
        done, failed = self._run_steps(extra["steps"]) if extra else ([], [])
        shown = checked or outcome
        first = checked.message if checked else outcome.failed or "Sudah kucoba, tapi belum berhasil."
        asks = checked and checked.options and checked.message.endswith("?")
        status = "pilih" if asks else "selesai" if checked and not checked.partial and not failed else "gagal"
        return self._reply(status, " ".join((first, *done, *failed)), shown.details,
                           options=self._offer(checked.options, text) if checked else None, text=text, started=started, source=cmd.source, action=cmd.action)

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


_NAME = re.compile(rf"^(?:(?:{_HI})[\s,]+)?(?:levian|lev)\b[\s,:!.?]*", re.I)
_NAME_LAST = re.compile(r"(,?)\s*\blevian[\s!.?]*$", re.I)
_HELLO = re.compile(rf"(?:{_HI})(?:\s+(?:juga|semua|bro))*[\s!.?]*", re.I)
_HELP = re.compile(r"(?:(?:kamu|lu|lo|elu|levian)\s+)?(?:tuh\s+|itu\s+)?(?:bisa|bs)\s+(?:ngapain|apa)(?:\s+(?:aja|saja|sih|emang))*[\s!.?]*|help|bantuan|cara (?:pakai|pake)(?:nya)?(?:\s+gimana)?[\s!.?]*|(?:gimana )cara (?:pakai|pake)(?:nya)?[\s!.?]*", re.I)
_CLOSE_CARD = re.compile(r"(?:tolong\s+)?(?:tutup|matiin|hilangkan|ilangin)\s+(?:kartu|pengingat|notif(?:ikasi)?)(?:nya)?(?:\s+(?:itu|dong|ya))*[\s!.]*", re.I)
_ABILITIES = (
    "Buka atau tutup: \"buka spotify sama discord\", \"tutup chrome\"",
    "Main dan mode: \"mau main wilds\", \"mode ngoding\", \"seperti kemarin\"",
    "Kuliah: \"lanjut tugas manpro\", \"ada tugas mepet?\", \"cari file laporan\"",
    "Mencatat: \"tubes dikumpul Jumat jam 23.59\", \"ingetin jam 8 ada kelas\"",
    "Laptop: \"kok ngelag?\", \"sisa disk berapa\", \"rapikan downloads\"",
    "Diajari: \"kalau aku mau nonton, buka chrome sama netflix.com\"",
)
_DEED = re.compile(r"\b(?:di)?(?:buka|tutup|hapus|kirim|pesan|pesen|beli|bayar|transfer|ingat|inget|catat|unduh|download|install|uninstall|mati|matiin|restart|shutdown|cari|cek|close|open|jangan)(?:in|kan|i)?\b", re.I)
"""Perintah yang gagal dikenali bukan kegiatan yang perlu diajari."""
_PLAIN = re.compile(r"(?:(?:tolong|tlg|eh)\s+)?(ing[ae]t(?:in|kan)|catat|catet|note)\b", re.I)
_OTHER_DEED = re.compile(r"(?:(?:tolong|tlg|coba)\s+)?(?:tutup|close|mati|main|cek|cari|catat|ingat|inget|lanjut|rapi|ada\b|apa\b|kenapa|kok\b|jangan|ga\s?jadi|gak\s?jadi)", re.I)
_THANKS = re.compile(r"(?:(?:oke?|sip|wah|mantap)[\s,]+)?(?:makasih|makasi|terima ?kasih|thanks|thank you|thx|tq)(?:\s+(?:ya+|yak|banyak|banget|bgt|bro))*[\s!.?]*", re.I)


def called(text: str) -> tuple[str, str]:
    """(perintah tanpa panggilan nama, jenis basa-basi). "Levian, buka spotify" sama dengan "buka spotify"."""
    rest = _NAME.sub("", text, count=1)
    last = _NAME_LAST.search(rest)
    bare = rest[:last.start()] if last else rest
    if not bare or _HELLO.fullmatch(bare):
        return bare, "sapaan"
    if _HELP.fullmatch(bare):
        return bare, "bantuan"
    if _CLOSE_CARD.fullmatch(bare):
        return bare, "tutup kartu"
    if _THANKS.fullmatch(bare):
        return bare, "terima kasih"
    return (bare if last and last[1] else rest), ""


def greeting(now: datetime, name: str) -> str:
    part = "Pagi" if 4 <= now.hour < 11 else "Siang" if 11 <= now.hour < 15 else "Sore" if 15 <= now.hour < 18 else "Malam"
    return f"{part}, {name}." if name else f"Selamat {part.lower()}."
