"""Permintaan yang jelas dijawab dengan tindakan atau alasan, tidak pernah dengan "oke" saja."""

from datetime import datetime, timedelta

import pytest

from levian.actions import desktop, launch, work
from levian.actions.base import ActionError
from levian.contracts import Command, Entry, Guess, Item, Plan, Question
from levian.engine import _excused, _honest, _merged
from levian.router import timeparse
from levian.router.steps import Scene, asked, completed, settle
from levian.sources.apps import App
from levian.sources.win import Window
from tests.test_engine import UNSURE, Brain, engine
from tests.test_place import campus  # noqa: F401

NOW = datetime(2026, 12, 31, 19)


class Empty(Brain):
    """Bilang oke, tetapi langkahnya selalu kosong."""
    def __init__(self, say):
        super().__init__({"maksud": "x", "langkah": [], "jawab": say})


@pytest.mark.parametrize("text,yes", [
    ("sudahlah, tolong buka folder jarkom saja", True), ("bisa bantu buka folder jarkom ga?", True), ("tutup spotify", True),
    ("makasih ya udah bukain chrome", False), ("tadi aku buka chrome terus ngelag", False), ("kenapa chrome kebuka sendiri", False), ("jgn buka discord dulu", False),
    ("cara buka file rar gimana", False), ("ya jangaan tutup chrome", False), ("buka puasa jam brp ya", False), ("kalo buka steam berat ga?", False),
])
def test_a_clear_request_is_told_apart_from_a_story(ctx, text, yes):
    assert asked(text) is yes


@pytest.mark.parametrize("say,yes", [
    ("Oke, folder dibuka.", False), ("Oke, buka folder Jaringan Komputer sekarang.", False), ("Siap!", False),
    ("Aku tidak bisa membuka itu.", True), ("Yang mana, ya?", True), ("Steam belum terpasang di laptop ini.", True),
])
def test_only_a_reason_or_a_question_excuses_doing_nothing(say, yes):
    assert _excused(say) is yes


def test_empty_plan_for_a_clear_request_still_opens_the_folder(campus, nothing_real, monkeypatch):  # noqa: F811
    monkeypatch.setattr(desktop.win, "windows", lambda: [Window(1, "Jaringan Komputer", 8, folder=True)])
    monkeypatch.setattr(desktop.win, "processes", lambda: {8: r"c:\windows\explorer.exe"})
    e = engine(campus, Guess("tanya", confidence=UNSURE))
    e.brain = Empty("Oke, folder dibuka.")
    reply = e.command("sudahlah, tolong buka folder jarkom saja")
    assert reply["status"] == "selesai" and "Jaringan Komputer sudah kubuka" in reply["message"], reply
    assert e.brain.calls == 2


def test_empty_plan_never_claims_a_deed(ctx):
    e = engine(ctx, Guess("tanya", confidence=UNSURE))
    e.brain = Empty("Oke, semuanya dibuka.")
    assert "Belum ada yang kukerjakan" in e.command("tolong bukain semua yang kemarin itu")["message"]


@pytest.mark.parametrize("action,target", [("buka_situs", "detik.com"), ("buka_app", "chrome"), ("cari_web", "detik.com")])
def test_an_address_the_user_wrote_is_opened(ctx, nothing_real, action, target):
    found = settle(Guess(action, target, source="otak"), "saya minta buka 'detik.com' sekarang", Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Command) and found.action == "buka_situs" and found.items[0].id == "detik.com"
    launch.open_sites(ctx, found)
    assert any("https://detik.com" in str(c) for c in nothing_real)


def test_an_address_the_brain_made_up_is_not_opened(ctx):
    found = settle(Guess("buka_situs", "berita-palsu.xyz", source="otak"), "buka situs berita nasional", Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Command) and found.action == "cari_web" and "xyz" not in found.text


@pytest.mark.parametrize("text", ["buka catatan.md", "buka tugas erd.docx", "kirim ke budi@example.com"])
def test_file_names_and_emails_are_not_addresses(ctx, text):
    found = settle(Guess("buka_app", text, source="otak"), text, Scene(), ctx.catalog, ctx.now())
    assert not (isinstance(found, Command) and found.action == "buka_situs")


def test_a_file_in_a_folder_is_a_file(ctx):
    plan = completed(Plan(steps=(Guess("buka_folder", "manpro", source="otak"),)), "coba buka file pptx presentasi manpro di folder manpro dong, mau gue liat", ctx.catalog)
    assert [s.action for s in plan.steps] == ["buka_file"] and "presentasi" in plan.steps[0].target


@pytest.mark.parametrize("text", ["buka folder tempat file pdf jarkom", "buka folder jarkom", "isi folder jarkom file apa aja"])
def test_a_folder_stays_a_folder(ctx, text):
    plan = completed(Plan(steps=(Guess("buka_folder", "jarkom", source="otak"),)), text, ctx.catalog)
    assert [s.action for s in plan.steps] == ["buka_folder"]


def test_names_kept_by_mistake_in_both_columns_do_not_empty_the_list(ctx):
    scene = Scene((Item("app", "chrome", "Google Chrome"), Item("app", "discord", "Discord")))
    found = settle(Guess("tutup_app", "Chrome", exclude="Chrome", source="otak"), "tutup semua aplikasi kecuali chrome", scene, ctx.catalog, ctx.now())
    assert isinstance(found, Command) and [i.id for i in found.items] == ["discord"]
    alone = settle(Guess("tutup_app", "Chrome", source="otak"), "chrome jangan ditutup ya", scene, ctx.catalog, ctx.now())
    assert isinstance(alone, Question)


@pytest.mark.parametrize("text,action", [("list tugas gw yg urgent mana nih", "cek_tugas"), ("cek sisa deadline ada apa aja", "cek_tugas")])
def test_asking_for_tasks_never_becomes_a_new_task(ctx, text, action):
    found = settle(Guess("tambah_tugas", "urgent", source="otak"), text, Scene(), ctx.catalog, ctx.now())
    assert isinstance(found, Command) and found.action == action


def test_vague_work_offers_what_is_due_first(campus):  # noqa: F811
    campus.memory.add_task("Laporan akhir", "jarkom", datetime.now() + timedelta(days=1))
    campus.now = datetime.now
    reply = engine(campus, Guess("tanya", confidence=UNSURE), {"maksud": "x", "langkah": [{"aksi": "buka_proyek", "target": "tugas"}], "jawab": ""}).command("temenin aku ngerjain tugas dong")
    assert reply["status"] == "pilih" and "Laporan akhir" in reply["message"] and "Jaringan Komputer" in reply["options"][0]["label"]


def test_open_apps_are_named_in_the_sentence(ctx, monkeypatch):
    monkeypatch.setattr(launch, "running", lambda _: ([ctx.apps["chrome"], ctx.apps["spotify"]], []))
    assert "Google Chrome dan Spotify" in desktop.list_apps(ctx, Command("cek_app")).message


def test_closing_an_idle_app_says_what_is_open(ctx, monkeypatch):
    monkeypatch.setattr(launch, "alive", lambda _: {})
    monkeypatch.setattr(launch, "running", lambda _: ([ctx.apps["spotify"]], []))
    with pytest.raises(ActionError, match="Spotify"):
        launch.preview_close(ctx, Command("tutup_app", (Item("app", "chrome", "Google Chrome"),)))


def test_what_cannot_be_done_is_still_said_beside_the_work():
    say, _ = _honest("Siap. Isinya tidak bisa kuringkas, karena aku tidak bisa membaca dokumen.", True)
    assert "tidak bisa kuringkas" in say


@pytest.mark.parametrize("text,due", [
    ("Rabu 12.00", "2027-01-06T12:00"), ("besok 7:15", "2027-01-01T07:15"), ("21.30", "2026-12-31T21:30"), ("3 hari ke depan", "2027-01-03T09:00"), ("tiga hari lagi", "2027-01-03T09:00"), ("seminggu lagi", "2027-01-07T09:00"),
])
def test_bare_clocks_and_ranges_are_times(text, due):
    assert timeparse.parse(text, NOW).isoformat(timespec="minutes") == due


@pytest.mark.parametrize("text", ["ipk 3.45", "bab 12.30", "ram 15.50 gb", "versi 10.20", "harga 12.50 ribu"])
def test_other_numbers_are_not_clocks(text):
    assert timeparse.parse(text, NOW) is None


@pytest.mark.parametrize("text,last", [
    ("tugas besok sama dua hari ke depan apa aja", 2), ("tugas buat besok, lusa, sama hari setelahnya", 3), ("list tugas 3 hari ke depan", 3), ("tugas minggu ini", 3),
])
def test_task_range_reaches_the_last_day_named(ctx, text, last):
    found = settle(Guess("cek_tugas", time="besok" if "besok" in text else "", source="otak"), text, Scene(), ctx.catalog, NOW)
    assert (found.when.date() - NOW.date()).days == last


def test_task_list_says_its_range_and_what_comes_after(ctx):
    ctx.now = lambda: NOW
    for title, days in (("Laporan", 1), ("Tubes", 2), ("Prototype", 6)):
        ctx.memory.add_task(title, "", NOW + timedelta(days=days))
    message = work.list_tasks(ctx, Command("cek_tugas", when=NOW + timedelta(days=2))).message
    assert "2 tugas" in message and "Sabtu" in message and "1 lagi" in message


def test_the_app_the_favour_is_for_is_not_closed(ctx):
    plan = completed(Plan(steps=(Guess("tutup_app", "discord", source="otak"),)), "matikan discord sekarang agar memori lebih optimal untuk spotify", ctx.catalog)
    assert [s.target for s in plan.steps] == ["discord"]


@pytest.mark.parametrize("say", [
    "Senin malam: Tubes Basis Data. Selasa siang: Prototype IMK.", "Selain itu, ada tugas Tubes Basis Data Sabtu malam.", "Besok jam 10 ada Laporan Akhir.", "RAM-nya aman kok, masih lega banget.",
])
def test_the_brain_never_states_facts_beside_checked_results(say):
    assert _honest(say, True)[0] == ""


@pytest.mark.parametrize("say", ["Siap, jangan sampai telat!", "Biar fokus, ya.", "Gas!", "Semangat ngerjain laporannya!"])
def test_small_warm_words_stay(say):
    assert _honest(say, True)[0]


def test_a_bare_file_name_means_open_it(ctx):
    assert [s.action for s in completed(Plan(), "catatan nlp.md", ctx.catalog).steps] == ["buka_file"]
    assert not completed(Plan(), "catatan nlp.md itu isinya jelek banget sumpah", ctx.catalog).steps


@pytest.mark.parametrize("say", ["Oke, mau cek tugas Prototype?", "Mau aku cek lagi sekarang?"])
def test_asking_back_what_was_just_ordered_is_no_excuse(say):
    assert not _excused(say)


def test_the_same_check_runs_once():
    twice = _merged([Command("cek_laptop", text="suhu"), Command("cek_laptop", text="cek lagi suhu")])
    assert len(twice) == 1


def test_closing_apps_before_opening_a_folder_is_not_about_folders(ctx):
    scene = Scene((Item("app", "discord", "Discord"),), recent=(Item("app", "discord", "Discord"),))
    found = settle(Guess("tutup_app", "app tadi", source="otak"), "gak jadi main, tutup app app tadi dan buka antigravity di direktori presentasi", scene, ctx.catalog, ctx.now(), False)
    assert isinstance(found, Command) and [i.id for i in found.items] == ["discord"]


def test_asking_why_does_not_cancel_a_separate_order(ctx):
    text = "cek laptop dong kok panas, sekalian tutup discord"
    assert asked(text)
    plan = completed(Plan(steps=(Guess("cek_laptop", source="otak"),)), text, ctx.catalog)
    assert [s.action for s in plan.steps] == ["cek_laptop", "tutup_app"]


def test_asking_why_still_repeats_nothing(ctx, nothing_real):
    e = engine(ctx, Guess("tanya", confidence=UNSURE), {"maksud": "x", "langkah": [{"aksi": "buka_app", "target": "spotify"}], "jawab": "Karena tadi berat."})
    e.command("kenapa ya spotify suka nutup sendiri pas lagi dipakai buat nugas bareng")
    assert not nothing_real


def test_the_most_urgent_one_is_opened_without_asking(campus, nothing_real):  # noqa: F811
    campus.now = datetime.now
    campus.memory.add_task("Laporan akhir", "jarkom", datetime.now() + timedelta(days=1))
    campus.memory.add_task("Tubes", "nlp", datetime.now() + timedelta(days=4))
    reply = engine(campus, Guess("tanya", confidence=UNSURE), {"maksud": "x", "langkah": [{"aksi": "buka_proyek", "target": "yang paling mepet"}], "jawab": ""}).command("yang paling mepet itu lanjutin dong")
    assert "Folder: Jaringan Komputer" in reply["details"] and nothing_real, reply


@pytest.mark.parametrize("text", ["udah aman belum kalo aku matiin laptop", "aman ga nih kalo laptopnya kumatiin sekarang", "boleh kucabut gak laptopnya, udah aman?"])
def test_safe_to_shut_down_is_checked_not_guessed(ctx, text):
    assert [s.action for s in completed(Plan(say="Aman."), text, ctx.catalog).steps] == ["status_git"]


@pytest.mark.parametrize("text, guess, site, browser", [
    ("buka youtube di edge", Guess("buka_situs", "YouTube, Microsoft Edge", source="otak"), "youtube", "edge"),
    ("buka youtube pake edge dong", Guess("buka_app", "youtube"), "youtube", "edge"),
    ("buka detik.com lewat edge", Guess("buka_situs", "detik.com", source="otak"), "detik.com", "edge"),
    ("buka youtube di browser", Guess("buka_situs", "YouTube", source="otak"), "youtube", None),
    ("buka youtube di firefox", Guess("buka_situs", "YouTube", source="otak"), "youtube", ""),  # Firefox tidak terpasang
])
def test_the_browser_the_user_named_is_how_not_what(ctx, nothing_real, text, guess, site, browser):
    ctx.apps |= {"chrome": App("chrome", "Google Chrome", r"c:\chrome.exe"), "edge": App("edge", "Microsoft Edge", r"c:\edge.exe")}
    ctx.catalog.app = [Entry("chrome", "Google Chrome", ("chrome", "browser")), Entry("edge", "Microsoft Edge", ("edge",))]
    ctx.catalog.situs = [Entry("youtube", "YouTube")]
    ctx.settings.update(browser="Google Chrome")
    found = settle(guess, text, Scene(), ctx.catalog, ctx.now())
    assert found.action == "buka_situs" and [i.id for i in found.items] == [site] and (found.using.id if found.using else None) == browser
    told = launch.open_sites(ctx, found).message
    assert nothing_real[-1][0] == (r"c:\edge.exe" if browser == "edge" else r"c:\chrome.exe")
    assert ("Firefox tidak ada" in told) == (browser == "")


def test_a_search_uses_the_browser_the_user_named(ctx, nothing_real):
    ctx.apps |= {"chrome": App("chrome", "Google Chrome", r"c:\chrome.exe"), "edge": App("edge", "Microsoft Edge", r"c:\edge.exe")}
    ctx.catalog.app = [Entry("chrome", "Google Chrome", ("chrome", "browser")), Entry("edge", "Microsoft Edge", ("edge",))]
    found = settle(Guess("cari_web", "resep soto di edge", source="otak"), "cariin resep soto di edge", Scene(), ctx.catalog, ctx.now())
    assert (found.text, found.using.id) == ("resep soto", "edge")
