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
u32.GetClassNameW.argtypes = u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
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
    folder: bool = False
    """Jendela File Explorer. Prosesnya sama dengan desktop dan bilah tugas, jadi hanya jendelanya yang boleh ditutup."""


def windows() -> list[Window]:
    found: list[Window] = []

    def visit(handle: int, _: int) -> bool:
        if u32.IsWindowVisible(handle) and (length := u32.GetWindowTextLengthW(handle)):
            cloaked = ctypes.c_int(0)  # app UWP yang tertidur tetap "visible" tetapi tidak tampak
            _dwm.DwmGetWindowAttribute(wintypes.HWND(handle), 14, ctypes.byref(cloaked), 4)
            if not cloaked.value:
                title, kind, pid = ctypes.create_unicode_buffer(length + 1), ctypes.create_unicode_buffer(64), wintypes.DWORD()
                u32.GetClassNameW(handle, kind, 64)
                u32.GetWindowTextW(handle, title, length + 1)
                u32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
                found.append(Window(handle, title.value, pid.value, kind.value == "CabinetWClass"))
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


class _Unique(ctypes.Structure):
    _fields_ = [("pid", wintypes.DWORD), ("start", wintypes.FILETIME)]


def ask_to_end(pids: list[int]) -> bool:
    """Meminta app menutup diri lewat Restart Manager, cara yang sama dengan pemasang program. Tanpa paksaan: app yang menolak tetap hidup."""
    rm = ctypes.WinDLL("rstrtmgr")
    targets = []
    for pid in pids:
        handle = _k32.OpenProcess(0x1000, False, pid)
        if handle:
            try:
                start, other = wintypes.FILETIME(), wintypes.FILETIME()
                if _k32.GetProcessTimes(wintypes.HANDLE(handle), ctypes.byref(start), *[ctypes.byref(other)] * 3):
                    targets.append(_Unique(pid, start))  # waktu mulai ikut dicocokkan, jadi pid yang sudah berganti pemilik tidak kena
            finally:
                _k32.CloseHandle(handle)
    if not targets:
        return True
    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    if rm.RmStartSession(ctypes.byref(session), 0, key):
        return False
    try:
        return not rm.RmRegisterResources(session, 0, None, len(targets), (_Unique * len(targets))(*targets), 0, None) and rm.RmShutdown(session, 0, None) == 0
    finally:
        rm.RmEndSession(session)


def fullscreen() -> bool:
    """Game atau presentasi memenuhi layar, menurut Windows sendiri."""
    state = ctypes.c_int()
    ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)
