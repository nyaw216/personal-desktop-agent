"""Menutup app cukup disetujui satu kali, dan tidak pernah diusulkan bila tidak diminta."""

import pytest

from levian.actions import desktop, launch
from levian.contracts import Guess, Plan, Question
from levian.router.steps import Scene, completed, settle
from levian.sources.win import Window
from tests.test_engine import UNSURE, engine


@pytest.fixture
def busy(ctx, monkeypatch):
    """Chrome dan Discord sedang terbuka; menutup sungguh menghilangkan jendelanya."""
    open_ = {101: ("chrome", "Tab penting - Google Chrome"), 102: ("discord", "Discord")}
    monkeypatch.setattr(launch.win, "windows", lambda: [Window(h, title, h) for h, (_, title) in open_.items()])
    monkeypatch.setattr(launch.win, "processes", lambda: {h: ctx.apps[a].exe.lower() for h, (a, _) in open_.items()})
    monkeypatch.setattr(launch.win.u32, "PostMessageW", lambda handle, *_: open_.pop(handle, None), raising=False)
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps if a.id == "spotify" or a.id in {k for k, _ in open_.values()}})
    ctx.running = lambda: {a for a, _ in open_.values()}
    return ctx


def plan(*steps, say=""):
    return {"maksud": "uji", "langkah": [dict(zip(("aksi", "target"), s)) for s in steps], "jawab": say}


def asked(ctx, text, *steps):
    e = engine(ctx, Guess("tanya", confidence=UNSURE), plan(*steps))
    return e, e.command(text)


def test_an_uncertain_closing_is_asked_with_one_button_not_two(busy):
    e, reply = asked(busy, "tutup yang gak penting itu dong", ("tutup_app", "Google Chrome"))
    assert reply["confirm"] and not reply["options"], reply
    e.choose(reply["confirm"]["token"])
    assert busy.running() == {"discord"}


@pytest.mark.parametrize("again", [
    "duh malah nanya, ya udah tutup aja buruan, lag parah nih", "klik 'Tutup' dong, kok malah nanya lagi sih, capek deh", "tutup chrome sekarang, jangan banyak tanya", "iya tutup", "udah tutup aja cepetan",
])
def test_repeating_the_order_is_the_approval(busy, again):
    e, reply = asked(busy, "tutup chrome", ("tutup_app", "Google Chrome"))
    assert reply["confirm"] and "chrome" in busy.running()
    done = e.command(again)
    assert busy.running() == {"discord"} and done["status"] == "selesai", done


@pytest.mark.parametrize("other", ["jangan ditutup", "tutup discord aja", "buka spotify", "kok malah nanya", "kenapa harus ditutup", "tutup chrome sama steam", "emang kalau ditutup kenapa"])
def test_anything_else_is_not_an_approval(busy, other):
    e, _ = asked(busy, "tutup chrome", ("tutup_app", "Google Chrome"))
    e.command(other)
    assert "chrome" in busy.running()


def test_closing_nobody_asked_for_is_dropped(busy, nothing_real):
    _, reply = asked(busy, "laper, eh jangan ding, buka spotify aja deh", ("tutup_app", "Google Chrome"), ("buka_app", "Spotify"))
    assert "Chrome" not in reply["message"] and not reply["confirm"] and not reply["options"], reply


def test_volume_of_one_app_without_its_name_is_asked(ctx, nothing_real):
    found = settle(Guess("atur_suara", "turun", source="otak"), "maksud saya hanya suara musiknya saja, yang lain jangan dikecilkan, apa bisa?", Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Question) and "App" in found.message.title()


def test_volume_with_an_app_named_changes_only_that_app(ctx, nothing_real, monkeypatch):
    level = {"spotify": (80, False)}
    monkeypatch.setattr(desktop.win, "processes", lambda: {7: ctx.apps["spotify"].exe, 8: r"c:\\lain.exe"})
    monkeypatch.setattr(desktop.volume, "read_app", lambda pids: level.get("spotify") if pids == {7} else None)
    monkeypatch.setattr(desktop.volume, "write_app", lambda pids, percent, muted: level.update(spotify=(percent, muted)))
    found = settle(Guess("atur_suara", "turun", source="otak"), "kecilkan suara musik di spotify", Scene(), ctx.catalog, ctx.now())
    done = desktop.sound(ctx, found)
    assert "Volume Spotify sekarang 55%, tadinya 80%" in done.message and desktop.check_sound(ctx, found, done)
    assert not any(s[0] == "suara" for s in nothing_real)
    level.clear()
    with pytest.raises(desktop.ActionError, match="tidak mengeluarkan suara"):
        desktop.sound(ctx, found)


@pytest.mark.parametrize("text", ["buka folder basis data terus cari file normalisasi.pdf", "buka folder basis data, sekalian cariin normalisasi.pdf"])
def test_a_forgotten_search_is_added(ctx, text):
    steps = completed(Plan(steps=(Guess("buka_folder", "basis data", source="otak"),)), text, ctx.catalog).steps
    assert [(s.action, s.target) for s in steps] == [("buka_folder", "basis data"), ("cari_file", "normalisasi.pdf")]


@pytest.mark.parametrize("text,action", [("beresin folder download", "rapikan_downloads"), ("tolong rapiin folder downloads dong", "rapikan_downloads"), ("buka folder download", "buka_folder")])
def test_tidying_downloads_is_not_opening_it(ctx, text, action):
    assert [s.action for s in completed(Plan(steps=(Guess("buka_folder", "Downloads", source="otak"),)), text, ctx.catalog).steps] == [action]


def test_items_named_beside_the_order_still_count(busy):
    e, _ = asked(busy, "tutup chrome sama discord", ("tutup_app", "Google Chrome, Discord"))
    e.command("ya udah tutup chrome discord buruan gue mau tidur")
    assert busy.running() == set()


