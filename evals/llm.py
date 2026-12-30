"""Menjalankan otak AI pada kalimat uji atau sampel latih, memakai kode produksi yang sama.

python -m evals.llm <model|haiku> <uji|latih[:biji]> <folder model> <llama-server.exe> <keluaran.json>
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import time
from pathlib import Path

from nyala.brain import models
from nyala.brain.local import LocalBrain

DATA = Path(__file__).with_name("data")


def cases(which: str) -> list[dict]:
    rows = [json.loads(line) for line in (DATA / ("test.jsonl" if which == "uji" else "train.jsonl")).read_text(encoding="utf-8").splitlines() if line.strip()]
    if which == "uji":
        return rows
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["action"], []).append(row)
    picker = random.Random(int(which.partition(":")[2] or 7))
    return [r for _, g in sorted(groups.items()) for r in picker.sample(g, min(6, len(g)))]


def vram() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return int(out.stdout.split()[0])


def main() -> None:
    name, which, folder, engine, target = sys.argv[1:]
    before = vram()
    brain = LocalBrain(Path(folder), models.ALL[name], engine=Path(engine))
    started = time.perf_counter()
    brain._start()
    load, used = time.perf_counter() - started, vram() - before
    answers = []
    try:
        for case in cases(which):
            started = time.perf_counter()
            try:
                answer = brain.understand(case["text"], 20)
            except Exception as error:
                answer = {"aksi": "tanya", "target": "", "waktu": "", "galat": type(error).__name__}
            answers.append({"text": case["text"], "action": case["action"], **answer, "ms": round(1000 * (time.perf_counter() - started))})
    finally:
        brain.unload()
    ms = sorted(a["ms"] for a in answers)
    summary = {"model": name, "data": which, "muat_detik": round(load, 1), "vram_mb": used, "p50_ms": ms[len(ms) // 2], "p95_ms": ms[int(len(ms) * .95)],
               "aksi_sama": round(sum(a["aksi"] == a["action"] for a in answers) / len(answers), 3), "n": len(answers), "galat": sum("galat" in a for a in answers)}
    Path(target).write_text(json.dumps({"ringkasan": summary, "jawaban": answers}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
