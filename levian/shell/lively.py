"""Levian sebagai wallpaper: paket halaman untuk app Lively Wallpaper. Levian tidak menyalin kode Lively, hanya menaruh halamannya sendiri dan menyuruh Lively menampilkannya."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import winreg
from pathlib import Path
from typing import Any

import psutil

from levian import config

_FOLDER = "levian"
_SESSION = "sesi.json"
_VERSION = "versi.json"
"""Halaman yang sudah tampil membandingkannya, lalu memuat ulang dirinya setelah Levian diperbarui."""
_PARTS = ("wallpaper.html", "wallpaper.css", "wallpaper.js", "laut.js", "tombol.js", "wallpaper.jpg", "LivelyInfo.json", "app.css", "maskot.css", "core.js", "maskot.js", "pesan.js")
_KEYBOARD = 2
"""Nilai `InputForward` di Lively untuk mouse dan keyboard."""

_PATIENCE = 45
"""Detik. Lively yang baru dibuka butuh waktu sebelum mau menerima perintah."""
_RETRY = 5


class NotReady(Exception):
    """Lively belum bisa dipakai. Pesannya untuk user."""


def clipboard() -> str:
    """Teks di papan klip. Hanya dipanggil saat user menekan Ctrl+V di wallpaper."""
    import win32clipboard

    try:
        win32clipboard.OpenClipboard()
        try:
            return str(win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT))
        finally:
            win32clipboard.CloseClipboard()
    except (win32clipboard.error, TypeError):  # kosong, berisi gambar, atau sedang dipakai app lain
        return ""


_DESKTOP = ("Progman", "WorkerW")
_PAGE = "Chrome_WidgetWin_1"
_DOWN, _UP = 0x0201, 0x0202


def touch() -> bool:
    """Mengulang klik user ke halamannya. Klik pertama sesudah memakai app lain hanya mengaktifkan desktop: Lively tidak meneruskannya, jadi halamannya tidak mendapat fokus dan ketikannya hilang."""
    import win32gui

    here = win32gui.GetCursorPos()
    if win32gui.GetClassName(win32gui.GetForegroundWindow()) not in _DESKTOP or win32gui.GetClassName(win32gui.GetAncestor(win32gui.WindowFromPoint(here), 2)) not in _DESKTOP:
        return False  # ada jendela lain di bawah kursor: kliknya bukan untuk wallpaper
    roots: list[int] = []
    win32gui.EnumWindows(lambda h, _: roots.append(h) if win32gui.GetClassName(h) in _DESKTOP else None, None)
    pages: list[int] = []
    for root in roots:
        try:
            win32gui.EnumChildWindows(root, lambda h, _: pages.append(h) if win32gui.GetClassName(h) == _PAGE and win32gui.GetWindowText(h) == "Levian" else None, None)
        except win32gui.error:  # tidak punya anak
            continue
    for page in pages:
        left, top, right, bottom = win32gui.GetWindowRect(page)
        if left <= here[0] < right and top <= here[1] < bottom:
            spot = (here[1] - top) << 16 | (here[0] - left)
            win32gui.PostMessage(page, _DOWN, 1, spot)
            win32gui.PostMessage(page, _UP, 0, spot)
            return True
    return False


def icons_shown() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced") as key:
            return not winreg.QueryValueEx(key, "HideIcons")[0]
    except OSError:
        return True


def _running() -> bool:
    return any((p.info["name"] or "").lower() == "lively.exe" for p in psutil.process_iter(["name"]))


class Lively:
    def __init__(self) -> None:
        local = Path(os.environ["LOCALAPPDATA"])
        self.data, self.exe = local / "Lively Wallpaper", local / "Programs/Lively Wallpaper/Lively.exe"
        self.session: tuple[int, str] | None = None
        """(port, token) pintu wallpaper selama Levian menyala."""

    def _settings(self) -> dict[str, Any]:
        try:
            values = json.loads((self.data / "Settings.json").read_text(encoding="utf-8-sig"))
            return values if isinstance(values, dict) else {}
        except (OSError, ValueError):
            return {}

    @property
    def folder(self) -> Path | None:
        library = self._settings().get("WallpaperDir")
        return Path(library) / "wallpapers" / _FOLDER if library and Path(library).is_dir() else None

    @property
    def found(self) -> bool:
        return self.exe.is_file() and self.folder is not None

    @property
    def typing(self) -> bool:
        """Lively diatur meneruskan ketikan, bukan hanya mouse."""
        return self._settings().get("InputForward") == _KEYBOARD

    @property
    def shown(self) -> bool:
        try:
            rows = json.loads((self.data / "WallpaperLayout.json").read_text(encoding="utf-8-sig"))
            return any(Path(str(r.get("LivelyInfoPath", ""))) == self.folder for r in rows)
        except (OSError, ValueError, AttributeError, TypeError):
            return False

    def install(self) -> Path:
        """Menyalin halaman versi ini. Aman diulang tiap Levian menyala."""
        folder = self.folder
        if not self.exe.is_file() or folder is None:
            raise NotReady("Lively Wallpaper belum terpasang. Pasang dulu dari rocksdanister.github.io/lively, buka sekali, lalu nyalakan lagi pilihan ini.")
        folder.mkdir(parents=True, exist_ok=True)
        for name in _PARTS:
            shutil.copyfile(config.ROOT / "levian/ui" / name, folder / name)
        mark = hashlib.sha256(b"".join((folder / name).read_bytes() for name in _PARTS)).hexdigest()[:12]
        (folder / _VERSION).write_text(json.dumps({"versi": mark}), encoding="utf-8")
        return folder

    def open(self) -> None:
        """Menyegarkan halamannya dan memberi tahu alamat serta token sesi ini."""
        folder = self.install()
        if self.session:
            fresh = folder / f"{_SESSION}.baru"
            fresh.write_text(json.dumps(dict(zip(("port", "token"), self.session, strict=True))), encoding="utf-8")
            fresh.replace(folder / _SESSION)

    def close(self) -> None:
        if folder := self.folder:
            (folder / _SESSION).unlink(missing_ok=True)

    def _tell(self, *order: str) -> None:
        subprocess.Popen([self.exe, *order], cwd=self.exe.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def show(self) -> None:
        """Selesai hanya bila Lively sendiri mencatat halaman ini sebagai wallpaper."""
        self.open()
        if not _running():
            self._tell()  # yang pertama dibuka mengabaikan perintah di belakang namanya
        end = time.monotonic() + _PATIENCE
        while True:
            self._tell("setwp", "--file", str(self.folder))
            again = time.monotonic() + _RETRY
            while not self.shown and time.monotonic() < again:
                time.sleep(min(0.2, _RETRY))
            if self.shown:
                break
            if time.monotonic() > end:
                self.close()
                raise NotReady("Lively tidak menampilkan halamannya. Buka Lively sampai jendelanya muncul, lalu nyalakan lagi pilihan ini.")
        self._tell("app", "--showIcons", "false")  # ketikan juga sampai ke desktop: ikon yang tampil bisa terpilih lalu terbuka oleh Enter

    def remove(self, icons: bool = True) -> None:
        """`icons`: ikon desktop tampil sebelum wallpaper ini dipasang."""
        if self.found and self.shown:
            self._tell("closewp", "--monitor", "-1")
        if self.found and icons and _running():
            self._tell("app", "--showIcons", "true")
        self.close()
