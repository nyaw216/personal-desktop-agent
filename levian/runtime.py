"""Merangkai semua bagian dan menjalankan tugas latar: pengingat, sesi terakhir, dan menahan diri saat main game."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import keyring
import psutil

from levian import config, planner
from levian.actions import launch, work
from levian.actions.base import Context, names
from levian.brain import models, prompt
from levian.brain.local import LocalBrain
from levian.contracts import Command, Entry, Item
from levian.engine import Engine
from levian.habits import clock
from levian.memory.db import Memory
from levian.privacy.gateway import Gateway
from levian.router.classifier import Router
from levian.shell.lively import Lively
from levian.social import greeting
from levian.sources import apps, laptop, study, win

log = logging.getLogger("levian")
_SERVICES = {"haiku": "LEVIAN_ANTHROPIC", "gemini": "LEVIAN_GOOGLE"}
_USER = "api"
_IDLE_SECONDS = 300
_KNOWN_APPS = ("Spotify", "Google Chrome", "Microsoft Edge", "Firefox", "Word", "Excel", "Notion", "Figma", "Canva", "WhatsApp", "Discord", "Steam", "Notepad")
_DAYS = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember")


def read_key(provider: str) -> str | None:
    return keyring.get_password(_SERVICES[provider], _USER)


_COOLED = 75
"""Derajat GPU yang dianggap sudah dingin lagi."""


class Runtime:
    def __init__(self, folder: Path | None = None) -> None:
        folder = folder or config.data_dir()
        self.settings = config.Settings(folder)
        self.memory = Memory(folder / "levian.db")
        self.ctx = Context(self.settings, self.memory, boot=datetime.fromtimestamp(int(psutil.boot_time()) // 60 * 60).isoformat(), private=lambda: self.settings["brain_mode"] not in ("otomatis", "luar"))
        best, spare = models.for_laptop(psutil.virtual_memory().total / 2**30, laptop.vram_gb())
        self.brain = LocalBrain(folder / "models", best, busy=self.gaming, spare=spare)
        self.gateway = Gateway(folder / "levian-kiriman.db", private=self.ctx.private, limit_usd=lambda: float(self.settings["limit_usd"]), key=read_key,
                               chosen=lambda: self.settings["cloud"] if self.settings["cloud"] in _SERVICES else "haiku")
        self.brain.names = lambda: prompt.names(self.ctx.catalog)
        self.ctx.sent = self.gateway.handed_over
        self.ctx.judge, self.ctx.wish = self.brain.weigh, self.brain.wish
        self.engine = Engine(self.ctx, Router(config.ROOT / "levian/router/model/e5" if (config.ROOT / "levian/router/model/e5").is_dir() else folder / "models"), self.brain, self.gateway)
        self.on_card: Callable[[bool], None] = lambda visible: None
        self.on_change: Callable[[], None] = lambda: None
        self.hotkey, self.hotkey_ok = "Alt+Spasi", False
        self.wall = Lively()
        self._loose: list[tuple[str, int, int]] = []
        self._game, self._day = False, None
        self._used, self._warming = time.monotonic(), threading.Lock()
        self._stop, self._wake = threading.Event(), threading.Event()
        self._threads: list[threading.Thread] = []
        self._showing: tuple[int, bool] | None = None
        self._seen: set[str] | None = None

    # Hidup dan mati

    def start(self) -> None:
        self.refresh_study()
        for name, work_ in (("levian-siap", self._prepare), ("levian-latar", self._background)):
            thread = threading.Thread(target=work_, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        self.brain.stop()
        for thread in self._threads:
            thread.join(3)
        self.memory.close()

    def refresh_study(self) -> None:
        """Yang cepat (di bawah 50 ms), jadi boleh sebelum jendela muncul."""
        aliases = self.settings["course_aliases"]
        self.ctx.catalog.matkul, self.ctx.courses = study.courses(study.courses_root(self.settings["courses_root"]), aliases)
        self.ctx.catalog.proyek, self.ctx.projects = study.projects()
        same = {e.id.lower() for e in self.ctx.catalog.matkul} | {e.label.lower() for e in self.ctx.catalog.matkul}
        self.ctx.catalog.proyek = [e for e in self.ctx.catalog.proyek if e.label.lower() not in same]  # folder kuliah yang pernah dibuka di editor
        self.ctx.games = apps.games()
        self.ctx.catalog.game = apps.game_entries(self.ctx.games)
        self.ctx.catalog.situs = [Entry(k, k.upper() if len(k) < 4 else k.capitalize()) for k in self.settings["sites"]]
        self.ctx.catalog.nickname(self.settings["nicknames"])

    def _prepare(self) -> None:
        try:
            self.ctx.apps = apps.installed()
            self.ctx.catalog.app = apps.entries(self.ctx.apps, self.settings["app_aliases"])
            self.ctx.catalog.nickname({"browser": self._browser(), **self.settings["nicknames"]})
            self.engine.router.predict("halo", self.ctx.catalog, datetime.now())  # memuat pengenal kalimat sebelum perintah pertama
            self._loose = [row for row in work.loose_ends(self.ctx, 6) if row[2]]
        except Exception as error:  # tanpa daftar app, Levian tetap bisa dipakai untuk tugas dan file
            log.error("persiapan gagal: %s", type(error).__name__)
        self.on_change()

    def _background(self) -> None:
        """Bangun hanya saat ada pengingat atau tiap menit; tidak ada polling cepat."""
        minutes = 0
        while not self._stop.is_set():
            try:
                self._game = self._detect_game()
                self.brain.rest()
                if time.monotonic() - self._used > _IDLE_SECONDS:
                    self.engine.router.lepas()
                self._watch_deadlines()
                if not self._game:
                    self.memory.close_alerts("panas-")  # gamenya sudah ditutup
                elif minutes % 2 == 0:
                    self._watch_heat()
                if minutes % 5 == 0:
                    self._remember_session()
                if self._day != (today := datetime.now().date()):
                    self._day = today
                    self.memory.prune()
                    self.gateway.prune()
                self._show_due()
            except Exception as error:
                log.error("tugas latar gagal: %s", type(error).__name__)
            minutes += 1
            self._wake.wait(self._pause(datetime.now()))
            self._wake.clear()

    def _pause(self, now: datetime) -> float:
        upcoming = self.memory.next_card(now)
        return 60.0 if upcoming is None else min(60.0, max(1.0, (upcoming - now).total_seconds()))

    def warm(self) -> None:
        """Dipanggil saat bar dibuka: menyiapkan otak selagi user mengetik. Dengan baterai, model besar menunggu sampai benar-benar perlu."""
        self._used = time.monotonic()

        def work_() -> None:
            if not self._warming.acquire(blocking=False):
                return
            try:
                self.engine.router.predict("halo", self.ctx.catalog, datetime.now())
                battery = psutil.sensors_battery()
                if self.settings["brain_mode"] != "luar" and (battery is None or battery.power_plugged) and self.brain.state == "mati" and not self.gaming():
                    self.brain.warm()
            finally:
                self._warming.release()

        threading.Thread(target=work_, name="levian-hangat", daemon=True).start()

    def wake(self) -> None:
        self._wake.set()

    # Game

    def _detect_game(self) -> bool:
        return bool(launch.alive(list(self.ctx.games.values()))) if self.ctx.games else False

    def gaming(self) -> bool:
        return self._game or win.fullscreen()

    # Kartu

    def _watch_deadlines(self) -> None:
        now = datetime.now()
        for task in self.memory.tasks():
            left, event = datetime.fromisoformat(task["due"]) - now, planner.is_event(task["title"], task["lasts"])
            if event and left < -timedelta(minutes=task["lasts"] or 60):
                self.memory.finish_task(task["id"])  # acara yang sudah lewat tidak perlu ditandai selesai oleh user
                continue
            for hours, urgent in ((2, True), (24, True), (72, False)):
                if timedelta(0) < left <= timedelta(hours=hours):
                    self.memory.add_card(now, task["title"], f"{'Mulai' if event else 'Tenggat'} {work.when(datetime.fromisoformat(task['due']), now)}. {self._neglect(task) or ''}".strip(), urgent, f"tenggat-{task['id']}-{hours}")
                    break

    def _watch_heat(self) -> None:
        reading = laptop.gpu()
        if reading.get("throttled") and reading.get("gpu_c", 0) >= 87:
            now = datetime.now()
            self.memory.add_card(now, f"GPU {reading['gpu_c']}°C dan mulai menahan kecepatan", "Cek ventilasinya, atau turunkan setelan grafis.", True, f"panas-{now:%Y%m%d%H}")
        elif 0 < reading.get("gpu_c", 0) < _COOLED:
            self.memory.close_alerts("panas-")  # sudah dingin, jadi kabarnya basi

    def current_card(self) -> dict[str, Any] | None:
        for card in self.memory.due_cards(datetime.now()):
            if card["urgent"] or not self.gaming():
                return {"id": card["id"], "title": card["title"], "body": card["body"], "urgent": bool(card["urgent"])}
        return None

    def _show_due(self) -> None:
        card = self.current_card()
        now = (card["id"], self.gaming()) if card else None  # setelah game ditutup, kartu yang sama harus bisa diklik lagi
        if now != self._showing:
            self._showing = now
            self.on_card(card is not None)

    def dismiss(self, card_id: int) -> None:
        self.memory.close_card(card_id)
        self.wake()

    # Sesi

    def _remember_session(self) -> None:
        running = win.processes()
        shown = {running.get(w.pid, "") for w in win.windows()}
        opened = [a.id for a in self.ctx.apps.values() if a.folder and any(a.owns(exe) for exe in shown)]
        if opened:
            self.memory.save_session(self.ctx.boot, opened[:12], next(iter(self.ctx.projects), ""))
        if self.ctx.apps:
            self._watch(opened, datetime.now())

    def _watch(self, visible: list[str], now: datetime) -> None:
        """Mencatat app yang baru muncul sejak pemeriksaan sebelumnya. Hanya nama app dan jamnya, hanya di laptop ini."""
        if not self.settings["learn"]:
            self._seen = None
            return
        if self._seen is None:  # Levian baru jalan: yang sudah tercatat sejak laptop menyala bukan pembukaan baru
            self._seen = {app for _, app in self.memory.opens(datetime.fromisoformat(self.ctx.boot))}
        self.memory.add_opens(now, [i for i in visible if i not in self._seen and not launch.is_tool(self.ctx.apps[i].name)])
        self._seen = set(visible)

    def _browser(self) -> str:
        try:
            return launch.browser(self.ctx).name
        except launch.ActionError:
            return ""

    # Beranda

    def _neglect(self, task: dict[str, Any]) -> str | None:
        """Penjaga tenggat: berapa lama folder mata kuliahnya tidak disentuh."""
        folder = self.ctx.courses.get(task["course"])
        touched = study.last_touched(folder) if folder else None
        days = (datetime.now() - touched).days if touched else 0
        return f"Foldernya belum kamu sentuh {days} hari." if days >= 2 else None

    def home(self) -> dict[str, Any]:
        now = datetime.now()
        items: list[dict[str, Any]] = []
        for task in self.memory.tasks():
            due = datetime.fromisoformat(task["due"])
            if due - now > timedelta(days=3):
                break
            days = (due.date() - now.date()).days
            event = planner.is_event(task["title"], task["lasts"])
            left = "sedang berlangsung" if due < now and event else "sudah lewat tenggat" if due < now else f"mulai {work.when(due, now)}" if event else f"tenggatnya {work.when(due, now)}" if days < 2 else f"tinggal {days} hari"
            text = f"{task['title']} {left}. {self._neglect(task) or ''}".strip()
            items.append({"id": f"tugas-{task['id']}", "level": "mendesak" if days < 2 else "info", "text": text,
                          "command": {"label": "Lanjutkan", "text": f"lanjut {task['course']}"} if task["course"] in self.ctx.courses else None})
        for name, _, ahead in self._loose:
            items.append({"id": f"git-{name}", "level": "info", "text": f"{ahead} commit di {name} belum di-push.", "command": {"label": "Buka", "text": f"lanjut {name}"}})
        titles = {t["id"]: t["title"] for t in self.memory.tasks()}
        if session := next((b for b in self.memory.blocks() if b["end"] > now.isoformat() and b["start"][:10] == now.date().isoformat() and b["task"] in titles), None):
            start, end = datetime.fromisoformat(session["start"]), datetime.fromisoformat(session["end"])
            items.insert(0, {"id": f"jadwal-{session['id']}", "level": "info", "text": f"{'Sekarang' if start <= now else 'Nanti'} {start:%H.%M}–{end:%H.%M} waktunya {titles[session['task']]}.",
                             "command": {"label": "Jadwal hari ini", "text": "jadwalku hari ini apa aja"}})
        items.sort(key=lambda i: i["level"] != "mendesak")
        if not items and not self.settings["first_run"] and (groups := self.engine.groups()):
            group, together = groups[0]
            listed = names([i.label for i in together])
            items.append({"id": f"kebiasaan-{'-'.join(group.apps)}", "level": "info", "text": f"{listed} sering kamu buka bareng, biasanya sekitar {clock(group.around)}. Mau jadi satu perintah?",
                          "command": {"label": "Jadikan satu", "text": f"jadikan satu perintah: {', '.join(i.label for i in together)}"}})
        chips = [{"label": label, "text": f"mau {mode}"} for mode, label in (("main", "Main"), ("ngoding", "Ngoding")) if self._ready(mode)]
        if recent := self._recent_course():
            chips.insert(0, {"label": f"Lanjut {self._short(recent)}", "text": f"lanjut {recent}"})
        chips += [{"label": r["label"][:20].capitalize(), "text": r["label"]} for r in sorted(self.memory.routines(), key=lambda r: r["at"], reverse=True) if r["key"].startswith("=")][:max(0, 3 - len(chips))]
        if self.memory.last_session(self.ctx.boot):
            chips.append({"label": "Seperti kemarin", "text": "seperti kemarin"})
        state = self.brain.state
        label = {"siap": "Otak lokal siap", "mati": "Otak lokal istirahat", "belum_ada": "Otak lokal belum diunduh (opsional)", "mengunduh": f"Mengunduh otak lokal {self.brain.percent}%"}[state]
        return {"greeting": greeting(now, self.settings["name"]), "name": self.settings["name"], "date_text": f"{_DAYS[now.weekday()]}, {now.day} {_MONTHS[now.month - 1]}", "items": items[:3],
                "empty_text": "Tidak ada yang mendesak.", "chips": chips[:4], "private": self.ctx.private(), "brain": {"state": state, "label": label}, "first_run": self.settings["first_run"], "examples": self._examples()}

    def _ready(self, mode: str) -> bool:
        return self.engine._knows(Command("jalankan_mode", (Item("mode", mode, mode),)))

    def _examples(self) -> list[str]:
        """Contoh dari app yang benar-benar ada di laptop ini, supaya percobaan pertama pasti jalan."""
        here = [n for n in _KNOWN_APPS if any(a.name.lower() == n.lower() for a in self.ctx.apps.values())][:2]
        first = [f"buka {here[0].lower()}"] if here else []
        teach = [f"kalau aku mau kerja, buka {' sama '.join(n.lower() for n in here)}"] if len(here) > 1 else []
        plan = ["jadwalin semua tugasku"] if len(self.memory.tasks()) > 1 else []
        return [*first, *plan, *teach, "kok laptopku ngelag?", "kamu bisa apa aja?"][:4]

    def _short(self, course: str) -> str:
        """Sebutan pendek mata kuliah, supaya tombolnya tidak terpotong."""
        entry = next((e for e in self.ctx.catalog.matkul if e.id == course), None)
        short = min((a for a in entry.aliases if len(a) > 1), key=len, default=course) if entry and len(course) > 14 else course
        return short.upper() if len(short) <= 4 else short

    def _recent_course(self) -> str | None:
        """Mata kuliah yang foldernya paling baru disentuh, dihitung sekali per jam."""
        hour = datetime.now().replace(minute=0, second=0, microsecond=0)
        if getattr(self, "_recent", (None, None))[0] != hour:
            touched = [(t, name) for name, folder in self.ctx.courses.items() if (t := study.last_touched(folder))]
            self._recent = (hour, max(touched)[1] if touched else None)
        return self._recent[1]
