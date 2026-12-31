"""Laptop tiruan: Windows, jendela, folder, dan suara palsu di bawah kode aksi yang asli. Tidak ada app sungguhan yang disentuh."""

from __future__ import annotations

import os
import re
import time
from datetime import datetime
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from levian.actions import REGISTRY, desktop, launch, work
from levian.actions.base import Action, ActionError, Context, Outcome, Preview
from levian.config import Settings
from levian.contracts import Catalog, Command, Entry
from levian.memory import db
from levian.router.train import muat_katalog
from levian.sources import study
from levian.sources.apps import App, entries, game_entries, windows_pages
from levian.sources.win import Window

NOW = datetime(2026, 12, 31, 19, 0)  # Kamis; semua label waktu dihitung dari sini
_TRAY = {"discord", "steam", "spotify", "whatsapp", "telegram", "docker"}
_COURSE_FOLDERS = {"nlp": ["Tugas 1 Tokenisasi", "Tubes Klasifikasi", "Materi"], "manpro": ["Bismillah Presentasi", "Laporan Akhir", "WBS dan Gantt"], "ka": ["Laporan Akhir", "Praktikum"],
                   "jarkom": ["Laporan Praktikum", "Topologi"], "basdat": ["Tugas ERD", "Praktikum SQL"], "sisop": ["Tugas Penjadwalan"], "imk": ["Prototype Figma", "Laporan Akhir"]}
_FILES = {"nlp": ["NLP13_evaluasi_model.pdf", "catatan nlp.md"], "manpro": ["presentasi manpro kelompok 4.pptx", "WBS proyek.xlsx"], "ka": ["slide neural network.pptx", "KA_bab5.pdf"],
          "jarkom": ["subnetting.pdf", "modul 7 routing.pdf"], "basdat": ["normalisasi.pdf", "tugas erd.docx"], "sisop": ["penjadwalan cpu.pdf"], "imk": ["heuristik nielsen.pdf"]}
_real_actions = dict(REGISTRY)


class _Clock(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        return NOW


TAUGHT = {"main": {"apps": ["Steam", "Discord", "Spotify"]}, "ngoding": {"apps": ["Claude"], "project": True, "sites": ["lms"]}, "nugas": {"apps": ["Claude"], "sites": ["lms"]},
          "bersih": {"disk": True}, "presentasi": {"slides": True, "awake": True}, "kuis": {"split": ["lms", "gemini"]}}
"""Kebiasaan yang sudah diajarkan pemilik laptop contoh ini. Levian yang baru dipasang belum tahu apa pun."""


def _theirs(own: dict[str, Any]) -> Catalog:
    ours = {"fileexplorer", "windowsexplorer", "taskmanager", "commandprompt", "cmd", "settings", "setelan"}  # sudah disediakan laptopnya
    found = {k: App(k, name) for name in own["app"] if (k := re.sub(r"\W", "", name.lower())) and k not in ours}
    games = {k: App(k, name) for name in own.get("game", ()) if (k := re.sub(r"\W", "", name.lower()))}
    return Catalog(app=entries(found, {}), game=game_entries(games))


_NEEDS_APP = frozenset(".doc .docx .xls .xlsx .ppt .pptx .psd .ai .aep .prproj .indd .cdr .dwg .skp .blend .fig .rdata .sav".split())
"""Tanpa appnya, Windows menolak membukanya. PDF, gambar, dan teks punya penampil bawaan."""
_READERS = ((".pdf", ("acrobat", "foxit", "pdf", "edge", "chrome")), (".docx.doc.rtf.odt", ("word", "wps", "libreoffice")), (".xlsx.xls.csv.ods", ("excel", "wps", "libreoffice")), (".pptx.ppt.odp", ("powerpoint", "wps", "libreoffice")),
            (".png.jpg.jpeg.heic", ("photos", "photoshop", "paint")), (".mp4.mov.mkv.mp3.wav", ("vlc", "mediaplayer", "spotify")), (".txt.md.log", ("notepad",)), (".psd", ("photoshop",)), (".ai", ("illustrator",)))


class Laptop:
    def __init__(self, folder: Path, visible: list[str], hidden: list[str], stuck: list[str] = (), tasks: list[tuple[str, str, str]] = (), taught: bool = True, own: dict[str, Any] | None = None) -> None:  # type: ignore[assignment]
        """`own`: laptop milik orang lain, {"nama", "app": [...], "game": [...], "folder": ["Documents/Keuangan"], "file": ["Documents/Keuangan/rekap.xlsx"]}."""
        self.home, self.stuck, self.done, self.ids = folder / "home", set(stuck), [], count(400, 4)
        self.windows: list[Window] = []
        self.processes: dict[int, str] = {4: r"c:\windows\system32\svchost.exe", 8: r"c:\windows\explorer.exe"}
        self.level, self.muted, self.small = 50, False, set()
        self.own = own
        catalog = _theirs(own) if own else muat_katalog()
        catalog.app += [Entry("agide", "Antigravity IDE", ("antigravity ide",)), Entry("taskmgr", "Task Manager"), Entry("cmd", "Command Prompt", ("cmd",))][1 if own else 0:]
        apps = {e.id: App(e.id, e.label, rf"c:\apps\{e.id}\{e.id}.exe", rf"c:\apps\{e.id}") for e in catalog.app}
        pages = windows_pages()
        catalog.app += entries(pages, {})
        apps |= pages
        semester = self.home / "Documents/Semester 5"
        courses, projects = {}, {}
        for name in (own or {}).get("folder", ()):
            (self.home / name).mkdir(parents=True, exist_ok=True)
        for name in (own or {}).get("file", ()):
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text("isi", encoding="utf-8")
        if own:
            catalog.matkul, courses = study.courses(study.courses_root("", [self.home / "Documents", self.home / "Desktop"]), {})
        for entry in catalog.matkul if not own else ():
            root = courses[entry.id] = semester / entry.label
            for name in _COURSE_FOLDERS[entry.id]:
                (root / name).mkdir(parents=True)
            for name in _FILES[entry.id]:
                (root / name).write_text("isi", encoding="utf-8")
        for entry in catalog.proyek:
            (projects.setdefault(entry.id, self.home / "Documents/proyek" / entry.label)).mkdir(parents=True)
        for name in ("Desktop" if own else "Desktop/foto kegiatan", "Documents", "Downloads"):
            (self.home / name).mkdir(parents=True, exist_ok=True)
        (folder / "data").mkdir()
        settings = Settings(folder / "data")
        if own:
            settings.update(name=own["nama"])
            catalog.situs = [Entry(k, k.upper() if len(k) < 4 else k.capitalize()) for k in settings["sites"]]
            catalog.nickname({"browser": next((e.label for w in ("chrome", "edge", "firefox", "brave", "opera") for e in catalog.app if w in e.label.lower()), "")})
        else:
            settings.update(name="Raka", sites={**{e.id: f"https://{e.id}.contoh.com/" for e in catalog.situs}, "lms": "https://lms.contoh.ac.id/"})
        if taught:
            settings.update(modes=TAUGHT)
        self._patch()
        self.memory = db.Memory(folder / "data/levian.db")
        for title, course, due in tasks:
            self.memory.add_task(title, course, datetime.fromisoformat(due))
        self.ctx = Context(settings, self.memory, catalog, apps, {e.id: App(str(n), e.label, "", rf"d:\steam\{e.id}") for n, e in enumerate(catalog.game, 100)}, courses, projects, boot="b", now=lambda: NOW)
        for key in (k for k in visible if k in apps):
            self.start(key)
        for key in (k for k in hidden if k in apps):
            self.processes[next(self.ids)] = apps[key].exe

    # Yang dilihat dan diubah kode aksi

    def start(self, key: str, title: str = "") -> None:
        app = self.ctx.apps[key]
        pid = next((p for p, e in self.processes.items() if e == app.exe), None) or next(self.ids)
        self.processes[pid] = app.exe
        old = next((w for w in self.windows if w.pid == pid), None)
        if old and title:
            self.windows.remove(old)
        if not old or title:
            self.windows.append(Window(next(self.ids), f"{title} - {app.name}" if title else app.name, pid))

    def _reader(self, suffix: str) -> str | None:
        """App bawaan untuk satu jenis berkas di laptop ini, seperti yang dipilihkan Windows."""
        wanted = next((names for kinds, names in _READERS if suffix in kinds), ())
        return next((key for name in wanted for key in self.ctx.apps if name in key), None)

    def _startfile(self, thing: Any) -> None:
        text = str(thing)
        if text.startswith("shell:AppsFolder"):
            self.start(text.split("\\", 1)[1])
        elif text.startswith("spotify:search:"):
            self.start("spotify")
        elif text.startswith("ms-settings:"):
            self.processes[12] = r"c:\windows\system32\applicationframehost.exe"
            self.windows.append(Window(next(self.ids), "Settings", 12))
        elif text.startswith("steam://"):
            game = next(g for g in self.ctx.games.values() if g.id == text.rsplit("/", 1)[1])
            pid = next(self.ids)
            self.processes[pid] = game.folder + r"\game.exe"
            self.windows.append(Window(next(self.ids), game.name, pid))
        elif Path(text).is_dir():
            self.windows.append(Window(next(self.ids), Path(text).name, 8, folder=True))
        elif reader := self._reader(Path(text).suffix.lower()):
            self.start(reader, Path(text).name)
        elif Path(text).suffix.lower() in _NEEDS_APP:
            error = OSError("tidak ada app untuk jenis ini")
            error.winerror = 1155
            raise error
        else:
            pid = next(self.ids)
            self.processes[pid] = r"c:\windows\penampil.exe"
            self.windows.append(Window(next(self.ids), Path(text).name, pid))

    def _spawn(self, exe: str, *arguments: str) -> None:
        key = next(a.id for a in self.ctx.apps.values() if a.exe == exe)
        for argument in arguments or ("",):
            self.start(key, argument if "://" in argument else Path(argument).name)

    def _post(self, handle: int, message: int, *_: Any) -> None:
        window = next((w for w in self.windows if w.handle == handle), None)
        key = next((a.id for a in self.ctx.apps.values() if window and a.exe == self.processes.get(window.pid)), "")
        if window and message == 0x10 and key not in self.stuck:
            self.windows.remove(window)
            if key not in _TRAY and window.pid != 8 and not any(w.pid == window.pid for w in self.windows):
                self.processes.pop(window.pid, None)

    def _end(self, pids: list[int]) -> bool:
        for pid in pids:
            self.processes.pop(pid, None)
        return True

    def _patch(self) -> None:
        launch._WAIT = 0.4
        launch._spawn, launch.os.startfile = self._spawn, self._startfile  # type: ignore[attr-defined]
        launch.AWAKE.set, launch._split = lambda: None, lambda ctx, urls: True
        win = launch.win
        win.windows, win.processes, win.ask_to_end = lambda: list(self.windows), lambda: dict(self.processes), self._end
        win.u32 = _Keys(self)  # type: ignore[assignment]
        desktop.volume.read = lambda: (self.level, self.muted)
        desktop.volume.write = self._volume
        desktop.study.spot = lambda name: self.home / name
        Path.home = classmethod(lambda cls: self.home)  # type: ignore[method-assign,assignment]
        work._wait_title = lambda words, seconds=1: [w for w in words if any(w.lower() in x.title.lower() for x in self.windows)]
        db.datetime = _Clock
        REGISTRY.update(_real_actions)
        always = lambda c, m, o: o  # noqa: E731
        REGISTRY["cek_laptop"] = Action(lambda c, m: Outcome("Disk C sisa 84 GB, terpakai 82%." if re.search(r"disk|storage|space|penyimpanan", m.text, re.I) else "Suhu CPU 71 derajat, RAM 11 dari 16 GB, disk C sisa 84 GB.", ("RAM terbesar: Google Chrome 3,1 GB",)), always)
        REGISTRY["status_git"] = Action(lambda c, m: Outcome("Ada 1 hal yang belum beres.", ("kasirku: 2 file belum di-commit",)), always)
        REGISTRY["kunci_layar"] = Action(lambda c, m: Outcome("Layarnya kukunci."), always)
        REGISTRY["rapikan_downloads"] = Action(lambda c, m: Outcome("Tidak ada file baru yang cocok di Downloads."), always)
        work.has_claude = lambda: not self.own or any("claude" in a.lower() for a in self.own["app"])  # laptop orang lain biasanya tidak punya Claude Code
        REGISTRY["serahkan_ke_claude"] = Action(lambda c, m: Outcome("Claude Code sudah terbuka."), always, lambda c, m: Preview("Buka Claude Code", (m.text,), "Serahkan ke Claude Code?", m))
        for name, action in list(REGISTRY.items()):
            REGISTRY[name] = Action(self._noted(action.run), action.verify, action.preview)
        desktop.psutil = SimpleNamespace(process_iter=lambda fields: [SimpleNamespace(info={"exe": exe, "memory_info": SimpleNamespace(rss=(0.4 + n % 5 * 0.6) * 2**30)}) for n, exe in enumerate(self.processes.values())])

    def _noted(self, run: Any) -> Any:
        def noted(ctx: Context, command: Command) -> Outcome:
            entry = {"aksi": command.action, "ids": sorted(i.id for i in command.items if i.kind != "folder"), "kapan": command.when and command.when.isoformat(timespec="minutes"),
                     "isi": " ".join((command.text, command.where, *(Path(i.id).as_posix().rsplit("home/", 1)[-1] for i in command.items if i.kind == "folder"))).lower(), "dengan": command.using.id if command.using else "", "jadi": True}
            self.done.append(entry)
            try:
                return run(ctx, command)
            except ActionError:
                entry["jadi"] = False
                raise
        return noted

    def _volume(self, level: int, muted: bool) -> None:
        self.level, self.muted = level, muted

    def running(self) -> set[str]:
        visible, hidden = launch.running(self.ctx)
        return {a.id for a in (*visible, *hidden)}


class _Keys:
    """user32 palsu."""
    def __init__(self, laptop: Laptop) -> None:
        self.PostMessageW, self.laptop = laptop._post, laptop

    def ShowWindow(self, handle: int, how: int) -> int:
        self.laptop.small.add(int(handle))
        return 1

    def IsIconic(self, handle: int) -> bool:
        return int(handle) in self.laptop.small

    def keybd_event(self, *_: Any) -> None:
        pass


def rapi(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


__all__ = ["NOW", "Laptop", "os", "rapi", "time"]
