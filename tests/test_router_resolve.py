import json
from datetime import datetime
from pathlib import Path

import pytest

from levian.contracts import Catalog, Command, Entry, Guess, Question
from levian.router.resolve import resolve

KAMIS = datetime(2026, 12, 31, 19, 0)
RAW = json.loads((Path(__file__).parents[1] / "evals/data/catalog.json").read_text(encoding="utf-8"))
CAT = Catalog(**{k: [Entry(e["id"], e["label"], tuple(e["aliases"])) for e in v] for k, v in RAW.items()})


def jalan(action, text, target="", time=""):
    return resolve(Guess(action, target, time), text, CAT, KAMIS)


def ids(cmd):
    assert isinstance(cmd, Command), cmd
    return [i.id for i in cmd.items]


def test_beberapa_app_dan_salah_ketik():
    assert ids(jalan("buka_app", "bukain spotifi sm discord")) == ["spotify", "discord"]


def test_satu_app_tak_dikenal_membatalkan_semuanya():
    assert isinstance(jalan("buka_app", "buka chrome sama photoshop"), Question)
    assert isinstance(jalan("buka_app", "bukain photoshop sm discord"), Question)
    assert ids(jalan("buka_app", "pengen dengerin lagu, buka spotify")) == ["spotify"]
    assert ids(jalan("tutup_app", "exit zoom, udah kelar kelasnya")) == ["zoom"]
    assert isinstance(jalan("buka_app", "buka chrome, photoshop"), Question)
    assert isinstance(jalan("buka_app", "buka chrome", target="chrome, photoshop"), Question)


def test_judul_setengah_menawarkan_pilihan():
    q = jalan("main_game", "main monster hunter yuk")
    assert isinstance(q, Question)
    assert sorted(o.items[0].id for o in q.options) == ["mh_rise", "mh_wilds", "mh_world"]


def test_jenis_benda_menentukan_aksi():
    assert jalan("buka_app", "buka wilds").action == "main_game"
    assert jalan("main_game", "main discord").action == "buka_app"


@pytest.mark.parametrize("action,text", [
    ("buka_app", "buka photoshop"), ("tutup_app", "tutup semuanya"), ("main_game", "main gta"),
    ("buka_proyek", "lanjut yang tadi"), ("ingatkan", "ingetin aku ya"), ("ingatkan", "ingetin beli pulsa"),
    ("buka_app", "jangan buka spotify dulu"), ("tidak_bisa", "kirim wa ke mama"), ("tanya", "hmm"),
    ("aksi_karangan", "halo"), ("rapikan_downloads", "hapus semua isi downloads"), ("tutup_app", "uninstall discord"),
])
def test_tidak_bertindak(action, text):
    assert isinstance(jalan(action, text), Question)


def test_jangan_lupa_bukan_larangan():
    cmd = jalan("ingatkan", "jangan lupa ingetin bawa ktm besok", target="bawa ktm", time="besok")
    assert isinstance(cmd, Command) and cmd.when == datetime(2027, 1, 1, 9, 0)


def test_tenggat_tanpa_jam_jatuh_di_ujung_hari():
    assert jalan("tambah_tugas", "tugas erd dikumpul besok", "erd", "besok").when == datetime(2027, 1, 1, 23, 59)


def test_yakin_rendah_dari_lokal_hanya_menawarkan():
    q = resolve(Guess("buka_app", confidence=0.01), "buka chrome", CAT, KAMIS)
    assert isinstance(q, Question) and q.options[0].items[0].id == "chrome"


@pytest.mark.parametrize("text", ["", "a" * 5000, "buka " * 1000, "🔥🔥🔥", "jam 99:99", "\x00\n\t", "İİİ jam 8"])
def test_masukan_aneh_tidak_melempar(text):
    from levian.contracts import LABELS
    for action in LABELS:
        assert isinstance(resolve(Guess(action, text, text), text, CAT, KAMIS), (Command, Question))
        assert isinstance(resolve(Guess(action), text, Catalog(), KAMIS), (Command, Question))


def test_everyday_words_are_not_mistaken_for_project_names():
    from levian.contracts import Entry
    from levian.router.resolve import match

    folders = [("proyek", Entry("a", "tugas akhir")), ("proyek", Entry("b", "tugas-besar")), ("app", Entry("c", "Files"))]
    assert match("ada tugas apa", folders) == [] and match("cari file laporan", folders) == []
    assert match("lanjut tugas akhir", folders)[0][2][0][1].id == "a"


def test_exact_name_beats_a_name_that_only_differs_by_punctuation():
    from levian.contracts import Entry
    from levian.router.resolve import match

    apps = [("app", Entry("a", "Notepad++")), ("app", Entry("b", "Notepad"))]
    assert [e.id for _, e in match("buka notepad dong", apps)[0][2]] == ["b"]
    assert [e.id for _, e in match("buka notepad++", apps)[0][2]] == ["a"]


def test_open_followed_by_a_known_name_is_certain_unless_more_words_follow():
    from levian.contracts import Catalog, Entry
    from levian.router.classifier import buka_pasti

    catalog = Catalog(app=[Entry("d", "DiskPulse"), Entry("x", "Excel"), Entry("s", "Spotify")])
    assert buka_pasti("buka diskpulse dong aku mau bersihin storage", catalog).target == "diskpulse"
    assert buka_pasti("buka spotify sama excel", catalog).target == "spotify, excel"
    assert buka_pasti("buka excel anggaran himpunan", catalog) is None
    assert buka_pasti("excel mahal ya", catalog) is None
