"""Pemeriksa rencana otak tajam: yang janggal ditangkap, yang wajar dibiarkan."""

from datetime import datetime

import pytest

from levian import doubts
from levian.actions import work
from levian.contracts import LESSON, Guess, Plan
from tests.test_looking import NOW
from tests.test_remembering import _facts, sharp  # noqa: F401

KEBUT = doubts.Taught("mode kebut", "Discord, Spotify")


def _notes(text, *planned, last=KEBUT, say="", facts=None):
    return " ".join(doubts.notes(Plan(steps=planned, say=say), text, facts or {}, last, known=[last] if last else []))


@pytest.mark.parametrize("said", [
    "ttp discord, yg lain biarin", "nutup discord dong, sisanya tetep", "pateni discord, liyane tetep", "tutupen discord yg lain tetep",
    "nutup discord ya, sekalian inget 'si ijo' = whatsapp", "discord e pateni, sekalian inget 'si ijo' = whatsapp", "tutup discord aja, sisanya ttp"])
def test_a_close_that_was_asked_for_is_never_dropped(ctx, said):
    plan = Plan(steps=(Guess("tutup_app", "Discord"), Guess("ingat", "'si ijo' = WhatsApp")) if "inget" in said else (Guess("tutup_app", "Discord"),))
    assert any(s.action == "tutup_app" for s in doubts.settled(plan, said, [], ctx.catalog).steps)


@pytest.mark.parametrize("said", ["spotify ne ganti steam wae, sisanya ttp kyk biasa", "chrome vscode tetep, spotify-nya ga usah ikut"])
def test_a_revision_alone_never_closes(ctx, said):
    plan = Plan(steps=(Guess(LESSON, "mode kebut", using="Discord, Steam"), Guess("tutup_app", "Spotify")))
    assert [s.action for s in doubts.settled(plan, said, [KEBUT], ctx.catalog).steps] == [LESSON]


@pytest.mark.parametrize("said, step", [
    ("tolong ubah deadline tugas jarkom jadi jumat", Guess("tambah_tugas", "tugas jarkom")), ("eh ralat, kuis nlp hari rabu", Guess("tambah_tugas", "kuis nlp")),
    ("revisi proposal dikumpul besok jam 9, catat", Guess("tambah_tugas", "revisi proposal")), ("kemarin aku revisi laporan sampe malem", Guess("tanya", ""))])
def test_correcting_a_task_is_not_editing_a_command(said, step):
    assert "mode kebut" not in _notes(said, step)


@pytest.mark.parametrize("said", ["revisi sandi td itu. discord ga usah ditutup", "spotify ga usah ikut lagi ya", "mode kebutnya ralat, tanpa spotify"])
def test_revising_the_command_is_recognised(said):
    assert "mode kebut" in _notes(said, Guess("tanya", ""))


@pytest.mark.parametrize("said", ["tadi si andi itu bilang apa maksudnya", "si ijo itu apa sih?", "si budi itu baik orangnya", "kok si ijo tu gak kebuka?"])
def test_talking_about_someone_is_not_teaching_a_nickname(said):
    assert "belum tersimpan" not in _notes(said, last=None)


@pytest.mark.parametrize("said, told", [
    ("mumet bgt abis kuis, dolanan sek sedilit ah", True), ("pusing bgt, mlm ini doang mo ngegame smpe subuh", True), ("tadi seru banget main sama anak kos", True),
    ("aku pengen main sekarang dong", False), ("aku mau ngoding sekarang ya lev", False), ("ayo mabar sama anak anak malam ini", False), ("mumet nih, siapin mode main dong lev", False)])
def test_who_is_telling_a_story(said, told):
    assert doubts.only_a_story(Plan(steps=(Guess("jalankan_mode", "main"),)), said) is told


def test_another_preference_never_replaces_the_first(sharp, ctx):  # noqa: F811
    ctx.memory.add_fact("Preferensi: jawab maksimal 2 kalimat", NOW)
    sharp(([("ingat", "Preferensi: jangan pakai emoji")], "")).command("eh inget ya, jangan pakai emoji")
    assert _facts(ctx) == ["Preferensi: jawab maksimal 2 kalimat", "Preferensi: jangan pakai emoji"]


def test_a_new_report_never_overwrites_another_task(sharp, ctx):  # noqa: F811
    ctx.memory.add_task("Tugas Jarkom", "jarkom", datetime(2027, 1, 2, 23, 59))
    e = sharp(([("tambah_tugas", "Laporan Jarkom", {"waktu": "2027-01-09"})], ""))
    e.command("eh ada laporan jarkom baru, dikumpul minggu depan")
    assert sorted((t["title"], t["due"][:10]) for t in ctx.memory.tasks()) == [("Laporan Jarkom", "2027-01-09"), ("Tugas Jarkom", "2027-01-02")]


def test_asking_about_a_command_saves_nothing(sharp, ctx):  # noqa: F811
    e = sharp(([], "Yang kuingat: kebut membuka Discord."), ([("ingat", "'kebut' = Discord")], ""))
    e.command("kalau aku bilang kebut, biasanya kamu ngapain?")
    assert len(e.brain.heard) == 1 and not _facts(ctx)


@pytest.mark.parametrize("fact, name, meant", [
    ("'manpro' itu mata kuliah Manajemen Proyek, dosennya Pak Budi", "manpro", "manpro"), ("'skripsi' itu yang bikin aku stres", "skripsi", "skripsi"), ("'si otak' = Claude", "si otak", "Claude")])
def test_a_description_is_not_another_name(sharp, ctx, fact, name, meant):  # noqa: F811
    ctx.memory.add_fact(fact, NOW)
    assert sharp()._nicknamed(Guess("buka_file", name)).target == meant


@pytest.mark.parametrize("name", ["cv.pdf", "laporan.pdf", "materi AI", "ppt UI", "file cv", "bab 5"])
def test_a_named_file_is_never_swapped_for_the_topic(ctx, document_at, name):
    document_at("materi transformer attention.pdf", "x")
    assert not work.likely(ctx, name, "lanjut bahas transformer attention")


@pytest.mark.parametrize("name", ["ppt", "ppt ne", "slidenya", "filenya", "materinya"])
def test_only_the_kind_was_named(ctx, document_at, name):
    path = document_at("presentasi manpro.pptx", "x")
    document_at("slide neural network.pptx", "x")
    assert work.likely(ctx, name, "presentasi manpro kelompok 4") == str(path)


def test_the_engine_in_use_is_never_left_half_replaced(tmp_path, monkeypatch):
    from scripts import siapkan
    engine = tmp_path / "engine"
    engine.mkdir()
    (engine / "llama-server.exe").write_text("lama")
    monkeypatch.setattr(siapkan, "_VULKAN", {})
    with (engine / "llama-server.exe").open("rb"), pytest.raises(SystemExit):
        siapkan._engine(engine, {}, None)
    assert (engine / "llama-server.exe").read_text() == "lama"
    siapkan._engine(engine, {}, None)
    assert (engine / "versi.txt").is_file() and not (tmp_path / "engine.lama").exists()


def test_a_command_is_found_by_the_word_the_user_used():
    known = [KEBUT, doubts.Taught("gas", "Discord")]
    assert doubts.last_taught(["halo", "mode kebut cuy", "gas"], known) == KEBUT
    assert doubts.last_taught(["halo", "gasoline mahal"], known) is None


SANDI = "'bapak kos' = tutup Steam, Discord; buka Spotify"


def test_a_command_taught_on_another_day_can_be_revised(sharp, ctx, nothing_real):  # noqa: F811
    ctx.memory.add_fact(SANDI, NOW)
    e = sharp(([(LESSON, "bapak kos", {"dengan": "tutup Steam; buka Spotify"})], ""))
    e.command("revisi sandi td itu. discord ga usah ditutup, kelompokku rapat di situ soale. liyane tetep")
    assert len(e.brain.heard) == 1 and _facts(ctx) == ["'bapak kos' = tutup Steam; buka Spotify"]


def test_a_command_that_closes_still_closes(sharp, ctx, monkeypatch):  # noqa: F811
    from levian.actions import launch
    ctx.memory.add_fact(SANDI, NOW)
    app = ctx.apps["discord"]
    monkeypatch.setattr(launch, "running", lambda c: ([app], []))
    e = sharp(([("tutup_app", "Discord"), ("buka_app", "Spotify")], ""))
    reply = e.command("BAPAK KOS. BAPAK KOS. cepet")
    assert len(e.brain.heard) == 1 and any(s["label"] == "Tutup app: Discord" for s in reply["steps"]), reply


def test_only_changing_the_way_it_answers_opens_nothing(sharp, ctx, nothing_real):  # noqa: F811
    rule = ("ingat", "Basdat dijelaskan panjang dengan contoh, selain itu 2-3 kalimat")
    e = sharp(([rule, ("buka_app", "Discord, Spotify")], "Siap."))
    e.command("khusus basdat jelasin agak panjang + contoh ya, sisanya ttp kyk biasa")
    assert _facts(ctx) and not nothing_real


def test_the_part_that_asked_for_opening_is_quoted():
    assert "'sing mau tak batalke bukaen sisan'" in _notes("lha jebul kuise subnetting jg metu. sing mau tak batalke bukaen sisan. nek /27 host e piro?", say="Ada 30.")


@pytest.mark.parametrize("say", ["Aku nggak tahu persentasenya karena nggak punya akses ke silabus kamu.", "Aku nggak nemu info itu di catatan."])
def test_giving_up_on_a_file_just_read_is_sent_back(say):
    assert "baca_file" in " ".join(doubts.notes(Plan(say=say), "brarti tugas+kuis brp persen", {}, None, "catatan nlp.md"))
    assert not doubts.notes(Plan(say=say), "brarti tugas+kuis brp persen", {}, None)


def test_a_change_points_at_the_old_memories(sharp, ctx):  # noqa: F811
    for fact in ("Bagian Raka di presentasi manpro adalah slide risiko.", "Dimas yang mengatur jadwal presentasi manpro.", "Adik Raka bernama Dita"):
        ctx.memory.add_fact(fact, NOW)
    new = "Presentasi manpro: jadwal bagian Raka, slide risiko bagian Sekar"
    e = sharp(([("ingat", new)], ""), ([("ingat", new, {"dengan": "#1, #2"})], ""))
    e.command("plot twist. dimas ngilang cok, jadwal skrg jd bagianku. risiko tak oper ke Sekar")
    assert _facts(ctx) == ["Adik Raka bernama Dita", new]


def test_a_new_story_about_the_same_course_is_just_added(sharp, ctx):  # noqa: F811
    ctx.memory.add_fact("Dosen basdat Pak Budi suka memberi kuis dadakan", NOW)
    e = sharp(([("ingat", "Ruang kelas basdat Pak Budi di gedung E")], ""))
    e.command("eh kelas basdat pak budi tu di gedung E ya, inget")
    assert len(e.brain.heard) == 1 and len(_facts(ctx)) == 2


def test_no_longer_closing_it_does_not_mean_opening_it():
    last = doubts.Taught("bapak kos", "tutup Steam, Discord; buka Word")
    said = "revisi sandi td itu. discord ga usah ditutup, liyane tetep"
    assert "bagian buka" in _notes(said, Guess(LESSON, "bapak kos", using="tutup Steam; buka Word, Discord"), last=last)
    assert not _notes(said, Guess(LESSON, "bapak kos", using="tutup Steam; buka Word"), last=last)
