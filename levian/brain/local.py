"""Otak lokal: llama-server bawaan app, hanya di loopback, dimuat saat dibutuhkan dan dilepas saat menganggur atau main game."""

from __future__ import annotations

import json
import logging
import re
import secrets
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psutil

from levian import config
from levian.brain import prompt, sums
from levian.contracts import Plan
from levian.privacy import egress
from levian.sources import laptop

log = logging.getLogger("levian")
_IDLE_SECONDS = 300
_IDLE_ROOMY = 1800
"""Selagi dicas dan RAM masih lega. Bangun dari mati makan waktu sekitar 25 detik, jadi tidak perlu cepat-cepat dilepas."""
_ROOMY = 4.0
"""GB yang masih bebas selagi modelnya termuat."""
_LONGEST = 90
"""Detik. Laptop tanpa GPU menulis pelan, tetapi tidak boleh menggantung."""
_ROOM = 20_480
"""Token. Perintah sistem dan nama benda di laptop sekitar 10 ribu; sisanya untuk obrolan, isi berkas, dan jawaban."""
_SLACK = 5 * 2**30
"""Ruang disk yang tetap disisakan untuk Windows setelah model terunduh."""
_DEEP = 900
"""Token untuk berpikir sebelum menjawab soal bertahap, sekitar 18 detik di GPU laptop."""
_WORDS = 1400
"""Token untuk satu jawaban. Cukup untuk rencana belajar tiga minggu."""


@dataclass(frozen=True)
class Model:
    id: str
    label: str
    file: str
    url: str
    sha256: str
    size_mb: int
    run: tuple[str, ...] = ()
    """Cara menjalankannya di mesin, misalnya bagian mana yang tinggal di RAM."""
    sharp: bool = False
    """Cukup pintar untuk menulis nama dan waktu pastinya sendiri. Model kecil butuh kalimat user dicocokkan ulang oleh kode."""
    think: int = 0
    """Paling banyak sekian token dipakai berpikir sebelum menjawab. 0: langsung menjawab."""
    ram_gb: float = 0
    """RAM yang harus masih bebas sebelum dimuat, supaya app lain tidak ikut tersendat."""
    more: tuple[tuple[str, str, str], ...] = ()
    """Bagian berikutnya (nama berkas, alamat, sidik jari) untuk model yang berkasnya terbagi. Mesinnya menemukan sendiri dari nama berkas pertama."""

    helper: str = ""
    """Berkas di `more` yang menebak kata berikutnya lebih dulu. Isi jawabannya sama, hanya lebih cepat."""

    @property
    def parts(self) -> tuple[tuple[str, str, str], ...]:
        return ((self.file, self.url, self.sha256), *self.more)


class LocalUnavailable(Exception):
    pass


class _Hard(Exception):
    """Otak menandai soalnya bertahap."""


_LINE = re.compile(r"(?<!\\)\\n")
"""Baris baru di dalam JSON mentah. Dibiarkan, huruf n-nya menempel ke angka sesudahnya."""


class _Slip(Exception):
    """Otak menulis hitungan yang salah. Isinya hitungan yang benar."""


def engine_path() -> Path:
    """Mesin CUDA (scripts/siapkan.py) membaca dan menulis jauh lebih cepat, tetapi hanya untuk kartu NVIDIA. Yang ikut paket memakai Vulkan."""
    if (fast := config.data_dir() / "engine-cuda/llama-server.exe").is_file() and laptop.vram_gb():
        return fast
    return next((p for p in (config.ROOT / "engine/llama-server.exe", config.data_dir() / "engine/llama-server.exe") if p.is_file()), config.ROOT / "engine/llama-server.exe")


def _plugged() -> bool:
    battery = psutil.sensors_battery()
    return battery is None or bool(battery.power_plugged)


def _free_ram() -> float:
    return psutil.virtual_memory().available / 2**30


class LocalBrain:
    def __init__(self, folder: Path, model: Model, busy: Callable[[], bool] = lambda: False, engine: Path | None = None, spare: Model | None = None, free: Callable[[], float] = _free_ram) -> None:
        self.folder, self.model, self.spare, self._busy, self._free = folder, model, spare, busy, free
        """`spare`: model kecil yang menggantikan selama `model` belum diunduh, atau RAM sedang penuh."""
        self._engine = engine or engine_path()
        self._lock = threading.RLock()
        self._process: subprocess.Popen[bytes] | None = None
        self._running = model
        self._job: Any = None
        self._port, self._key = 0, ""
        self._used = 0.0
        self._progress = (0, 0)
        self._cancel, self._stopping = threading.Event(), threading.Event()
        self._downloading = False
        self.error = ""
        self.names: Callable[[], str] = lambda: ""
        """Daftar benda di laptop, ditambahkan ke perintah sistem. Tidak keluar dari loopback."""
        self._weighed: dict[str, tuple[float, str]] = {}
        self._wished: dict[tuple[str, tuple[str, ...], date], dict[str, Any]] = {}

    @property
    def sharp(self) -> bool:
        """Mengikuti model yang sedang jalan, atau yang akan dimuat berikutnya. Tanpa model, yang bekerja hanya kode."""
        return self._running.sharp if self._alive() else any(m.sharp for m in self._usable()[:1])

    @property
    def installed(self) -> bool:
        return self._has(self.model)

    def _has(self, model: Model) -> bool:
        return all((self.folder / name).is_file() for name, _, _ in model.parts)

    def _alive(self) -> bool:
        return bool(self._process and self._process.poll() is None)

    def _usable(self) -> list[Model]:
        """Model yang ada di laptop, yang sebaiknya dimuat lebih dulu di depan."""
        here = [m for m in (self.model, self.spare) if m and self._has(m)]
        return here[1:] if len(here) > 1 and self._free() < here[0].ram_gb else here

    @property
    def state(self) -> str:
        if self._downloading:
            return "mengunduh"
        if not self._engine.is_file() or not self._usable():
            return "belum_ada"
        return "siap" if self._alive() else "mati"

    @property
    def percent(self) -> int:
        done, total = self._progress
        return int(100 * done / total) if total else 0

    def _start(self) -> None:
        if self._alive():
            return
        if self._stopping.is_set():
            raise LocalUnavailable("Levian sedang ditutup.")
        if self._busy():
            raise LocalUnavailable("Model lokal istirahat selama game berjalan.")
        usable = self._usable()
        if not usable or not self._engine.is_file():
            raise LocalUnavailable("Model lokal belum diunduh.")
        for n, model in enumerate(usable, 1):
            if self._launch(model, last=n == len(usable)):
                return
            log.warning("%s gagal dimuat", model.id)
        raise LocalUnavailable("Model lokal gagal dimuat.")

    def _launch(self, model: Model, last: bool) -> bool:
        self._key = secrets.token_urlsafe(24)
        guess = ("--model-draft", str(self.folder / model.helper), "--spec-type", "draft-mtp", "--spec-draft-n-max", "2") if model.helper else ()
        for place in (guess, (), *([("--device", "none")] if last else [])):  # port acak bisa kebetulan terpakai; percobaan terakhir tanpa GPU, untuk laptop yang GPU-nya tidak ada atau penuh
            if self._stopping.is_set():
                break
            self._port, self._running = 20000 + secrets.randbelow(29000), model
            self._process = subprocess.Popen(
                [str(self._engine), "-m", str(self.folder / model.file), "--host", "127.0.0.1", "--port", str(self._port), "-ngl", "99", "-c", str(_ROOM), "-np", "1",
                 "--no-webui", "--jinja", "--reasoning-budget", str(model.think or (_DEEP if model.sharp else 0)), "--log-disable", *model.run, *place],
                env={**_clean_environment(), "LLAMA_API_KEY": self._key}, cwd=self._engine.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._job = _tie_to_us(self._process)
            deadline = time.monotonic() + (150 if model.size_mb > 8000 else 45)
            while time.monotonic() < deadline and self._process.poll() is None and not self._stopping.is_set():
                try:
                    if egress.loopback(self._port, "/health", None, 1)[0] == 200:
                        self._ask(prompt.message("halo"), 45)  # menghangatkan cache untuk perintah sistem yang panjang
                        return True
                except (OSError, ValueError):
                    pass
                time.sleep(0.1)  # juga saat mesinnya menjawab "masih memuat"
            self.unload()
        return False

    def _ask(self, text: str, timeout: float, heard: Callable[[str], None] = lambda raw: None, quick: bool = False) -> Plan:
        if not self.sharp:
            return prompt.read(self._write(text, prompt.LOCAL_SCHEMA, timeout, heard), "otak")

        def careful(raw: str) -> None:
            heard(raw)
            if slip := sums.wrong(_LINE.sub("\n", raw), text):
                raise _Slip(slip)

        def wary(raw: str) -> None:
            if not quick and not self._running.think and prompt.HARD.search(raw):
                heard(raw)
                raise _Hard
            careful(raw)
        try:
            try:
                return prompt.read(self._write(text, prompt.SHARP_SCHEMA, timeout, wary), "otak")
            except _Hard:  # jawaban cepatnya dibuang sebelum sempat ditulis, lalu soal yang sama dipikirkan dulu
                text = prompt.worked_out(text)
                return prompt.read(self._write(text, prompt.SHARP_SCHEMA, timeout, careful, _DEEP), "otak")
        except _Slip as slip:  # dihentikan begitu salah, lalu ditulis ulang sekali dengan angka yang benar
            return prompt.read(self._write(text + prompt.recount(str(slip)), prompt.SHARP_SCHEMA, timeout, heard), "otak")

    def _write(self, text: str, schema: dict[str, Any], timeout: float, heard: Callable[[str], None] = lambda raw: None, think: int = 0) -> Any:
        """Perintah sistemnya selalu sama, supaya cache yang sudah hangat tetap terpakai untuk pertanyaan jenis apa pun."""
        raw, deadline, think = "", time.monotonic() + _LONGEST, think or self._running.think
        for piece in egress.loopback_stream(self._port, "/v1/chat/completions", {
            "messages": [{"role": "system", "content": prompt.system(self.sharp) + self.names()}, {"role": "user", "content": text}],
            "temperature": 0, "max_tokens": _WORDS + think, "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": bool(think) or self._running.sharp},
            "thinking_budget_tokens": think,  # diatur per permintaan: mengganti enable_thinking mengubah awal perintah sistem, dan ribuan tokennya dibaca ulang
            "response_format": {"type": "json_schema", "json_schema": {"name": "rencana", "strict": True, "schema": schema}},
        }, timeout, self._key):
            raw += piece
            heard(raw)
            if time.monotonic() > deadline or self._stopping.is_set():
                raise ValueError("terlalu lama")
        return json.loads(re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL))

    def plan(self, text: str, scene: str = "", heard: Callable[[str], None] = lambda raw: None, timeout: float = 20, quick: bool = False) -> Plan:
        """Susun rencana untuk satu pesan. `heard` menerima JSON yang sudah tertulis sejauh ini. `quick`: soalnya sudah dipikirkan di giliran ini, jadi langsung dijawab."""
        with self._lock:
            self._start()
            self._used = time.monotonic()
            try:
                return self._ask(prompt.message(text, scene), timeout, heard, quick)
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                raise LocalUnavailable("Otak lokal tidak menjawab dengan benar.") from None
            finally:
                self._used = time.monotonic()

    def weigh(self, titles: list[str]) -> dict[str, tuple[float, str]]:
        """Perkiraan (jam, alasan) tiap tugas. Kosong bila otaknya tidak siap: jadwal tetap bisa disusun tanpa ini."""
        new = [t for t in dict.fromkeys(titles) if t not in self._weighed][:12]
        if new:
            with self._lock:
                try:
                    self._start()
                    rows = self._write(prompt.weighing(new), prompt.WEIGHT_SCHEMA, 20)["tugas"]
                    self._weighed |= {new[r["nomor"] - 1]: (float(r["jam"]), str(r["alasan"])[:80].strip(" .")) for r in rows if 0 < r["nomor"] <= len(new) and r["jam"] > 0}
                except (LocalUnavailable, OSError, ValueError, KeyError, IndexError, TypeError) as error:
                    log.info("berat tugas tidak ditimbang: %s", type(error).__name__)
                finally:
                    self._used = time.monotonic()
        return {t: self._weighed[t] for t in titles if t in self._weighed}

    def wish(self, text: str, titles: list[str], now: datetime, ahead: list[str]) -> dict[str, Any] | None:
        """Syarat waktu dan koreksi berat tugas yang disebut user. None bila otaknya tidak siap."""
        key = (text, (*titles, *ahead), now.date())
        if key not in self._wished:
            with self._lock:
                try:
                    self._start()
                    self._wished[key] = self._write(prompt.wishing(text, titles, now, ahead), prompt.WISH_SCHEMA, 20)
                except (LocalUnavailable, OSError, ValueError) as error:
                    log.info("syarat jadwal tidak dibaca otak: %s", type(error).__name__)
                    return None
                finally:
                    self._used = time.monotonic()
        return self._wished[key]

    def warm(self) -> None:
        with self._lock:
            try:
                self._start()
                self._used = time.monotonic()
            except LocalUnavailable as error:
                self.error = str(error)

    def rest(self) -> None:
        """Dipanggil berkala: bebaskan VRAM bila menganggur atau game berjalan."""
        if not self._lock.acquire(blocking=False):
            return  # sedang dimuat atau menjawab, jadi tidak menganggur
        try:
            patience = _IDLE_ROOMY if self._free() >= _ROOMY and _plugged() else _IDLE_SECONDS
            if self._process and (self._busy() or time.monotonic() - self._used > patience):
                self.unload()
        finally:
            self._lock.release()

    def stop(self) -> None:
        """Levian ditutup: muatan yang sedang berjalan dihentikan, tidak ditunggu."""
        self._stopping.set()
        self._cancel.set()
        process = self._process
        if process and process.poll() is None:
            process.kill()
        self.unload()

    def unload(self) -> None:
        with self._lock:
            process, self._process, self._job = self._process, None, None
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()

    def download(self) -> None:
        with self._lock:
            if self._downloading or self.installed:
                return
            self._downloading, self.error, self._progress = True, "", (0, 0)
            self._cancel.clear()

        def work() -> None:
            total, finished = self.model.size_mb * 10**6, 0
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                here = sum(f.stat().st_size for name, _, _ in self.model.parts for f in (self.folder / name, self.folder / f"{name}.part") if f.is_file())
                if (free := shutil.disk_usage(self.folder).free) < total - here + _SLACK:
                    self.error = f"Butuh ruang kosong {(total - here + _SLACK) / 2**30:.0f} GB di disk, sekarang tinggal {free / 2**30:.0f} GB. Kosongkan dulu, lalu tekan Unduh lagi."
                    return
                for name, url, sha256 in self.model.parts:
                    path = self.folder / name
                    if not path.is_file():
                        egress.download(url, path, sha256, lambda d, _, before=finished: setattr(self, "_progress", (before + d, total)), self._cancel.is_set)
                    if not path.is_file():
                        return  # dibatalkan
                    finished += path.stat().st_size
            except Exception as error:  # jaringan melempar banyak tipe galat; user cukup tahu harus mencoba lagi
                self.error = "Unduhan terputus. Cek internet dan ruang disk, lalu tekan Unduh lagi. Dilanjutkan dari yang sudah ada."
                log.warning("unduhan gagal: %s", type(error).__name__)
            finally:
                self._downloading = False

        threading.Thread(target=work, name="levian-unduh", daemon=True).start()

    def cancel(self) -> None:
        self._cancel.set()

    def delete(self) -> None:
        """Yang ditawarkan di setelan. Bila itu belum diunduh, yang dihapus penggantinya."""
        self.unload()
        gone = self.spare if self.spare and not self.installed else self.model
        for name, _, _ in gone.parts:
            (self.folder / name).unlink(missing_ok=True)
        for name, _, _ in self.model.parts:
            (self.folder / f"{name}.part").unlink(missing_ok=True)


def _clean_environment() -> dict[str, str]:
    import os

    return {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "PROGRAMDATA", "NUMBER_OF_PROCESSORS"}}


def _tie_to_us(process: subprocess.Popen[bytes]) -> Any:
    """Job object: Windows ikut mematikan mesinnya bila Levian berhenti dengan cara apa pun."""
    import win32job

    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    win32job.AssignProcessToJobObject(job, int(process._handle))
    return job
