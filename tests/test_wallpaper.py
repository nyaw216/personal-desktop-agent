"""Wallpaper Lively: pintu API-nya sempit, paketnya utuh, dan ketikannya benar walau Windows tidak mengirim status Shift."""

import json
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from levian import config
from levian.api import create_app
from levian.runtime import Runtime
from levian.shell import autostart, lively

_POPEN = subprocess.Popen
PAGE = "https://0a1b2c3d4e5f6071.localhost"
DOOR = {"x-levian-token": "pintu-wallpaper", "origin": PAGE, "sec-fetch-site": "cross-site"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    for module in ("levian.runtime.keyring", "levian.api.keyring"):
        monkeypatch.setattr(f"{module}.get_password", lambda s, u: None)
    monkeypatch.setattr(autostart, "enabled", lambda: False)
    (tmp_path / "data").mkdir()
    rt = Runtime(tmp_path / "data")
    rt.settings.update(wallpaper=True)
    yield rt, TestClient(create_app("rahasia-sesi", 5000, rt, "pintu-wallpaper"), base_url="http://127.0.0.1:5000")
    rt.memory.close()


def test_wallpaper_can_chat_and_only_its_own_origin_may_read_the_answer(app):
    _, client = app
    reply = client.post("/api/command", headers=DOOR, json={"text": "halo"})
    assert reply.status_code == 200 and json.loads(reply.text.splitlines()[-1])["reply"]["status"] == "ngobrol"
    assert reply.headers["access-control-allow-origin"] == PAGE
    assert client.get("/api/home", headers=DOOR).json()["greeting"]


@pytest.mark.parametrize("method, path", [("GET", "/api/settings"), ("PUT", "/api/settings"), ("PUT", "/api/settings/keys/gemini"), ("GET", "/api/chats"), ("GET", "/api/chats/1"), ("DELETE", "/api/chats"),
                                          ("GET", "/api/outbox"), ("GET", "/api/routines"), ("DELETE", "/api/model"), ("GET", "/"), ("GET", "/api/home/"), ("GET", "/api//settings")])
def test_wallpaper_cannot_reach_settings_keys_or_history(app, method, path):
    _, client = app
    refused = client.request(method, path, headers=DOOR, **({"json": {}} if method == "PUT" else {}))
    assert refused.status_code == 403 and "access-control-allow-origin" not in refused.headers


@pytest.mark.parametrize("change", [{"x-levian-token": "rahasia-sesi"}, {"x-levian-token": ""}, {"origin": "https://jahat.example"}, {"origin": "https://0a1b2c3d4e5f6071.localhost.jahat.example"},
                                    {"origin": "http://0a1b2c3d4e5f6071.localhost"}, {"origin": "https://situs.localhost"}, {"origin": "null"}, {"host": "jahat.example"}])
def test_other_origins_and_tokens_are_refused_at_the_wallpaper_door(app, change):
    _, client = app
    refused = client.post("/api/command", headers={**DOOR, **change}, json={"text": "halo"})
    assert refused.status_code == 403 and "access-control-allow-origin" not in refused.headers


def test_wallpaper_token_opens_nothing_without_the_wallpaper_origin(app):
    _, client = app
    assert client.get("/api/settings", headers={"x-levian-token": "pintu-wallpaper"}).status_code == 403
    assert client.get("/api/home", headers={"x-levian-token": "pintu-wallpaper"}).status_code == 403


def test_preflight_is_answered_only_for_the_door(app):
    _, client = app
    ask = {"origin": PAGE, "access-control-request-method": "POST", "access-control-request-headers": "content-type,x-levian-token", "sec-fetch-site": "cross-site"}
    good = client.options("/api/command", headers=ask)
    assert good.status_code == 204 and good.headers["access-control-allow-origin"] == PAGE and "x-levian-token" in good.headers["access-control-allow-headers"].lower()
    assert client.options("/api/settings", headers={**ask, "access-control-request-method": "PUT"}).status_code == 403
    assert client.options("/api/command", headers={**ask, "origin": "https://jahat.example"}).status_code == 403


def test_door_stays_shut_when_the_wallpaper_is_not_used(tmp_path, app):
    rt, _ = app
    client = TestClient(create_app("rahasia-sesi", 5000, rt), base_url="http://127.0.0.1:5000")
    assert client.get("/api/home", headers={**DOOR, "x-levian-token": ""}).status_code == 403


class _Desk:
    """Susunan jendela tiruan: desktop (1) berisi halaman Levian (2) dan wallpaper lain (3)."""
    error = OSError

    def __init__(self, front="Progman", under=1, cursor=(1100, 1239)):
        self.names, self.front, self.under, self.cursor, self.sent = {1: front, 2: "Chrome_WidgetWin_1", 3: "Chrome_WidgetWin_1", 9: "Notepad"}, 1, under, cursor, []

    GetCursorPos = lambda self: self.cursor  # noqa: E731
    GetForegroundWindow = lambda self: self.front  # noqa: E731
    GetClassName = lambda self, h: self.names[h]  # noqa: E731
    WindowFromPoint = lambda self, at: self.under  # noqa: E731
    GetAncestor = lambda self, h, kind: h  # noqa: E731
    GetWindowText = lambda self, h: {2: "Levian", 3: "Hujan"}[h]  # noqa: E731
    GetWindowRect = lambda self, h: (100, 200, 2560, 1440)  # noqa: E731
    EnumWindows = lambda self, each, extra: [each(h, extra) for h in (1, 9)]  # noqa: E731
    EnumChildWindows = lambda self, root, each, extra: [each(h, extra) for h in (3, 2)]  # noqa: E731
    PostMessage = lambda self, *message: self.sent.append(message)  # noqa: E731


def test_the_first_click_after_another_app_is_repeated_on_levians_page_only(app, monkeypatch):
    _, client = app
    desk = _Desk()
    monkeypatch.setitem(sys.modules, "win32gui", desk)
    assert client.post("/api/touch", headers=DOOR, json={}).json() == {"ok": True}
    assert desk.sent == [(2, 0x201, 1, 1039 << 16 | 1000), (2, 0x202, 0, 1039 << 16 | 1000)]


@pytest.mark.parametrize("desk", [_Desk(front="Notepad"), _Desk(under=9), _Desk(cursor=(5, 5))], ids=["app lain di depan", "app lain di bawah kursor", "di luar halaman"])
def test_a_click_meant_for_something_else_is_not_repeated(monkeypatch, desk):
    monkeypatch.setitem(sys.modules, "win32gui", desk)
    assert not lively.touch() and not desk.sent


def test_clipboard_is_read_only_through_the_door_and_never_logged(app, monkeypatch, caplog):
    _, client = app
    monkeypatch.setattr(lively, "clipboard", lambda: "isi papan klip")
    assert client.post("/api/paste", headers=DOOR, json={}).json() == {"text": "isi papan klip"}
    assert "papan klip" not in caplog.text
    assert client.post("/api/paste", headers={**DOOR, "x-levian-token": "salah"}, json={}).status_code == 403


@pytest.fixture
def home(tmp_path, monkeypatch):
    data, program = tmp_path / "Lively Wallpaper", tmp_path / "Programs/Lively Wallpaper"
    (data / "Library/wallpapers").mkdir(parents=True)
    program.mkdir(parents=True)
    (program / "Lively.exe").write_bytes(b"")
    (data / "Settings.json").write_text(json.dumps({"WallpaperDir": str(data / "Library"), "InputForward": 2}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    return data


@pytest.fixture
def lively_app(home, monkeypatch):
    """Lively tiruan: perintah yang datang selagi ia belum hidup diabaikan, seperti aslinya."""
    class Fake:
        alive, icons, obeys, ran = True, True, True, []

        def __call__(self, args, **_):
            order = [str(a) for a in args][1:]
            self.ran.append(order)
            if not self.alive:
                self.alive = True
            elif self.obeys and order[:1] == ["setwp"]:
                (home / "WallpaperLayout.json").write_text(json.dumps([{"LivelyInfoPath": order[2]}]), encoding="utf-8")
            elif order[:1] == ["closewp"]:
                (home / "WallpaperLayout.json").write_text("[]", encoding="utf-8")
            elif order[:2] == ["app", "--showIcons"]:
                self.icons = order[2] == "true"
    fake = Fake()
    fake.ran = []
    monkeypatch.setattr(lively.subprocess, "Popen", fake)
    monkeypatch.setattr(lively, "_running", lambda: fake.alive)
    monkeypatch.setattr(lively, "icons_shown", lambda: fake.icons)
    monkeypatch.setattr(lively, "_PATIENCE", 0.3)
    monkeypatch.setattr(lively, "_RETRY", 0.05)
    return fake


def test_package_is_complete_and_carries_no_secret_after_goodbye(home):
    wall = lively.Lively()
    folder = wall.install()
    info = json.loads((folder / "LivelyInfo.json").read_text(encoding="utf-8"))
    assert info["Type"] == 1 and (folder / info["FileName"]).is_file() and (folder / info["Thumbnail"]).is_file()
    for script in folder.glob("*.js"):  # semua yang diimpor ikut tersalin
        for line in script.read_text(encoding="utf-8").splitlines():
            if line.startswith("import"):
                assert (folder / line.split("'")[1]).is_file(), line
    wall.session = (4321, "token-rahasia")
    wall.open()
    assert json.loads((folder / "sesi.json").read_text(encoding="utf-8")) == {"port": 4321, "token": "token-rahasia"}
    wall.close()
    assert not any("token-rahasia" in p.read_text(encoding="utf-8", errors="ignore") for p in folder.rglob("*") if p.is_file())


def test_the_page_can_tell_that_it_was_updated(home, monkeypatch, tmp_path):
    wall = lively.Lively()
    mark = lambda: json.loads((wall.install() / "versi.json").read_text(encoding="utf-8"))["versi"]  # noqa: E731
    first = mark()
    assert mark() == first
    shutil.copytree(config.ROOT / "levian/ui", tmp_path / "baru/levian/ui")
    with (tmp_path / "baru/levian/ui/tombol.js").open("a", encoding="utf-8") as script:
        script.write("// berubah")
    monkeypatch.setattr(config, "ROOT", tmp_path / "baru")
    assert mark() != first


def test_without_lively_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    wall = lively.Lively()
    assert not wall.found
    wall.session = (1, "x")
    with pytest.raises(lively.NotReady):
        wall.show()
    wall.close()
    assert not list(tmp_path.rglob("sesi.json"))


@pytest.mark.parametrize("alive", [True, False])
def test_showing_works_whether_or_not_lively_was_running(lively_app, alive):
    lively_app.alive = alive
    wall = lively.Lively()
    wall.show()
    assert wall.shown and not lively_app.icons  # ikon yang tampil bisa terbuka oleh Enter


def test_a_wallpaper_that_never_appears_is_not_called_a_success(lively_app):
    lively_app.obeys = False
    with pytest.raises(lively.NotReady):
        lively.Lively().show()
    assert lively_app.icons


def test_keyboard_forwarding_that_is_off_is_reported(home):
    (home / "Settings.json").write_text(json.dumps({"WallpaperDir": str(home / "Library"), "InputForward": 1}), encoding="utf-8")
    assert not lively.Lively().typing
    (home / "Settings.json").write_text("rusak", encoding="utf-8")
    assert not lively.Lively().found


def test_someone_elses_wallpaper_is_never_closed(home, monkeypatch):
    ran = []
    monkeypatch.setattr(lively.subprocess, "Popen", lambda args, **_: ran.append([str(a) for a in args]))
    wall = lively.Lively()
    wall.install()
    (home / "WallpaperLayout.json").write_text(json.dumps([{"LivelyInfoPath": str(home / "Library/wallpapers/milik-orang")}]), encoding="utf-8")
    wall.remove()
    assert not any("closewp" in r for r in ran)
    (home / "WallpaperLayout.json").write_text(json.dumps([{"LivelyInfoPath": str(home / "Library/wallpapers/levian")}]), encoding="utf-8")
    wall.remove()
    assert any("closewp" in r for r in ran)


@pytest.mark.skipif(not shutil.which("node"), reason="butuh Node")
def test_keys_forwarded_without_shift_state_still_type_what_was_pressed(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", _POPEN)  # yang dijalankan hanya Node
    script = """
import { papanTombol } from './tombol.js';
const papan = papanTombol();
let jam = 0;
const tekan = (key, lain = {}) => papan.turun({ key, timeStamp: jam += 100, shiftKey: false, ctrlKey: false, altKey: false, getModifierState: () => false, ...lain });
const lepas = (key) => papan.naik({ key, timeStamp: jam += 100 });
const hasil = {};
hasil.biasa = tekan('b');
tekan('Shift'); hasil.besar = tekan('b'); hasil.tanya = tekan('/'); hasil.seru = tekan('1'); hasil.kutip = tekan("'"); lepas('Shift');
hasil.sesudah = tekan('b');
tekan('Control'); hasil.tempel = tekan('v'); hasil.semua = tekan('a'); hasil.salin = tekan('c'); lepas('Control');
tekan('CapsLock'); hasil.kapital = tekan('b'); hasil.angka = tekan('1'); tekan('Shift'); hasil.kapitalShift = tekan('b'); lepas('Shift'); tekan('CapsLock');
hasil.kecil = tekan('b');
hasil.benar = tekan('B', { shiftKey: true });
tekan('Shift'); papan.lupa(); hasil.lupa = tekan('b');
tekan('Alt'); hasil.alt = tekan('b'); lepas('Alt');
hasil.panah = tekan('ArrowLeft');
tekan('Alt'); jam += 5000; hasil.sepulangAltTab = tekan('b');
tekan('Shift'); for (let n = 0; n < 40; n++) tekan('Shift'); hasil.shiftDitahan = tekan('b'); lepas('Shift');
console.log(JSON.stringify(hasil, (k, v) => v ?? 'biarkan'));
"""
    ran = subprocess.run(["node", "--input-type=module", "-e", script], cwd=config.ROOT / "levian/ui", capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert ran.returncode == 0, ran.stderr
    assert json.loads(ran.stdout) == {
        "biasa": "biarkan", "besar": {"teks": "B"}, "tanya": {"teks": "?"}, "seru": {"teks": "!"}, "kutip": {"teks": '"'}, "sesudah": "biarkan",
        "tempel": {"aksi": "tempel"}, "semua": {"aksi": "semua"}, "salin": {"aksi": "salin"}, "kapital": {"teks": "B"}, "angka": "biarkan", "kapitalShift": "biarkan", "kecil": "biarkan",
        "benar": "biarkan", "lupa": "biarkan", "alt": {"aksi": "diam"}, "panah": "biarkan",
        "sepulangAltTab": "biarkan", "shiftDitahan": {"teks": "B"}}


# Yang benar-benar datang di Windows 11 (26300) setelah wallpaper diklik: tombol asli dan titipan Lively, urutannya tidak tentu.
_TWINS = {
    "titipan dulu": ([("Shift", "", 0), ("a", "", 3), ("Shift", "ShiftLeft", 5), ("A", "KeyA", 6), ("B", "AudioVolumeUp", 51), ("b", "KeyB", 55), ("1", "", 103), ("1", "Digit1", 105)], "Shift a b 1"),
    "titipan terlambat": ([("h", "KeyH", 0), ("h", "", 2), ("a", "KeyA", 90), ("l", "KeyL", 180), ("a", "", 190), ("l", "", 260)], "h a l"),
    "huruf kembar yang cepat": ([("l", "KeyL", 0), ("l", "", 2), ("l", "KeyL", 70), ("l", "", 73)], "l l"),
    "ditahan": ([("l", "KeyL", 0), ("l", "", 2), ("l", "KeyL", 500), ("l", "", 502), ("l", "KeyL", 533), ("l", "", 535)], "l l l"),
    "garis miring, enter, hapus": ([("/", "NumpadDivide", 0, 191), ("?", "Slash", 3, 191), ("/", "NumpadDivide", 100, 191), ("/", "Slash", 104, 191), ("Delete", "Delete", 200), ("Delete", "Delete", 203), ("Backspace", "", 300), ("Backspace", "Backspace", 303), ("Enter", "NumpadEnter", 400), ("Enter", "Enter", 403)], "/ / Delete Backspace Enter"),
    "angka di kanan": ([("/", "NumpadDivide", 0, 111), ("7", "Numpad7", 200), ("/", "NumpadDivide", 400, 111)], "/ 7 /"),
    "tanda tanya sesudah huruf": ([("g", "KeyG", 0), ("g", "", 2), ("Shift", "", 50), ("/", "NumpadDivide", 52, 191), ("Shift", "ShiftLeft", 54), ("?", "Slash", 55, 191)], "g Shift ?"),
    "hanya titipan": ([("h", "", 0), ("a", "", 90), ("a", "", 180), ("B", "AudioVolumeUp", 270)], "h a a B"),
    "fokus hilang": ([("h", "KeyH", 0), ("h", "", 2), None, ("a", "", 90), ("l", "", 180)], "h a l"),
}


@pytest.mark.skipif(not shutil.which("node"), reason="butuh Node")
@pytest.mark.parametrize("events, typed", _TWINS.values(), ids=_TWINS)
def test_a_key_that_arrives_twice_is_typed_once(monkeypatch, events, typed):
    monkeypatch.setattr(subprocess, "Popen", _POPEN)
    script = f"""import {{ papanTombol }} from './tombol.js';
const papan = papanTombol();
const jadi = [];
for (const k of {json.dumps(events)}) {{ if (!k) papan.pergi(); else if (!papan.kembar({{ key: k[0], code: k[1], timeStamp: 1000 + k[2], keyCode: k[3] ?? k[0].toUpperCase().charCodeAt(0) + 1000 * (k[0].length - 1) }})) jadi.push(k[0]); }}
console.log(jadi.join(' '));"""
    ran = subprocess.run(["node", "--input-type=module", "-e", script], cwd=config.ROOT / "levian/ui", capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert ran.stdout.strip() == typed, ran.stderr


def test_turning_it_on_moves_the_chat_and_turning_it_off_puts_everything_back(home, app, lively_app):
    rt, client = app
    good = {"x-levian-token": "rahasia-sesi"}
    rt.wall = lively.Lively()
    rt.wall.session = (5000, "pintu-wallpaper")
    rt.settings.update(wallpaper=False)
    seen = client.put("/api/settings", headers=good, json={"wallpaper": True}).json()
    assert seen["wallpaper"] == {"on": True, "found": True, "typing": True} and not seen["panel"] and not lively_app.icons
    off = client.put("/api/settings", headers=good, json={"wallpaper": False}).json()
    assert not off["wallpaper"]["on"] and off["panel"] and lively_app.icons
    assert not list(home.rglob("sesi.json"))
    (home.parent / "Programs/Lively Wallpaper/Lively.exe").unlink()
    refused = client.put("/api/settings", headers=good, json={"wallpaper": True})
    assert refused.status_code == 409 and "Lively" in refused.json()["suggested_action"] and not rt.settings["wallpaper"]


def test_icons_and_panel_the_user_had_hidden_stay_hidden(app, lively_app):
    rt, client = app
    good, lively_app.icons = {"x-levian-token": "rahasia-sesi"}, False
    rt.wall = lively.Lively()
    rt.settings.update(wallpaper=False, panel=False)
    for on in (True, True, False):  # dinyalakan dua kali tidak boleh menimpa catatan keadaan semula
        seen = client.put("/api/settings", headers=good, json={"wallpaper": on}).json()
    assert not seen["panel"] and not lively_app.icons


def test_the_door_is_shut_while_the_wallpaper_is_off(app):
    rt, client = app
    rt.settings.update(wallpaper=False)
    assert client.get("/api/home", headers=DOOR).status_code == 403
    rt.settings.update(wallpaper=True)
    assert client.get("/api/home", headers=DOOR).status_code == 200


def test_typing_on_the_wallpaper_wakes_the_brain(app, monkeypatch):
    rt, client = app
    woken = []
    monkeypatch.setattr(rt, "warm", lambda: woken.append(1))
    assert client.post("/api/warm", headers=DOOR, json={}).status_code == 200 and woken == [1]
