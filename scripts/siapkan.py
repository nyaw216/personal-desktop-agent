"""Menyiapkan dua berkas biner yang tidak disimpan di repo: mesin llama.cpp dan pengenal kalimat e5.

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
from scripts.ringkas_e5 import ringkas

_LLAMA = ("https://github.com/ggml-org/llama.cpp/releases/download/b13837/llama-b13837-bin-win-vulkan-x64.zip", "ec871399ee85e862c5c4062e423d11ecbaeefb13707724241fae65d44aad5ccd")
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


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    data = config.data_dir()
    small = data / "models/e5-small"
    if not (small / "onnx/model_qint8_avx512_vnni.onnx").is_file():
        with tempfile.TemporaryDirectory() as folder:
            for name, sha256 in _E5_FILES.items():
                _fetch(_E5 + name, Path(folder) / name, sha256, source and source / "models/e5-small" / name)
            ringkas(Path(folder), small)
    engine = data / "engine"
    if not (engine / "llama-server.exe").is_file():
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "llama.zip"
            _fetch(_LLAMA[0], archive, _LLAMA[1], source and source / "engine/llama.zip")
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    name = Path(info.filename).name  # tanpa folder: isi zip tidak bisa menulis ke luar tujuan
                    if name == "llama-server.exe" or name.endswith(".dll") or name.startswith("LICENSE"):
                        engine.mkdir(parents=True, exist_ok=True)
                        (engine / name).write_bytes(z.read(info))
    print(f"Siap di {data}")


if __name__ == "__main__":
    main()
