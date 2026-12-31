"""Kesalahan yang ditemukan peninjau. Sebagian besar gagal di versi sebelum perbaikannya; sisanya menjaga supaya kalimat wajar tidak ikut ditolak."""
import shutil
import threading
import time
from datetime import datetime, timedelta

import pytest

from levian import routines
from levian.actions import launch, work
from levian.contracts import Catalog, Command, Entry, Guess, Item, Question
from levian.social import called
from levian.privacy import red
from levian.privacy.redact import Mask
from levian.router.resolve import match, resolve
from tests.test_brain import machine  # noqa: F401
from tests.test_engine import SURE, UNSURE, engine
from tests.test_runtime import rt  # noqa: F401

SOON = timedelta(days=1)


# Menandai selesai

def test_a_half_matching_title_is_asked_not_finished(ctx):
    ctx.memory.add_task("Kuis AI", "", datetime.now() + SOON)
    levian = engine(ctx, Guess("tandai_selesai", "kuis statistik", confidence=SURE))
    reply = levian.command("kuis statistik sudah selesai")
    assert reply["status"] == "pilih" and [o["label"].split(",")[0] for o in reply["options"]] == ["Kuis AI"] and len(ctx.memory.tasks()) == 1
    assert levian.choose(reply["options"][0]["token"])["status"] == "selesai" and ctx.memory.tasks() == []


def test_finishing_a_task_takes_its_deadline_card_down(ctx):
    task = ctx.memory.add_task("Laporan", "", datetime.now() + SOON)
    ctx.memory.add_card(datetime.now(), "Laporan", source=f"tenggat-{task}-24")
    ctx.memory.add_card(datetime.now(), "Lain", source=f"tenggat-{task}9-24")
    ctx.memory.finish_task(task)
    assert [c["title"] for c in ctx.memory.due_cards(datetime.now())] == ["Lain"]


# Mengajari

@pytest.mark.parametrize("text", ["setiap jam 7 ingatkan aku buka discord", "nanti kalau jam 9 ingetin buka spotify", "kalau aku mau fokus, jangan buka discord, buka spotify", "kalau main buka discord kok lag ya"])
def test_reminders_bans_and_complaints_are_not_lessons(ctx, text):
    assert routines.read(text, ctx.catalog) is None


def test_closing_cannot_be_taught_as_opening(ctx):
    reply = engine(ctx, Guess("tanya", confidence=UNSURE)).command("kalau aku mau fokus, buka spotify terus tutup discord")
    assert reply["status"] == "ditolak" and "menutup" in reply["message"]


def test_file_name_is_not_taught_as_a_website(ctx):
    assert routines.read("kalau nugas, buka catatan.md", ctx.catalog).steps == ()
    assert routines.read("kalau nugas, buka notion.so", ctx.catalog).steps[0].id == "notion.so"


@pytest.mark.parametrize("text", ["aku mau hapus semua file di downloads", "aku mau kirim email ke dosen", "aku mau buka photoshop"])
def test_failed_commands_are_not_offered_as_lessons(ctx, text):
    levian = engine(ctx, Guess("tanya", confidence=UNSURE), local={"aksi": "tidak_bisa", "target": "", "waktu": ""})
    assert "Aku belum tahu" not in levian.command(text)["message"]
    assert "Aku belum tahu" not in engine(ctx, Guess("tanya", confidence=UNSURE)).command(text)["message"]


def test_next_command_after_an_offer_is_still_a_command(ctx, nothing_real, monkeypatch):
    monkeypatch.setattr(launch, "alive", lambda apps: {a.id: "jendela" for a in apps})
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    levian.command("aku mau santai")
    asked = levian.command("buka spotify")
    assert [o["label"] for o in asked["options"]] == ["Buka sekali ini saja"]
    assert levian.choose(asked["options"][0]["token"])["status"] == "selesai"
    assert len(nothing_real) == 1 and ctx.memory.routines() == []
    levian.command("aku mau santai")
    assert "aku buka" not in levian.command("tutup discord")["message"]


def test_nonton_is_not_notion():
    assert match("aku mau nonton", [("app", Entry("notion", "Notion"))]) == []


# Percakapan

def test_the_answer_to_kapan_completes_the_reminder(ctx):
    levian = engine(ctx, Guess("ingatkan", "minum obat", confidence=SURE))
    assert "Kapan?" in levian.command("ingetin minum obat")["message"]
    class Second(type(levian.router)):
        def predict(self, text, catalog, now):
            return Guess("ingatkan", "minum obat", confidence=SURE) if "ingetin" in text else Guess("tanya", confidence=UNSURE)
    levian.router = Second(None)
    reply = levian.command("besok jam 8")
    assert reply["status"] == "selesai" and "minum obat" in reply["message"] and "08.00" in reply["message"]


def test_missing_time_is_asked_even_without_a_brain(ctx):
    levian = engine(ctx, Guess("tanya", confidence=0.26))
    assert "Kapan?" in levian.command("ingetin minum obat")["message"]
    assert "minum obat" in levian.command("besok jam 8")["message"] and len(ctx.memory.due_cards(datetime.now() + timedelta(days=2))) == 1


def test_a_question_is_never_labelled_done(ctx, tmp_path, monkeypatch):
    file = type("F", (), {"path": tmp_path / "home/Downloads/nlp.md"})()
    monkeypatch.setattr(work.study, "sort_downloads", lambda *a: [(file, "NLP")])
    reply = engine(ctx, Guess("rapikan_downloads", confidence=SURE)).command("rapikan downloads")
    assert reply["message"].endswith("?") and reply["status"] == "pilih" and reply["options"]


def test_a_click_while_busy_does_not_burn_the_choice(ctx, monkeypatch):
    monkeypatch.setattr(launch, "_closable", lambda c, a: [work.win.Window(7, "x", 99)])
    levian = engine(ctx, Guess("tutup_app", "chrome", confidence=SURE))
    token = levian.command("tutup chrome")["confirm"]["token"]
    with levian._working:
        assert "belum selesai" in levian.choose(token)["message"]
    assert "kedaluwarsa" not in levian.choose(token)["message"]


@pytest.mark.parametrize("text", ["kamu bisa apa aja?", "bisa ngapain aja", "help", "levian, bantuan", "cara pakainya gimana"])
def test_help_is_answered(ctx, text):
    assert called(text)[1] == "bantuan" and len(engine(ctx, Guess("tanya")).command(text)["details"]) >= 5


def test_reminder_can_be_closed_by_typing(ctx):
    ctx.memory.add_card(datetime.now(), "minum")
    engine(ctx, Guess("tutup_app", "", confidence=SURE)).command("tutup pengingatnya")
    assert ctx.memory.due_cards(datetime.now()) == []


def test_partial_opening_is_not_reported_as_done(ctx, monkeypatch):
    monkeypatch.setattr(launch, "alive", lambda apps: {"spotify": "jendela"})
    assert engine(ctx, Guess("buka_app", "spotify, discord", confidence=SURE)).command("buka spotify sama discord")["status"] == "gagal"


def test_why_the_outside_ai_was_not_used_is_told(ctx):
    ctx.settings.update(brain_mode="otomatis")
    levian = engine(ctx, Guess("tanya", confidence=UNSURE))
    levian.gateway.plan = lambda *a: (_ for _ in ()).throw(work_unavailable())
    assert "Jatahnya" in " ".join(levian.command("anu itu lho")["details"])


def work_unavailable():
    from levian.privacy.gateway import Unavailable
    return Unavailable("Gemini: Jatahnya sedang habis, coba lagi nanti.")


# Downloads

def test_a_file_in_use_leaves_no_copy_behind(tmp_path, monkeypatch):
    source, target = tmp_path / "a.pdf", tmp_path / "b.pdf"
    source.write_text("isi")
    def half(a, b):
        shutil.copy2(a, b)
        raise PermissionError
    monkeypatch.setattr(work.shutil, "move", half)
    with pytest.raises(OSError):
        work._shift(source, target)
    assert source.exists() and not target.exists()


def test_one_open_file_does_not_stop_the_undo(ctx, tmp_path, monkeypatch):
    downloads = tmp_path / "home/Downloads"
    for n in ("a.md", "b.md"):
        (downloads / n).write_text(n)
    done = work.sort_downloads(ctx, work.MoveCommand("rapikan_downloads", "klik", tuple((downloads / n, "NLP") for n in ("a.md", "b.md"))))
    real = shutil.move
    monkeypatch.setattr(work.shutil, "move", lambda a, b: (_ for _ in ()).throw(PermissionError()) if a.name == "a.md" else real(a, b))
    back = work.sort_downloads(ctx, done.options[0][1])
    assert (downloads / "b.md").exists() and "1 file masih terbuka" in back.message and back.options


# Otak lokal

def test_background_rest_does_not_unload_a_model_that_is_loading(machine):  # noqa: F811
    brain, _, _ = machine
    brain.warm()
    brain._used = -1e9
    hold, done = threading.Event(), threading.Event()
    def loading():
        with brain._lock:
            hold.set()
            done.wait(5)
    thread = threading.Thread(target=loading)
    thread.start()
    hold.wait(5)
    started = time.monotonic()
    brain.rest()
    assert time.monotonic() - started < 1 and brain.state == "siap"
    done.set()
    thread.join()


def test_quitting_does_not_wait_for_the_model(machine, monkeypatch):  # noqa: F811
    from levian.brain import local
    brain, started, _ = machine
    monkeypatch.setattr(local.egress, "loopback", lambda *a: (503, None))
    monkeypatch.setattr(local.subprocess.Popen, "kill", lambda self: setattr(self, "dead", 1), raising=False)
    thread = threading.Thread(target=brain.warm)
    thread.start()
    time.sleep(0.3)
    begin = time.monotonic()
    brain.stop()
    thread.join(5)
    assert time.monotonic() - begin < 2 and not thread.is_alive() and len(started) == 1


# Kartu

def test_card_is_drawn_again_when_the_game_ends(rt):  # noqa: F811
    shown = []
    rt.on_card = shown.append
    rt.memory.add_card(datetime.now(), "penting", urgent=True)
    rt._game = True
    rt._show_due()
    rt._game = False
    rt._show_due()
    assert shown == [True, True]


def test_deadline_card_keeps_the_time_readable(rt):  # noqa: F811
    rt.memory.add_task("laporan praktikum jaringan komputer modul lima", "", datetime.now() + timedelta(hours=20))
    rt._watch_deadlines()
    card = rt.current_card()
    assert "enggat" not in card["title"] and card["body"].startswith("Tenggat ")


# Privasi

@pytest.mark.parametrize("number", ["0812 - 3456 - 7890", "0812/3456/7890", "0812 – 3456 – 7890", "0812, 3456, 7890", "21/478123/TK/52891", "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw", "sk_live_4eC39HqLyjWDarjt"])
def test_numbers_in_unusual_shapes_are_red(number):
    assert red.find(f"catat {number}") and not any(part in red.scrub(f"catat {number}") for part in ("3456", "478123", "AAHd", "4eC39"))


@pytest.mark.parametrize("text", ["ingetin 08.30, 12.15, 15.45", "kelas 08/12/2026 19.00", "jam 08.00-09.40 kuliah", "SK_Rektor_2024 dimana", "pindah ke 2 januari 2027 jam 8"])
def test_schedules_are_not_red(text):
    assert red.find(text) == []


def test_overlapping_secrets_leave_nothing_behind():
    assert red.scrub("password wifi 12345678 rumahbiru77") == "[disembunyikan]"
    assert red.scrub("x 0812-3456-7890@contoh.com y") == "x [disembunyikan] y"


@pytest.mark.parametrize("word", ["2024_skripsi_DewiLestari", "3siti_aminah", "99budi"])
def test_names_behind_a_number_are_masked(ctx, word):
    assert word not in Mask(ctx.catalog).hide(f"buka {word}")
    assert Mask(ctx.catalog).hide("ingetin 30 menit lagi, jam 7.30") .count("ANGKA") == 0


def test_a_taught_website_does_not_make_its_words_public(ctx):
    ctx.catalog.situs.append(Entry("budisantoso.dev", "budisantoso.dev"))
    assert "budisantoso" not in Mask(ctx.catalog).hide("bilang budisantoso")


def test_mistyped_privacy_mode_stays_private(rt):  # noqa: F811
    rt.settings.values["brain_mode"] = "Privat"
    assert rt.ctx.private()


def test_handover_is_listed_in_what_was_sent(rt):  # noqa: F811
    rt.settings.update(brain_mode="otomatis")
    rt.ctx.sent("rapikan modul login")
    assert [(e["purpose"], e["body"]) for e in rt.gateway.outbox()] == [("serahkan ke Claude Code", "rapikan modul login")]


def test_laptop_question_label_does_not_echo_the_sentence(ctx):
    assert engine(ctx, Guess("tanya"))._label(Command("cek_laptop", text="pesenin gofood dong")) == "Periksa laptop"
    assert engine(ctx, Guess("tanya"))._label(Command("buka_app", (Item("app", "spotify", "Spotify"),))) == "Buka app: Spotify"





# Kalimat yang lebih liar

CAT = Catalog(
    app=[Entry("chrome", "Google Chrome", ("chrome", "browser")), Entry("ppt", "Microsoft PowerPoint", ("ppt",)), Entry("discord", "Discord")],
    game=[Entry("1", "Minecraft")], situs=[Entry("gemini", "Gemini"), Entry("lms", "LMS")],
    matkul=[Entry("imk", "Interaksi Manusia dan Komputer", ("imk",)), Entry("sisop", "Sistem Operasi", ("sisop",))], proyek=[Entry("kasir", "kasirku")])
NOW = datetime(2026, 12, 31, 19, 0)


@pytest.mark.parametrize("text, guess, action, item", [
    ("bukain gemini di browser", Guess("buka_app", "gemini"), "buka_situs", "gemini"),
    ("ngoding kasirku lagi", Guess("jalankan_mode", "ngoding"), "buka_proyek", "kasir"),
    ("buka tubes sisop", Guess("buka_app", "tubes sisop"), "buka_proyek", "sisop"),
    ("lanjut tugas interaksi manusia dan komputer", Guess("buka_proyek", "Interaksi Manusia dan Komputer"), "buka_proyek", "imk"),
    ("maincraf kuy", Guess("main_game", "Minecraft", source="otak"), "main_game", "1"),
    ("buka tubes imk", Guess("buka_app", "Discord", source="otak"), "buka_proyek", "imk"),
    ("discord, eh ga usah, ppt aja", Guess("buka_app", "discord"), "buka_app", "ppt"),
])
def test_the_named_thing_decides_what_is_opened(text, guess, action, item):
    found = resolve(guess, text, CAT, NOW)
    assert (found.action, [i.id for i in found.items]) == (action, [item])


@pytest.mark.parametrize("text, guess, offered", [
    ("pengen nambang diamond", Guess("main_game", "Minecraft", source="otak"), ["main_game"]),  # masuk akal, tetapi namanya tidak disebut
    ("nyalain diskrod", Guess("buka_app", "dskord", source="otak"), ["buka_app"]),
    ("DISCORD DISCORD", Guess("tutup_app", "Discord", source="otak"), ["buka_app", "tutup_app"]),
    ("gemini dong", Guess("tanya", source="otak"), ["buka_situs"]),
    ("udahan ah discordnya", Guess("tanya", source="otak"), ["tutup_app", "buka_app"]),
    ("jgn gemini dong", Guess("tanya", source="otak"), []),
])
def test_what_was_not_said_waits_for_one_click(text, guess, offered):
    found = resolve(guess, text, CAT, NOW)
    assert isinstance(found, Question) and [o.action for o in found.options] == offered


def test_a_finished_task_is_not_recorded_as_a_new_one():
    assert resolve(Guess("tambah_tugas", "laporan imk", "tadi pagi"), "laporan imk udh w upload td pagi", CAT, NOW).action == "tandai_selesai"
    assert resolve(Guess("tandai_selesai", "tugas erd"), "tugas erd udah aku kumpulin", CAT, NOW).action == "tandai_selesai"
    assert resolve(Guess("tambah_tugas", "laporan imk", "besok"), "laporan imk udah mau dikumpul besok jam 8", CAT, NOW).action == "tambah_tugas"


def test_a_document_is_not_the_program_that_opens_it():
    assert resolve(Guess("buka_app", "ppt"), "bukain ppt kelompok 4", CAT, NOW).action == "buka_file"
    assert resolve(Guess("buka_app", "ppt"), "bukain ppt dong", CAT, NOW).action == "buka_app"


@pytest.mark.parametrize("text, action", [("jgn buka discord", "buka_app"), ("gausah buka discord", "buka_app"), ("submitin tugas imk", "tandai_selesai")])
def test_bans_and_handing_in_run_nothing(text, action):
    assert isinstance(resolve(Guess(action, "discord" if "discord" in text else "tugas imk"), text, CAT, NOW), Question)


def test_names_on_this_laptop_are_only_for_the_local_model(ctx, monkeypatch, tmp_path):
    """Nama folder kuliah dan proyek ikut ke otak lokal, tidak pernah ke AI luar."""
    from levian.brain import prompt
    from levian.privacy import egress
    from levian.privacy.gateway import Gateway
    assert "toko" in prompt.names(ctx.catalog) and "NLP" in prompt.names(ctx.catalog)
    sent = []
    monkeypatch.setattr(egress, "post_ai", lambda body, key, to: sent.append(body.decode()) or {"content": [{"type": "text", "text": '{"maksud":"uji","langkah":[],"jawab":"halo"}'}], "usage": {"input_tokens": 1, "output_tokens": 1}, "stop_reason": "end_turn"})
    Gateway(tmp_path / "g.db", private=lambda: False, limit_usd=lambda: 3.0, key=lambda _: "x").plan("lanjut yang kemarin", ctx.catalog)
    assert sent and "toko" not in sent[0] and "Yang ada di laptop ini" not in sent[0]
