"""Menyiapkan berkas biner yang tidak disimpan di repo: mesin llama.cpp dan pengenal kalimat e5.

python scripts/siapkan.py [folder asal berkas yang sudah diunduh]

Semuanya masuk ke folder data Levian (%LOCALAPPDATA%\\Levian) dan diperiksa checksum-nya.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from levian import config
from levian.privacy import egress
from levian.sources import laptop
from scripts.ringkas_e5 import ringkas

_BUILD = "b13868"
_RELEASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{_BUILD}/"
_VULKAN = {f"llama-{_BUILD}-bin-win-vulkan-x64.zip": "e937a738b7dcfac47d88114c6001d5a2a3094fede88cb1d5a4b3da45b09ec1d4"}
_CUDA = {f"llama-{_BUILD}-bin-win-cuda-13.5-x64.zip": "eb4412ae652c6bd78b01fd4e68fb796b48fa416f02e449511bb3a824626e1ce4", "cudart-llama-bin-win-cuda-13.5-x64.zip": "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba"}
"""Hanya untuk laptop NVIDIA, jadi tidak ikut paket."""
_E5 = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/"
_E5_FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_qint8_avx512_vnni.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
}


def _matches(path: Path, sha256: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == sha256


def _fetch(url: str, target: Path, sha256: str, local: Path | None) -> None:
    if _matches(target, sha256):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if local and _matches(local, sha256):
        shutil.copyfile(local, target)
    else:
        print(f"Mengunduh {target.name}")
        egress.download(url, target, sha256, lambda done, total: None, lambda: False)


def _engine(target: Path, archives: dict[str, str], source: Path | None) -> None:
    """Satu mesin utuh. Yang lama baru diganti setelah semua berkas yang baru lengkap."""
    stamp = target / "versi.txt"
    if stamp.is_file() and stamp.read_text(encoding="utf-8") == _BUILD:
        return
    fresh = target.with_name(f"{target.name}.baru")
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as folder:
        for name, sha256 in archives.items():
            archive = Path(folder) / name
            _fetch(_RELEASE + name, archive, sha256, source and source / "engine" / name)
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    inside = Path(info.filename).name  # tanpa folder: isi zip tidak bisa menulis ke luar tujuan
                    if inside == "llama-server.exe" or inside.endswith(".dll") or inside.startswith("LICENSE"):
                        (fresh / inside).write_bytes(z.read(info))
    (fresh / stamp.name).write_text(_BUILD, encoding="utf-8")
    old = target.with_name(f"{target.name}.lama")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        try:
            target.rename(old)  # gagal utuh bila mesinnya sedang dipakai, jadi yang lama tidak pernah tinggal separuh
        except OSError:
            raise SystemExit(f"{target.name} sedang dipakai. Tutup Levian dulu, lalu jalankan lagi.") from None
    fresh.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    data = config.data_dir()
    small = data / "models/e5-small"
    if not (small / "onnx/model_qint8_avx512_vnni.onnx").is_file():
        with tempfile.TemporaryDirectory() as folder:
            for name, sha256 in _E5_FILES.items():
                _fetch(_E5 + name, Path(folder) / name, sha256, source and source / "models/e5-small" / name)
            ringkas(Path(folder), small)
    _engine(data / "engine", _VULKAN, source)
    if laptop.vram_gb():
        _engine(data / "engine-cuda", _CUDA, source)
    print(f"Siap di {data}")


if __name__ == "__main__":
    main()
