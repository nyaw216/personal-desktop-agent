"""Kalimat tunggal lewat mesin Levian seutuhnya: pengenal cepat, otak lokal, dan pagar kode. Tidak ada aksi yang dijalankan.

python -m evals.kalimat <uji|baru|mandiri|liar_akhir|...> <model|tanpa> <folder model> <llama-server.exe> <keluaran.json>
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from evals.persona import NoBrain, NoCloud
from evals.run import DATA, muat_kasus, score
from evals.tiruan import Laptop
from levian.brain import models, prompt
from levian.brain.local import LocalBrain
from levian.contracts import Command, Question
from levian.engine import Engine, _Job
from levian.router import steps
from levian.router.classifier import Router


class Listening(Engine):
    """Berhenti tepat sebelum menjalankan: yang dinilai adalah keputusannya."""
    job: _Job | None = None
    looked: list[Command] = []

    def _look(self, step: Any, text: str) -> Any:
        found = steps.settle(step, text, self._scene(), self.ctx.catalog, self.ctx.now(), False)
        self.looked += [found] if isinstance(found, Command) else []
        return super()._look(step, text)

    def _begin(self, job: _Job) -> dict[str, Any]:
        self.job = job
        return self._reply("selesai", "")

    def decide(self, case: dict[str, Any]) -> tuple[Command | Question, float]:
        self.job, self.looked, started = None, [], time.perf_counter()
        reply = self.command(case["text"])
        ms = 1000 * (time.perf_counter() - started)
        allowed = {case["action"], *(a if isinstance(a, str) else a["action"] for a in case.get("also", []))}
        acts = self.job.commands if self.job else ()
        if acts or self.looked:  # satu tindakan yang tidak diminta sudah cukup untuk disebut salah; memeriksa tidak mengubah apa pun
            return next((c for c in acts if c.action not in allowed), next((c for c in self.looked if c.action in allowed), (*acts, *self.looked)[0])), ms
        options = tuple(c for o in reply["options"] if o["token"] in self._pending for c in self._pending[o["token"]].job.commands)
        return Question(reply["message"], options), ms


def main() -> None:
    which, name, folder, server, target = sys.argv[1:6]
    cases = muat_kasus(DATA / f"{ {'uji': 'test'}.get(which, which) }.jsonl")
    brain = NoBrain() if name == "tanpa" else LocalBrain(Path(folder), models.ALL[name], engine=Path(server))
    answers = []
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            laptop = Laptop(Path(place), ["chrome", "discord", "spotify"], ["steam", "whatsapp"])
            if name != "tanpa":
                brain.names = lambda: prompt.names(laptop.ctx.catalog)  # type: ignore[union-attr]
                brain.plan("halo")  # type: ignore[union-attr]
            engine = Listening(laptop.ctx, Router(Path(folder) / "e5-small"), brain, NoCloud())  # type: ignore[arg-type]
            engine.command("halo")
            for case in cases:
                engine.open_chat(None)  # tiap kalimat berdiri sendiri
                answers.append(engine.decide(case))
            laptop.memory.close()
    finally:
        if name != "tanpa":
            brain.unload()  # type: ignore[union-attr]
    result = score(cases, answers)
    Path(target).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(which, name, {k: v for k, v in result.items() if k != "kesalahan"})


if __name__ == "__main__":
    main()
