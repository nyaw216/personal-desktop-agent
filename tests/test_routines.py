import pytest

from levian import routines
from levian.actions import launch
from levian.contracts import Entry, Guess
from tests.test_engine import SURE, UNSURE, engine


@pytest.fixture
def everything_opens(monkeypatch, ctx):
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps})


def steps(ctx):
    return [[s[2] for s in r["steps"]] for r in ctx.memory.routines()]


def test_new_activity_is_shown_first_saved_on_click_then_runs(ctx, nothing_real, everything_opens):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    asked = levian.command("kalau aku mau nonton anime buka discord sama spotify")
    assert asked["status"] == "konfirmasi" and asked["details"] == ["Discord", "Spotify"]
    assert steps(ctx) == [] and nothing_real == []
    levian.choose(asked["confirm"]["token"])
    assert steps(ctx) == [["Discord", "Spotify"]] and nothing_real == []
    done = levian.command("Aku mau nonton anime dong")
    assert done["status"] == "selesai" and "Discord" in done["message"] and len(nothing_real) == 2


def test_step_is_added_to_a_command_that_already_works(ctx, nothing_real, everything_opens):
    levian = engine(ctx, Guess("buka_app", "discord", confidence=SURE))
    asked = levian.command("sekarang kalau aku minta buka discord buka spotify juga ya")
    assert asked["status"] == "konfirmasi" and asked["details"] == ["Spotify"] and nothing_real == []
    levian.choose(asked["confirm"]["token"])
    assert levian.command("rutinitasku")["details"] == ["buka discord: juga Spotify"]
    reply = levian.command("bukain discord")
    assert reply["status"] == "selesai" and "Discord" in reply["message"] and "Spotify" in reply["message"] and len(nothing_real) == 2


def test_added_step_still_runs_when_the_usual_part_fails_and_the_failure_is_told(ctx, nothing_real, everything_opens):
    levian = engine(ctx, Guess("jalankan_mode", "kemarin", confidence=SURE))
    levian.choose(levian.command("sekarang kalau aku minta lanjut yang kemarin buka spotify juga")["confirm"]["token"])
    reply = levian.command("lanjut yang kemarin")
    assert reply["status"] == "gagal" and "Belum ada catatan" in reply["message"] and "Spotify" in reply["message"] and len(nothing_real) == 1


def test_unknown_activity_offers_to_learn_and_runs_right_away(ctx, nothing_real, everything_opens):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    assert "belum tahu" in levian.command("aku mau lakuin rekaman podcast")["message"]
    done = levian.command("discord, spotify")  # Levian yang bertanya, jadi jawabannya langsung dikerjakan dan diingat
    assert done["status"] == "selesai" and "rekaman podcast" in done["message"] and len(nothing_real) == 2 and steps(ctx) == [["Discord", "Spotify"]]
    levian.choose(next(o["token"] for o in done["options"] if o["label"] == "Jangan diingat"))
    assert steps(ctx) == []


def test_misheard_app_is_named_and_the_lesson_continues(ctx):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    levian.command("aku mau rekaman podcast")
    assert "obs" in levian.command("discord, obs")["message"]
    levian.command("discord")
    assert steps(ctx) == [["Discord"]]


def test_juga_adds_while_a_new_lesson_replaces(ctx):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    for text in ("kalau aku mau santai buka discord", "kalau aku mau santai buka spotify juga"):
        levian.choose(levian.command(text)["confirm"]["token"])
    assert steps(ctx) == [["Discord", "Spotify"]]
    levian.choose(levian.command("kalau aku mau santai buka steam")["confirm"]["token"])
    assert steps(ctx) == [["Steam"]]
    assert "kulupakan" in levian.command("lupain santai")["message"] and steps(ctx) == []


@pytest.mark.parametrize("text", ["kalau aku mau santai tutup discord", "kalau aku mau beres hapus file lama", "kalau bisa buka discord dong", "buka discord"])
def test_only_opening_can_be_taught(ctx, text):
    lesson = routines.read(text, ctx.catalog)
    assert lesson is None or not lesson.steps or lesson.unknown


def test_command_with_its_own_meaning_cannot_be_hijacked(ctx):
    levian = engine(ctx, Guess("tutup_app", "discord", confidence=SURE))
    reply = levian.command("kalau aku minta tutup discord buka spotify")
    assert reply["status"] == "ditolak" and reply["confirm"] is None


def test_unknown_app_is_named_and_site_address_is_accepted(ctx):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    assert "photoshop" in levian.command("kalau aku mau desain buka photoshop")["message"]
    levian.choose(levian.command("kalau aku mau streaming buka netflix.com")["confirm"]["token"])
    assert ctx.settings["sites"]["netflix.com"] == "https://netflix.com"


def test_cancelled_lesson_is_not_saved(ctx):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    token = levian.command("kalau aku mau santai buka discord")["confirm"]["token"]
    levian.cancel(token)
    assert levian.choose(token)["status"] == "ditolak" and steps(ctx) == []


def test_ambiguous_name_is_not_guessed():
    from levian.contracts import Catalog
    catalog = Catalog(game=[Entry("w", "Hunter Wilds", ("hunter",)), Entry("r", "Hunter Rise", ("hunter",))])
    assert routines.read("kalau aku mau mabar bareng buka hunter", catalog).unknown == "hunter"


@pytest.mark.parametrize("text, asks", [("kamu sudah diajari apa aja", True), ("rutinitas apa aja yang kamu ingat", True), ("rutinitasku", True), ("ada tugas apa aja", False)])
def test_list_question_is_recognised(text, asks):
    assert routines.asks_for_list(text) is asks
