"""Satu-satunya tempat Levian membuka sambungan jaringan. Diawasi test: modul lain dilarang mengimpor pustaka jaringan."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx

from levian.privacy.providers import Provider

_MODEL_HOSTS = ("huggingface.co", ".hf.co", ".huggingface.co", "github.com", ".githubusercontent.com")


class Refused(OSError):
    """Server menjawab dengan galat. Hanya kodenya yang disimpan; isi jawabannya bisa memuat potongan permintaan."""
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


def post_ai(body: bytes, key: str, to: Provider) -> dict[str, Any]:
    """Hanya dipanggil `gateway`. Tanpa pengalihan dan tanpa proksi dari lingkungan."""
    with httpx.Client(timeout=httpx.Timeout(8, connect=4), follow_redirects=False, trust_env=False) as client:
        reply = client.post(to.url, content=body, headers={to.key_header: key, "content-type": "application/json", **dict(to.headers)})
    if reply.status_code != 200:
        raise Refused(402 if reply.status_code == 400 and b"credit balance" in reply.content else reply.status_code)  # saldo kosong dijawab Anthropic dengan 400
    return reply.json()


def loopback(port: int, path: str, payload: dict[str, Any] | None, timeout: float = 8, key: str = "") -> tuple[int, Any]:
    """Ke mesin lokal di laptop ini saja. Alamatnya tetap, jadi isi `path` tidak bisa membelokkannya."""
    if not re.fullmatch(r"/[\w/-]*", path):
        raise ValueError("path tidak sah")
    connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
        connection.request("GET" if payload is None else "POST", path, None if payload is None else json.dumps(payload), headers)
        reply = connection.getresponse()
        return reply.status, json.loads(reply.read() or b"null")
    finally:
        connection.close()


def loopback_stream(port: int, path: str, payload: dict[str, Any], timeout: float, key: str) -> Iterator[str]:
    """Seperti `loopback`, tetapi jawabannya mengalir sepotong demi sepotong (Server-Sent Events)."""
    if not re.fullmatch(r"/[\w/-]*", path):
        raise ValueError("path tidak sah")
    connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        connection.request("POST", path, json.dumps({**payload, "stream": True}), {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        reply = connection.getresponse()
        if reply.status != 200:
            raise Refused(reply.status)
        for line in reply:
            data = line.decode("utf-8").removeprefix("data: ").strip()
            if data == "[DONE]":
                return
            if data and (choices := json.loads(data).get("choices")):
                yield choices[0].get("delta", {}).get("content") or ""
    finally:
        connection.close()


def download(url: str, target: Path, sha256: str, progress: Callable[[int, int], None], cancelled: Callable[[], bool]) -> None:
    """Mengunduh berkas model. Tidak membawa data user; berkas baru dipakai setelah checksum-nya cocok."""
    part = target.with_suffix(target.suffix + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    done = part.stat().st_size if part.exists() else 0
    digest = hashlib.sha256()
    if done:
        with part.open("rb") as f:
            while chunk := f.read(1 << 20):
                digest.update(chunk)

    def check(request: httpx.Request) -> None:
        host = request.url.host
        if request.url.scheme != "https" or not any(host == h or (h[0] == "." and host.endswith(h)) for h in _MODEL_HOSTS):
            raise OSError(f"alamat unduhan tidak dikenal: {host}")

    with httpx.Client(follow_redirects=True, trust_env=False, timeout=30, event_hooks={"request": [check]}) as client:
        with client.stream("GET", url, headers={"Range": f"bytes={done}-"} if done else {}) as reply:
            if reply.status_code == 416:
                part.unlink()
                raise OSError("unduhan lama rusak, coba lagi")
            reply.raise_for_status()
            if done and reply.status_code != 206:
                done, digest = 0, hashlib.sha256()
            total = done + int(reply.headers.get("content-length", 0))
            with part.open("ab" if done else "wb") as f:
                for chunk in reply.iter_bytes(1 << 20):
                    if cancelled():
                        return
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done, total)
    if digest.hexdigest() != sha256:
        part.unlink()
        raise OSError("berkas yang diunduh tidak cocok dengan checksum-nya")
    part.replace(target)
