"""Levian mulai kosong lalu belajar dari pemiliknya, dan yang sudah ia tahu tentang pemilik lama tidak hilang."""
import json
from datetime import datetime, timedelta

import pytest

from levian import habits
from levian.actions import launch
from levian.config import DEFAULTS, Settings
from levian.contracts import Command, Entry, Guess
from levian.sources.apps import App, entries
from tests.test_engine import SURE, UNSURE, engine
from tests.test_runtime import rt  # noqa: F401

DAY = datetime(2026, 12, 7, 9, 0)
OWNER = {"main": {"apps": ["Steam", "Discord", "Spotify"]}, "ngoding": {"apps": ["Claude"], "project": True, "sites": ["lms"]}}
MAIN = Guess("jalankan_mode", "main", confidence=SURE)


@pytest.fixture
def everything_opens(monkeypatch, ctx):
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps})


def press(levian, reply, label, skip=()):
    buttons = [*reply["options"], *([reply["confirm"]] if reply["confirm"] else [])]
    return levian.choose(next(b["token"] for b in buttons if b["label"] == label), skip)


def days(*apps, count, hour=9, minute=0, start=DAY):
    return [(start + timedelta(days=d, hours=hour - 9, minutes=minute + n), a) for d in range(count) for n, a in enumerate(apps)]


# Bawaan

def test_a_new_levian_has_no_owner_specific_apps():
    text = json.dumps({k: DEFAULTS[k] for k in ("modes", "nicknames", "habits_skipped", "browser", "editor", "app_aliases", "course_aliases")}).lower()
    assert not [w for w in ("steam", "discord", "spotify", "claude", "lms", "gemini", "antigravity") if w in text]


def test_what_the_owner_already_had_survives_the_new_defaults(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"name": "Raka", "browser": "Google Chrome", "modes": OWNER}), encoding="utf-8")
    kept = Settings(tmp_path)
    assert kept["modes"] == OWNER and kept["browser"] == "Google Chrome" and kept["learn"] is True


def test_owner_mode_still_opens_the_same_apps_without_questions(ctx, nothing_real, everything_opens):
    ctx.settings.update(modes=OWNER)
    reply = engine(ctx, MAIN).command("mau main")
    assert reply["status"] == "selesai" and len(nothing_real) == 3 and all(n in reply["message"] for n in ("Steam", "Discord", "Spotify"))


# Kegiatan yang belum pernah diajarkan

def test_empty_mode_is_asked_never_reported_as_ready(ctx, nothing_real, everything_opens):
    ctx.apps = {k: a for k, a in ctx.apps.items() if k == "chrome"}
    levian = engine(ctx, Guess("jalankan_mode", "kuis", confidence=SURE))
    asked = levian.command("mau kuis")
    assert asked["status"] == "pilih" and "kuis" in asked["message"] and nothing_real == []
    done = levian.command("chrome")
    assert done["status"] == "selesai" and "Kuingat" in done["message"] and len(nothing_real) == 1
    again = levian.command("mau kuis")
    assert again["status"] == "selesai" and "Google Chrome" in again["message"] and "siap" not in again["message"] and len(nothing_real) == 2


def test_first_time_suggests_only_what_is_installed_and_ticks_can_be_removed(ctx, nothing_real, everything_opens):
    levian = engine(ctx, MAIN)
    asked = levian.command("mau main")
    assert asked["status"] == "konfirmasi" and {c["label"] for c in asked["choices"]} == {"Steam", "Discord"} and nothing_real == []
    press(levian, asked, "Buka dan ingat", ["discord"])
    assert len(nothing_real) == 1
    assert levian.command("mau main")["status"] == "selesai" and len(nothing_real) == 2


def test_open_once_is_not_remembered(ctx, nothing_real, everything_opens):
    levian = engine(ctx, MAIN)
    press(levian, levian.command("mau main"), "Buka sekali ini saja")
    assert len(nothing_real) == 2 and ctx.memory.routines() == []


def test_unknown_mode_does_not_hold_back_the_rest(ctx, nothing_real, everything_opens):
    plan = {"maksud": "x", "langkah": [{"aksi": "buka_app", "target": "spotify"}, {"aksi": "jalankan_mode", "target": "kuis"}], "jawab": ""}
    levian = engine(ctx, Guess("tanya", confidence=UNSURE), local=plan)
    reply = levian.command("bukain spotify terus siapin kuis")
    assert "Spotify" in reply["message"] and "belum tahu" in reply["message"] and len(nothing_real) == 1
    assert "Kuingat" in levian.command("chrome")["message"]


def test_verb_in_the_answer_opens_now_and_only_offers_to_remember(ctx, nothing_real, everything_opens):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    levian.command("aku mau rekaman podcast")
    reply = levian.command("buka discord")
    assert reply["status"] == "selesai" and len(nothing_real) == 1 and ctx.memory.routines() == []
    press(levian, reply, "Ingat untuk \"rekaman podcast\"")
    assert [r["label"] for r in ctx.memory.routines()] == ["rekaman podcast"]


def test_what_the_user_opened_after_saying_it_is_suggested_next_time(ctx):
    ctx.now = lambda: DAY
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    levian.command("aku mau siaran malam")
    said = datetime.fromisoformat(ctx.memory.history()[-1]["at"])
    ctx.memory.add_opens(said + timedelta(minutes=2), ["discord"])
    ctx.memory.add_opens(said + timedelta(minutes=3), ["spotify"])
    ctx.memory.add_opens(said + timedelta(hours=2), ["steam"])
    asked = levian.command("mau siaran malam nih")
    assert "sebelumnya" in asked["message"] and {c["label"] for c in asked["choices"]} == {"Discord", "Spotify"}


# Mengubah dan melupakan

@pytest.mark.parametrize("text", ["kalau main ga usah buka spotify", "kalau mau main jangan buka spotify lagi", "spotify ga usah dibuka kalau main"])
def test_one_app_can_be_taken_out_of_a_habit(ctx, nothing_real, everything_opens, text):
    ctx.settings.update(modes=OWNER)
    levian = engine(ctx, MAIN)
    assert "Spotify tidak kubuka lagi" in levian.command(text)["message"] and nothing_real == []
    assert ctx.settings["modes"]["main"]["apps"] == ["Steam", "Discord"] and ctx.settings["modes"]["ngoding"] == OWNER["ngoding"]


def test_forgetting_a_mode_starts_over_and_can_be_undone(ctx):
    ctx.settings.update(modes=OWNER)
    levian = engine(ctx, MAIN)
    gone = levian.command("lupain main")
    assert "kulupakan" in gone["message"] and ctx.settings["modes"]["main"] == {}
    press(levian, gone, "Kembalikan")
    assert ctx.settings["modes"] == OWNER


def test_forget_everything_waits_for_a_click_and_keeps_tasks(ctx):
    ctx.settings.update(modes=OWNER, nicknames={"dc": "Discord"})
    ctx.memory.add_task("Laporan", "", DAY)
    ctx.memory.add_opens(DAY, ["steam"])
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    asked = levian.command("lupain semua tentang aku")
    assert asked["status"] == "konfirmasi" and ctx.settings["modes"] == OWNER
    press(levian, asked, "Lupakan semuanya")
    assert ctx.settings["modes"] == DEFAULTS["modes"] and ctx.settings["nicknames"] == {} and ctx.memory.opens() == [] and len(ctx.memory.tasks()) == 1


def test_everything_known_can_be_read_back(ctx):
    ctx.settings.update(name="Rani", modes=OWNER, nicknames={"hijau": "Spotify"})
    said = engine(ctx, Guess("tanya", confidence=UNSURE)).command("apa aja yang kamu tahu tentang aku?")
    assert {"Namamu: Rani", "main: Steam, Discord, Spotify", "\"hijau\" itu Spotify"} <= set(said["details"])
    ctx.settings.update(name="", modes={}, nicknames={})
    assert "masih kosong" in engine(ctx, Guess("tanya", confidence=UNSURE)).command("kamu tau apa soal kebiasaanku")["message"]


# Julukan dan nama

@pytest.mark.parametrize("text", ["ijo itu spotify", "kalau aku bilang ijo itu maksudnya spotify", "ijo = spotify", "ijo artinya spotify ya"])
def test_nickname_is_learned_and_used(ctx, nothing_real, everything_opens, text):
    levian = engine(ctx, Guess("buka_app", "ijo", confidence=SURE))
    if "=" in text or "itu maksudnya" in text or "artinya" in text:
        assert "Kuingat" in levian.command(text)["message"]
        assert levian.command("buka ijo")["status"] == "selesai" and len(nothing_real) == 1
        assert "tidak lagi" in levian.command("lupain ijo")["message"]
        assert "tidak menemukan" in levian.command("buka ijo")["message"]
    else:
        levian.command(text)  # "X itu Y" terlalu umum untuk dianggap ajaran
        assert ctx.settings["nicknames"] == {}


@pytest.mark.parametrize("text", ["wbs itu maksudnya apa", "discord itu maksudnya spotify", "besok itu artinya spotify?", "main berarti steam", "itu maksudku spotify"])
def test_questions_and_known_words_are_not_nicknames(ctx, text):
    engine(ctx, Guess("tanya", confidence=UNSURE)).command(text)
    assert ctx.settings["nicknames"] == {}


def test_a_name_that_was_not_found_can_be_remembered_after_it_is_explained(ctx, everything_opens):
    levian = engine(ctx, Guess("buka_app", "ijo", confidence=SURE))
    assert "tidak menemukan" in levian.command("buka ijo")["message"]
    levian.router.guess = Guess("buka_app", "spotify", confidence=SURE)
    reply = levian.command("maksudku buka spotify")
    press(levian, reply, "Ingat: \"ijo\" itu Spotify")
    assert ctx.settings["nicknames"] == {"ijo": "Spotify"}


@pytest.mark.parametrize("text, name", [("panggil aku rani", "Rani"), ("namaku budi santoso ya", "Budi Santoso"), ("nama aku siapa?", ""), ("namaku siapa", "")])
def test_name_is_remembered_when_told(ctx, text, name):
    engine(ctx, Guess("tanya", confidence=UNSURE)).command(text)
    assert ctx.settings["name"] == name


# Kebiasaan yang teramati

def test_apps_opened_together_on_several_days_become_a_group():
    opens = days("figma", "slack", count=4) + days("chrome", count=12, hour=14)
    assert [(g.apps, g.days, habits.clock(g.around)) for g in habits.together(opens)] == [(("figma", "slack"), 4, "09.00")]


@pytest.mark.parametrize("opens", [
    days("figma", "slack", count=2),
    days("figma", count=5) + days("slack", count=5, hour=15),
    days("chrome", count=20) + days("notepad", count=3, minute=5),
])
def test_coincidence_is_not_a_habit(opens):
    assert habits.together(opens) == []


def test_a_daily_browser_may_belong_to_a_group_but_does_not_hide_it():
    opens = days("chrome", count=12) + days("figma", "slack", count=4, minute=2)
    assert [g.apps for g in habits.together(opens)] == [("chrome", "figma", "slack")]


def test_known_groups_are_not_offered_again():
    opens = days("figma", "slack", count=4)
    assert habits.together(opens, [frozenset({"figma", "slack", "notion"})]) == []


def test_observed_group_is_offered_named_and_then_works(rt, monkeypatch, nothing_real):  # noqa: F811
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps})
    rt.settings.update(first_run=False)
    rt.ctx.apps = {i: App(i, n, rf"c:\a\{i}\{i}.exe", rf"c:\a\{i}") for i, n in (("figma", "Figma"), ("slack", "Slack"))}
    rt.ctx.catalog.app = entries(rt.ctx.apps, {})
    assert rt.home()["items"] == []
    for at, app in days("figma", "slack", count=4, start=datetime.now().replace(hour=9, minute=0) - timedelta(days=5)):
        rt.memory.add_opens(at, [app])
    offer = rt.home()["items"][0]
    assert "Figma dan Slack" in offer["text"]
    asked = rt.engine.command(offer["command"]["text"])
    assert asked["status"] == "pilih" and nothing_real == []
    assert "Kuingat" in rt.engine.command("mulai kerja")["message"]
    assert rt.engine.command("mulai kerja")["status"] == "selesai" and len(nothing_real) == 2
    assert rt.home()["items"] == [] and "Mulai kerja" in [c["label"] for c in rt.home()["chips"]]


def test_declined_group_is_not_offered_again(rt):  # noqa: F811
    rt.settings.update(first_run=False)
    rt.ctx.apps = {i: App(i, n, "", rf"c:\a\{i}") for i, n in (("figma", "Figma"), ("slack", "Slack"))}
    rt.ctx.catalog.app = entries(rt.ctx.apps, {})
    for at, app in days("figma", "slack", count=4, start=datetime.now().replace(hour=9, minute=0) - timedelta(days=5)):
        rt.memory.add_opens(at, [app])
    asked = rt.engine.command(rt.home()["items"][0]["command"]["text"])
    press(rt.engine, asked, "Jangan tawarkan lagi")
    assert rt.home()["items"] == []


def test_only_newly_opened_apps_are_noted_and_learning_can_be_off(rt):  # noqa: F811
    rt.ctx.apps = {i: App(i, n, "", rf"c:\a\{i}") for i, n in (("figma", "Figma"), ("slack", "Slack"), ("asus", "ASUS Armoury Crate"))}
    now = datetime.now()
    rt._watch(["figma", "asus"], now)
    rt._watch(["figma", "slack"], now + timedelta(minutes=5))
    rt._watch(["slack"], now + timedelta(minutes=10))
    assert [a for _, a in rt.memory.opens()] == ["figma", "slack"]
    rt._seen = None  # Levian dibuka ulang
    rt._watch(["figma", "slack"], now + timedelta(minutes=20))
    assert len(rt.memory.opens()) == 2
    rt.settings.update(learn=False)
    rt._watch(["asus", "figma", "slack"], now + timedelta(minutes=30))
    assert len(rt.memory.opens()) == 2


def test_notes_about_opened_apps_expire(ctx):
    ctx.memory.add_opens(datetime.now() - timedelta(days=91), ["figma"])
    ctx.memory.add_opens(datetime.now(), ["slack"])
    ctx.memory.prune()
    assert [a for _, a in ctx.memory.opens()] == ["slack"]


# Laptop yang isinya berbeda

def test_home_of_an_empty_levian_shows_nothing_it_does_not_know(rt):  # noqa: F811
    rt.ctx.apps = {"word": App("word", "Word", "", r"c:\a\word"), "chrome": App("chrome", "Google Chrome", "", r"c:\a\chrome")}
    home = rt.home()
    assert home["chips"] == [] and home["examples"][0] == "buka google chrome" and "word" in home["examples"][1]


@pytest.mark.parametrize("name, said", [("Adobe Photoshop 2025", "photoshop"), ("Microsoft Excel", "excel"), ("CorelDRAW 2024 (64-Bit)", "coreldraw"), ("Mozilla Firefox", "firefox"),
                                        ("PyCharm Community Edition 2024.3", "pycharm"), ("PowerToys", "power toys"), ("Blackmagic Design DaVinci Resolve", "davinci resolve")])
def test_everyday_name_is_derived_from_the_official_one(name, said):
    entry = entries({"x": App("x", name)}, {})[0]
    assert said in entry.aliases


def test_playing_a_game_brings_only_the_friends_app_the_user_uses(ctx):
    assert launch.usual(ctx, "main") == ()
    ctx.memory.save_routine("jalankan_mode:main", "main", [("app", "discord", "Discord")])
    assert [i.label for i in launch.usual(ctx, "main")] == ["Discord"]


def test_browser_follows_windows_when_not_set(ctx, monkeypatch):
    ctx.apps["firefox"] = App("firefox", "Firefox", r"c:\apps\firefox\firefox.exe", r"c:\apps\firefox")
    ctx.catalog.app.append(Entry("firefox", "Firefox"))
    monkeypatch.setattr(launch, "default_browser", lambda apps: apps["firefox"])
    assert launch.browser(ctx).name == "Firefox"
    ctx.settings.update(browser="Google Chrome")
    assert launch.browser(ctx).name == "Google Chrome"


def test_the_apps_offered_for_a_slow_laptop_are_the_owners_own(ctx, monkeypatch):
    from levian.actions import work
    from levian.sources import laptop

    monkeypatch.setattr(laptop, "diagnose", lambda state: ("Laptopmu baik-baik saja.", [], None))
    monkeypatch.setattr(laptop, "answer", lambda state, text: None)
    ctx.apps = {"a": App("a", "MyASUS", "", r"c:\a\myasus.exe"), "k": App("k", "Kipas Kencang", "", r"c:\a\kipas.exe")}
    offered = lambda: [label for label, _ in work.check_laptop(ctx, Command("cek_laptop", text="laptopku lemot")).options]  # noqa: E731
    assert offered() == ["Buka MyASUS"]
    ctx.settings.update(tuner="Kipas Kencang")
    assert offered() == ["Buka Kipas Kencang"]
    monkeypatch.setattr(laptop, "answer", lambda state, text: "Baterai 85%, sedang dicas.")
    assert offered() == []  # pertanyaannya sudah terjawab, tidak ada yang perlu disetel
