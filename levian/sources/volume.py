"""Volume utama dan volume tiap app di Windows lewat Core Audio. Ditulis langsung dengan ctypes supaya tidak menambah pustaka."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any
from uuid import UUID

_CLSID_ENUMERATOR, _IID_ENUMERATOR, _IID_VOLUME = "BCDE0395-E52F-467C-8E3D-C4579291692E", "A95664D2-9614-4F35-A746-DE8DB63617E6", "5CDF2C82-841E-4546-9722-0CF74078229A"


_IID_MANAGER, _IID_CONTROL, _IID_SIMPLE = "77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F", "BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D", "87CE5498-68D6-44E5-9215-6DA47EF883D8"


def _guid(text: str) -> Any:
    return (ctypes.c_byte * 16).from_buffer_copy(UUID(text).bytes_le)


def _call(this: Any, index: int, *arguments: Any) -> None:
    """Memanggil metode COM nomor `index` di tabel fungsinya."""
    table = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    code = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(type(a) if not isinstance(a, type(ctypes.byref(ctypes.c_int()))) else ctypes.c_void_p for a in arguments))(table[index])(this, *arguments)
    if code < 0:
        raise OSError(f"Core Audio menolak ({code & 0xFFFFFFFF:#x})")


class _Endpoint:
    def __init__(self, interface: str = _IID_VOLUME) -> None:
        self._interface = interface

    def __enter__(self) -> ctypes.c_void_p:
        ole = ctypes.WinDLL("ole32")
        self._ole, self._held = ole, []
        self._owned = ole.CoInitializeEx(None, 0) in (0, 1)
        enumerator, device, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(_guid(_CLSID_ENUMERATOR)), None, 23, ctypes.byref(_guid(_IID_ENUMERATOR)), ctypes.byref(enumerator)) < 0:
            raise OSError("Core Audio tidak tersedia")
        self._held.append(enumerator)
        _call(enumerator, 4, wintypes.DWORD(0), wintypes.DWORD(1), ctypes.byref(device))  # GetDefaultAudioEndpoint(eRender, eMultimedia)
        self._held.append(device)
        _call(device, 3, ctypes.byref(_guid(self._interface)), wintypes.DWORD(23), ctypes.c_void_p(None), ctypes.byref(volume))  # Activate
        self._held.append(volume)
        return volume

    def __exit__(self, *_: object) -> None:
        for thing in reversed(self._held):
            _call(thing, 2)
        if self._owned:
            self._ole.CoUninitialize()


def read() -> tuple[int, bool]:
    """(persen, senyap)"""
    with _Endpoint() as volume:
        level, muted = ctypes.c_float(), wintypes.BOOL()
        _call(volume, 9, ctypes.byref(level))
        _call(volume, 15, ctypes.byref(muted))
        return round(level.value * 100), bool(muted.value)


def write(percent: int, muted: bool) -> None:
    with _Endpoint() as volume:
        _call(volume, 7, ctypes.c_float(percent / 100), ctypes.c_void_p(None))
        _call(volume, 14, wintypes.BOOL(muted), ctypes.c_void_p(None))


def _sessions(pids: set[int], change: tuple[int, bool] | None = None) -> list[tuple[int, bool]]:
    """(persen, senyap) tiap aliran suara milik proses itu, setelah diubah bila diminta. Kosong: belum ada suara yang keluar."""
    result = []
    with _Endpoint(_IID_MANAGER) as manager:
        rows, count, held = ctypes.c_void_p(), ctypes.c_int(), []
        _call(manager, 5, ctypes.byref(rows))  # GetSessionEnumerator
        held.append(rows)
        try:
            _call(rows, 3, ctypes.byref(count))
            for n in range(count.value):
                session, control, simple, pid = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), wintypes.DWORD()
                _call(rows, 4, ctypes.c_int(n), ctypes.byref(session))
                held.append(session)
                _call(session, 0, ctypes.byref(_guid(_IID_CONTROL)), ctypes.byref(control))
                held.append(control)
                _call(control, 14, ctypes.byref(pid))
                if pid.value not in pids:
                    continue
                _call(session, 0, ctypes.byref(_guid(_IID_SIMPLE)), ctypes.byref(simple))
                held.append(simple)
                if change:
                    _call(simple, 3, ctypes.c_float(change[0] / 100), ctypes.c_void_p(None))
                    _call(simple, 5, wintypes.BOOL(change[1]), ctypes.c_void_p(None))
                level, muted = ctypes.c_float(), wintypes.BOOL()
                _call(simple, 4, ctypes.byref(level))
                _call(simple, 6, ctypes.byref(muted))
                result.append((round(level.value * 100), bool(muted.value)))
        finally:
            for thing in reversed(held):
                _call(thing, 2)
    return result


def read_app(pids: set[int]) -> tuple[int, bool] | None:
    """(persen, senyap) satu app, dibanding volume utama. None bila app itu belum mengeluarkan suara."""
    found = _sessions(pids)
    return max(found) if found else None


def write_app(pids: set[int], percent: int, muted: bool) -> None:
    _sessions(pids, (percent, muted))
