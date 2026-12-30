"""Membaca jendela dan proses Windows. Tidak ada yang diubah di sini."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

import psutil

u32 = ctypes.WinDLL("user32", use_last_error=True)
_CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
u32.EnumWindows.argtypes = [_CALLBACK, wintypes.LPARAM]
u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u32.GetWindowTextLengthW.argtypes = u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_dwm = ctypes.WinDLL("dwmapi")


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    pid: int


def windows() -> list[Window]:
    found: list[Window] = []

    def visit(handle: int, _: int) -> bool:
        if u32.IsWindowVisible(handle) and (length := u32.GetWindowTextLengthW(handle)):
            cloaked = ctypes.c_int(0)  # app UWP yang tertidur tetap "visible" tetapi tidak tampak
            _dwm.DwmGetWindowAttribute(wintypes.HWND(handle), 14, ctypes.byref(cloaked), 4)
            if not cloaked.value:
                title, pid = ctypes.create_unicode_buffer(length + 1), wintypes.DWORD()
                u32.GetWindowTextW(handle, title, length + 1)
                u32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
                found.append(Window(handle, title.value, pid.value))
        return True

    u32.EnumWindows(_CALLBACK(visit), 0)
    return found


def processes() -> dict[int, str]:
    """pid → lokasi exe, huruf kecil. Proses yang tidak boleh dibaca dilewati."""
    found = {}
    for p in psutil.process_iter(["exe"]):
        if p.info["exe"]:
            found[p.pid] = os.path.normcase(p.info["exe"])
    return found


def fullscreen() -> bool:
    """Game atau presentasi memenuhi layar, menurut Windows sendiri."""
    state = ctypes.c_int()
    ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)
