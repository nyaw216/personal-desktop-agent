"""Membuang token non-Latin dari multilingual-e5-small. RAM turun jauh; hasil untuk teks Latin harus persis sama, dan itu diperiksa di sini.

python scripts/ringkas_e5.py <folder e5 asli> <folder tujuan>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import numpy_helper

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from levian.router.classifier import E5

FILE = "model_qint8_avx512_vnni.onnx"
TABLE = "embeddings.word_embeddings.weight_quantized"


def ringkas(source: Path, target: Path) -> None:
    spec = json.loads((source / "tokenizer.json").read_text(encoding="utf-8"))
    vocab, added = spec["model"]["vocab"], {t["id"]: t for t in spec["added_tokens"]}
    keep = [i for i, (token, _) in enumerate(vocab) if i in added or i == spec["model"]["unk_id"] or token.replace("▁", "").isascii()]
    keep += [i for i in added if i >= len(vocab)]
    new = {old: i for i, old in enumerate(keep)}
    spec["model"]["vocab"] = [vocab[i] for i in keep if i < len(vocab)]
    spec["model"]["unk_id"] = new[spec["model"]["unk_id"]]
    for token in added.values():
        token["id"] = new[token["id"]]
    for item in spec["post_processor"].get("special_tokens", {}).values():
        item["ids"] = [new[i] for i in item["ids"]]

    model = onnx.load(str(source / "onnx" / FILE))
    table = next(t for t in model.graph.initializer if t.name == TABLE)
    table.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(table)[keep], TABLE))
    (target / "onnx").mkdir(parents=True, exist_ok=True)
    (target / "tokenizer.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    onnx.save(model, str(target / "onnx" / FILE))

    data = Path(__file__).resolve().parents[1] / "evals/data"
    texts = [json.loads(line)["text"] for name in ("train", "test") for line in (data / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]
    before, after = E5(source, FILE), E5(target, FILE)
    worst = max(float(np.abs(before.embed(t) - after.embed(t)).max()) for t in texts if t.isascii())
    print(f"{len(vocab)} -> {len(keep)} token; selisih terbesar pada {sum(t.isascii() for t in texts)} kalimat: {worst:.2e}")
    if worst > 1e-5:
        raise SystemExit("hasilnya berubah, jangan dipakai")


if __name__ == "__main__":
    ringkas(Path(sys.argv[1]), Path(sys.argv[2]))
