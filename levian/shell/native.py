"""Sentuhan Win32 untuk jendela Levian sendiri: lapisan paling bawah, tembus klik, pintasan global, satu instans."""

from __future__ import annotations

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32.FindWindowW.restype = u32.GetForegroundWindow.restype = u32.SetWindowLongPtrW.restype = wintypes.HWND
u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
u32.GetWindowLongW.argtypes, u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int], [wintypes.HWND, ctypes.c_int, ctypes.c_long]
u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HWND]
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
u32.SetForegroundWindow.argtypes = u32.IsWindow.argtypes = u32.IsIconic.argtypes = [wintypes.HWND]
u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

_EXSTYLE, _OWNER = -20, -8
_TOOL, _NOACTIVATE, _LAYERED, _THROUGH = 0x80, 0x08000000, 0x80000, 0x20
_NOSIZE, _NOMOVE, _NOACTIVATE_POS, _SHOW = 0x1, 0x2, 0x10, 0x40
_BOTTOM, _TOPMOST = wintypes.HWND(1), wintypes.HWND(-1)


def work_area() -> tuple[int, int, int, int]:
    area = wintypes.RECT()
    u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
    return area.left, area.top, area.right, area.bottom


def scale(handle: int) -> float:
    return u32.GetDpiForWindow(wintypes.HWND(handle)) / 96


def place(handle: int, x: int, y: int, width: int, height: int, topmost: bool = False) -> None:
    """Ukuran logis, posisi piksel. Tidak merebut fokus."""
    s = scale(handle)
    u32.SetWindowPos(handle, _TOPMOST if topmost else None, x, y, int(width * s), int(height * s), _NOACTIVATE_POS | (0 if topmost else 0x4))


def pin_to_desktop(handle: int) -> None:
    """Desktop dijadikan pemilik jendela: tetap ada setelah Win+D, dan tidak muncul di Alt+Tab atau bilah tugas."""
    u32.SetWindowLongW(handle, _EXSTYLE, u32.GetWindowLongW(handle, _EXSTYLE) | _TOOL)
    u32.SetWindowLongPtrW(handle, _OWNER, u32.FindWindowW("Progman", None))
    to_bottom(handle)


def to_bottom(handle: int) -> None:
    u32.SetWindowPos(handle, _BOTTOM, 0, 0, 0, 0, _NOSIZE | _NOMOVE | _NOACTIVATE_POS)


def allow_typing(handle: int) -> None:
    """Klik pada jendela ini boleh mengaktifkannya. Tanpa ini, ketikan tetap jatuh ke desktop."""
    u32.SetWindowLongW(handle, _EXSTYLE, u32.GetWindowLongW(handle, _EXSTYLE) & ~_NOACTIVATE)


def hide_from_switcher(handle: int) -> None:
    u32.SetWindowLongW(handle, _EXSTYLE, u32.GetWindowLongW(handle, _EXSTYLE) | _TOOL)


def ghost(handle: int, click_through: bool) -> None:
    """Kartu: tidak merebut fokus; tembus klik hanya saat game atau video layar penuh."""
    style = u32.GetWindowLongW(handle, _EXSTYLE) | _TOOL | _NOACTIVATE
    style = style | _LAYERED | _THROUGH if click_through else style & ~_THROUGH
    u32.SetWindowLongW(handle, _EXSTYLE, style)
    if click_through:
        u32.SetLayeredWindowAttributes(wintypes.HWND(handle), 0, 240, 2)


def bring_forward(handle: int) -> None:
    """Windows menolak perebutan fokus dari latar; penekan pintasan global diizinkan, jadi cukup diminta langsung."""
    u32.ShowWindow(handle, 9 if u32.IsIconic(handle) else 5)
    if not u32.SetForegroundWindow(handle):
        current = u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), None)
        ours = k32.GetCurrentThreadId()
        u32.AttachThreadInput(ours, current, True)
        u32.SetForegroundWindow(handle)
        u32.AttachThreadInput(ours, current, False)


class Hotkey:
    """Pintasan global. Thread-nya tidur di GetMessage, jadi tidak memakai CPU."""

    CHOICES = (("Alt+Spasi", 0x0001, 0x20), ("Ctrl+Alt+Spasi", 0x0003, 0x20), ("Ctrl+Alt+N", 0x0003, 0x4E))

    def __init__(self, pressed: Callable[[], None]) -> None:
        self._pressed, self.label, self._thread = pressed, "", 0
        ready = threading.Event()

        def loop() -> None:
            self._thread = k32.GetCurrentThreadId()
            for label, modifiers, key in self.CHOICES:
                if u32.RegisterHotKey(None, 1, modifiers | 0x4000, key):
                    self.label = label
                    break
            ready.set()
            message = wintypes.MSG()
            while self.label and u32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312:
                    self._pressed()
            u32.UnregisterHotKey(None, 1)

        threading.Thread(target=loop, name="levian-pintasan", daemon=True).start()
        ready.wait(3)

    def close(self) -> None:
        if self._thread:
            u32.PostThreadMessageW(self._thread, 0x0012, 0, 0)


class SingleInstance:
    """Peluncuran kedua hanya membangunkan yang pertama lewat event bernama."""

    def __init__(self) -> None:
        k32.CreateEventW.restype = wintypes.HANDLE
        self._event = wintypes.HANDLE(k32.CreateEventW(None, False, False, "Local\\Levian-bangun"))
        self.first = ctypes.get_last_error() != 183

    def wake_first(self) -> None:
        k32.SetEvent(self._event)

    def listen(self, woken: Callable[[], None], stopped: threading.Event) -> None:
        def loop() -> None:
            while True:
                if k32.WaitForSingleObject(self._event, 0xFFFFFFFF) != 0 or stopped.is_set():
                    return
                woken()

        threading.Thread(target=loop, name="levian-instans", daemon=True).start()
