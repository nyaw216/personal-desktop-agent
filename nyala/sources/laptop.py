"""Kondisi laptop. Diagnosisnya aturan biasa, bukan AI. Nilai yang tidak terbaca adalah None, bukan nol karangan."""

from __future__ import annotations

import ctypes
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import psutil

_SOFT_HEAT, _HARD_HEAT, _POWER_CAP = 0x20, 0x40, 0x04
_NAMES = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "msedgewebview2.exe": "WebView2", "code.exe": "VS Code", "vmmem": "WSL/Docker", "vmmemwsl": "WSL/Docker",
          "language_server.exe": "Antigravity", "msmpeng.exe": "Windows Defender"}


@dataclass
class State:
    cpu: float
    ram: float
    ram_free_gb: float
    disk_free_gb: float
    disk_pct: float
    plugged: bool | None = None
    battery: int | None = None
    zone_c: float | None = None
    gpu: float | None = None
    gpu_c: int | None = None
    vram: float | None = None
    throttled: bool = False
    hogs: list[tuple[str, float]] = field(default_factory=list)
    """Nama app dan GB RAM-nya, terbesar lebih dulu."""
    busy: list[tuple[str, float]] = field(default_factory=list)
    """Nama app dan persen CPU seluruh laptop."""


def gpu() -> dict[str, Any]:
    try:
        import pynvml as nv

        nv.nvmlInit()
        try:
            h = nv.nvmlDeviceGetHandleByIndex(0)
            memory, reasons = nv.nvmlDeviceGetMemoryInfo(h), nv.nvmlDeviceGetCurrentClocksThrottleReasons(h)
            # Sebagian laptop menyalakan tanda panas lunak setiap kali dayanya dibatasi.
            hot = bool(reasons & _HARD_HEAT or (reasons & _SOFT_HEAT and not reasons & _POWER_CAP))
            return {"gpu": float(nv.nvmlDeviceGetUtilizationRates(h).gpu), "gpu_c": int(nv.nvmlDeviceGetTemperature(h, 0)),
                    "vram": 100 * memory.used / memory.total, "throttled": hot}
        finally:
            nv.nvmlShutdown()
    except Exception:  # tanpa NVIDIA, atau driver sedang diganti
        return {}


def zone_temperature() -> float | None:
    """Zona termal Windows: perkiraan suhu badan laptop, bukan tiap inti CPU."""
    try:
        import win32pdh

        path = r"\Thermal Zone Information(*)\Temperature"
        query = win32pdh.OpenQuery()
        try:
            counter = win32pdh.AddEnglishCounter(query, path)
            win32pdh.CollectQueryData(query)
            values = win32pdh.GetFormattedCounterArray(counter, win32pdh.PDH_FMT_DOUBLE)
            hottest = max(values.values()) - 273.15
            return round(hottest, 1) if 0 < hottest < 130 else None
        finally:
            win32pdh.CloseQuery(query)
    except Exception:  # penghitungnya tidak ada di semua laptop
        return None


def read(seconds: float = 0.6) -> State:
    before = {}
    for p in psutil.process_iter(["name"]):
        try:
            before[p] = sum(p.cpu_times()[:2])
        except psutil.Error:
            continue
    cpu = psutil.cpu_percent(seconds)
    ram, busy = defaultdict(float), defaultdict(float)
    cores = psutil.cpu_count() or 1
    for p, start in before.items():
        try:
            raw = p.info["name"] or ""
            if raw.lower() in ("system idle process", ""):
                continue
            name = _NAMES.get(raw.lower(), raw.removesuffix(".exe"))
            busy[name] += max(0.0, sum(p.cpu_times()[:2]) - start) / seconds / cores * 100
            info = p.memory_info()
            ram[name] += getattr(info, "private", info.rss) / 2**30
        except psutil.Error:
            continue
    memory, disk, battery = psutil.virtual_memory(), shutil.disk_usage("C:\\"), psutil.sensors_battery()

    def top(values: dict[str, float], least: float) -> list[tuple[str, float]]:
        return [(n, round(v, 1)) for n, v in sorted(values.items(), key=lambda i: -i[1])[:3] if v >= least]

    return State(cpu, memory.percent, memory.available / 2**30, disk.free / 2**30, 100 * disk.used / disk.total,
                 battery.power_plugged if battery else None, int(battery.percent) if battery else None,
                 zone_temperature(), hogs=top(ram, 0.3), busy=top(busy, 5), **gpu())


def diagnose(s: State) -> tuple[str, list[str], str | None]:
    """(kesimpulan, rincian, app yang layak ditutup). Yang paling mungkin terasa disebut lebih dulu."""
    causes: list[str] = []
    close = None
    if s.throttled or (s.gpu_c or 0) >= 87:
        causes.append(f"GPU {s.gpu_c}°C dan menahan kecepatannya karena panas")
    if (s.zone_c or 0) >= 95:
        causes.append(f"badan laptop panas (sekitar {s.zone_c:.0f}°C)")
    if s.ram >= 88:
        causes.append(f"RAM hampir penuh, sisa {s.ram_free_gb:.1f} GB")
        close = s.hogs[0][0] if s.hogs else None
    if s.cpu >= 85:
        causes.append(f"prosesor bekerja {s.cpu:.0f}%" + (f", paling banyak oleh {s.busy[0][0]}" if s.busy else ""))
    if (s.vram or 0) >= 93:
        causes.append(f"memori GPU terpakai {s.vram:.0f}%")
    if s.disk_free_gb < 20:
        causes.append(f"disk C sisa {s.disk_free_gb:.0f} GB")
    if s.plugged is False:
        causes.append("sedang memakai baterai, jadi performanya dibatasi")
    details = [f"Prosesor {s.cpu:.0f}% · RAM {s.ram:.0f}% (sisa {s.ram_free_gb:.1f} GB)"]
    if s.gpu_c is not None:
        details.append(f"GPU {s.gpu:.0f}%, {s.gpu_c}°C · memori GPU {s.vram:.0f}%")
    if s.zone_c is not None:
        details.append(f"Suhu badan laptop sekitar {s.zone_c:.0f}°C (perkiraan)")
    details.append(f"Disk C sisa {s.disk_free_gb:.0f} GB")
    if s.hogs:
        details.append("RAM terbanyak: " + ", ".join(f"{n} {gb:.1f} GB" for n, gb in s.hogs))
    text = "; ".join(causes)
    message = f"Kemungkinan penyebabnya: {text}." if causes else "Suhu, RAM, dan bebannya wajar. Kalau yang patah-patah gamenya, FrameCraft bisa mengukurnya."
    return message, details, close


def keep_awake(on: bool) -> None:
    """Layar tidak tidur selama presentasi. Berlaku untuk thread pemanggil saja."""
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x3 if on else 0))
