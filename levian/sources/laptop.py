"""Kondisi laptop. Diagnosisnya aturan biasa, bukan AI. Nilai yang tidak terbaca adalah None, bukan nol karangan."""

from __future__ import annotations

import ctypes
import re
import shutil
import struct
import time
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


def vram_gb() -> float:
    """VRAM kartu NVIDIA seluruhnya, 0 bila tidak ada."""
    try:
        import pynvml as nv

        nv.nvmlInit()
        try:
            return nv.nvmlDeviceGetMemoryInfo(nv.nvmlDeviceGetHandleByIndex(0)).total / 2**30
        finally:
            nv.nvmlShutdown()
    except Exception:  # tanpa NVIDIA, atau driver sedang diganti
        return 0.0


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


def _snapshot() -> dict[int, tuple[str, float, float]]:
    """{pid: (nama, detik CPU, GB RAM pribadi)} untuk semua proses dalam satu panggilan, seperti Task Manager."""
    size = ctypes.c_ulong(1 << 20)
    while True:
        buffer = ctypes.create_string_buffer(size.value)
        status = ctypes.windll.ntdll.NtQuerySystemInformation(5, buffer, size, ctypes.byref(size))
        if status & 0xFFFFFFFF != 0xC0000004:  # buffer kurang besar
            break
        size.value += 1 << 16
    if status:
        return {}
    found, at = {}, 0
    while True:
        step, _, private = struct.unpack_from("<IIq", buffer, at)
        user, kernel, length = struct.unpack_from("<qqH", buffer, at + 0x28)
        name_at, _, pid = struct.unpack_from("<QqQ", buffer, at + 0x40)
        if pid:  # nol adalah waktu menganggur
            found[pid] = ((ctypes.string_at(name_at, length).decode("utf-16-le", "replace") if name_at else ""), (user + kernel) / 1e7, private / 2**30)
        if not step:
            return found
        at += step


def read(seconds: float = 0.4) -> State:
    before, started = _snapshot(), time.perf_counter()
    psutil.cpu_percent(None)
    zone, card = zone_temperature(), gpu()  # membaca sensor sekaligus mengisi waktu ukur
    time.sleep(max(0.0, seconds - (time.perf_counter() - started)))
    cpu, after = psutil.cpu_percent(None), _snapshot()
    elapsed = (time.perf_counter() - started) * (psutil.cpu_count() or 1)
    ram, busy = defaultdict(float), defaultdict(float)
    for pid, (raw, used, private) in after.items():
        if raw:
            name = _NAMES.get(raw.lower(), raw.removesuffix(".exe"))
            ram[name] += private
            if pid in before:
                busy[name] += max(0.0, used - before[pid][1]) / elapsed * 100
    memory, disk, battery = psutil.virtual_memory(), shutil.disk_usage("C:\\"), psutil.sensors_battery()

    def top(values: dict[str, float], least: float) -> list[tuple[str, float]]:
        return [(n, round(v, 1)) for n, v in sorted(values.items(), key=lambda i: -i[1])[:3] if v >= least]

    return State(cpu, memory.percent, memory.available / 2**30, disk.free / 2**30, 100 * disk.used / disk.total,
                 battery.power_plugged if battery else None, int(battery.percent) if battery else None,
                 zone, hogs=top(ram, 0.3), busy=top(busy, 5), **card)


def _koma(gb: float) -> str:
    return f"{gb:.1f}".replace(".", ",")


def answer(s: State, question: str) -> str:
    """Pertanyaan yang menyebut bendanya dijawab dengan angkanya. Kosong bila keluhannya umum."""
    q = question.lower()
    if re.search(r"\b(?:disk|storage|penyimpanan|ssd|drive|space)", q):
        return f"Disk C sisa {s.disk_free_gb:.0f} GB, terpakai {s.disk_pct:.0f}%."
    if re.search(r"\b(?:baterai|batre|batere|battery|dicas|ngecas)", q) and s.battery is not None:
        return f"Baterai {s.battery}%, {'sedang dicas' if s.plugged else 'tidak dicas'}."
    if re.search(r"\b(?:ram|memori)(?:ku|nya)?\b", q):
        most = ", ".join(f"{n} {_koma(gb)} GB" for n, gb in s.hogs)
        return f"RAM terpakai {s.ram:.0f}%, sisa {_koma(s.ram_free_gb)} GB." + (f" Terbanyak: {most}." if most else "")
    if re.search(r"\b(?:suhu|temperatur|temp|derajat)", q) and (s.gpu_c is not None or s.zone_c is not None):
        return " ".join(([f"GPU {s.gpu_c}°C."] if s.gpu_c is not None else []) + ([f"Badan laptop sekitar {s.zone_c:.0f}°C."] if s.zone_c is not None else []))
    return ""


def diagnose(s: State) -> tuple[str, list[str], str | None]:
    """(kesimpulan, rincian, app yang layak ditutup). Yang paling mungkin terasa disebut lebih dulu."""
    causes: list[str] = []
    close = None
    if s.throttled or (s.gpu_c or 0) >= 87:
        causes.append(f"GPU {s.gpu_c}°C dan menahan kecepatannya karena panas")
    if (s.zone_c or 0) >= 95:
        causes.append(f"badan laptop panas (sekitar {s.zone_c:.0f}°C)")
    if s.ram >= 88:
        causes.append(f"RAM hampir penuh, sisa {_koma(s.ram_free_gb)} GB")
        close = s.hogs[0][0] if s.hogs else None
    if s.cpu >= 85:
        causes.append(f"prosesor bekerja {s.cpu:.0f}%" + (f", paling banyak oleh {s.busy[0][0]}" if s.busy else ""))
    if (s.vram or 0) >= 93:
        causes.append(f"memori GPU terpakai {s.vram:.0f}%")
    if s.disk_free_gb < 20:
        causes.append(f"disk C sisa {s.disk_free_gb:.0f} GB")
    if s.plugged is False:
        causes.append("sedang memakai baterai, jadi performanya dibatasi")
    details = [f"Prosesor {s.cpu:.0f}% · RAM {s.ram:.0f}% (sisa {_koma(s.ram_free_gb)} GB)"]
    if s.gpu_c is not None:
        details.append(f"GPU {s.gpu:.0f}%, {s.gpu_c}°C · memori GPU {s.vram:.0f}%")
    if s.zone_c is not None:
        details.append(f"Suhu badan laptop sekitar {s.zone_c:.0f}°C (perkiraan)")
    details.append(f"Disk C sisa {s.disk_free_gb:.0f} GB")
    if s.hogs:
        details.append("RAM terbanyak: " + ", ".join(f"{n} {_koma(gb)} GB" for n, gb in s.hogs))
    text = "; ".join(causes)
    warm = (s.zone_c or 0) >= 88 or (s.gpu_c or 0) >= 80
    calm = "Laptopnya sedang panas, tapi RAM dan bebannya wajar. Beri ruang di bawahnya supaya udaranya lewat." if warm else "Laptopnya terlihat wajar. Tidak ada yang membebani sekarang."
    message = f"Kemungkinan penyebabnya: {text}." if causes else calm
    return message, details, close


def keep_awake(on: bool) -> None:
    """Layar tidak tidur selama presentasi. Berlaku untuk thread pemanggil saja."""
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x3 if on else 0))
