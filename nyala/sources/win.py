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
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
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


_denied: dict[int, str] = {}
"""Lokasi exe milik proses admin dan layanan. Membacanya lambat, jadi hanya sekali per proses."""


def processes() -> dict[int, str]:
    """pid → lokasi exe, huruf kecil. Proses yang tidak boleh dibaca dilewati."""
    found, buffer, pids = {}, ctypes.create_unicode_buffer(1024), psutil.pids()
    for pid in set(_denied).difference(pids):
        _denied.pop(pid, None)
    for pid in pids:
        handle = _k32.OpenProcess(0x1000, False, pid)  # hanya hak melihat nama
        if not handle:
            if pid not in _denied:
                try:
                    _denied[pid] = os.path.normcase(psutil.Process(pid).exe())
                except psutil.Error:
                    _denied[pid] = ""
            if _denied.get(pid):
                found[pid] = _denied[pid]
            continue
        try:
            size = wintypes.DWORD(len(buffer))
            if _k32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                found[pid] = os.path.normcase(buffer.value)
        finally:
            _k32.CloseHandle(handle)
    return found


def fullscreen() -> bool:
    """Game atau presentasi memenuhi layar, menurut Windows sendiri."""
    state = ctypes.c_int()
    ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)
