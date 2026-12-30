"""Latih pengklasifikasi dan pilih semua setelan lewat validasi silang di data LATIH.

    python -m levian.router.train [folder e5-small]

Butuh scikit-learn (hanya di sini, runtime tidak). Data uji tidak pernah dibaca.
"""
from __future__ import annotations

import json
import sys
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold

from levian.contracts import LABELS, Catalog, Command, Entry, Guess

from .classifier import BOBOT, E5, ciri, entitas, fitur, isian, umum
from .resolve import match, resolve

AKAR = Path(__file__).parents[2]
NOW = datetime(2026, 12, 31, 19, 0)
# Lebih ketat dari sasaran 2%: kalimat CV ditulis serumpun dengan data latih, jadi lebih mudah dari pemakaian asli.
BATAS_SALAH = 0.01


def muat_katalog() -> Catalog:
    raw = json.loads((AKAR / "evals/data/catalog.json").read_text(encoding="utf-8"))
    return Catalog(**{k: [Entry(e["id"], e["label"], tuple(e["aliases"])) for e in v] for k, v in raw.items()})


def salah_bila_dijalankan(r: dict, pred: str, cat: Catalog) -> bool:
    """Apakah tebakan `pred` yang dipercaya penuh akan menjalankan sesuatu yang salah."""
    target, waktu = isian(pred, r["text"], cat)
    hasil = resolve(Guess(pred, target, waktu), r["text"], cat, NOW)
    if not isinstance(hasil, Command):
        return False
    if hasil.action != r["action"]:
        return True
    if hasil.items and hasil.action != "jalankan_mode" and r.get("target"):
        jenis = {i.kind for i in hasil.items}
        mau = match(r["target"], [(k, e) for k in jenis for e in cat.of(k)])
        return {e.id for *_, isi in mau for _, e in isi} != {i.id for i in hasil.items}
    return False


def main() -> None:
    warnings.filterwarnings("ignore")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    cat = muat_katalog()
    rows = [json.loads(b) for b in (AKAR / "evals/data/train.jsonl").read_text(encoding="utf-8").splitlines()]
    teks = [r["text"] for r in rows]
    y = np.array([LABELS.index(r["action"]) for r in rows])
    grup = [r.get("of", r["text"]) for r in rows]
    nilai = np.array([not r.get("aug") for r in rows])  # hanya kalimat asli yang menilai
    lipat = list(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(teks, y, grup))
    salah = {}

    def cv(X_dari, C) -> np.ndarray:
        P = np.zeros((len(rows), len(LABELS)))
        for latih, uji in lipat:
            Xl, Xu = X_dari(latih, uji)
            m = LogisticRegression(C=C, max_iter=3000).fit(Xl, y[latih])
            P[np.ix_(uji, m.classes_)] = m.predict_proba(Xu)
        return P

    def akurasi(P) -> float:
        return float((P.argmax(1) == y)[nilai].mean())

    def ambang(P) -> tuple[float, float, float]:
        """Ambang terkecil dengan salah eksekusi <= BATAS_SALAH; juga (salah, porsi benar tanpa ragu)."""
        pred, p = P.argmax(1), P.max(1)
        jelek = np.zeros(len(rows), bool)
        for i in np.flatnonzero(nilai):
            kunci = (i, pred[i])
            if kunci not in salah:
                salah[kunci] = salah_bila_dijalankan(rows[i], LABELS[pred[i]], cat)
            jelek[i] = salah[kunci]
        for t in np.arange(0.05, 0.99, 0.01):
            if (rate := (jelek & (p >= t))[nilai].mean()) <= BATAS_SALAH:
                break
        yakin_benar = ((p >= t) & (pred == y))[nilai].mean()
        return float(round(t, 2)), float(rate), float(yakin_benar)

    def cetak(nama, P) -> None:
        t, s, b = ambang(P)
        print(f"{nama:34s} akurasi_cv={akurasi(P):.3f}  ambang={t:.2f} salah_eksekusi={s:.3f} yakin_dan_benar={b:.3f}")

    ringkas: dict = {}

    # --- TF-IDF
    calon = []
    for topeng in (False, True):
        t_teks = [entitas(t, cat) if topeng else t for t in teks]

        def X_tfidf(latih, uji, t_teks=t_teks):
            v = TfidfVectorizer(analyzer=fitur, sublinear_tf=True, min_df=2)
            return v.fit_transform([t_teks[i] for i in latih]), v.transform([t_teks[i] for i in uji])

        for C in (3, 10, 30, 100):
            P = cv(X_tfidf, C)
            cetak(f"tfidf topeng={topeng} C={C}", P)
            calon.append((akurasi(P), -C, topeng, C, P, t_teks))
    _, _, topeng, C, Pt, t_teks = max(calon, key=lambda c: c[:2])
    t_t, s_t, b_t = ambang(Pt)
    v = TfidfVectorizer(analyzer=fitur, sublinear_tf=True, min_df=2)
    X = v.fit_transform(t_teks)
    m = LogisticRegression(C=C, max_iter=3000).fit(X, y)
    BOBOT.mkdir(exist_ok=True)
    urut = [LABELS[c] for c in m.classes_]
    assert urut == list(LABELS)
    np.savez_compressed(
        BOBOT / "tfidf.npz", vocab=np.array(v.get_feature_names_out().tolist()), idf=v.idf_.astype(np.float32),
        coef=m.coef_.astype(np.float16), intercept=m.intercept_.astype(np.float32), labels=np.array(urut),
        topeng=topeng, ambang=t_t,
    )
    ringkas["tfidf"] = dict(topeng=topeng, C=C, akurasi_cv=akurasi(Pt), ambang=t_t, salah_cv=s_t, yakin_benar_cv=b_t)

    # --- e5: kalimat asli + bertopeng, lalu digabung dengan tfidf dan ciri kalimat
    calon = []
    for berkas in ("model_qint8_avx512_vnni.onnx", "model_O4.onnx"):
        e5 = E5(folder, berkas) if folder else None
        if not (e5 and e5.ada()):
            continue
        V = np.stack([np.concatenate([e5.embed(t), e5.embed(umum(entitas(t, cat)))]) for t in teks])

        def X_e5(latih, uji, V=V):
            return V[latih], V[uji]

        for C in (10, 30, 100):
            P = cv(X_e5, C)
            cetak(f"e5 {berkas[6:-5]} C={C}", P)
            calon.append((akurasi(P), -C, berkas == "model_O4.onnx", C, P, V, berkas))
    if calon:
        # qint8 dua kali lebih cepat di CPU tanpa AVX512; O4 hanya dipakai bila akurasinya unggul > 0,01
        terbaik = max(c[0] for c in calon)
        _, _, _, Ce, Pe, V, berkas = max((c for c in calon if c[0] >= terbaik - 0.01), key=lambda c: (not c[2], c[0], c[1]))
        t_e, s_e, b_e = ambang(Pe)
        F = np.stack([ciri(t, cat) for t in teks])
        gab = []
        for skala, C, skala_ciri in ((2, 3, 0.5), (3, 3, 0.5), (3, 3, 0.0), (5, 1, 0.5), (3, 1, 0.5)):
            def X_gab(latih, uji, skala=skala, skala_ciri=skala_ciri):
                A, B = X_tfidf(latih, uji, t_teks)
                return (sp.hstack([sp.csr_matrix(V[latih] * skala), A, sp.csr_matrix(F[latih] * skala_ciri)]).tocsr(),
                        sp.hstack([sp.csr_matrix(V[uji] * skala), B, sp.csr_matrix(F[uji] * skala_ciri)]).tocsr())

            P = cv(X_gab, C)
            cetak(f"gabungan skala={skala} C={C} ciri={skala_ciri}", P)
            gab.append((akurasi(P), -C, skala, skala_ciri, C, P))
        _, _, skala, skala_ciri, Cg, Pg = max(gab, key=lambda c: c[:2])
        t_g, s_g, b_g = ambang(Pg)
        ringkas["e5"] = dict(berkas=berkas, C=Ce, akurasi_cv=akurasi(Pe), ambang=t_e, salah_cv=s_e, yakin_benar_cv=b_e)
        ringkas["gabungan"] = dict(skala=skala, C=Cg, skala_ciri=skala_ciri, akurasi_cv=akurasi(Pg), ambang=t_g,
                                   salah_cv=s_g, yakin_benar_cv=b_g)
        pilihan = max(("tfidf", "e5", "gabungan"), key=lambda k: (ringkas[k]["akurasi_cv"], ringkas[k]["yakin_benar_cv"]))
        ringkas["pilihan"] = pilihan
        me = LogisticRegression(C=Ce, max_iter=3000).fit(V, y)
        mg = LogisticRegression(C=Cg, max_iter=3000).fit(
            sp.hstack([sp.csr_matrix(V * skala), X, sp.csr_matrix(F * skala_ciri)]).tocsr(), y)
        n, m_t = V.shape[1], X.shape[1]
        np.savez_compressed(
            BOBOT / "e5.npz", berkas=berkas, pilihan=pilihan,
            coef_e5=me.coef_.astype(np.float16), bias_e5=me.intercept_.astype(np.float32), ambang_e5=t_e,
            coef_v=mg.coef_[:, :n].astype(np.float16), coef_t=mg.coef_[:, n:n + m_t].astype(np.float16),
            coef_c=mg.coef_[:, n + m_t:].astype(np.float16), bias=mg.intercept_.astype(np.float32),
            skala=skala, skala_ciri=skala_ciri, ambang=t_g,
        )
    (BOBOT / "cv.json").write_text(json.dumps(ringkas, indent=1), encoding="utf-8")
    print(json.dumps(ringkas, indent=1))


if __name__ == "__main__":
    main()
