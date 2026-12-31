import json
import socket

import pytest
from fastapi.testclient import TestClient

from levian import runtime as runtime_module
from levian.api import create_app
from levian.privacy import egress
from levian.runtime import Runtime
from levian.shell import autostart

GOOD = {"x-levian-token": "rahasia-sesi"}


@pytest.fixture
def key_store(monkeypatch):
    store = {}
    for module in ("levian.runtime.keyring", "levian.api.keyring"):
        monkeypatch.setattr(f"{module}.get_password", lambda s, u: store.get((s, u)))
        monkeypatch.setattr(f"{module}.set_password", lambda s, u, p: store.__setitem__((s, u), p))
        monkeypatch.setattr(f"{module}.delete_password", lambda s, u: store.pop((s, u)))
    return store


@pytest.fixture
def app(tmp_path, monkeypatch, key_store):
    monkeypatch.setattr(autostart, "enabled", lambda: False)
    monkeypatch.setattr(autostart, "enable", lambda on: None)
    (tmp_path / "data").mkdir()
    rt = Runtime(tmp_path / "data")
    yield rt, TestClient(create_app("rahasia-sesi", 5000, rt), base_url="http://127.0.0.1:5000")
    rt.memory.close()


def lines(response):
    return [json.loads(line) for line in response.text.splitlines()]


def said(client, text):
    return lines(client.post("/api/command", headers=GOOD, json={"text": text}))[-1]["reply"]


@pytest.mark.parametrize("headers", [{}, {"x-levian-token": "salah"}, {**GOOD, "host": "jahat.example"}, {**GOOD, "host": "127.0.0.1:9999"}, {**GOOD, "origin": "https://jahat.example"},
                                     {**GOOD, "origin": "null"}, {**GOOD, "origin": "http://127.0.0.1:9999"}, {**GOOD, "sec-fetch-site": "cross-site"}])
def test_other_websites_cannot_reach_the_api(app, headers):
    _, client = app
    assert client.get("/api/home", headers=headers).status_code == 403
    assert client.post("/api/command", headers=headers, json={"text": "buka spotify"}).status_code == 403


def test_simple_form_posts_and_huge_bodies_are_refused(app):
    _, client = app
    assert client.post("/api/command", headers={**GOOD, "content-type": "text/plain"}, content='{"text":"x"}').status_code == 415
    assert client.post("/api/command", headers=GOOD, json={"text": "x" * 20000}).status_code == 413
    assert client.post("/api/command", headers=GOOD, json={"text": "x", "action": "tutup_app"}).status_code == 422


def test_page_is_served_with_strict_policy_and_without_the_token(app):
    _, client = app
    page = client.get("/?view=panel")
    assert page.status_code == 200 and "rahasia-sesi" not in page.text
    policy = page.headers["content-security-policy"]
    assert "unsafe" not in policy and "frame-ancestors 'none'" in policy
    assert client.get("/main.js").headers["content-type"].startswith("text/javascript")


def test_wrong_key_is_not_echoed_and_right_key_is_not_returned(app, key_store, tmp_path, caplog):
    _, client = app
    bad = client.put("/api/settings/keys/haiku", headers=GOOD, json={"key": "sk-salah-RAHASIAKU"})
    assert bad.status_code == 422 and "RAHASIAKU" not in bad.text
    good = "sk-ant-api03-" + "Z" * 30
    assert client.put("/api/settings/keys/haiku", headers=GOOD, json={"key": good}).json() == {"has_key": True}
    assert good not in client.get("/api/settings", headers=GOOD).text and good not in caplog.text
    assert all(good.encode() not in f.read_bytes() for f in (tmp_path / "data").iterdir() if f.is_file())


def test_address_with_token_is_refused(app):
    """Tautan kalender Moodle memuat token akun, jadi tidak boleh tersimpan di setelan."""
    rt, client = app
    for url in ("https://lms.example.id/calendar/export.php?authtoken=abc", "http://lms.example.id/", "javascript:alert(1)", "file:///C:/x", "https://a.id/ --x"):
        assert client.put("/api/settings", headers=GOOD, json={"lms_url": url}).status_code == 422
    assert client.put("/api/settings", headers=GOOD, json={"lms_url": "https://lms.example.id/"}).json()["lms_url"] == "https://lms.example.id/"
    assert rt.settings["sites"]["gemini"]


def test_private_mode_runs_every_command_without_any_outside_connection(app, monkeypatch, key_store):
    """Semua sambungan selain loopback digagalkan; seluruh perintah tetap harus terjawab."""
    rt, client = app
    key_store[(runtime_module._SERVICES["haiku"], runtime_module._USER)] = "sk-ant-api03-" + "Z" * 30
    tried, real = [], socket.socket.connect

    def guard(sock, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            tried.append(address)
            raise OSError("diblokir test")
        return real(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: tried.append(host) or (_ for _ in ()).throw(OSError("diblokir test")))
    monkeypatch.setattr(egress, "post_ai", lambda *a: tried.append("ai"))
    assert rt.settings["brain_mode"] == "privat"
    for text in ("buka spotify", "tutup chrome", "mau main", "main wilds", "lanjut nlp", "buka file tubes", "buka youtube", "ada tugas apa", "tubes dikumpul besok jam 10",
                 "tubes udah selesai", "kok ngelag", "ingetin jam 8 ada kelas", "catat ide baru", "cari pdf evaluasi", "ada yang belum disave ga", "rapihin downloads", "bikinin fungsi login",
                 "bosen nih", "rekap transaksi dari email dong", "entah apa ini maksudnya"):
        reply = said(client, text)
        assert reply["status"] in ("selesai", "gagal", "konfirmasi", "pilih", "ditolak", "ngobrol") and reply["message"]
        assert "salah di sisiku" not in reply["message"], text
    assert tried == [] and rt.gateway.outbox() == []


def test_broken_settings_file_is_set_aside_not_erased(tmp_path):
    from levian.config import Settings
    (tmp_path / "config.json").write_text("{rusak", encoding="utf-8")
    assert Settings(tmp_path)["brain_mode"] == "privat"
    assert (tmp_path / "config.rusak.json").read_text(encoding="utf-8") == "{rusak"


def test_taught_routines_can_be_seen_and_forgotten(app):
    runtime, client = app
    runtime.memory.save_routine("=anime nonton", "nonton anime", [("app", "discord", "Discord")])
    row = client.get("/api/routines", headers=GOOD).json()["routines"][0]
    assert row["label"] == "nonton anime" and row["opens"] == "Discord"
    assert client.delete(f"/api/routines/{row['id']}", headers={**GOOD, "content-type": "application/json"}).json() == {"ok": True}
    assert client.get("/api/routines", headers=GOOD).json() == {"routines": []}


def test_each_provider_keeps_its_own_key(app, key_store):
    _, client = app
    google = "AQ.contohKunciUjiYangBukanAsli0123"
    assert client.put("/api/settings/keys/gemini", headers=GOOD, json={"key": "sk-ant-api03-" + "a" * 30}).status_code == 422
    assert client.put("/api/settings/keys/lain", headers=GOOD, json={"key": google}).status_code == 422
    assert client.put("/api/settings/keys/gemini", headers=GOOD, json={"key": google}).json() == {"has_key": True}
    assert client.get("/api/settings", headers=GOOD).json()["cloud"]["has_key"] is False  # yang terpilih masih Haiku
    view = client.put("/api/settings", headers=GOOD, json={"cloud": "gemini"}).json()
    assert view["cloud"]["chosen"] == "gemini" and view["cloud"]["has_key"] and google not in str(view)


def test_a_conversation_can_be_read_again_continued_and_deleted(app, tmp_path):
    rt, client = app
    told = {**GOOD, "content-type": "application/json"}
    first = said(client, "halo levian")
    said(client, "ada tugas apa")
    rows = client.get(f"/api/chats/{first['chat']}", headers=GOOD).json()["messages"]
    assert [r["role"] for r in rows] == ["user", "levian"] * 2 and rows[0]["text"] == "halo levian"
    client.post("/api/chats", headers=GOOD, json={})
    second = said(client, "makasih kalimatrahasiaku")
    assert second["chat"] != first["chat"] and len(client.get("/api/chats", headers=GOOD).json()["chats"]) == 2
    assert client.post(f"/api/chats/{first['chat']}/open", headers=GOOD, json={}).json() == {"current": first["chat"]}
    assert said(client, "oke")["chat"] == first["chat"]
    assert client.delete(f"/api/chats/{second['chat']}", headers=told).json()["deleted"] == 1
    rt.memory._db.execute("DELETE FROM history")  # riwayat perintah dan obrolan disimpan terpisah
    rt.memory._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert b"kalimatrahasiaku" not in (tmp_path / "data/levian.db").read_bytes()
    assert client.delete("/api/chats", headers=told).json() == {"deleted": 1, "current": None}


def test_the_process_is_told_while_it_happens(app):
    rt, client = app
    rt.memory.add_task("laporan", "", __import__("datetime").datetime.now())
    events = lines(client.post("/api/command", headers=GOOD, json={"text": "ada tugas apa"}))
    assert events[-1]["type"] == "akhir" and [e["steps"][0]["state"] for e in events if e["type"] == "langkah"][:1] in (["jalan"], [])


def test_choosing_accepts_a_list_of_things_to_leave_alone(app):
    _, client = app
    assert client.post("/api/choose", headers=GOOD, json={"token": "x", "skip": ["discord"]}).status_code == 200
    assert client.post("/api/choose", headers=GOOD, json={"token": "x", "skip": "discord"}).status_code == 422
    assert client.post("/api/choose", headers=GOOD, json={"token": "x", "skip": ["a" * 900]}).status_code == 422
