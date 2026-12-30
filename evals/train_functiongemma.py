"""Latih ulang FunctionGemma 270M supaya mengeluarkan {"aksi","target","waktu"}.

    train-venv\\Scripts\\python.exe -m evals.train_functiongemma [folder models]
    train-venv\\Scripts\\python.exe -m evals.run --engine llm:functiongemma-nyala

Pakai: tebak = muat(<folder functiongemma-nyala>); tebak("bukain spotify") -> Guess(source="otak").
Keluaran yang peluangnya di bawah ambang (dipilih dari data latih yang disisihkan) dijadikan "tanya".
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("USE_HUB_KERNELS", "NO")  # jangan unduh dan jalankan kernel dari hub

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from levian.contracts import LABELS, Guess

DATA = Path(__file__).parent / "data" / "train.jsonl"
MODELS = Path(os.environ.get("LOCALAPPDATA", ".")) / "Levian-dev" / "models"
ALAT = "cuda" if torch.cuda.is_available() else "cpu"
BATAS_DETIK = 7 * 60


def minta(text: str) -> str:
    return f"<start_of_turn>user\nPerintah laptop: {text}<end_of_turn>\n<start_of_turn>model\n"


def jawab(r: dict) -> str:
    return json.dumps({"aksi": r["action"], "target": r.get("target", ""), "waktu": r.get("time", "")}, ensure_ascii=False)


@torch.no_grad()
def keluaran(model, tok, text: str) -> tuple[dict, float]:
    """(JSON hasil, peluang token terlemah)."""
    x = tok(minta(text[:400]), return_tensors="pt").to(ALAT)
    akhir = [tok.eos_token_id, tok.convert_tokens_to_ids("<end_of_turn>")]
    g = model.generate(**x, max_new_tokens=96, do_sample=False, eos_token_id=akhir, pad_token_id=tok.pad_token_id,
                       return_dict_in_generate=True, output_scores=True)
    baru = g.sequences[0, x["input_ids"].shape[1]:]
    peluang = model.compute_transition_scores(g.sequences, g.scores, normalize_logits=True)[0].exp()
    teks = tok.decode(baru, skip_special_tokens=True)
    try:
        d = json.loads(teks[teks.index("{"):teks.rindex("}") + 1])
    except ValueError:
        return {"aksi": "tanya"}, 0.0
    return (d if d.get("aksi") in LABELS else {"aksi": "tanya"}), float(peluang.min())


def muat(folder: Path):
    tok = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForCausalLM.from_pretrained(folder, dtype=torch.float32).to(ALAT).eval()
    model.generation_config.max_length = None  # hanya max_new_tokens yang dipakai
    ambang = json.loads((Path(folder) / "nyala.json").read_text())["ambang"]

    def tebak(text: str) -> Guess:
        d, p = keluaran(model, tok, text)
        if p < ambang:
            return Guess("tanya", source="otak")
        return Guess(d["aksi"], str(d.get("target") or ""), str(d.get("waktu") or ""), p, "otak")

    return tebak


def latih(dasar: Path, rows: list[dict], epoch: int, nilai: list[dict] | None, mulai: float):
    torch.manual_seed(0)
    acak = random.Random(0)
    tok = AutoTokenizer.from_pretrained(dasar)
    model = AutoModelForCausalLM.from_pretrained(dasar, dtype=torch.float32, attn_implementation="sdpa").to(ALAT)
    akhir = tok.convert_tokens_to_ids("<end_of_turn>")
    contoh = []
    for r in rows:
        p = tok(minta(r["text"])).input_ids
        j = tok(jawab(r), add_special_tokens=False).input_ids + [akhir]
        contoh.append((p + j, [-100] * len(p) + j))
    # tabel embedding (262 ribu kata, 2/3 parameter) dibekukan: gradien dan state optimizernya tidak muat
    model.get_input_embeddings().weight.requires_grad_(False)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-4, weight_decay=0.01, fused=ALAT == "cuda")
    langkah = (len(contoh) + 15) // 16 * epoch
    jadwal = torch.optim.lr_scheduler.OneCycleLR(opt, 1e-4, total_steps=langkah, pct_start=0.1)
    riwayat = []
    for e in range(epoch):
        model.train()
        acak.shuffle(contoh)
        total = 0.0
        for i in range(0, len(contoh), 16):
            batch = contoh[i:i + 16]
            n = max(len(a) for a, _ in batch)
            ids = torch.tensor([a + [tok.pad_token_id] * (n - len(a)) for a, _ in batch], device=ALAT)
            lab = torch.tensor([b + [-100] * (n - len(b)) for _, b in batch], device=ALAT)
            mask = torch.tensor([[1] * len(a) + [0] * (n - len(a)) for a, _ in batch], device=ALAT)
            with torch.autocast(ALAT, dtype=torch.bfloat16):
                # logit hanya di posisi jawaban: seluruh kosakata 262 ribu di tiap posisi tidak muat di 8 GB
                h = model.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[:, :-1]
                pakai = lab[:, 1:] != -100
                loss = torch.nn.functional.cross_entropy(model.lm_head(h[pakai]).float(), lab[:, 1:][pakai])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            jadwal.step()
            opt.zero_grad()
            total += loss.item() * len(batch)
        ket = f"epoch {e + 1}/{epoch} loss={total / len(contoh):.4f} t={time.time() - mulai:.0f}s"
        if nilai and e + 1 in (8, 12):
            model.eval()
            hasil = [keluaran(model, tok, r["text"]) for r in nilai]
            akurasi = sum(d["aksi"] == r["action"] for (d, _), r in zip(hasil, nilai)) / len(nilai)
            riwayat.append((akurasi, e + 1, hasil))
            ket += f" akurasi_validasi={akurasi:.3f}"
        print(ket, flush=True)
        if time.time() - mulai > BATAS_DETIK * (0.65 if nilai else 1) and (riwayat or not nilai):
            break
    return model.eval(), tok, riwayat


def main() -> None:
    mulai = time.time()
    if ALAT == "cuda":
        torch.cuda.set_per_process_memory_fraction(0.85)  # lebih baik gagal daripada meluber ke RAM
    models = Path(sys.argv[1]) if len(sys.argv) > 1 else MODELS
    rows = [json.loads(b) for b in DATA.read_text(encoding="utf-8").splitlines()]
    asli = [r for r in rows if not r.get("aug")]
    random.Random(1).shuffle(asli)
    nilai = asli[:150]
    sisih = {r["text"] for r in nilai}
    sisa = [r for r in rows if r.get("of", r["text"]) not in sisih]
    _, _, riwayat = latih(models / "functiongemma", sisa, 12, nilai, mulai)
    akurasi, epoch, hasil = max(riwayat, key=lambda x: x[:2])

    def salah(t: float) -> float:
        return sum(p >= t and d["aksi"] != r["action"] and d["aksi"] not in ("tanya", "tidak_bisa")
                   for (d, p), r in zip(hasil, nilai)) / len(nilai)

    ambang = next((t / 100 for t in range(0, 100) if salah(t / 100) <= 0.01), 0.99)
    print(f"dipilih: epoch={epoch} akurasi_validasi={akurasi:.3f} ambang={ambang}", flush=True)
    model, tok, _ = latih(models / "functiongemma", rows, epoch, None, mulai)
    keluar = models / "functiongemma-nyala"
    model.save_pretrained(keluar)
    tok.save_pretrained(keluar)
    (keluar / "nyala.json").write_text(json.dumps({"ambang": ambang, "epoch": epoch, "akurasi_validasi": akurasi}))
    print(f"selesai {time.time() - mulai:.0f}s -> {keluar}")


if __name__ == "__main__":
    main()
