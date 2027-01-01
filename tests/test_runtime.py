from datetime import datetime, timedelta

import pytest

from levian import runtime as module
from levian.runtime import Runtime
from levian.sources import laptop, study
from levian.sources.apps import App
from levian.sources.win import Window


@pytest.fixture
def rt(tmp_path, monkeypatch):
    monkeypatch.setattr(module.win, "fullscreen", lambda: False)
    (tmp_path / "data").mkdir()
    runtime = Runtime(tmp_path / "data")
    yield runtime
    runtime.memory.close()


def test_deadline_warns_once_per_step(rt):
    rt.memory.add_task("Laporan", "", datetime.now() + timedelta(hours=20))
    rt._watch_deadlines()
    rt._watch_deadlines()
    assert len(rt.memory.due_cards(datetime.now())) == 1 and rt.current_card()["urgent"]


def test_far_and_passed_deadlines_do_not_warn(rt):
    for hours in (200, -5):
        rt.memory.add_task("Laporan", "", datetime.now() + timedelta(hours=hours))
    rt._watch_deadlines()
    assert rt.current_card() is None


def test_only_urgent_cards_interrupt_a_game(rt):
    rt.memory.add_card(datetime.now(), "santai", urgent=False)
    assert rt.current_card()["title"] == "santai"
    rt._game = True
    assert rt.current_card() is None
    rt.memory.add_card(datetime.now(), "penting", urgent=True)
    assert rt.current_card()["title"] == "penting"


def test_card_is_announced_once_and_taken_down_after_dismissal(rt):
    shown = []
    rt.on_card = shown.append
    card = rt.memory.add_card(datetime.now(), "minum")
    rt._show_due()
    rt._show_due()
    rt.dismiss(card)
    rt._show_due()
    assert shown == [True, False]


def test_a_card_left_open_does_not_keep_the_background_busy(rt):
    now = datetime.now()
    rt.memory.add_card(now - timedelta(minutes=3), "belum ditutup")
    assert rt._pause(now) == 60
    rt.memory.add_card(now + timedelta(seconds=10), "sebentar lagi")
    assert 8 <= rt._pause(now) <= 10


@pytest.mark.parametrize("reading, warned", [({"throttled": True, "gpu_c": 90}, True), ({"throttled": True, "gpu_c": 70}, False), ({"throttled": False, "gpu_c": 90}, False), ({}, False)])
def test_heat_card_needs_real_throttling(rt, monkeypatch, reading, warned):
    monkeypatch.setattr(laptop, "gpu", lambda: reading)
    rt._watch_heat()
    assert (rt.current_card() is not None) is warned


def test_open_apps_are_remembered_for_next_time(rt, monkeypatch):
    rt.ctx.apps = {"spotify": App("spotify", "Spotify", r"c:\apps\spotify\spotify.exe", r"c:\apps\spotify")}
    monkeypatch.setattr(module.win, "processes", lambda: {7: r"c:\apps\spotify\spotify.exe"})
    monkeypatch.setattr(module.win, "windows", lambda: [Window(1, "Spotify", 7)])
    rt._remember_session()
    assert rt.memory.last_session("boot lain")["apps"] == ["spotify"]


def test_home_shows_neglected_work_first_and_at_most_three(rt, monkeypatch, tmp_path):
    rt.ctx.courses = {"NLP": tmp_path}
    monkeypatch.setattr(study, "last_touched", lambda folder: datetime.now() - timedelta(days=6))
    for n, hours in enumerate((60, 10, 50, 55)):
        rt.memory.add_task(f"Tugas {n}", "NLP" if n == 1 else "", datetime.now() + timedelta(hours=hours))
    items = rt.home()["items"]
    assert len(items) == 3 and items[0]["level"] == "mendesak" and "6 hari" in items[0]["text"] and items[0]["command"]["text"] == "lanjut NLP"


def test_settings_offer_the_better_model_while_the_small_one_works(tmp_path, monkeypatch):
    from levian.brain import models
    monkeypatch.setattr(module.models, "for_laptop", lambda ram, vram: (models.BEST, models.CHOSEN))
    monkeypatch.setattr("levian.brain.local.engine_path", lambda: tmp_path / "server.exe")
    (tmp_path / "server.exe").touch()
    (tmp_path / "data/models").mkdir(parents=True)
    (tmp_path / "data/models" / models.CHOSEN.file).touch()
    runtime = Runtime(tmp_path / "data")
    assert (runtime.brain.state, runtime.brain.installed, runtime.brain.model.id) == ("mati", False, models.BEST.id)
    runtime.brain.delete()
    assert runtime.brain.state == "belum_ada"
    runtime.memory.close()


def test_a_heat_warning_goes_away_once_it_is_cool_again(rt, monkeypatch):
    reading = {"throttled": True, "gpu_c": 88}
    monkeypatch.setattr(module.laptop, "gpu", lambda: reading)
    rt._watch_heat()
    reading.update(throttled=False, gpu_c=80)
    rt._watch_heat()
    assert rt.current_card()
    reading.update(gpu_c=54)
    rt._watch_heat()
    assert rt.current_card() is None


def test_a_heat_warning_from_last_nights_game_is_gone_this_morning(rt, monkeypatch):
    rt.memory.add_card(datetime.now(), "GPU 87°C", source="panas-2026123123")
    rt.memory.add_card(datetime.now(), "Minum obat")
    monkeypatch.setattr(rt._stop, "is_set", iter([False, True]).__next__)
    monkeypatch.setattr(rt._wake, "wait", lambda seconds: None)
    rt._background()
    assert rt.current_card()["title"] == "Minum obat"
