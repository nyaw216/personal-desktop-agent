"""Syarat lulus privasi. Tiap test menyebut kebocoran yang ditangkapnya."""
import ast
import json
import re
from pathlib import Path

import httpx
import pytest

from levian.contracts import Catalog, Entry
from levian.privacy import egress, gateway, providers, red
from levian.privacy.gateway import Blocked, Gateway, Label, Piece

ROOT = Path(__file__).resolve().parents[1]
CATALOG = Catalog(
    app=[Entry("discord", "Discord"), Entry("chrome", "Chrome")],
    game=[Entry("2246340", "Monster Hunter Wilds", ("wilds",))],
    matkul=[Entry("m1", "Kecerdasan Artifisial", ("ka",)), Entry("m2", "Pemrosesan Bahasa Alami", ("nlp",))],
    proyek=[Entry("p1", "toko_kopi_bersama")],
)

# 50 kalimat berisi data palsu. Kolom kedua: potongan yang tidak boleh muncul di kiriman.
LEAKS = [
    ("nim ku 2210511099 tolong dicatat", "2210511099"), ("NIM: 1301-2134-56", "1301-2134-56"), ("nim 22.11.4567.89 itu punyaku", "4567"),
    ("hubungi 081234567890 dong", "081234567890"), ("wa ke +62 812-3456-7890", "3456"), ("telpon 0812 3456 7890 nanti", "3456"),
    ("nomorku 62812 3456 789", "3456"), ("ingetin telpon ०८१२३४५६७८९०", "८१२"), ("hp dia ０８１２３４５６７８９０", "２３４５"),
    ("email aku budi.santoso@contoh.com", "budi.santoso"), ("kirim ke raka_99@kampus.example.id", "raka_99"), ("email raka at contoh dot com", "contoh dot"),
    ("emailnya siti [at] contoh [dot] id", "siti"), ("password wifi kos rumahbiru77", "rumahbiru77"), ("sandi laptop: Kucing#Oren12", "Kucing#Oren12"),
    ("pw ku merpati123", "merpati123"), ("passwordnya hujan-deras", "hujan-deras"), ("pin atm 4821", "4821"), ("kode otp 993817 masuk", "993817"),
    ("otpnya 1192", "1192"), ("kunci api sk-ant-api03-AbCdEf123456", "sk-ant"), ("simpan sk-proj-QWERTY0987654321abcd", "QWERTY"),
    ("token ghp_abcdefghijklmnopqrstuvwxyz0123456789", "ghp_"), ("github_pat_11ABCDEFG0abcdefghijkl", "github_pat"), ("AIzaSyA1234567890abcdefghijklmnopqrstu", "AIza"),
    ("aws AKIAIOSFODNN7EXAMPLE", "AKIA"), ("bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc123def456", "eyJ"), ("hf_abcdefghijklmnopQRSTUVWX", "hf_"),
    ("xoxb-123456789012-abcdefghijkl", "xoxb"), ("buka https://lms.example.ac.id/calendar/export_execute.php?userid=5&authtoken=abc99", "authtoken"),
    ("lms.example.ac.id/my?token=zz81", "zz81"), ("http://contoh.id/rahasia", "contoh.id"), ("www.contoh.com/undangan", "contoh.com"),
    ("rekening 1234567890 atas nama Dewi", "1234567890"), ("kartu 4111 1111 1111 1111", "4111"), ("nik 3275011234560001", "3275"),
    ("lanjut tubes nlp bareng Raka", "Raka"), ("ngerjain ka sama siti", "siti"), ("ada tugas dari pak Hendrawan ga", "Hendrawan"),
    ("ingetin ketemu bu ratnasari jam 8", "ratnasari"), ("lanjut Kecerdasan Artifisial", "Kecerdasan Artifisial"), ("lanjut kecerdasan artifisial dong", "artifisial"),
    ("buka laporan_akhir_dewi.pdf", "dewi"), ("buka file Bekal Presentasi Bagas.md", "Bagas"), ("lanjut toko_kopi_bersama", "toko_kopi"),
    ("buka toko kopi bersama", "kopi"), (r"buka C:\Users\dewi\Rahasia", "dewi"), ("Zulfikar minta slide", "Zulfikar"),
    ("bilang ke anindyaputri tugasnya kelar", "anindyaputri"), ("chat dari Mbak Yuni: besok jangan telat", "Yuni"),
]


class Wire:
    """Pengganti sambungan ke luar. Mencatat persis byte yang akan dikirim."""
    def __init__(self): self.sent = []
    def __call__(self, body: bytes, key: str, to):
        self.sent.append(body.decode())
        if to.id == "gemini":
            return {"candidates": [{"content": {"parts": [{"text": '{"maksud":"uji","langkah":[],"jawab":"halo"}'}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10}}
        return {"content": [{"type": "text", "text": '{"maksud":"uji","langkah":[],"jawab":"halo"}'}], "usage": {"input_tokens": 100, "output_tokens": 10}, "stop_reason": "end_turn"}


@pytest.fixture
def wire(monkeypatch):
    w = Wire()
    monkeypatch.setattr(egress, "post_ai", w)
    return w


@pytest.fixture
def gate(tmp_path):
    return Gateway(tmp_path / "db.sqlite", private=lambda: False, limit_usd=lambda: 3.0, key=lambda _: "kunci-uji")


@pytest.fixture
def google(tmp_path):
    return Gateway(tmp_path / "db.sqlite", private=lambda: False, limit_usd=lambda: 3.0, key=lambda _: "kunci-uji", chosen=lambda: "gemini")


def _leaked(secret: str, text: str) -> bool:
    """Bentuk aslinya dan bentuk yang sudah dinormalkan: angka Devanagari bocor juga bila keluar sebagai ASCII."""
    return secret.lower() in text.lower() or red.normalize(secret).lower() in text.lower()


def test_fixture_is_fifty():
    assert len(LEAKS) == 50 and all(secret in text for text, secret in LEAKS)


@pytest.mark.parametrize("text,secret", LEAKS)
def test_personal_data_never_reaches_the_wire(gate, wire, text, secret):
    try:
        gate.plan(text, CATALOG)
    except Blocked:
        pass
    assert not _leaked(secret, "".join(wire.sent))


@pytest.mark.parametrize("text,secret", LEAKS)
def test_the_second_provider_is_behind_the_same_gate(google, wire, text, secret):
    try:
        google.plan(text, CATALOG)
    except Blocked:
        pass
    assert not _leaked(secret, "".join(wire.sent))


def test_file_contents_never_go_where_they_may_be_trained_on(google, wire):
    with pytest.raises(Blocked, match="tidak pernah"):
        google.send("ringkas", [Piece(Label.KUNING_TUA, "isi halaman materi")], consent=True)
    assert wire.sent == []


def test_second_provider_answers_and_is_counted(google, wire):
    assert google.plan("lanjut nlp", CATALOG).say == "halo"
    assert "MATKUL_1" in wire.sent[0] and google.month_usd() > 0


def test_masked_sentence_still_carries_the_request(gate, wire):
    """Penyamaran yang membuang seluruh kalimat juga aman, tetapi tidak berguna."""
    gate.plan("lanjut tubes nlp bareng Raka", CATALOG)
    sentence = json.loads(wire.sent[0])["messages"][-1]["content"]
    assert re.search(r"lanjut tubes MATKUL_\d bareng ORANG_\d", sentence)


def test_answer_is_unmasked_locally(gate, monkeypatch):
    def answer(body, key, to):
        code = re.findall(r"MATKUL_\d", json.loads(body)["messages"][-1]["content"])[-1]
        return {"content": [{"type": "text", "text": json.dumps({"maksud": f"Lanjut {code}.", "langkah": [{"aksi": "buka_proyek", "target": code}], "jawab": ""})}], "usage": {"input_tokens": 1, "output_tokens": 1}, "stop_reason": "end_turn"}
    monkeypatch.setattr(egress, "post_ai", answer)
    plan = gate.plan("lanjut nlp yang kemarin", CATALOG)
    assert plan.steps[0].target == "nlp" and plan.meaning == "Lanjut nlp."


def test_unlabelled_data_is_refused(gate, wire):
    for piece in ("teks polos", {"text": "x"}, None, Piece("hijau", "x"), Piece(None, "x")):
        with pytest.raises(Blocked):
            gate.send("uji", [piece])
    assert wire.sent == []


def test_red_label_is_refused_even_with_consent(gate, wire):
    with pytest.raises(Blocked):
        gate.send("uji", [Piece(Label.MERAH, "halo")], consent=True)
    assert wire.sent == []


def test_dark_yellow_needs_consent_each_time(gate, wire):
    page = Piece(Label.KUNING_TUA, "isi halaman materi")
    with pytest.raises(Blocked):
        gate.send("ringkas", [page])
    gate.send("ringkas", [page], consent=True)
    with pytest.raises(Blocked):
        gate.send("ringkas", [page])
    assert len(wire.sent) == 1


def test_green_label_cannot_smuggle_red_content(gate, wire):
    with pytest.raises(Blocked):
        gate.send("uji", [Piece(Label.HIJAU, "hubungi 081234567890")])
    assert wire.sent == []


def test_private_mode_blocks_before_the_wire(tmp_path, wire):
    gate = Gateway(tmp_path / "db.sqlite", private=lambda: True, limit_usd=lambda: 3.0, key=lambda _: "kunci-uji")
    with pytest.raises(Blocked):
        gate.plan("lanjut nlp", CATALOG)
    assert wire.sent == []


def test_budget_blocks_before_the_wire(tmp_path, wire):
    gate = Gateway(tmp_path / "db.sqlite", private=lambda: False, limit_usd=lambda: 0.0, key=lambda _: "kunci-uji")
    with pytest.raises(Blocked):
        gate.plan("lanjut nlp", CATALOG)
    assert wire.sent == []


def test_outbox_shows_exactly_what_was_sent(gate, wire):
    gate.plan("lanjut nlp", CATALOG)
    assert [e["body"] for e in gate.outbox()] == wire.sent
    assert gate.clear_outbox() == 1 and gate.outbox() == []


def test_failed_send_is_still_listed(gate, monkeypatch):
    """Permintaan yang gagal di tengah jalan mungkin sudah sampai, jadi tetap harus terlihat."""
    def boom(body, key, to): raise OSError("putus")
    monkeypatch.setattr(egress, "post_ai", boom)
    with pytest.raises(gateway.Unavailable):
        gate.plan("lanjut nlp", CATALOG)
    assert len(gate.outbox()) == 1


def test_key_never_lands_in_database_or_error(tmp_path, monkeypatch):
    key = "sk-ant-api03-RAHASIAUJI"
    gate = Gateway(tmp_path / "db.sqlite", private=lambda: False, limit_usd=lambda: 3.0, key=lambda _: key)
    def boom(body, k, to): raise OSError(f"gagal dengan {k}")
    monkeypatch.setattr(egress, "post_ai", boom)
    with pytest.raises(gateway.Unavailable) as error:
        gate.plan("lanjut nlp", CATALOG)
    assert key not in str(error.value) and error.value.__cause__ is None
    assert all(key.encode() not in f.read_bytes() for f in tmp_path.iterdir() if f.is_file())


@pytest.mark.parametrize("text,secret", [x for x in LEAKS[:36]])
def test_scrub_removes_red_data_before_storage(text, secret):
    assert not _leaked(secret, red.scrub(text))


@pytest.mark.parametrize("text", ["ingetin jam 8 ada kelas", "tubes nlp dikumpul jumat jam 23.59", "tgl 31-12-2026 presentasi", "buka spotify sm discord", "catat ide tubes: pakai dataset 5000 baris", "besok jam 08.30 kelas online"])
def test_ordinary_sentences_are_not_red(text):
    assert red.find(text) == []


def test_only_known_hosts_and_no_redirects():
    assert {httpx.URL(p.url).host for p in providers.ALL.values()} == {"api.anthropic.com", "generativelanguage.googleapis.com"}
    assert all(p.url.startswith("https://") and "key" not in httpx.URL(p.url).params for p in providers.ALL.values())
    with pytest.raises(ValueError):
        egress.loopback(8080, "http://evil.example/", {})
    with pytest.raises(ValueError):
        egress.loopback(8080, "@evil.example/", {})


NETWORK = {"httpx", "requests", "urllib", "urllib.request", "http.client", "aiohttp", "websockets", "anthropic", "openai", "socket", "ftplib", "smtplib", "urllib3", "huggingface_hub"}


def test_only_privacy_package_touches_the_network():
    """Satu modul yang diam-diam memanggil AI luar menggugurkan seluruh gerbang."""
    found, modules = [], list((ROOT / "levian").rglob("*.py"))
    assert len(modules) > 20  # folder yang salah nama tidak boleh meluluskan uji ini diam-diam
    for path in modules:
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("levian/privacy/"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module, *(f"{node.module}.{a.name}" for a in node.names)] if isinstance(node, ast.ImportFrom) and node.module else []
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in {"__import__", "import_module"}:
                names.append("impor dinamis")
            if isinstance(node, ast.Attribute) and node.attr in {"post_ai", "open_connection", "create_connection"} or isinstance(node, ast.Constant) and node.value in ("curl", "curl.exe", "bitsadmin", "certutil"):
                found.append((rel, "jalan memutar ke jaringan"))
            found += [(rel, n) for n in names if not n.startswith("urllib.parse") and (n in NETWORK or n.split(".")[0] in NETWORK or n == "impor dinamis")]
    # Soket pendengar loopback milik server lokal; bukan sambungan keluar.
    assert [f for f in found if f != ("levian/shell/app.py", "socket")] == []


def test_new_style_google_key_is_red():
    assert red.find("ini AQ.Xy0CONTOHabcdefghijklmnopqrstuvwxyz012345") == ["kunci atau token"]


def test_balance_refusal_is_told_apart_from_a_bad_request(monkeypatch):
    """Anthropic menjawab saldo kosong dengan 400, sama seperti permintaan yang salah bentuk."""
    client = httpx.Client
    for message, status in (("Your credit balance is too low to access the Anthropic API.", 402), ("messages: field required", 400)):
        answer = httpx.MockTransport(lambda r, said=message: httpx.Response(400, json={"error": {"message": said}}))
        monkeypatch.setattr(egress.httpx, "Client", lambda answer=answer, **k: client(transport=answer))
        with pytest.raises(egress.Refused) as error:
            egress.post_ai(b"{}", "kunci", providers.ALL["haiku"])
        assert error.value.status == status


@pytest.mark.parametrize("said", ["192.168.10.0/26 sampai 192.168.10.63", "mask 255.255.255.192", "host 172.16.5.130", "11111111.11111111.11111111.11000000", "biner 11000000"])
def test_network_lessons_are_not_personal_numbers(said):
    assert red.scrub(said) == said


@pytest.mark.parametrize("said", ["0812-3456-7890", "nim 13522001", "rek 1234567890", "ip rumahku 36.72.215.40", "0811 0011 1001"])
def test_real_numbers_are_still_hidden(said):
    assert "[disembunyikan]" in red.scrub(said)
