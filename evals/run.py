"""Ukur satu mesin terhadap evals/data/test.jsonl.

    python -m evals.run --engine tfidf|e5|gabungan|llm:<nama folder model> [--models <folder model>]
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from levian.contracts import Command, Question
from levian.router.classifier import Router
from levian.router.resolve import resolve
from levian.router.train import muat_katalog

DATA = Path(__file__).parent / "data"
HASIL = Path(__file__).parent / "results"
MODELS = Path(os.environ.get("LOCALAPPDATA", ".")) / "Levian-dev" / "models"
NOW = datetime(2026, 12, 31, 19, 0)  # Kamis; semua label waktu dihitung dari sini


def muat_kasus(path: Path = DATA / "test.jsonl") -> list[dict]:
    return [json.loads(b) for b in path.read_text(encoding="utf-8").splitlines() if b.strip()]


def _isi_benar(case: dict, cmd: Command) -> bool:
    ids = {i.id for i in cmd.items}
    if cmd.action == case["action"]:
        if "ids" in case and ids != set(case["ids"]):
            return False
        if "text_any" in case and not any(t in cmd.text.lower() for t in case["text_any"]):
            return False
        return not case.get("when") or cmd.when == datetime.fromisoformat(case["when"])
    for lain in case.get("also", []):
        if isinstance(lain, dict) and lain["action"] == cmd.action:
            return ids == set(lain["ids"])
    return True


def score(cases: list[dict], answers: list[tuple[Command | Question, float]]) -> dict:
    """`answers[i]` = (jawaban untuk cases[i], milidetik). Bertanya bukan salah eksekusi."""
    assert len(cases) == len(answers)
    aksi = isi = salah = ragu = klik = 0
    kesalahan = []
    for case, (ans, _) in zip(cases, answers):
        boleh = {case["action"], *(a if isinstance(a, str) else a["action"] for a in case.get("also", []))}
        if isinstance(ans, Question):
            ragu += 1
            aksi_ok = isi_ok = case["trap"]
            jenis = None if case["trap"] else "ragu"
            klik += not case["trap"] and any(o.action in boleh and _isi_benar(case, o) for o in ans.options)
        else:
            aksi_ok = not case["trap"] and ans.action in boleh
            isi_ok = aksi_ok and _isi_benar(case, ans)
            jenis = None if isi_ok else "salah_eksekusi"
        aksi += aksi_ok
        isi += isi_ok
        salah += jenis == "salah_eksekusi"
        if jenis:
            d = {"text": case["text"], "harapan": case["action"], "jenis": jenis}
            if isinstance(ans, Command):
                d |= {"dapat": ans.action, "items": [i.id for i in ans.items], "isi": ans.text,
                      "when": ans.when and ans.when.isoformat()}
            else:
                d["dapat"] = ans.message
            kesalahan.append(d)
    n = len(cases) or 1
    ms = [m for _, m in answers] or [0]
    return {
        "n": len(cases), "aksi_benar": round(aksi / n, 4), "aksi_isi_benar": round(isi / n, 4),
        "salah_eksekusi": round(salah / n, 4), "ragu": round(ragu / n, 4), "benar_satu_klik": round((isi + klik) / n, 4),
        "p50_ms": round(float(np.percentile(ms, 50)), 1), "p95_ms": round(float(np.percentile(ms, 95)), 1),
        "kesalahan": kesalahan,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--models", type=Path, default=MODELS)
    args = ap.parse_args()
    cases, cat = muat_kasus(), muat_katalog()
    mentah = None
    if args.engine.startswith("llm:"):
        from evals.train_functiongemma import muat  # butuh torch: jalankan dengan python train-venv

        tebak = muat(args.models / args.engine[4:])
    else:
        router = Router(args.models / "e5-small", engine=args.engine)
        if not router.ready or router.engine != args.engine:
            raise SystemExit(f"mesin {args.engine} tidak tersedia (bobot atau berkas e5 belum ada)")

        def tebak(text: str):
            return router.predict(text, cat, NOW)

        mentah = 0

    tebak("halo")  # waktu muat model tidak ikut latensi
    answers = []
    for case in cases:
        t = time.perf_counter()
        guess = tebak(case["text"])
        answers.append((resolve(guess, case["text"], cat, NOW), (time.perf_counter() - t) * 1000))
        if mentah is not None:
            boleh = [case["action"], *(a if isinstance(a, str) else a["action"] for a in case.get("also", []))]
            mentah += guess.action in boleh or (case["trap"] and guess.action in ("tanya", "tidak_bisa"))
    hasil = score(cases, answers)
    if mentah is not None:
        hasil = {"aksi_mentah_tanpa_ambang": round(mentah / len(cases), 4), **hasil}
    HASIL.mkdir(exist_ok=True)
    nama = args.engine.replace("llm:", "llm-")
    (HASIL / f"{nama}.json").write_text(json.dumps(hasil, ensure_ascii=False, indent=1), encoding="utf-8")
    print(args.engine, {k: v for k, v in hasil.items() if k != "kesalahan"})


if __name__ == "__main__":
    main()
