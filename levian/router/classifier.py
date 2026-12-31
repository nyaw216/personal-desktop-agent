"""Pengenal lokal: aksi dari pengklasifikasi linear, target dan waktu diambil kode dari kalimatnya.

Runtime hanya numpy (+ onnxruntime/tokenizers untuk e5). Bobot dibuat oleh `train.py`.
"""
from __future__ import annotations

import math
import re
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from levian.contracts import ACTIONS, MODES, Catalog, Guess

from . import timeparse
from .resolve import PENGISI, SAMBUNG, THRESHOLD, match, tokens

__all__ = ["Router", "THRESHOLD"]

BOBOT = Path(__file__).with_name("model")
MAKS_HURUF = 400


def entitas(text: str, catalog: Catalog) -> str:
    """Ganti nama benda dengan jenisnya supaya model tidak menghafal nama di data latih."""
    pool = [(k, e) for k in ("app", "game", "matkul", "proyek", "situs") for e in catalog.of(k)]
    for s, e, isi in reversed(match(text, pool)):
        text = f"{text[:s]}_{isi[0][0]}_{text[e:]}"
    return text


_SEBUTAN = {"_app_": "aplikasi", "_game_": "game", "_matkul_": "mata kuliah", "_proyek_": "proyek", "_situs_": "situs"}
_JENIS = ("app", "game", "matkul", "proyek", "situs")


def umum(text: str) -> str:
    """Versi bertopeng yang tetap berupa kalimat wajar, untuk e5."""
    return re.sub("|".join(_SEBUTAN), lambda m: _SEBUTAN[m[0]], text)


def ciri(text: str, catalog: Catalog) -> np.ndarray:
    """Apa saja yang ada di kalimat: jenis benda, mode, waktu, panjang."""
    kena = [k for *_, isi in match(text, [(k, e) for k in _JENIS for e in catalog.of(k)]) for k, _ in isi]
    return np.array(
        [*(k in kena for k in _JENIS), bool(match(text, [("mode", e) for e in catalog.of("mode")])),
         bool(timeparse.find(text)), len(text.split()) <= 2, len(kena) > 1], dtype=np.float32)


def fitur(text: str) -> list[str]:
    text = re.sub(r"(\w)\1{2,}", r"\1", text.lower())  # "lemottt" -> "lemot"
    kata = re.findall(r"\w+|\?", text)
    hasil = [f"w:{k}" for k in kata]
    hasil += [f"w:{a} {b}" for a, b in zip(["^", *kata], [*kata, "$"])]
    for k in kata:
        k = f" {k} "
        hasil += [k[i:i + n] for n in (2, 3, 4) for i in range(len(k) - n + 1)]
    return hasil


def _softmax(z: np.ndarray) -> np.ndarray:
    z = np.exp(z - z.max())
    return z / z.sum()


class E5:
    """multilingual-e5-small ONNX; dimuat saat pertama dipakai."""

    def __init__(self, folder: Path, berkas: str):
        self.folder, self.berkas, self.sesi, self.kunci = folder, berkas, None, threading.Lock()

    def ada(self) -> bool:
        return (self.folder / "tokenizer.json").is_file() and (self.folder / "onnx" / self.berkas).is_file()

    def lepas(self) -> None:
        with self.kunci:
            self.sesi = self.tok = None

    def embed(self, text: str) -> np.ndarray:
        with self.kunci:
            return self._embed(text)

    def _embed(self, text: str) -> np.ndarray:
        if self.sesi is None:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            tok = Tokenizer.from_file(str(self.folder / "tokenizer.json"))
            tok = tok.compile() if hasattr(tok, "compile") else tok  # tokenizers >= 1.0
            opsi = ort.SessionOptions()
            opsi.intra_op_num_threads, opsi.inter_op_num_threads = 2, 1
            opsi.log_severity_level = 3
            sesi = ort.InferenceSession(str(self.folder / "onnx" / self.berkas), opsi, providers=["CPUExecutionProvider"])
            self.tok, self.masukan, self.sesi = tok, {i.name for i in sesi.get_inputs()}, sesi
        ids = self.tok.encode("query: " + text).ids
        ids = np.array([ids if len(ids) <= 64 else [*ids[:63], ids[-1]]], dtype=np.int64)
        isi = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)}
        keluar = self.sesi.run(None, {k: v for k, v in isi.items() if k in self.masukan})[0]
        v = keluar[0].mean(axis=0)  # satu kalimat tanpa padding: rata-rata biasa = rata-rata bertopeng
        return (v / np.linalg.norm(v)).astype(np.float32)


class Router:
    """Tiga mesin: "tfidf", "e5" (kalimat asli + bertopeng), "gabungan" (satu regresi logistik atas semuanya)."""

    def __init__(self, model_dir: Path | None = None, engine: str | None = None, bobot: Path = BOBOT):
        """`model_dir`: folder e5-small (atau induknya). `engine` kosong: pilihan hasil validasi silang."""
        self.engine, self.ready, self._e5 = "tfidf", False, None
        try:
            self._t = dict(np.load(bobot / "tfidf.npz", allow_pickle=False))
        except OSError:
            return
        self._vocab = {v: i for i, v in enumerate(self._t.pop("vocab").tolist())}
        self.labels = self._t["labels"].tolist()
        self.ready = True
        if model_dir and engine != "tfidf" and (bobot / "e5.npz").is_file():
            self._w = dict(np.load(bobot / "e5.npz", allow_pickle=False))
            folder = Path(model_dir)
            if not (folder / "tokenizer.json").is_file():
                folder = folder / "e5-small"
            e5 = E5(folder, str(self._w["berkas"]))
            if e5.ada():
                self._e5 = e5
                self.engine = engine or str(self._w["pilihan"])

    def lepas(self) -> None:
        """Bebaskan RAM e5. Dimuat lagi sendiri (sekitar 0,25 detik) saat kalimat berikutnya datang."""
        if self._e5:
            self._e5.lepas()

    def _tfidf(self, text: str, catalog: Catalog) -> tuple[np.ndarray, np.ndarray]:
        """(indeks fitur, nilai) untuk satu kalimat."""
        if bool(self._t["topeng"]):
            text = entitas(text, catalog)
        hitung = Counter(i for f in fitur(text) if (i := self._vocab.get(f)) is not None)
        idx = np.fromiter(hitung, dtype=np.int64, count=len(hitung))
        x = np.array([1 + math.log(n) for n in hitung.values()], dtype=np.float32) * self._t["idf"][idx]
        return idx, x / (np.linalg.norm(x) or 1.0)

    def _vektor_e5(self, text: str, catalog: Catalog) -> np.ndarray:
        asli = self._e5.embed(text)
        lain = umum(entitas(text, catalog))
        return np.concatenate([asli, asli if lain == text else self._e5.embed(lain)])

    def proba(self, text: str, catalog: Catalog) -> tuple[np.ndarray, float]:
        """(peluang per label, ambang mesin yang dipakai)."""
        if self.engine != "tfidf":
            try:
                v, w = self._vektor_e5(text, catalog), self._w
                if self.engine == "e5":
                    return _softmax(w["coef_e5"].astype(np.float32) @ v + w["bias_e5"]), float(w["ambang_e5"])
                idx, x = self._tfidf(text, catalog)
                z = (w["coef_v"].astype(np.float32) @ (v * w["skala"]) + w["coef_t"][:, idx].astype(np.float32) @ x
                     + w["coef_c"].astype(np.float32) @ (ciri(text, catalog) * w["skala_ciri"]) + w["bias"])
                return _softmax(z), float(w["ambang"])
            except Exception:  # berkas e5 rusak atau unduhan terpotong: tetap jalan dengan tfidf
                self.engine = "tfidf"
        idx, x = self._tfidf(text, catalog)
        return _softmax(self._t["coef"][:, idx].astype(np.float32) @ x + self._t["intercept"]), float(self._t["ambang"])

    def predict(self, text: str, catalog: Catalog, now: datetime) -> Guess:
        text = text.strip()[:MAKS_HURUF]
        if not self.ready or not re.search(r"\w", text):
            return Guess("tanya", confidence=0.0)
        # Nama mode persis, termasuk tombol di panel, tidak perlu ditebak. Kata benda tunggal seperti "kuis" tetap ditebak.
        if (m := _MODE.fullmatch(text.lower())) and text.lower() not in _RANCU:
            return Guess("jalankan_mode", m[1], "", 1.0, "lokal")
        if pasti := buka_pasti(text, catalog):
            return pasti
        p, ambang = self.proba(text, catalog)
        i = int(p.argmax())
        action, q = self.labels[i], float(p[i])
        # diskalakan supaya satu THRESHOLD berlaku untuk mesin mana pun
        yakin = THRESHOLD * q / ambang if q < ambang else THRESHOLD + (1 - THRESHOLD) * (q - ambang) / (1 - ambang or 1)
        target, waktu = isian(action, text, catalog)
        return Guess(action, target, waktu, min(yakin, 1.0), "lokal")


_BUKA = re.compile(r"(?:(?:tolong|tlg|pls|please|coba|eh|bro)\s+)*(?:buka|bukain|bukakan|open|jalanin|jalankan|nyalain|launch)\s+(?:(?:app|aplikasi|game)\s+)?", re.I)
_AKSI = {"app": "buka_app", "game": "main_game", "situs": "buka_situs", "matkul": "buka_proyek", "proyek": "buka_proyek"}


def buka_pasti(text: str, catalog: Catalog) -> Guess | None:
    """"Buka" yang langsung diikuti satu nama yang dikenal sudah pasti artinya. Nama yang diikuti kata lain ("buka excel anggaran") tetap ditebak."""
    if not (m := _BUKA.match(text)):
        return None
    hasil = match(text, [(k, e) for k in _JENIS for e in catalog.of(k)])
    if not hasil or hasil[0][0] != m.end() or len(hasil[0][2]) != 1:
        return None
    lanjutan = next((t for t in tokens(text) if t[1] >= hasil[0][1]), None)
    if lanjutan and lanjutan[0] not in PENGISI | SAMBUNG:
        return None
    if len(hasil) > 1 and lanjutan and lanjutan[0] not in SAMBUNG:
        text = text[:hasil[0][1]]  # nama kedua ada di kalimat berikutnya, bukan bagian dari daftar
    jenis = hasil[0][2][0][0]
    target = isian(_AKSI[jenis], text, catalog)[0]
    return Guess(_AKSI[jenis], target, "", 1.0, "lokal")


_RANCU = {"kuis", "quiz", "kuliah", "belajar", "presentasi", "present", "sidang", "kemarin", "bersih"}
_MODE = re.compile(r"(?:(?:aku|gw|gue)\s+)?(?:(?:mau|mo|ayo|yuk|mode|mulai|lanjut|saatnya|waktunya|siapin)\s+)*("
                   + "|".join(sorted((re.escape(a) for v in MODES.values() for a in v), key=len, reverse=True))
                   + r")(?:\s+(?:dong|yuk|nih|aja|dulu|ah|lagi))*[.!]?")

_AWAL = {
    "buka_file": r"(?:buka(?:in|kan)?|open|tampilkan|liat(?:in)?)|(?:file|dokumen|berkas)(?:\s+yang\s+namanya)?",
    "cari_file": r"(?:cari(?:in|kan)?|temu(?:in|kan)|search(?:ing)?|find|lacak|nyari)|(?:file|berkas)",
    "catat": r"(?:catat(?:an|in)?|catet(?:in)?|note[sd]?|nyatet|simpa?n(?:in)?|save|tulis(?:in|kan)?)",
    "tambah_tugas": r"(?:tambah(?:in|kan)?|catat|catet(?:in)?|masukin|input|add|simpan|simpen|new\s+task)|"
                    r"(?:tugas\s+baru)|(?:ke\s+)?(?:daftar|list|todo)(?:\s+(?:tugas|kuliah))?|(?:ada\s+)?tugas",
    "tandai_selesai": r"(?:tandai|tandain|centang|ceklis|checklist|coret|mark)|(?:tugas)",
    "ingatkan": r"(?:ingetin|ingatkan|ingetkan|remind(?:\s+me)?|pengingat|reminder|alarm|timer)|"
                r"(?:pasang|buat|bikin|set)(?=\s+(?:pengingat|alarm|reminder|timer))",
    "buka_folder": r"(?:buka(?:in|kan)?|open|tampil(?:in|kan)|liat(?:in)?|masuk|akses|pergi|ke|isi)|(?:folder|direktori|directory)(?:nya)?",
    "cari_web": r"(?:cari(?:in|kan)?(?:\s+tahu)?|search(?:ing)?|google|googling(?:in)?|googlein|browsing|cek|coba)|(?:di|lewat|ke)\s+(?:internet|google|web|browser|online)|(?:soal|tentang|info)",
}
_SELA = r"(?:aku|gw|gue|saya|dong|donk|tolong|tlg|pls|ya|buat|untuk|utk|nanti)"
_EKOR = {
    "tambah_tugas": r"(?:dl|deadline|dead line|tenggat(?:nya)?|dikumpul(?:in)?|kumpul|due|masukin|catat|catet|simpen|tambahin)",
    "tandai_selesai": r"(?:udah|udh|sudah|dah|selesai|selese|kelar|beres|done|rampung|finished|complete|disubmit|submit|"
                      r"dikumpul(?:in|kan)?|kumpulin|tandain)",
    "buka_file": r"(?:dong|donk|ya|buka)",
    "cari_file": r"(?:dong|donk|ya|cariin|dimana|di mana|mana)",
    "cari_web": r"(?:dong|donk|ya|(?:di|lewat)\s+(?:internet|google|web|browser))",
    "buka_folder": r"(?:dong|donk|ya|bukain|buka|folder)",
}


def isian(action: str, text: str, catalog: Catalog) -> tuple[str, str]:
    """(target, waktu) sebagai kata-kata user."""
    spec = ACTIONS.get(action)
    if spec is None:
        return "", ""
    potongan = timeparse.find(text) if spec.time != "tidak" else []
    waktu = " ".join(text[s:e] for s, e, *_ in potongan)
    if spec.target == "tidak":
        return "", waktu
    if action == "serahkan_ke_claude":
        return text, waktu
    if spec.kinds:
        jenis = spec.kinds
        if action in ("buka_app", "main_game", "buka_situs"):
            jenis = ("app", "game", "situs")
        hasil = match(text, [(k, e) for k in jenis for e in catalog.of(k)])
        return ", ".join(text[s:e] for s, e, _ in hasil), waktu
    for s, e, *_ in reversed(potongan):
        text = f"{text[:s]} {text[e:]}"
    if awal := _AWAL.get(action):
        text = re.sub(rf"^\W*(?:(?:{_SELA}|{awal})\b[\s:,]*)+", "", text, flags=re.I)
    ekor = _EKOR.get(action, r"(?:dong|donk|ya|yak|nih|deh)")
    text = re.sub(rf"(?:[\s,:]+{ekor}\b)+\W*$", "", text, flags=re.I)
    return " ".join(text.split()).strip(" ,:.-"), waktu
