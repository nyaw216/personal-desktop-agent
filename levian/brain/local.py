"""Otak lokal: llama-server bawaan app, hanya di loopback, dimuat saat dibutuhkan dan dilepas saat menganggur atau main game."""

from __future__ import annotations

import json
import logging
import re
import secrets
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from levian import config
from levian.brain import prompt
from levian.contracts import Plan
from levian.privacy import egress

log = logging.getLogger("levian")
_IDLE_SECONDS = 300
_LONGEST = 60
"""Detik. Laptop tanpa GPU menulis pelan, tetapi tidak boleh menggantung."""


@dataclass(frozen=True)
class Model:
    id: str
    label: str
    file: str
    url: str
    sha256: str
    size_mb: int


class LocalUnavailable(Exception):
    pass


def engine_path() -> Path:
    return next((p for p in (config.ROOT / "engine/llama-server.exe", config.data_dir() / "engine/llama-server.exe") if p.is_file()), config.ROOT / "engine/llama-server.exe")


class LocalBrain:
    def __init__(self, folder: Path, model: Model, busy: Callable[[], bool] = lambda: False, engine: Path | None = None) -> None:
        self.folder, self.model, self._busy = folder, model, busy
        self._engine = engine or engine_path()
        self._lock = threading.RLock()
        self._process: subprocess.Popen[bytes] | None = None
        self._job: Any = None
        self._port, self._key = 0, ""
        self._used = 0.0
        self._progress = (0, 0)
        self._cancel, self._stopping = threading.Event(), threading.Event()
        self._downloading = False
        self.error = ""
        self.names: Callable[[], str] = lambda: ""
        """Daftar benda di laptop, ditambahkan ke perintah sistem. Tidak keluar dari loopback."""

    @property
    def path(self) -> Path:
        return self.folder / self.model.file

    @property
    def state(self) -> str:
        if self._downloading:
            return "mengunduh"
        if not self.path.is_file() or not self._engine.is_file():
            return "belum_ada"
        return "siap" if self._process and self._process.poll() is None else "mati"

    @property
    def percent(self) -> int:
        done, total = self._progress
        return int(100 * done / total) if total else 0

    def _start(self) -> None:
        if self._process and self._process.poll() is None:
            return
        if self._stopping.is_set():
            raise LocalUnavailable("Levian sedang ditutup.")
        if self._busy():
            raise LocalUnavailable("Model lokal istirahat selama game berjalan.")
        if self.state != "mati":
            raise LocalUnavailable("Model lokal belum diunduh.")
        self._key = secrets.token_urlsafe(24)
        for place in ((), (), ("--device", "none")):  # port acak bisa kebetulan terpakai; percobaan terakhir tanpa GPU, untuk laptop yang GPU-nya tidak ada atau penuh
            self._port = 20000 + secrets.randbelow(29000)
            self._process = subprocess.Popen(
                [str(self._engine), "-m", str(self.path), "--host", "127.0.0.1", "--port", str(self._port), "-ngl", "99", "-c", "8192", "-np", "1",
                 "--no-webui", "--jinja", "--reasoning-budget", "0", "--log-disable", *place],
                env={**_clean_environment(), "LLAMA_API_KEY": self._key}, cwd=self._engine.parent, creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._job = _tie_to_us(self._process)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline and self._process.poll() is None and not self._stopping.is_set():
                try:
                    if egress.loopback(self._port, "/health", None, 1)[0] == 200:
                        self._ask(prompt.message("halo"), 45)  # menghangatkan cache untuk perintah sistem yang panjang
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(0.1)  # juga saat mesinnya menjawab "masih memuat"
            self.unload()
            if self._stopping.is_set():
                break
        raise LocalUnavailable("Model lokal gagal dimuat.")

    def _ask(self, text: str, timeout: float, heard: Callable[[str], None] = lambda raw: None) -> Plan:
        raw, deadline = "", time.monotonic() + _LONGEST
        for piece in egress.loopback_stream(self._port, "/v1/chat/completions", {
            "messages": [{"role": "system", "content": prompt.system() + self.names()}, {"role": "user", "content": text}],
            "temperature": 0, "max_tokens": 600, "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "rencana", "strict": True, "schema": prompt.LOCAL_SCHEMA}},
        }, timeout, self._key):
            raw += piece
            heard(raw)
            if time.monotonic() > deadline or self._stopping.is_set():
                raise ValueError("terlalu lama")
        return prompt.read(json.loads(re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)), "otak")

    def plan(self, text: str, scene: str = "", heard: Callable[[str], None] = lambda raw: None, timeout: float = 20) -> Plan:
        """Susun rencana untuk satu pesan. `heard` menerima JSON yang sudah tertulis sejauh ini."""
        with self._lock:
            self._start()
            self._used = time.monotonic()
            try:
                return self._ask(prompt.message(text, scene), timeout, heard)
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                raise LocalUnavailable("Otak lokal tidak menjawab dengan benar.") from None
            finally:
                self._used = time.monotonic()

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
            if self._process and (self._busy() or time.monotonic() - self._used > _IDLE_SECONDS):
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
            if self._downloading or self.path.is_file():
                return
            self._downloading, self.error = True, ""
            self._cancel.clear()

        def work() -> None:
            try:
                egress.download(self.model.url, self.path, self.model.sha256, lambda d, t: setattr(self, "_progress", (d, t)), self._cancel.is_set)
            except Exception as error:  # jaringan melempar banyak tipe galat; user cukup tahu harus mencoba lagi
                self.error = "Unduhan terputus. Cek internet dan ruang disk, lalu tekan Unduh lagi. Dilanjutkan dari yang sudah ada."
                log.warning("unduhan gagal: %s", type(error).__name__)
            finally:
                self._downloading = False

        threading.Thread(target=work, name="levian-unduh", daemon=True).start()

    def cancel(self) -> None:
        self._cancel.set()

    def delete(self) -> None:
        self.unload()
        self.path.unlink(missing_ok=True)
        self.path.with_suffix(self.path.suffix + ".part").unlink(missing_ok=True)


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
