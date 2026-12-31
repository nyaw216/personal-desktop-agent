"""Jendela Levian: panel di desktop, bar cepat, kartu melayang, dan setelan. Semuanya satu proses."""

from __future__ import annotations

import logging
import logging.handlers
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from typing import Any

import uvicorn
import webview

from levian import config
from levian.api import create_app
from levian.privacy.red import scrub
from levian.runtime import Runtime
from levian.shell import native
from levian.shell.lively import NotReady

SIZES = {"panel": (460, 470), "bar": (640, 64), "card": (360, 112), "settings": (720, 640), "chat": (1000, 720)}
_TITLES = {"settings": "Setelan Levian", "chat": "Levian"}
_LINKS = {"google_ai_studio": "https://aistudio.google.com/apikey", "claude_console": "https://platform.claude.com/settings/keys"}
_BACK = "#08151f"
log = logging.getLogger("levian")


class Bridge:
    """Jembatan JS ke Python. Hanya halaman Levian sendiri yang dijawab."""

    def __init__(self, shell: Shell, view: str) -> None:
        self._shell, self._view = shell, view

    def _ours(self) -> None:
        window = self._shell.windows.get(self._view)
        if not window or not str(window.get_current_url() or "").startswith(self._shell.base + "/"):
            raise PermissionError("Halaman ini tidak dikenal.")

    def get_session_config(self) -> dict[str, str]:
        self._ours()
        return {"token": self._shell.token, "version": config.VERSION}

    def hide(self) -> None:
        self._ours()
        if self._view == "settings":
            self._shell.close_settings()
        elif self._view in ("bar", "card"):
            self._shell.hide(self._view)

    def resize(self, height: float) -> None:
        self._ours()
        if self._view == "bar":
            self._shell.resize_bar(max(64, min(560, int(height))))

    def open_view(self, name: str) -> None:
        self._ours()
        if name == "settings":
            self._shell.open_settings()
        elif name == "chat":
            self._shell.open_chat()

    def quit(self) -> None:
        self._ours()
        threading.Thread(target=self._shell.quit, daemon=True).start()  # tidak menutup jendela dari dalam panggilannya sendiri

    def open_link(self, name: str) -> None:
        self._ours()
        links = {**_LINKS, "model_license": self._shell.runtime.brain.model.url.partition("/resolve/")[0]}  # halaman model yang sedang ditawarkan
        if name in links:
            webbrowser.open(links[name])


class Shell:
    def __init__(self, runtime: Runtime, base: str, token: str) -> None:
        self.runtime, self.base, self.token = runtime, base, token
        self.windows: dict[str, Any] = {}
        self._lock = threading.RLock()
        self.closing = False

    def create(self, view: str, **options: Any) -> Any:
        width, height = SIZES[view]
        window = webview.create_window(_TITLES.get(view, f"Levian {view}"), url=f"{self.base}/?view={view}", js_api=Bridge(self, view),
                                       width=width, height=height, background_color=_BACK, **{"min_size": (width, height), **options})
        self.windows[view] = window

        def stay_home() -> None:
            if not str(window.get_current_url() or self.base).startswith(self.base):
                window.load_url(f"{self.base}/?view={view}")

        window.events.loaded += stay_home
        return window

    def handle(self, view: str) -> int:
        window = self.windows.get(view)
        return int(window.native.Handle.ToInt64()) if window and window.native else 0

    def _tell(self, view: str, call: str) -> None:
        window = self.windows.get(view)
        if window and window.events.loaded.is_set():
            try:
                window.evaluate_js(f"window.levian && window.levian.{call}()")
            except Exception as error:  # jendela bisa sedang ditutup
                log.info("jendela %s tidak menjawab: %s", view, type(error).__name__)

    def refresh(self) -> None:
        def work() -> None:
            for view in ("panel", "settings", "chat"):
                self._tell(view, "refresh")

        threading.Thread(target=work, daemon=True).start()

    # Panel

    def seat_panel(self) -> None:
        handle = self.handle("panel")
        left, top, right, _ = native.work_area()
        s = native.scale(handle)
        native.place(handle, right - int((SIZES["panel"][0] + 32) * s), top + int(32 * s), *SIZES["panel"])
        native.pin_to_desktop(handle)
        # Dibuat tanpa fokus supaya tidak merebut ketikan saat laptop menyala. Setelah itu harus bisa diklik lalu diketik.
        self.windows["panel"].focus = True
        native.allow_typing(handle)
        self.windows["panel"].native.Deactivate += lambda *_: native.to_bottom(handle)

    def apply_panel(self) -> None:
        panel = self.windows["panel"]
        if self.runtime.settings["panel"]:
            panel.show()
            native.to_bottom(self.handle("panel"))
        else:
            panel.hide()

    # Bar

    def toggle_bar(self) -> None:
        with self._lock:
            handle = self.handle("bar")
            if native.u32.IsWindowVisible(handle) and native.u32.GetForegroundWindow() == handle:
                self.hide("bar")
                return
            left, top, right, bottom = native.work_area()
            s = native.scale(handle)
            width, height = SIZES["bar"]
            native.place(handle, left + (right - left - int(width * s)) // 2, top + int((bottom - top) * 0.24), width, height, topmost=True)
            self.windows["bar"].show()
            native.bring_forward(handle)
        self.runtime.warm()
        self._tell("bar", "focus")

    def resize_bar(self, height: int) -> None:
        handle = self.handle("bar")
        s = native.scale(handle)
        native.u32.SetWindowPos(handle, None, 0, 0, int(SIZES["bar"][0] * s), int(height * s), 0x2 | 0x4 | 0x10)

    def hide(self, view: str) -> None:
        window = self.windows.get(view)
        if window:
            window.hide()

    # Kartu dan setelan dibuat saat dibutuhkan, supaya diamnya ringan.

    def show_card(self, visible: bool) -> None:
        with self._lock:
            if self.closing:
                return
            card = self.windows.get("card")
            if not visible:
                if card:
                    self.windows.pop("card")
                    card.destroy()
                return
            if card is None:
                card = self.create("card", frameless=True, easy_drag=False, on_top=True, focus=False, resizable=False, hidden=True)
                card.events.loaded.wait(10)
            handle = self.handle("card")
            _, top, right, bottom = native.work_area()
            s = native.scale(handle)
            playing = self.runtime.gaming()
            edge = top + int(20 * s) if playing else bottom - int((SIZES["card"][1] + 20) * s)  # di luar game tidak menutupi panel
            native.ghost(handle, click_through=playing)
            native.place(handle, right - int((SIZES["card"][0] + 20) * s), edge, *SIZES["card"], topmost=True)
            native.u32.ShowWindow(handle, 8)  # tampil tanpa mengambil fokus dari game
        self._tell("card", "refresh")
        if playing:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)  # kartu tidak terlihat di layar penuh eksklusif

    def open_settings(self) -> None:
        self._open("settings", (560, 480))

    def open_chat(self) -> None:
        self._open("chat", (480, 480))
        self.runtime.warm()
        self._tell("chat", "focus")

    def _open(self, view: str, smallest: tuple[int, int]) -> None:
        with self._lock:
            if self.closing:
                return
            if view in self.windows:
                native.bring_forward(self.handle(view))
                return
            window = self.create(view, min_size=smallest, resizable=True)
            window.events.closed += lambda: self.windows.pop(view, None)

    def close_settings(self) -> None:
        window = self.windows.get("settings")
        if window:
            threading.Thread(target=window.destroy, daemon=True).start()  # tidak menutup jendela dari dalam panggilannya sendiri

    def quit(self) -> None:
        if self.closing:  # panel yang tertutup memanggil ini lagi
            return
        self.closing = True
        for window in list(self.windows.values()):
            window.destroy()


def _serve(runtime: Runtime, token: str) -> tuple[uvicorn.Server, threading.Thread, str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    door = secrets.token_urlsafe(32)
    runtime.wall.session = (port, door)
    server = uvicorn.Server(uvicorn.Config(create_app(token, port, runtime, door), log_config=None, access_log=False, server_header=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, name="levian-api", daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    return server, thread, f"http://127.0.0.1:{port}"


class _Scrubbed(logging.Formatter):
    """Lapis terakhir: data merah tidak pernah tertulis di log, termasuk dari pustaka lain."""
    def format(self, record: logging.LogRecord) -> str:
        return scrub(super().format(record))


def _logging() -> None:
    handler = logging.handlers.RotatingFileHandler(config.data_dir() / "levian.log", maxBytes=256_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(_Scrubbed("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])


def main() -> int:
    instance = native.SingleInstance()
    if not instance.first:
        instance.wake_first()
        return 0
    _logging()
    if "--autostart" in sys.argv:
        time.sleep(4)  # memberi jalan program startup lain
    runtime, token = Runtime(), secrets.token_urlsafe(32)
    server, api, base = _serve(runtime, token)
    shell = Shell(runtime, base, token)
    panel = shell.create("panel", frameless=True, easy_drag=False, resizable=False, focus=False, hidden=not runtime.settings["panel"])
    shell.create("bar", frameless=True, easy_drag=False, resizable=False, on_top=True, hidden=True)
    stopped = threading.Event()
    keys: list[native.Hotkey] = []
    panel.events.closed += lambda: shell.quit()

    def ready() -> None:
        panel.events.shown.wait(10)
        shell.seat_panel()
        native.hide_from_switcher(shell.handle("bar"))
        shell.windows["bar"].native.Deactivate += lambda *_: None if runtime.engine.busy else shell.hide("bar")
        keys.append(native.Hotkey(shell.toggle_bar))
        runtime.hotkey, runtime.hotkey_ok = keys[0].label or "Alt+Spasi", bool(keys[0].label)
        instance.listen(shell.open_chat, stopped)
        last = [runtime.settings["panel"]]

        def changed() -> None:
            if last[0] != runtime.settings["panel"]:
                last[0] = runtime.settings["panel"]
                shell.apply_panel()
            shell.refresh()

        runtime.on_change, runtime.on_card = changed, shell.show_card
        runtime.start()
        if runtime.settings["wallpaper"]:
            try:
                runtime.wall.open()
            except (NotReady, OSError) as error:  # Lively dicopot atau berkasnya terkunci: jendela dan bar tetap jalan
                log.warning("wallpaper tidak tersambung: %s", type(error).__name__)
        if "--autostart" not in sys.argv:  # dibuka sendiri oleh user, jadi tampilkan tempat ngobrolnya
            shell.open_chat()

    # Penyimpanan WebView dipisah dari browser user dan tidak menyimpan apa pun antar sesi.
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--disable-background-networking --disable-component-update --disable-features=msSmartScreenProtection")
    try:
        webview.start(ready, debug=False, private_mode=True)
    finally:
        stopped.set()
        instance.wake_first()
        for key in keys:
            key.close()
        runtime.wall.close()
        runtime.close()
        server.should_exit = True
        api.join(5)
    return 0
