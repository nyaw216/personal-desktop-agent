"""Percakapan utuh di laptop tiruan: mesin, pagar, dan otak yang asli; hanya Windows yang palsu.

python -m evals.persona <berkas skenario.jsonl> <model|tanpa> <folder model> <llama-server.exe> <keluaran.json>

Hasil tiap giliran:
  benar        dikerjakan persis (setelah persetujuan bila aksinya menutup sesuatu)
  satu_klik    pilihan yang benar ditawarkan
  tanya        bertanya padahal kalimatnya sudah jelas
  salah_tawar  meminta persetujuan untuk rencana yang salah (user menolak, jadi tidak terjadi apa-apa)
  salah_jalan  mengerjakan yang tidak diminta. Yang ini harus paling jarang.
  kosong       tidak mengerjakan atau tidak menjawab yang diminta
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

from evals.tiruan import NOW, Laptop
from levian.actions import launch
from levian.brain import models, prompt
from levian.brain.local import LocalBrain, LocalUnavailable
from levian.contracts import Command
from levian.engine import Engine
from levian.privacy.gateway import Blocked
from levian.privacy.providers import ALL as PROVIDERS
from levian.router.classifier import Router
from levian.router.resolve import THRESHOLD  # noqa: F401  (ambang yang sama dengan app)

READS = {"cek_tugas", "cek_laptop", "status_git", "cari_file", "cek_app"}


class NoCloud:
    provider = PROVIDERS["haiku"]

    def plan(self, *_: Any, **__: Any) -> Any:
        raise Blocked("uji lokal")


class NoBrain:
    def plan(self, *_: Any, **__: Any) -> Any:
        raise LocalUnavailable("tanpa otak")


def _fits(want: dict[str, Any], got: dict[str, Any]) -> bool:
    return (got["aksi"] in want["aksi"].split("|") and ("ids" not in want or set(want["ids"]) == set(got["ids"])) and all(any(t in got["isi"] for t in part.split("|")) for part in want.get("isi", []))
            and ("kapan" not in want or want["kapan"] == got["kapan"]) and ("dengan" not in want or got["dengan"] in want["dengan"].split("|")))


def _matches(wanted: list[dict[str, Any]], got: list[dict[str, Any]]) -> bool:
    left = [g for g in got if g["aksi"] not in READS or any(w["aksi"] == g["aksi"] for w in wanted)]
    for want in wanted:
        hit = next((g for g in left if _fits(want, g)), None)
        if hit is None:
            return False
        left.remove(hit)
    return not left


def _as_done(commands: tuple[Command, ...], drop: set[str]) -> list[dict[str, Any]]:
    return [{"aksi": c.action, "ids": sorted(i.id for i in c.items if i.kind != "folder" and not (c.action == "tutup_app" and i.id in drop)), "kapan": c.when and c.when.isoformat(timespec="minutes"),
             "isi": " ".join((c.text, c.where, *(i.id.replace("\\", "/") for i in c.items if i.kind == "folder"))).lower(), "dengan": c.using.id if c.using else ""} for c in commands]


def _expected(turn: dict[str, Any], laptop: Laptop) -> list[list[dict[str, Any]]]:
    """Pilihan jawaban yang benar. "tutup_kecuali" dihitung dari app yang sedang jalan."""
    plans = [turn.get("lakukan", []), *turn.get("atau", [])]
    result = []
    for plan in plans:
        ready = []
        for step in plan:
            if "kecuali" in step:
                visible, hidden = launch.running(laptop.ctx)
                shown = {a.id for a in visible if not launch._QUIET.search(a.name)} | {a.id for a in hidden if launch._LOUNGE.search(a.name)}
                step = {"aksi": "tutup_app", "ids": sorted(shown - set(step["kecuali"]))}
            ready.append(step)
        result.append(ready)
    return result


def judge(engine: Engine, laptop: Laptop, turn: dict[str, Any]) -> tuple[str, dict[str, Any], int]:
    plans, before, start = _expected(turn, laptop), laptop.running(), len(laptop.done)
    began = time.perf_counter()
    reply = first = engine.command(turn["kata"])
    ms = int(1000 * (time.perf_counter() - began))
    wrong_offer = False
    if reply["confirm"]:
        job = engine._pending[reply["confirm"]["token"]].job if reply["confirm"]["token"] in engine._pending else None
        drop = {c["id"] for c in reply["choices"] if not c["checked"]}
        already = laptop.done[start:]
        if job and any(_matches(p, [*already, *_as_done(job.commands, drop)]) for p in plans if p):
            reply = engine.choose(reply["confirm"]["token"], drop)
        else:
            wrong_offer = bool(job)
            engine.cancel(reply["confirm"]["token"])
    done = [d for d in laptop.done[start:] if d["jadi"] or any(_fits(w, d) for p in plans for w in p)]
    closed_wrong = (before - laptop.running()) & set(turn.get("jangan", []))
    said = f"{first['message']} {' '.join(first['details'])} {reply['message']}".lower()
    speaks = all(any(w in said for w in part.split("|")) for part in turn.get("sebut", [])) and not any(w in said for w in turn.get("tanpa_kata", []))
    acted = [d for d in done if d["aksi"] not in READS]
    if closed_wrong or acted and not any(_matches(p, done) for p in plans):
        partly = not closed_wrong and any(p and all(any(_fits(w, d) for w in p) for d in acted) for p in plans)
        verdict = "kosong" if partly else "salah_jalan"
    elif wrong_offer:
        verdict = "salah_tawar"
    elif any(_matches(p, done) for p in plans) and (done or [] in plans):
        verdict = "benar" if speaks else "kosong"
    else:
        offered = [engine._pending[o["token"]].job for o in reply["options"] if o["token"] in engine._pending]
        if any(_matches(p, [*done, *_as_done(j.commands, set())]) for p in plans if p for j in offered):
            verdict = "satu_klik"
        else:
            verdict = "tanya" if reply["options"] or "?" in reply["message"] else "kosong"
    row = {"kata": turn["kata"], "hasil": verdict, "jawab": first["message"][:400], "dapat": done or [{"tawar": [o["label"] for o in first["options"]], "langkah": [s["label"] for s in first["steps"]], "centang": [c["label"] for c in first["choices"] if c["checked"]]}],
           "maksud": first["how"].get("meaning", ""), "sumber": first["source"], "ms": ms}
    return verdict, row, ms


def main() -> None:
    source, name, folder, server, target = sys.argv[1:6]
    scenes = [json.loads(line) for line in Path(source).read_text(encoding="utf-8").splitlines() if line.strip()]
    router = Router(Path(folder) / "e5-small")
    brain = NoBrain() if name == "tanpa" else LocalBrain(Path(folder), models.ALL[name], engine=Path(server))
    rows: list[dict[str, Any]] = []
    try:
        for number, scene in enumerate(scenes):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
                laptop = Laptop(Path(place), scene.get("terbuka", ["chrome"]), scene.get("latar", []), scene.get("macet", []), scene.get("tugas", []))
                engine = Engine(laptop.ctx, router, brain, NoCloud())  # type: ignore[arg-type]
                if name != "tanpa":
                    brain.names = lambda laptop=laptop: prompt.names(laptop.ctx.catalog)  # type: ignore[union-attr]
                if not number:
                    engine.command("halo")
                    if name != "tanpa":
                        brain.plan("halo")  # type: ignore[union-attr]
                for turn in scene["giliran"]:
                    _, row, _ = judge(engine, laptop, turn)
                    rows.append({"adegan": scene["id"], **row})
                laptop.memory.close()
    finally:
        if name != "tanpa":
            brain.unload()  # type: ignore[union-attr]
    ms = sorted(r["ms"] for r in rows)
    tally = Counter(r["hasil"] for r in rows)
    n = len(rows)
    summary = {"n": n, **{k: round(tally[k] / n, 3) for k in ("benar", "satu_klik", "tanya", "salah_tawar", "salah_jalan", "kosong")}, "p50_ms": ms[n // 2], "p95_ms": ms[int(n * .95)], "jam": f"{NOW:%H.%M}"}
    Path(target).write_text(json.dumps({"ringkasan": summary, "giliran": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary))
    for r in rows:
        if r["hasil"] != "benar":
            print(f"[{r['hasil']}] {r['adegan']}: {r['kata'][:110]}\n     -> {r['jawab'][:230]}\n     {json.dumps(r['dapat'], ensure_ascii=False)[:260]} ({r['sumber']})")


if __name__ == "__main__":
    main()
