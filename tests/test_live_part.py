"""Hanya bagian pesan yang benar-benar menyuruh yang dikerjakan: cerita, bantahan, dan alasan bukan perintah."""

import pytest

from levian import routines
from levian.contracts import Guess, Item, Plan
from levian.engine import _promises
from levian.router.steps import Scene, asked, barred, completed, settle, surviving
from tests.test_engine import UNSURE, engine
from tests.test_place import campus  # noqa: F401
from tests.test_request import Empty


def folder(target, where=""):
    return Plan(steps=(Guess("buka_folder", target, where=where, source="otak"),))


@pytest.mark.parametrize("text", [
    "Buka folder jarkom, saya mau ambil file subnetting.pdf sekarang",
    "bukain folder jarkom dong soalnya mau liat routing.pdf",
    "Saya minta buka folder jarkom, bukan buka file-nya. Coba buka folder jarkom sekarang",
    "bukan buka pdf nya, buka folder jarkom",
    "tadi aku suruh buka catatan nlp.md, sekarang buka folder jarkom aja",
])
def test_a_file_in_a_story_or_reason_never_replaces_the_folder(ctx, text):
    plan = completed(folder("jarkom"), text, ctx.catalog)
    assert [(s.action, s.target) for s in plan.steps] == [("buka_folder", "jarkom")]


@pytest.mark.parametrize("text,file", [
    ("buka folder jarkom terus buka file routing.pdf", "routing.pdf"), ("tolong bukakan nielsen.pdf di folder jarkom, mau kubaca", "nielsen.pdf"),
    ("buka slide yang routing.pptx", "routing.pptx"), ("yang subnetting.pdf", "subnetting.pdf"),
])
def test_a_file_that_is_asked_for_is_still_opened(ctx, text, file):
    assert ("buka_file", file) in [(s.action, s.target) for s in completed(Plan(), text, ctx.catalog).steps]


def test_the_folder_stays_when_the_file_is_a_second_request(ctx):
    plan = completed(folder("jarkom"), "buka folder jarkom terus buka file routing.pdf", ctx.catalog)
    assert [s.action for s in plan.steps] == ["buka_folder", "buka_file"]


@pytest.mark.parametrize("text", [
    "kok malah nanya bukannya ditutup, ya udah tutupin chrome discord steam buruan gue mau tidur",
    "gak ketutup juga ya sudah tutup chrome discord steam", "ribet amat yaudah close chrome discord steam aja",
])
def test_an_order_after_a_complaint_is_an_order(ctx, text):
    assert asked(text)
    plan = completed(Plan(), text, ctx.catalog)
    assert [s.action for s in plan.steps] == ["tutup_app"] and all(n in plan.steps[0].target for n in ("Chrome", "Discord", "Steam"))


@pytest.mark.parametrize("text", ["makasih ya udah tutupin chrome", "tadi ya udah kututup chromenya", "chrome udah tutup ya"])
def test_thanks_and_reports_are_still_no_order(text):
    assert not asked(text)


@pytest.mark.parametrize("say", [
    "Oke, semua aplikasi ditutup. Selamat tidur!", "Siap, Chrome dibuka.", "Chrome dan Discord ditutup ya.", "Oke dicatat!", "Baik, foldernya dibukakan.", "Pengingatnya dipasang jam 9.",
])
def test_a_passive_claim_without_any_step_is_a_promise(say):
    assert _promises(say)


@pytest.mark.parametrize("say", [
    "File docx dibuka pakai Word.", "Kalau Chrome ditutup, tabnya hilang.", "Tab yang sudah ditutup bisa dikembalikan dengan Ctrl+Shift+T.",
    "Mau semuanya ditutup?", "Port 22 dipakai untuk SSH, dan biasanya ditutup oleh firewall kampus supaya tidak disalahgunakan.",
])
def test_an_explanation_is_no_promise(say):
    assert not _promises(say)


def test_nothing_is_claimed_when_the_brain_keeps_saying_it_is_done(ctx):
    e = engine(ctx, Guess("tanya", confidence=UNSURE))
    e.brain = Empty("Oke, semua aplikasi ditutup. Selamat tidur!")
    said = e.command("kok malah nanya sih, beresin aja semuanya dong")["message"]
    assert "ditutup" not in said


def test_a_course_the_user_names_beats_the_place_the_brain_remembers(campus):  # noqa: F811
    found = settle(Guess("buka_folder", "topologi", where="Pemrosesan Bahasa Alami", source="otak"), "buka folder topologi di folder jarkom", Scene(), campus.catalog, campus.now())
    assert "jaringan" in found.where.lower() or "jarkom" in found.where.lower()


@pytest.mark.parametrize("text,where", [("buka folder topologi yang tadi", "Jaringan Komputer"), ("buka materi nlp sama topologi jarkom", "nlp")])
def test_a_place_from_the_talk_stays_when_the_user_names_no_other(campus, text, where):  # noqa: F811
    found = settle(Guess("buka_folder", "topologi", where=where, source="otak"), text, Scene(), campus.catalog, campus.now(), alone=False)
    assert found.where == where


@pytest.mark.parametrize("text", ["tapi tolong tutup kembali subfolder yang kosong supaya rapi, ya", "tutup lagi foldernya dong", "tutupin folder yang kebuka"])
def test_closing_a_folder_is_never_answered_with_a_story(ctx, text):
    ctx.catalog.app.append(type(ctx.catalog.app[0])("explorer", "File Explorer"))
    plan = completed(Plan(say="Aku tidak bisa melihat isi folder di Obsidian."), text, ctx.catalog)
    assert [s.action for s in plan.steps] == ["tutup_app"] and plan.say == ""
    found = settle(plan.steps[0], text, Scene((Item("app", "explorer", "File Explorer"), Item("app", "chrome", "Google Chrome"))), ctx.catalog, ctx.now())
    assert [i.id for i in found.items] == ["explorer"]


@pytest.mark.parametrize("text", ["kalau kamu bisa, kalau tidak, buka saja catatan nlp.md", "buka notepad, kalau tidak bisa buka saja word"])
def test_if_and_only_words_are_not_app_names(ctx, text):
    ctx.catalog.app.append(type(ctx.catalog.app[0])("calc", "Kalkulator", ("calculator", "calc")))
    assert not any("Kalkulator" in s.target for s in completed(Plan(), text, ctx.catalog).steps)


@pytest.mark.parametrize("word", ["kalau", "kalo", "karena", "kalian", "kapan", "dan", "jika", "mas", "pintu"])
def test_everyday_words_never_sound_like_an_app(ctx, word):
    ctx.catalog.app += [type(ctx.catalog.app[0])("calc", "Kalkulator", ("kalku", "calc")), type(ctx.catalog.app[0])("karen", "Karen"), type(ctx.catalog.app[0])("maps", "Maps"), type(ctx.catalog.app[0])("paint", "Paint")]
    plan = completed(Plan(), f"buka notepad {word} tuliskan liriknya", ctx.catalog)
    assert not any(n in s.target for s in plan.steps for n in ("Kalkulator", "Karen", "Maps", "Paint"))


@pytest.mark.parametrize("text", [
    "Kalau tidak bisa dikecilkan, coba buka saja folder jarkom", "kalo gagal buka chrome aja", "kalau ga jadi mabar buka spotify aja", "kalau gitu buka discord", "kalau begitu bukain nlp dong",
])
def test_a_fallback_is_a_request_not_a_lesson(ctx, text):
    assert routines.read(text, ctx.catalog) is None


@pytest.mark.parametrize("text", ["kalau aku mau nonton buka chrome", "kalau lagi ga ada kelas buka steam", "tiap nugas buka spotify"])
def test_an_activity_is_still_a_lesson(ctx, text):
    assert routines.read(text, ctx.catalog) is not None


@pytest.mark.parametrize("text,left", [
    ("buka chrome aja deh mabar batalin dulu", "buka chrome aja deh"), ("buka discord aja deh gajadi", ""), ("tutup spotify aja chrome jangan", "tutup spotify aja"), ("buka steam batalin", ""),
])
def test_cancelling_one_thing_keeps_the_order_before_it(text, left):
    assert surviving(text) == left


@pytest.mark.parametrize("text", ["Jika kucing bisa menggonggong, apakah dia harus buka file skripsi saya atau tutup pintunya saja?", "file itu buka file apa sih"])
def test_a_riddle_adds_no_file(ctx, text):
    assert completed(Plan(say="Hehe."), text, ctx.catalog).steps == ()


@pytest.mark.parametrize("text,names", [
    ("mabar batalin dulu gue mau dengerin spotify", set()), ("gausah buka discord soalnya aku mau pakai chrome", {"discord"}), ("jangan buka chrome sama discord ya", {"chrome", "discord"}),
])
def test_what_is_wanted_instead_is_not_forbidden(ctx, text, names):
    assert {i for _, i in barred(text, ctx.catalog)} == names


@pytest.mark.parametrize("text,inside", [
    ("Terima kasih. Sekarang, tolong buatkan catatan baru di aplikasi Notepad dengan judul 'Struktur Laporan' berisi poin bab pendahuluan, landasan teori, dan pembahasan.", ("Struktur Laporan", "pendahuluan", "landasan teori", "pembahasan")),
    ("tolong buatkan catatan baru di Obsidian dengan judul 'Inspirasi Malam Tahun Baru'", ("Inspirasi Malam Tahun Baru",)),
    ("bikinin catatan dong isinya beli kabel lan besok", ("beli kabel lan",)),
])
def test_a_note_that_is_asked_for_is_saved_not_only_shown(ctx, text, inside):
    plan = completed(Plan(say="Siap, ini catatannya: bla bla."), text, ctx.catalog)
    assert [s.action for s in plan.steps] == ["catat"] and plan.say == ""
    found = settle(plan.steps[0], text, Scene(), ctx.catalog, ctx.now())
    assert all(part in found.text for part in inside) and "Terima kasih" not in found.text, found


@pytest.mark.parametrize("text", ["buka catatan nlp.md", "buatkan catatan dong", "cara bikin catatan yang bagus gimana", "tadi aku bikin catatan soal nlp", "buatin pantun dong"])
def test_talk_about_notes_saves_nothing(ctx, text):
    assert not any(s.action == "catat" for s in completed(Plan(say="Hai."), text, ctx.catalog).steps)
