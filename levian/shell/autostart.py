"""Menyala bersama Windows lewat daftar Run milik user. Tidak butuh hak admin."""

from __future__ import annotations

import subprocess
import sys
import winreg
from pathlib import Path

_KEY, _NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "Levian"


def _command() -> str:
    if getattr(sys, "frozen", False):
        return subprocess.list2cmdline([sys.executable, "--autostart"])
    return subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")), str(Path(__file__).resolve().parents[2] / "run_levian.py"), "--autostart"])


def enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            return bool(winreg.QueryValueEx(key, _NAME)[0])
    except OSError:
        return False


def enable(on: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, _NAME, 0, winreg.REG_SZ, _command())
        elif enabled():
            winreg.DeleteValue(key, _NAME)
