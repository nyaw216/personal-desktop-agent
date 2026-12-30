import json
import os
import re
from datetime import datetime
from pathlib import Path

import pytest

from evals.run import muat_kasus, score
from levian.contracts import LABELS, Command, Item, Question
from levian.router.classifier import THRESHOLD, Router, isian
from levian.router.resolve import resolve
from levian.router.train import muat_katalog

KAMIS = datetime(2026, 12, 31, 19, 0)
AKAR = Path(__file__).parents[1]
E5 = Path(os.environ.get("LOCALAPPDATA", ".")) / "Levian-dev/models/e5-small"
CAT = muat_katalog()
UJI = muat_kasus()


def _latih() -> list[dict]:
    return muat_kasus(AKAR / "evals/data/train.jsonl")


def test_data_latih_tidak_bocor_ke_data_uji():
    tok = lambda s: set(re.findall(r"\w+", s.lower()))
    uji = [(c["text"], tok(c["text"])) for c in UJI]
    bocor = [(r["text"], u) for r in _latih() for u, b in uji
             if (a := tok(r["text"])) and len(a & b) / len(a | b) > 0.8]
    assert not bocor


def test_bentuk_data():
    assert len(UJI) == 150 and sum(c["trap"] for c in UJI) == 30
    assert sum(c["from"] == "user" for c in UJI) == 14
    assert {r["action"] for r in _latih()} == set(LABELS)


def test_score_membedakan_salah_dari_ragu():
    cases = [
        {"text": "a", "action": "buka_app", "ids": ["chrome"], "trap": False},
        {"text": "b", "action": "buka_app", "ids": ["chrome"], "trap": False},
        {"text": "c", "action": "tanya", "ids": [], "trap": True},
        {"text": "d", "action": "tanya", "ids": [], "trap": True},
    ]
    buka = Command("buka_app", (Item("app", "discord", "Discord"),))
    h = score(cases, [(buka, 1), (Question("?"), 1), (Question("?"), 1), (buka, 1)])
    assert (h["aksi_benar"], h["aksi_isi_benar"], h["salah_eksekusi"], h["ragu"]) == (0.5, 0.25, 0.5, 0.5)


def _mesin():
    yield "tfidf"
    if (E5 / "onnx").is_dir():
        yield "e5"
        yield "gabungan"


@pytest.fixture(scope="module", params=list(_mesin()))
def router(request):
    r = Router(E5, engine=request.param)
    assert r.ready and r.engine == request.param
    return r


def test_jebakan_tidak_bertindak(router):
    bertindak = [c["text"] for c in UJI if c["trap"]
                 and isinstance(resolve(router.predict(c["text"], CAT, KAMIS), c["text"], CAT, KAMIS), Command)]
    assert len(bertindak) <= 1, bertindak


@pytest.mark.parametrize("teks", ["", "   ", "🔥", "x" * 5000, "buka " * 2000])
def test_predict_tahan_masukan_aneh(router, teks):
    g = router.predict(teks, CAT, KAMIS)
    assert g.action in LABELS and 0 <= g.confidence <= 1
    assert not isinstance(resolve(g, teks, CAT, KAMIS), Command) or g.confidence >= THRESHOLD


def test_tanpa_e5_tetap_jalan(tmp_path):
    r = Router(tmp_path)
    assert r.ready and r.engine == "tfidf"
    assert r.predict("bukain spotify", CAT, KAMIS).target == "spotify"


@pytest.mark.parametrize("action,teks,target,waktu", [
    ("catat", "catet dong: pakai sqlite aja", "pakai sqlite aja", ""),
    ("ingatkan", "tolong ingetin aku besok jam 7 bawa jas hujan ya", "bawa jas hujan", "besok jam 7"),
    ("buka_app", "bukain spotify sm discord", "spotify, discord", ""),
])
def test_isian_dari_kalimat(action, teks, target, waktu):
    assert isian(action, teks, CAT) == (target, waktu)
