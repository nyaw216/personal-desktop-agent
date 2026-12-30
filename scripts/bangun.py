"""Membangun paket Levian dan memasangnya.

python scripts/bangun.py <folder hasil>            membangun
python scripts/bangun.py <folder hasil> --pasang   membangun, menyalin ke %LOCALAPPDATA%\\Programs\\Levian, dan membuat pintasan Start Menu

Jalankan scripts/siapkan.py lebih dulu. Model besar tidak ikut paket; diunduh dari Setelan.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from levian import config

_LLAMA_LICENSE = "MIT License\n\nCopyright (c) 2023-2026 The ggml authors\n\n" + """Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def build(out: Path) -> Path:
    data = config.data_dir()
    engine, small = data / "engine", data / "models/e5-small"
    if not (engine / "llama-server.exe").is_file() or not (small / "tokenizer.json").is_file():
        raise SystemExit("Jalankan scripts/siapkan.py dulu.")
    (engine / "LICENSE-llama.cpp").write_text(_LLAMA_LICENSE, encoding="utf-8")
    pairs = [(ROOT / "levian/ui", "levian/ui"), (ROOT / "levian/router/model", "levian/router/model"), (small, "levian/router/model/e5"),
             (ROOT / "levian/privacy/vocab.txt", "levian/privacy"), (engine, "engine"), (ROOT / "THIRD_PARTY_NOTICES.md", ".")]
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--name", "Levian", "--windowed", "--onedir",
                    "--icon", str(ROOT / "levian/ui/levian.ico"), "--distpath", str(out / "dist"), "--workpath", str(out / "build"), "--specpath", str(out),
                    "--collect-submodules", "keyring.backends", "--copy-metadata", "keyring", "--hidden-import", "win32timezone",
                    *(x for m in ("sklearn", "scipy", "PIL", "onnx", "pytest", "torch", "tkinter", "levian.router.train") for x in ("--exclude-module", m)),
                    *(x for source, target in pairs for x in ("--add-data", f"{source}{os.pathsep}{target}")),
                    str(ROOT / "run_levian.py")], check=True, cwd=out)
    return out / "dist/Levian"


def install(built: Path) -> Path:
    import pythoncom
    from win32com.client import Dispatch

    target = Path(os.environ["LOCALAPPDATA"]) / "Programs/Levian"
    fresh, old = target.with_name("Levian.baru"), target.with_name("Levian.lama")
    for folder in (fresh, old):
        shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(built, fresh)
    if target.exists():
        target.rename(old)  # gagal bila Levian masih berjalan; versi lama tetap utuh
    fresh.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    pythoncom.CoInitialize()
    link = Dispatch("WScript.Shell").CreateShortcut(str(Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Levian.lnk"))
    link.TargetPath, link.WorkingDirectory, link.Description = str(target / "Levian.exe"), str(target), "Levian, asisten laptop"
    link.Save()
    return target


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    result = build(folder)
    print(install(result) if "--pasang" in sys.argv else result)
