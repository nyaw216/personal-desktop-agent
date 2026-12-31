"""Bagian mesin yang belajar dari pemiliknya: rutinitas, julukan, nama panggilan, dan kebiasaan yang teramati.

Levian mulai kosong. Yang ia tahu hanya yang diajarkan, dijawab, atau berulang kali terlihat di laptop ini, dan semuanya bisa dilihat dan dilupakan."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from levian import habits, routines
from levian.actions import desktop, launch, work
from levian.actions.base import Choice, Context
from levian.config import DEFAULTS
from levian.contracts import LESSON, Command, Guess, Item, Plan, Question
from levian.privacy import red
from levian.router import steps
from levian.router.resolve import THRESHOLD, resolve
from levian.router.steps import names
from levian.talk import day_month, full_day

if TYPE_CHECKING:
    from levian.router.classifier import Router
    from levian.talk import Talk

TOKEN_LIFE = 300
Deed = Callable[[frozenset[str]], dict[str, Any]]
"""Yang dikerjakan saat tombolnya ditekan. Masukannya: id yang centangnya dilepas."""

_DEED = re.compile(r"\b(?:di)?(?:buka|tutup|hapus|kirim|pesan|pesen|beli|bayar|transfer|ingat|inget|catat|unduh|download|install|uninstall|mati|matiin|restart|shutdown|cari|cek|close|open|jangan|jadwal)(?:in|kan|i)?\b", re.I)
"""Perintah yang gagal dikenali bukan kegiatan yang perlu diajari."""
_OTHER_DEED = re.compile(r"(?:(?:tolong|tlg|coba)\s+)?(?:tutup|close|mati|main|cek|cari|catat|ingat|inget|lanjut|rapi|ada\b|apa\b|kenapa|kok\b|jangan|jadwal|ga\s?jadi|gak\s?jadi)", re.I)
_OPENING = re.compile(rf"\b{routines._VERB}\b", re.I)
_ME = r"(?:aku|saya|gw|gue|gua)"
_MY_NAME = re.compile(rf"^(?:(?:hai|halo|oke?|eh)[\s,]+)?(?:nama(?:ku| {_ME})|panggil(?:in)? (?:aja )?{_ME}|{_ME} (?:biasa )?dipanggil)\s+(?:(?:itu|adalah|aja|dengan)\s+)*(?!(?:siapa|apa|sapa|mana|kok|kenapa|jangan)\b)([^\W\d_][\w'-]*(?:\s+[^\W\d_][\w'-]*)?)(?:\s+(?:ya|yah|aja|dong|deh))*[\s.!]*$", re.I)
_ABOUT_ME = re.compile(rf"\b(?:tahu|tau|kenal|ingat|inget|pelajari|hafal|hapal)\b.*\b(?:tentang|soal|kebiasaan)\b.*(?:{_ME}\b|ku\b)|\bkebiasaan(?:ku| {_ME})\b.*\bapa\b|\bapa\b.*\bkebiasaan(?:ku| {_ME})\b", re.I)
_FORGET_ALL = re.compile(rf"^(?:tolong\s+)?(?:lupain|lupakan|hapus|reset)\s+(?:semua(?:nya)?|segala(?:nya)?)\s+(?:(?:yang|soal|tentang|kamu|ingat|tahu|tau)\s+)*(?:kebiasaan(?:ku)?|rutinitas(?:ku)?|{_ME})\b.*$", re.I)
_BUNDLE = re.compile(r"^jadikan satu perintah\s*:\s*(.+)$", re.I)
_NICKNAME = re.compile(r"^(?:(?:kalau|kalo|klo|tiap|setiap|jika)\s+)?(?:(?:aku|gw|gue|saya)\s+)?(?:(?:bilang|sebut|nyebut|nulis|tulis|ketik|ngomong)\s+)?[\"']?([\w .+-]{2,30}?)[\"']?\s*,?\s*(?:(?:itu|tuh)\s+)?"
                       r"(?:=|maksud(?:nya|ku)?|artinya|berarti|alias|sama dengan|sebutan(?:ku)? buat|julukan(?:ku)? buat)\s+(?:(?:ya|itu|adalah|si|app|aplikasi)\s+)*[\"']?([\w .+:&-]{2,60}?)[\"']?(?:\s+(?:ya|yah|dong|deh))*[\s.!]*$", re.I)


_KEEP_AS = re.compile(r"\b(?:me)?(?:nyimp[ae]n|simp[ae]n|ing[ae]t|rekam|jadi(?=in|kan)|save|remember)\w*\b(.*?)\b(?:sebagai|(?:men)?jadi(?!in|kan)|dengan\s+nama|bernama|namanya|as)\s+(?:(?:satu|sebuah|suatu|rutinitas|kegiatan|mode|perintah|paket|bernama|dengan\s+nama|namanya|saya|aku)\s+)*"
                      r"[\"'“‘]?(\w[\w +-]{1,38}?)[\"'”’]?(?=\s*(?:$|[.,!?]|[\"'”’]|\b(?:agar|biar|supaya|ya|dong|tersebut|itu|tadi)\b))", re.I)
"""Menyimpan yang barusan dibuka: "simpan yang tadi sebagai mulai kerja"."""
_QUOTED = re.compile(r"[\"'“‘](\w[\w +-]{1,38}?)[\"'”’]")
_JUST_NOW = re.compile(r"\b(?:ini|itu|tadi|barusan|tersebut|rangkaian|urutan|semua(?:nya)?|perintah)\b", re.I)
_HOW_TO_TEACH = re.compile(r"\b(?:cara(?:nya)?|gimana|bagaimana|langkah|(?:pen)?jelas(?:an|kan|in)\w*|ajar(?:i|in|kan)\s+(?:aku|saya|gw|gue))\b.*(?:\brutinitas|\bkegiatan|\bshortcut|\bpintasan|\bsatu\s+perintah|\bsekali\s+(?:perintah|ketik|bilang)|\bnga?jar(?:i|in)\b|\bmengajar(?:i|kan)?\b|\bajar(?:in|i)\s+(?:kamu|levian|lu|lo|anda)\b)", re.I)
_JUST = 1800  # "yang tadi" paling lama setengah jam
_CLOSES = re.compile(r"\b(?:tutup|close|matik?|matiin)\w*", re.I)
_DOES = re.compile(rf"{_CLOSES.pattern}|\b{routines._VERB}\b", re.I)
"""Arti sebutannya sebuah perintah, bukan nama benda."""
_BY_NAME = frozenset({*routines.OPENS.values(), "baca_file", "cari_file"})
_MANNER = re.compile(r"\b(?:(?:men)?(?:di)?jawab\w*|\w*jelas(?:in|kan|an)\w*|kalimat|emoji|singkat|ringkas|bertele\w*|(?:pakai|pake)\s+bahasa)\b", re.I)
"""Ingatan tentang cara menjawab."""


def _bare(label: str) -> set[str]:
    """"Mode kebut" dan "kebut" itu perintah yang sama."""
    return set(routines.words(label)) - {"mode", "perintah", "paket"} or set(routines.words(label))


class Learning:
    ctx: Context
    router: Router
    talk: Talk
    _lock: threading.Lock
    _turn: Any
    _reply: Callable[..., dict[str, Any]]
    _run_items: Callable[[tuple[Command, ...]], dict[str, Any]]
    _think: Callable[[str], tuple[Plan | None, str]]
    _start: Callable[[Command, str], dict[str, Any]]
    _sharp: bool

    def __init__(self) -> None:
        self._later: dict[str, tuple[float, Deed]] = {}
        self._learning: tuple[str, float, Command | None] | None = None
        """(kegiatan, batas waktu, perintah bawaannya): "apa yang kubuka kalau ...?" yang menunggu jawaban."""
        self._naming: tuple[tuple[Item, ...], float] | None = None
        """Kelompok app yang menunggu diberi nama."""
        self._lost: tuple[str, float] | None = None
        """Nama yang tadi tidak ditemukan. Bila user lalu menyebut nama aslinya, julukan itu bisa diingat."""
        self._did: list[tuple[float, Item]] = []
        """Yang baru saja dibuka lewat obrolan, supaya bisa disimpan sebagai satu rutinitas."""

    def _button(self, label: str, deed: Deed) -> dict[str, str]:
        with self._lock:
            now = time.monotonic()
            self._later = {k: v for k, v in self._later.items() if v[0] > now}
            self._later[token := secrets.token_urlsafe(18)] = (now + TOKEN_LIFE, deed)
        return {"label": label, "token": token}

    # Membaca kalimat yang mengajari

    def _teach(self, text: str) -> dict[str, Any] | None:
        """Mengajari, bertanya apa yang diingat, melupakan, atau menjalankan rutinitas. None bila ini perintah biasa."""
        now, memory = time.monotonic(), self.ctx.memory
        learning, self._learning = self._learning, None
        naming, self._naming = self._naming, None
        if routines.asks_for_list(text) or _ABOUT_ME.search(text):
            return self._known()
        if (m := _MY_NAME.match(text)) and not text.endswith("?"):
            name = " ".join(w[:1].upper() + w[1:] for w in m[1].split())[:30]
            self.ctx.settings.update(name=name)
            return self._reply("selesai", f"Oke, {name}. Kuingat.")
        if m := _BUNDLE.match(text):
            return self._bundle(m[1])
        if _FORGET_ALL.match(text):
            return self._reply("konfirmasi", "Semua yang kupelajari tentang kamu kulupakan: rutinitas, julukan, isi mode, cerita tentangmu, dan catatan app yang sering dibuka. Tugas, pengingat, dan obrolan tetap ada. Lanjut?",
                               confirm=self._button("Lupakan semuanya", lambda _: self._forget_all()))
        if (phrase := routines.forget(text)) and (gone := self._forget(phrase)):
            return gone
        if self._sharp:  # ajaran lain dibaca otak; di sini hanya perintah buatan yang dipanggil persis
            row = next((r for r in memory.routines() if r["key"] == routines.phrase_key(text)), None) if routines.words(text) else None
            return self._run_routine(row["steps"]) if row else None
        if less := self._less(text):
            return less
        if kept := self._keep_as(text):
            return kept
        if nick := self._nickname(text):
            return nick
        if told := self._inside(text):
            return told
        if lesson := routines.read(text, self.ctx.catalog, self._folder):
            return lesson.unknown and self._by_brain(text, lesson) or self._propose(lesson)
        if naming and naming[1] > now and (named := self._named(text, naming[0])):
            return named
        if learning and learning[1] > now and (answered := self._answered(text, learning)):
            return answered
        if row := next((r for r in memory.routines() if r["key"] in self._phrases(text)), None):
            return self._run_routine(row["steps"])
        return None

    def _understood(self, step: Guess, text: str) -> dict[str, Any]:
        """Ajaran yang ditangkap otak dari kalimat bebas. Yang ikut hanya benda yang memang disebut user, dan tetap menunggu satu persetujuan."""
        name = step.target.strip(" .,!?\"'“”‘’")
        if self._turn.sharp:
            return self._taken_in(name, step.using, text)
        spoken = re.findall(r"[a-z]+", text.lower())
        found, unknown = routines.steps_in(step.using, self.ctx.catalog, self._folder)
        items = tuple(i for i in (*found, *self._decoded(unknown)) if i.kind in ("folder", "file") or i.id in text.lower() or steps._mentioned(i, text, self.ctx.catalog) or any(routines.short_for(w, i.label) for w in spoken))
        if not items and _JUST_NOW.search(text):
            items = self._just_opened()
        if routines.words(name) and items:
            return self._propose(routines.Lesson(name, items))
        if not items and not set(routines.words(name)) & set(routines.words(text)):  # nama karangan otak: yang diminta bukan soal membuka sesuatu
            return self._reply("ngobrol", "Yang bisa kuingat baru apa saja yang dibuka untuk satu kegiatan, misalnya \"kalau mulai kerja, buka chrome sama word\". Kebiasaan lain belum bisa.")
        if not routines.words(name):
            return self._reply("pilih", "Boleh. Nama kegiatannya apa, dan apa saja yang dibuka? Misalnya \"kalau mulai kerja, buka chrome sama word\".")
        self._learning = (name, time.monotonic() + TOKEN_LIFE, self._built_in(name))
        return self._reply("pilih", f"Boleh. Yang dibuka untuk \"{name[:60]}\" apa saja? Sebut app, situs, atau foldernya, nanti kuingat.")

    def _taken_in(self, name: str, inside: str, text: str) -> dict[str, Any]:
        """Ajaran dari otak tajam disimpan langsung, dengan satu tombol untuk membatalkan. Yang isinya bukan sekadar membuka benda di laptop ini menjadi ingatan biasa."""
        found, unknown = routines.steps_in(inside, self.ctx.catalog, self._folder)
        items = tuple(dict.fromkeys((*found, *self._decoded(unknown))))
        built_in = self._built_in(name)
        whole = items and (not unknown or len(self._decoded(unknown)) == len(unknown.split()))
        old = next((r for r in self.ctx.memory.routines() if _bare(r["label"]) == _bare(name)), None)
        closes = _CLOSES.search(inside)  # kegiatan tersimpan hanya bisa membuka; yang juga menutup dijalankan otak, dan menutupnya tetap minta persetujuan
        if closes or not whole or not routines.words(name) or red.find(name) or built_in and built_in.action not in routines.ATTACHABLE:
            reply = self._start(Command("ingat", text=f"'{name}' = {inside if closes else f'buka {inside}'}", source="otak"), text)
            if old and reply["status"] == "selesai":
                self.ctx.memory.delete_routine(old["id"])  # versi lamanya tidak boleh ikut jalan
            return reply
        for fact in self.ctx.memory.facts():  # satu sebutan hanya punya satu arti, di mana pun disimpannya
            if fact["text"].lower().startswith(f"'{name.lower()}' ="):
                self.ctx.memory.delete_fact(fact["id"])
        mode = built_in.items[0].id if built_in and built_in.action == "jalankan_mode" else name.lower()
        if self.ctx.settings["modes"].get(mode):  # isinya kini persis yang diajarkan
            self.ctx.settings.update(modes={**self.ctx.settings["modes"], mode: {}})
        key = old["key"] if old else routines.key(built_in) if built_in else routines.phrase_key(name)
        reply = self._learn(key, old["label"] if old else name, items)
        added = tuple(i for i in items if i.id not in {s[1] for s in old["steps"]} and i.id not in {a.id for group in launch.running(self.ctx) for a in group}) if old else ()
        self.ctx.memory.settled_message(self.ctx.now())
        return {**reply, "message": f"{'Kuperbarui' if old else 'Kuingat'}: \"{old['label'] if old else name}\" membuka {names(items)}.", "options": [*([self._button(f"Buka {names(added)} sekarang", lambda _: self._run_items(tuple(routines.commands(added))))] if added else []), self._button("Jangan diingat", lambda _: self._forget(name) or self._reply("ngobrol", "Sudah tidak kuingat."))]}

    def _memories(self) -> list[str]:
        """Semua yang diketahui tentang user, untuk otak tajam: bernomor supaya bisa diganti atau dilupakan dengan tepat."""
        now, memory, settings, label = self.ctx.now(), self.ctx.memory, self.ctx.settings, lambda ids: ", ".join(self.ctx.apps[i].name for i in ids if i in self.ctx.apps)
        lines = [f"#{f['id']} ({day_month(datetime.fromisoformat(f['at']))}{', berlaku sampai ' + day_month(datetime.fromisoformat(f['until'])) if f['until'] else ''}) {f['text']}" for f in memory.facts(now)[-60:]]
        lines += [f"'{word}' = {meant}" for word, meant in settings["nicknames"].items()]
        commands = [f"{r['label']}: {', '.join(s[2] for s in r['steps'])}" for r in memory.routines()]
        commands += [f"{mode}: {', '.join(i.label for i in usual)}" for mode in settings["modes"] if (usual := launch.recipe_items(self.ctx, mode))]
        result = ["[Ingatan]", *(lines or ["Belum ada yang diceritakan user."])]
        if commands:
            result.append(f"Perintah dan mode buatan user, serta isinya: {'; '.join(commands)}")
        opens = memory.opens(now - timedelta(days=21))
        if usual_now := label(habits.lately(opens, now)):
            result.append(f"Biasanya sekitar jam ini: {usual_now}")
        if seen := [f"{full_day(at)} {at:%H.%M} {shown}" for at, apps in habits.diary(opens, now) if (shown := label(apps))]:
            result.append(f"App yang dibuka user sendiri belakangan ini: {'; '.join(seen)}")
        if said := memory.said_before(self.talk.chat or 0, now - timedelta(days=7), 14):
            result += ["Ucapan user di obrolan hari-hari lalu (sebagai latar; yang berlaku tetap yang tertulis di atas):", *(f"u{m['id']} ({full_day(datetime.fromisoformat(m['at']))}) {m['text'][:160]}" for m in said)]
        return result

    def _nicknamed(self, step: Guess) -> Guess:
        """"Buka si otak": julukan yang tersimpan sebagai ingatan diganti artinya, supaya bendanya ketemu."""
        if step.action not in _BY_NAME or not (name := step.target.strip(" .,!?\"'“”‘’")):
            return step
        quoted = rf"[\"'“‘]{re.escape(name)}[\"'”’]"
        for fact in reversed(self.ctx.memory.facts(self.ctx.now())):
            said = (re.search(rf"{quoted}\s*(?:=|artinya|berarti|adalah|itu)\s*(.+?)(?:\s*[;,]\s*(?=[\"'“‘])|\.?$)", fact["text"], re.I)
                    or re.search(rf"^(?:\w+\s+menyebut\s+(.+?)(?:\s+(?:sebagai|dengan))?|(.+?)\s+(?:di)?(?:sebut|panggil|juluk)\w*(?:\s+(?:sebagai|dengan))?)\s+{quoted}", fact["text"], re.I))
            if said:
                meant = next(g for g in said.groups() if g)
                return step if _DOES.search(meant) else replace(step, target=meant)
        return step

    def _manners(self) -> str:
        """Caranya ingin dijawab, diulang di dekat pesan. Di tengah ingatan yang panjang otak sering melewatkannya."""
        return "; ".join(f["text"].rstrip(".") for f in self.ctx.memory.facts(self.ctx.now()) if _MANNER.search(f["text"]))[:600]

    def _decoded(self, unknown: str) -> tuple[Item, ...]:
        """"ps ai" menjadi Photoshop dan Illustrator, bila singkatannya hanya cocok dengan satu app di laptop ini."""
        return tuple(Item("app", fit[0].id, fit[0].label) for w in unknown.split() if len(fit := [e for e in self.ctx.catalog.app if routines.short_for(w, e.label)]) == 1)

    def _by_brain(self, text: str, lesson: routines.Lesson) -> dict[str, Any] | None:
        """Ajaran yang nama appnya tidak dikenal aturan, misalnya "ps sama ai". Otak menebak appnya, dan setiap kata asing harus memang singkatan dari salah satunya."""
        if {"tutup", "tutupin", "close"} & set(lesson.unknown.lower().split()):
            return None
        if len(guessed := self._decoded(lesson.unknown)) == len(lesson.unknown.split()):
            return self._propose(routines.Lesson(lesson.phrase, tuple(dict.fromkeys((*lesson.steps, *guessed))), adds=lesson.adds))
        plan, _ = self._think(text)
        meant = ", ".join(s.using or s.target for s in plan.steps if s.action == LESSON or s.action in routines.OPENS.values()) if plan else ""
        items = tuple(dict.fromkeys((*lesson.steps, *(i for i in routines.steps_in(meant, self.ctx.catalog, self._folder)[0] if any(routines.short_for(w, i.label) for w in lesson.unknown.split())))))
        if not items or any(not any(routines.short_for(w, i.label) for i in items) for w in lesson.unknown.split()):
            return None
        return self._propose(routines.Lesson(lesson.phrase, items, adds=lesson.adds))

    def _inside(self, text: str) -> dict[str, Any] | None:
        """"Paket ngedit isinya apa aja?" dijawab, tidak dijalankan."""
        if not routines.asks_inside(text):
            return None
        said = set(routines.words(text))
        rows = [r for r in self.ctx.memory.routines() if r["key"].startswith("=") and (name := set(routines.words(r["label"]))) and name <= said]
        if row := max(rows, key=lambda r: len(r["label"]), default=None):
            return self._reply("selesai", f"\"{row['label']}\" membuka {names([Item(*s) for s in row['steps']])}. Bilang saja \"{row['label']}\" kalau mau dibuka sekarang.")
        return None

    def _familiar(self, text: str) -> bool:
        """Menyebut kegiatan yang sudah punya isi, jadi "makasih, mau main dulu" bisa berarti minta disiapkan."""
        said = set(routines.words(text))
        return any(set(routines.words(r["label"])) <= said for r in self.ctx.memory.routines()) or any(self._knows(Command("jalankan_mode", (i,))) for i in steps._names(text, self.ctx.catalog, "mode").values())

    def _taught(self, step: Guess, text: str) -> list[Command]:
        """Kegiatan yang pernah diajarkan, disebut di tengah kalimat biasa: "bisakah Anda menjalankan Laporan Bulanan itu?" Kosong bila bukan."""
        wanted, said = set(routines.words(step.target)), set(routines.words(text))
        for row in self.ctx.memory.routines():
            name = set(routines.words(row["label"]))
            if row["key"].startswith("=") and name and (name == wanted or wanted and _bare(row["label"]) == _bare(step.target) or step.action == "jalankan_mode" and (name <= wanted or name <= said and not wanted <= said)):
                return routines.commands(Item(*s) for s in row["steps"])
        return []

    @staticmethod
    def _phrases(text: str) -> set[str]:
        """Nama rutinitas yang mungkin dipanggil: seluruh pesan, yang dikutip, atau satu bagian bila bagian lainnya bukan perintah."""
        parts = steps.clauses(text)
        alone = [p for p in parts if all(o is p or not steps.asked(o) for o in parts)] if "?" not in text else []
        return {routines.phrase_key(p) for p in (text, *(_QUOTED.findall(text) if steps.asked(text) else ()), *alone) if routines.words(p)}

    def _folder(self, name: str, kind: str = "folder") -> Item | None:
        if kind == "file":
            path = work.file_called(self.ctx, Path(name).name)
            return Item("file", path, Path(path).name) if path else None
        found = desktop.locate(self.ctx, Command("buka_folder", text=name))
        return found.items[0] if isinstance(found, Command) else None

    def _just_opened(self) -> tuple[Item, ...]:
        return tuple(dict.fromkeys(i for at, i in self._did if at > time.monotonic() - _JUST))

    def _keep_as(self, text: str) -> dict[str, Any] | None:
        """"Simpan yang tadi sebagai mulai kerja", atau bertanya bagaimana caranya."""
        m, how = _KEEP_AS.search(text), _HOW_TO_TEACH.search(text)
        done = self._just_opened()
        name = q[1] if (q := _QUOTED.search(text)) else m[2] if m else ""
        name = re.sub(r"\s+(?:tersebut|itu|tadi|ya|dong)$", "", name.strip(), flags=re.I)
        if done and name and (how or m and _JUST_NOW.search(m[1])) and routines.words(name):
            also = tuple(i for i in routines.steps_in(text, self.ctx.catalog)[0] if i.kind in ("app", "situs"))
            return self._propose(routines.Lesson(name, tuple(dict.fromkeys((*done, *also)))))
        if not how:
            return None
        some = [i.label for i in done[:2]] or [a.name for n in ("Google Chrome", "Microsoft Edge", "Word", "Excel", "Spotify", "WhatsApp") for a in self.ctx.apps.values() if a.name.removeprefix("Microsoft ") == n.removeprefix("Microsoft ")][:2]
        phrase = name if name and routines.words(name) else "mulai kerja"
        now = f" Atau simpan yang barusan kubuka, bilang \"simpan yang tadi sebagai {phrase}\"." if done else ""
        return self._reply("ngobrol", f"Tulis saja kegiatannya dan apa yang dibuka, misalnya \"kalau {phrase}, buka {' sama '.join(some) or 'chrome'}\". Kutunjukkan dulu yang kutangkap, kamu setujui sekali, dan sejak itu cukup bilang \"{phrase}\".{now}")

    def _built_in(self, phrase: str) -> Command | None:
        """Perintah yang sudah dipahami tanpa diajari, kalau ada."""
        now = self.ctx.now()
        guess = self.router.predict(phrase, self.ctx.catalog, now)
        found = resolve(guess, phrase, self.ctx.catalog, now) if guess.confidence >= THRESHOLD else None
        return found if isinstance(found, Command) else None

    # Rutinitas

    def _propose(self, lesson: routines.Lesson) -> dict[str, Any]:
        """Tunjukkan dulu yang ditangkap. Kalimat ajaran bisa salah baca, jadi disimpan setelah satu klik."""
        if refused := self._unteachable(lesson):
            return refused
        built_in = self._built_in(lesson.phrase)
        if built_in and built_in.action not in routines.ATTACHABLE:
            return self._reply("ditolak", f"\"{lesson.phrase}\" sudah punya arti sendiri. Pakai nama lain, ya.")
        key = routines.key(built_in) if built_in else routines.phrase_key(lesson.phrase)
        old = self.ctx.memory.routine(key)
        items = lesson.steps
        if old and lesson.adds:
            items = tuple(dict.fromkeys((*(Item(*s) for s in old["steps"]), *items)))
        usual = self._usual(built_in)
        items = tuple(i for i in items if i not in usual)
        if not items:
            return self._reply("ditolak", "Itu memang sudah kubuka setiap kali kamu minta.")
        label = old["label"] if old else built_in.items[0].label if built_in and built_in.action == "jalankan_mode" else lesson.phrase
        what = f"Setiap \"{label}\", selain {names(usual)}, aku juga buka ini?" if usual else f"Setiap \"{label}\", aku buka ini?"
        return self._reply("konfirmasi", what, tuple(i.label for i in items), confirm=self._button("Ya, ingat", lambda _: self._learn(key, label, items)))

    def _unteachable(self, lesson: routines.Lesson) -> dict[str, Any] | None:
        if lesson.unknown or not lesson.steps:
            if {"tutup", "tutupin", "close"} & set(lesson.unknown.lower().split()):
                return self._reply("ditolak", "Rutinitas baru bisa membuka sesuatu, belum bisa menutup. Sebut yang dibuka saja.")
            missing = f"Aku belum nemu \"{lesson.unknown[:40]}\" di laptop ini." if lesson.unknown else "Yang harus dibuka apa saja?"
            return self._reply("pilih", f"{missing} Sebut nama app, game, atau foldernya. Untuk situs, tulis alamatnya, misalnya netflix.com.")
        if red.find(lesson.phrase):
            return self._reply("ditolak", "Kalimat itu memuat data pribadi, jadi tidak kusimpan. Coba nama yang lebih pendek.")
        return None

    def _usual(self, command: Command | None) -> tuple[Item, ...]:
        """Yang sudah dibuka perintah bawaannya tanpa diajari lagi."""
        if command is None:
            return ()
        return launch.recipe_items(self.ctx, command.items[0].id) if command.action == "jalankan_mode" else command.items

    def _learn(self, key: str, label: str, items: tuple[Item, ...], run: bool = False) -> dict[str, Any]:
        self._turn.text = self._turn.text or label
        known = self.ctx.settings["sites"]
        fresh = {i.id: f"https://{i.id}" for i in items if i.kind == "situs" and i.id not in known}
        if fresh:
            self.ctx.settings.update(sites={**known, **fresh})
        self.ctx.memory.save_routine(key, label, [(i.kind, i.id, i.label) for i in items])
        if not run:
            return self._reply("selesai", f"Kuingat. Bilang saja \"{label}\". Kalau berubah pikiran: \"lupain {label}\".")
        reply = self._run_routine([[i.kind, i.id, i.label] for i in items])
        return {**reply, "message": f"{reply['message']} Kuingat: tiap \"{label}\", ini yang kubuka.", "options": [*reply["options"], self._button("Jangan diingat", lambda _: self._forget(label) or self._reply("ngobrol", "Sudah tidak kuingat."))]}

    def _run_routine(self, items: list[list[str]]) -> dict[str, Any]:
        self._turn.text = self._turn.text or names([Item(*i) for i in items])
        return self._run_items(tuple(routines.commands(Item(*i) for i in items)))

    # Kegiatan yang belum dikenal

    def _knows(self, command: Command) -> bool:
        return launch.knows_mode(self.ctx, command.items[0].id) or self.ctx.memory.routine(routines.key(command)) is not None

    def _ask_habit(self, phrase: str, command: Command | None = None) -> dict[str, Any]:
        """"Aku mau desain" untuk pertama kali: usulkan yang masuk akal di laptop ini, atau tanya."""
        self._learning = (phrase, time.monotonic() + TOKEN_LIFE, command)
        seen = self._seen_after(phrase)
        items = seen or self._fitting(phrase)
        if not items:
            return self._reply("pilih", f"Aku belum tahu apa yang kamu buka untuk \"{phrase[:60]}\". Sebut saja, misalnya \"chrome, spotify, netflix.com\". Langsung kubuka dan kuingat.")
        key = routines.key(command) if command else routines.phrase_key(phrase)
        why = f"Waktu kamu bilang \"{phrase[:60]}\" sebelumnya, ini yang lalu kamu buka. Kubuka sekarang?" if seen else f"Aku belum tahu apa yang kamu buka untuk \"{phrase[:60]}\". Yang ini cocok?"

        def left(skip: frozenset[str]) -> tuple[Item, ...]:
            return tuple(i for i in items if i.id not in skip)

        def once(skip: frozenset[str]) -> dict[str, Any]:
            return self._run_routine([[i.kind, i.id, i.label] for i in left(skip)]) if left(skip) else self._reply("ngobrol", "Semua centangnya dilepas, jadi tidak ada yang kubuka.")

        def always(skip: frozenset[str]) -> dict[str, Any]:
            return self._learn(key, phrase, left(skip), run=True) if left(skip) else once(skip)

        return self._reply("konfirmasi", f"{why} Kalau bukan, sebut saja appnya.", () if len(items) > 1 else (items[0].label,), confirm=self._button("Buka dan ingat", always),
                           options=[self._button("Buka sekali ini saja", once)], choices=[Choice(i.id, i.label, "") for i in items] if len(items) > 1 else ())

    def _offer_lesson(self, text: str) -> dict[str, Any] | None:
        """Kegiatan yang belum dikenal: tawarkan untuk diajari."""
        phrase = self._activity(text)
        return self._ask_habit(phrase) if phrase else None

    def _activity(self, text: str) -> str | None:
        """Kegiatan yang disebut user. Diingat, jadi bila pesan berikutnya menyebut app, Levian tahu itu untuk apa."""
        phrase = routines.wanted(text)
        if not phrase or red.find(phrase) or _DEED.search(phrase):
            return None
        self._learning = (phrase, time.monotonic() + TOKEN_LIFE, None)
        return phrase

    def _answered(self, text: str, learning: tuple[str, float, Command | None]) -> dict[str, Any] | None:
        """Jawaban atas "apa yang kamu buka untuk ...?". Hanya nama app: dibuka dan diingat. "Buka X" bisa juga perintah biasa: dibuka, lalu ditawarkan untuk diingat."""
        phrase, _, command = learning
        if _OTHER_DEED.match(text) or text.endswith("?"):
            return None
        items, unknown = routines.steps_in(text, self.ctx.catalog, self._folder)
        if unknown and len(guessed := self._decoded(unknown)) == len(unknown.split()):
            items, unknown = tuple(dict.fromkeys((*items, *guessed))), ""
        if not items or unknown and len(unknown.split()) > 2:
            return None
        if unknown:  # satu nama meleset: user cukup menyebut ulang
            self._learning = learning
            return self._unteachable(routines.Lesson(phrase, items, unknown))
        key = routines.key(command) if command else routines.phrase_key(phrase)
        if not _OPENING.search(text):
            return self._learn(key, phrase, items, run=True)
        reply = self._run_routine([[i.kind, i.id, i.label] for i in items])
        return {**reply, "options": [*reply["options"], self._button(f"Ingat untuk \"{phrase[:40]}\"", lambda _: self._learn(key, phrase, items))]}

    def _seen_after(self, phrase: str) -> tuple[Item, ...]:
        """Yang dibuka sendiri oleh user setelah menyebut kegiatan yang sama dulu."""
        key = routines.phrase_key(phrase)
        moments = [datetime.fromisoformat(r["at"]) for r in self.ctx.memory.history() if routines.phrase_key(routines.wanted(r["text"]) or r["text"]) == key]
        return self._items(habits.following(self.ctx.memory.opens(), moments)) if moments else ()

    def _fitting(self, phrase: str) -> tuple[Item, ...]:
        installed = {a.id: a.name for a in self.ctx.apps.values() if a.folder}
        return self._items(habits.usual_for(phrase, installed, habits.favourites(self.ctx.memory.opens())))

    def _items(self, ids: list[str]) -> tuple[Item, ...]:
        return tuple(Item("app", i, self.ctx.apps[i].name) for i in ids if i in self.ctx.apps)

    # Kebiasaan yang teramati

    def groups(self) -> list[tuple[habits.Group, tuple[Item, ...]]]:
        """App yang sering dibuka bareng dan belum punya perintah sendiri."""
        known = [frozenset(s[1] for s in r["steps"]) for r in self.ctx.memory.routines()] + [frozenset(k) for k in self.ctx.settings["habits_skipped"]]
        known += [frozenset(i.id for i in launch.recipe_items(self.ctx, mode)) for mode in self.ctx.settings["modes"]]
        found = [(g, self._items(list(g.apps))) for g in habits.together(self.ctx.memory.opens(), known)]
        return [(g, items) for g, items in found if len(items) == len(g.apps)]

    def _bundle(self, listed: str) -> dict[str, Any]:
        items, unknown = routines.steps_in(listed, self.ctx.catalog)
        if unknown or len(items) < 2:
            return self._reply("pilih", "Sebut sedikitnya dua app, misalnya \"jadikan satu perintah: chrome, spotify\".")
        self._naming = (items, time.monotonic() + TOKEN_LIFE)
        ids = sorted(i.id for i in items)

        def never(_: frozenset[str]) -> dict[str, Any]:
            self.ctx.settings.update(habits_skipped=[*self.ctx.settings["habits_skipped"], ids])
            return self._reply("selesai", "Oke, yang itu tidak kutawarkan lagi.")

        return self._reply("pilih", f"Mau kamu panggil apa? Ketik namanya, misalnya \"mulai kerja\". Nanti {names(items)} kubuka sekaligus.", options=[self._button("Jangan tawarkan lagi", never)])

    def _named(self, text: str, items: tuple[Item, ...]) -> dict[str, Any] | None:
        phrase = text.strip(" .!\"'")
        if len(phrase.split()) > 5 or text.endswith("?") or _DEED.search(phrase) or not routines.words(phrase):
            return None
        built_in = self._built_in(phrase)
        if built_in and built_in.action != "jalankan_mode" or red.find(phrase):
            return self._reply("ditolak", f"\"{phrase}\" tidak bisa jadi nama rutinitas. Coba nama lain.")
        return self._learn(routines.key(built_in) if built_in else routines.phrase_key(phrase), phrase, items)

    # Julukan

    def _nickname(self, text: str) -> dict[str, Any] | None:
        """"ps itu photoshop". Hanya bila namanya jelas ada di laptop ini dan julukannya belum berarti apa-apa."""
        m = _NICKNAME.match(text)
        if not m or not (item := self._exactly(m[2])):
            return None
        word = m[1].strip().lower()
        if len(word.split()) > 3 or not routines.words(word) or self._means(word) or red.find(word):
            return None
        return self._call(word, item)

    def _exactly(self, name: str) -> Item | None:
        """Benda yang namanya disebut utuh, tanpa kata lain di sampingnya."""
        items, unknown = routines.steps_in(name, self.ctx.catalog)
        return items[0] if len(items) == 1 and not unknown and "." not in items[0].id[:1] else None

    def _means(self, word: str) -> bool:
        items, unknown = routines.steps_in(word, self.ctx.catalog)
        return bool(items) or not unknown

    def _call(self, word: str, item: Item) -> dict[str, Any]:
        self.ctx.settings.update(nicknames={**self.ctx.settings["nicknames"], word: item.label})
        self.ctx.catalog.nickname(self.ctx.settings["nicknames"])
        return self._reply("selesai", f"Siap, \"{word}\" itu {item.label}. Kuingat.", options=[self._button("Jangan diingat", lambda _: self._forget(word) or self._reply("ngobrol", "Sudah tidak kuingat."))])

    def _miss(self, asks: list[tuple[Any, Question]]) -> None:
        if lost := next((q.lost for _, q in asks if q.lost), ""):
            self._lost = (lost.lower(), time.monotonic() + TOKEN_LIFE)

    def _found(self, items: list[Item]) -> list[dict[str, str]]:
        """Tombol untuk mengingat julukan yang tadi tidak ketemu, setelah user menyebut nama aslinya."""
        lost, self._lost = self._lost, None
        if not lost or lost[1] < time.monotonic() or len(items) != 1 or items[0].kind in ("folder", "file") or len(lost[0].split()) > 3 or not routines.words(lost[0]) or self._means(lost[0]) or red.find(lost[0]):
            return []
        word, item = lost[0], items[0]
        return [self._button(f"Ingat: \"{word}\" itu {item.label}", lambda _: self._call(word, item))]

    # Melihat dan melupakan

    def _known(self) -> dict[str, Any]:
        settings, details = self.ctx.settings, []
        if settings["name"]:
            details.append(f"Namamu: {settings['name']}")
        for mode in settings["modes"]:
            if usual := launch.recipe_items(self.ctx, mode):
                details.append(f"{mode}: {', '.join(i.label for i in usual)}")
        details += [f"{r['label']}: {routines.shown(r)}" for r in self.ctx.memory.routines()]
        details += [f"\"{word}\" itu {label}" for word, label in settings["nicknames"].items()]
        details += [f["text"] for f in self.ctx.memory.facts()[-30:]]
        details += [f"Sering kamu buka bareng, sekitar {habits.clock(g.around)}: {', '.join(i.label for i in items)}" for g, items in self.groups()[:3]]
        if not details:
            return self._reply("selesai", "Belum ada, aku masih kosong. Ajari aku, misalnya \"kalau aku mau nonton, buka chrome sama spotify\" atau \"wa itu whatsapp\". Sisanya kupelajari sambil jalan.")
        return self._reply("selesai", "Ini yang kuingat tentang kamu. Untuk melupakan satu, bilang misalnya \"lupain main\".", tuple(details))

    def _forget(self, phrase: str) -> dict[str, Any] | None:
        """Melupakan rutinitas, isi mode, julukan, atau nama. Bisa dikembalikan dengan satu klik."""
        memory, settings, word = self.ctx.memory, self.ctx.settings, phrase.lower()
        if re.fullmatch(rf"nama(?:ku| {_ME})", word) and settings["name"]:
            settings.update(name="")
            return self._reply("selesai", "Oke, namamu kulupakan.")
        if word in settings["nicknames"]:
            meant = settings["nicknames"][word]
            settings.update(nicknames={k: v for k, v in settings["nicknames"].items() if k != word})
            self.ctx.catalog.nickname(settings["nicknames"], drop=word)
            return self._reply("selesai", f"Oke, \"{phrase}\" tidak lagi berarti {meant}.")
        built_in = self._built_in(phrase)
        keys = {routines.phrase_key(phrase), routines.key(built_in) if built_in else ""}
        row = next((r for r in memory.routines() if r["key"] in keys), None)
        mode = built_in.items[0].id if built_in and built_in.action == "jalankan_mode" else ""
        recipe = settings["modes"].get(mode, {}) if mode and launch.recipe_items(self.ctx, mode) else {}
        if not row and not recipe:
            return None

        def back(_: frozenset[str]) -> dict[str, Any]:
            if row:
                memory.save_routine(row["key"], row["label"], row["steps"])
            if recipe:
                settings.update(modes={**settings["modes"], mode: recipe})
            return self._reply("selesai", f"\"{phrase}\" kuingat lagi seperti semula.")

        if row:
            memory.delete_routine(row["id"])
        if recipe:
            settings.update(modes={**settings["modes"], mode: {}})
        return self._reply("selesai", f"Oke, \"{row['label'] if row else phrase}\" kulupakan.", options=[self._button("Kembalikan", back)])

    def _less(self, text: str) -> dict[str, Any] | None:
        """"Kalau main ga usah buka spotify": satu benda dikeluarkan dari kebiasaan yang sudah ada."""
        if not (lesson := routines.without(text, self.ctx.catalog)):
            return None
        memory, settings = self.ctx.memory, self.ctx.settings
        built_in = self._built_in(lesson.phrase)
        mode = built_in.items[0].id if built_in and built_in.action == "jalankan_mode" else ""
        row = memory.routine(routines.key(built_in) if built_in else routines.phrase_key(lesson.phrase))
        have = (*(launch.recipe_items(self.ctx, mode) if mode else ()), *(Item(*s) for s in (row["steps"] if row else ())))
        gone = [i for i in dict.fromkeys(have) if i in lesson.steps]
        if not row and not mode:
            return None
        if not gone:
            return self._reply("ngobrol", f"Memang tidak kubuka kalau \"{lesson.phrase}\".")
        if row:
            left = [s for s in row["steps"] if Item(*s) not in gone]
            memory.save_routine(row["key"], row["label"], left) if left else memory.delete_routine(row["id"])
        if mode:
            recipe = settings["modes"].get(mode, {})
            cut = {i.label for i in gone} | {i.id for i in gone}
            settings.update(modes={**settings["modes"], mode: {k: [x for x in v if x not in cut] if k in ("apps", "sites") else v for k, v in recipe.items()}})
        rest = [i for i in dict.fromkeys(have) if i not in gone]
        return self._reply("selesai", f"Oke, kalau \"{lesson.phrase}\", {names(gone)} tidak kubuka lagi." + (f" Tinggal {names(rest)}." if rest else ""))

    def _forget_all(self) -> dict[str, Any]:
        for row in self.ctx.memory.routines():
            self.ctx.memory.delete_routine(row["id"])
        self.ctx.memory.clear_opens()
        for fact in self.ctx.memory.facts():
            self.ctx.memory.delete_fact(fact["id"])
        for word in self.ctx.settings["nicknames"]:
            self.ctx.catalog.nickname({}, drop=word)
        self.ctx.settings.update(nicknames={}, modes=json.loads(json.dumps(DEFAULTS["modes"])), habits_skipped=[])
        return self._reply("selesai", "Semuanya kulupakan. Kita mulai dari awal.")


__all__ = ["TOKEN_LIFE", "Learning"]
