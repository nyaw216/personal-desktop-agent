"""Pagar rencana: apa pun tebakan otak, yang disuruh disisakan tidak ditutup dan yang tidak disebut tidak dijalankan diam-diam."""
from datetime import datetime

import pytest

from levian.contracts import Catalog, Command, Entry, Guess, Item, Question
from levian.router import steps

NOW = datetime(2026, 12, 31, 10, 0)
APPS = {"chrome": ("Google Chrome", ("chrome",)), "ide": ("Antigravity IDE", ("antigravity",)), "steam": ("Steam", ()), "discord": ("Discord", ("dc",)), "spotify": ("Spotify", ()),
        "word": ("Microsoft Word", ("word",)), "wa": ("WhatsApp", ("wa",))}
CATALOG = Catalog(app=[Entry(k, n, a) for k, (n, a) in APPS.items()], matkul=[Entry("mp", "Manajemen Proyek TIK", ("manajemen proyek", "manpro"))], situs=[Entry("youtube", "YouTube", ("yt",))])


def item(key): return Item("app", key, APPS[key][0])


SCENE = steps.Scene(visible=tuple(map(item, ("chrome", "ide", "steam", "word"))), hidden=(item("discord"), item("spotify")), recent=tuple(map(item, ("steam", "discord", "spotify"))),
                    said="aku mau main game dong bukain steam discord dan spotify. Steam, Discord, dan Spotify sudah kubuka.")


def settle(text, action, target="", scene=SCENE, alone=True, **more):
    return steps.settle(Guess(action, target, source="otak", **more), text, scene, CATALOG, NOW, alone)


def ids(found):
    assert isinstance(found, Command), found
    return {i.id for i in found.items}


@pytest.mark.parametrize("text", [
    "tutup aplikasi lain kecuali chrome dan antigravity",
    "tolong kill background apps dan aplikasi lain yang gak kepake dong, sisain chrome dan antigravity aja",
    "bukan keduanya, tutup aplikasi lain kecuali chrome dan antigravity",
    "tutup semua selain chrome, antigravity",
    "sisakan chrome sama antigravity, yang lain matiin",
    "chrome sama antigravity biarin aja, sisanya tutup",
    "jangan tutup chrome dan antigravity, tapi yang lain tutup semua",
    "close everything except chrome and antigravity",
])
@pytest.mark.parametrize("guess", [("semua", "Google Chrome, Antigravity IDE"), ("semua", ""), ("Google Chrome, Antigravity IDE", ""), ("Steam, Discord, Google Chrome", "")])
def test_what_the_user_wants_kept_is_never_closed_whatever_the_brain_says(text, guess):
    found = settle(text, "tutup_app", guess[0], exclude=guess[1])
    closing = {i.id for c in ([found] if isinstance(found, Command) else found.options) for i in c.items}
    assert not closing & {"chrome", "ide"}
    if guess[0] == "semua":
        assert closing == {"steam", "word", "discord", "spotify"}


def test_pointing_back_means_what_levian_opened():
    assert ids(settle("oke gak jadi main game, tutup app app tadi", "tutup_app", "semua")) == {"steam", "discord", "spotify"}
    assert ids(settle("tutup app app tadi", "tutup_app", "Steam, Discord, Spotify")) == {"steam", "discord", "spotify"}
    assert ids(settle("yang discord biarin aja, app tadi sisanya tutup", "tutup_app", "Steam, Spotify")) == {"steam", "spotify"}


def test_closing_everything_needs_words_that_say_so():
    found = settle("tutup dong", "tutup_app", "semua", scene=steps.Scene(visible=SCENE.visible))
    assert isinstance(found, Question) and not found.options


def test_apps_the_user_never_mentioned_wait_for_a_click():
    found = settle("tutup steam", "tutup_app", "Steam, WhatsApp")
    assert isinstance(found, Question) or ids(found) == {"steam"}
    found = settle("puyeng banget", "buka_app", "Spotify", scene=steps.Scene())
    assert isinstance(found, Question) and [c.action for c in found.options] == ["buka_app"]


def test_unknown_name_to_keep_stops_the_closing():
    found = settle("tutup semua kecuali fotosop", "tutup_app", "semua", exclude="fotosop")
    assert isinstance(found, Question) and "fotosop" in found.message and not found.options


@pytest.mark.parametrize("text,opened", [("jangan buka discord, spotify aja", {"spotify"}), ("buka spotify tapi discord jangan", {"spotify"}), ("jgn buka discord dulu", set())])
def test_forbidden_apps_are_not_opened(text, opened):
    found = settle(text, "buka_app", "Spotify, Discord" if opened else "Discord")
    assert (ids(found) if opened else set()) == opened and (opened or isinstance(found, Question))


@pytest.mark.parametrize("text,rest", [
    ("oke gak jadi main, tutup app app tadi", "tutup app app tadi"), ("gak jadi deh", ""), ("buka spotify, eh ga usah", ""), ("ga jadi buka chrome", ""),
    ("jangan lupa ingetin aku jam 5", "jangan lupa ingetin aku jam 5"), ("buka spotify", "buka spotify")])
def test_only_the_cancelled_clause_disappears(text, rest):
    assert steps.surviving(text) == rest


class Router:
    """Hanya mengenal kalimat pendek yang jelas, seperti pengenal cepat aslinya."""
    def predict(self, text, catalog, now):
        return Guess("buka_app", confidence=0.9) if text.startswith("buka ") and "folder" not in text else Guess("tanya", confidence=0.1)


def rough(text):
    plan, left = steps.rough(text, Router(), CATALOG, NOW)
    return [(s.action, s.target, s.exclude) for s in plan.steps], left


def test_without_a_brain_the_common_patterns_still_work():
    found, left = rough("oke gak jadi main, tutup app app tadi, lalu buka antigravity di direktori manajemen proyek tik yang bismillah presentasi, aku mau nyiapin presentasi manajemen proyek")
    assert [f[0] for f in found] == ["tutup_app", "buka_folder"] and not left
    assert {"bismillah", "presentasi", "manajemen"} <= set(found[1][1].split())
    found, _ = rough("tutup aplikasi lain kecuali chrome dan antigravity")
    assert found == [("tutup_app", "semua", "")]
    assert rough("buka spotify terus tolong pijitin aku")[1] == ["tolong pijitin aku"]


def test_a_kept_app_protects_its_sibling_and_a_named_list_is_not_kept():
    from levian.router.steps import kept

    catalog = Catalog(app=[Entry("ag", "Antigravity"), Entry("agi", "Antigravity IDE"), Entry("dc", "Discord"), Entry("st", "Steam"), Entry("ch", "Google Chrome", ("chrome",))])
    assert kept("tutup yang lain, sisain antigravity", catalog) == {"ag", "agi"}
    assert kept("tutup discord sama steam, chrome jangan", catalog) == {"ch"}
    assert kept("discord sama steam biarin, sisanya tutup", catalog) == {"dc", "st"}
