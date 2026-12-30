"""Skor Levian seutuhnya pada kalimat uji: pengenal cepat dulu, otak AI hanya saat ragu. Urutannya sama dengan engine.py.

python -m evals.gabungan <folder jawaban otak> [folder e5]

Membaca jawaban otak yang disimpan evals.llm (<model>-uji.json), jadi tidak memanggil model lagi.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from evals.run import DATA, MODELS, NOW, muat_kasus, score
from levian.contracts import Guess
from levian.router.classifier import Router
from levian.router.resolve import THRESHOLD, resolve
from levian.router.train import muat_katalog


def main() -> None:
    folder = Path(sys.argv[1])
    data = [a.split("=")[1] for a in sys.argv if a.startswith("--data=")]
    cases, catalog = muat_kasus(*[DATA / f"{d}.jsonl" for d in data]), muat_katalog()
    sys.argv = [a for a in sys.argv if not a.startswith("--data=")]
    router = Router(Path(sys.argv[2]) if len(sys.argv) > 2 else MODELS / "e5-small")
    router.predict("halo", catalog, NOW)
    first = []
    for case in cases:
        started = time.perf_counter()
        guess = router.predict(case["text"], catalog, NOW)
        first.append((guess, 1000 * (time.perf_counter() - started)))
    results = {"pengenal saja": score(cases, [(resolve(g, c["text"], catalog, NOW), ms) for c, (g, ms) in zip(cases, first)])}
    for path in sorted(folder.glob("*-uji.json")):
        saved = {a["text"]: a for a in json.loads(path.read_text(encoding="utf-8"))["jawaban"]}
        alone, both, asked = [], [], 0
        for case, (guess, ms) in zip(cases, first):
            a = saved[case["text"]]
            brain = Guess(a["aksi"], a["target"], a["waktu"], 1.0, "otak")
            alone.append((resolve(brain, case["text"], catalog, NOW), a["ms"]))
            sure = guess.confidence >= THRESHOLD
            asked += not sure
            both.append((resolve(guess, case["text"], catalog, NOW), ms) if sure else (resolve(brain, case["text"], catalog, NOW), ms + a["ms"]))
        name = path.name.removesuffix("-uji.json")
        results[f"{name} saja"] = score(cases, alone)
        results[f"{name} + pengenal"] = score(cases, both) | {"otak_dipanggil": round(asked / len(cases), 4)}
    (folder / "gabungan.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, r in results.items():
        print(f"{name:28}", {k: v for k, v in r.items() if k != "kesalahan"})


if __name__ == "__main__":
    main()
