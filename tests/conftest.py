import pytest

from levian.actions import desktop, launch, work
from levian.config import Settings
from levian.contracts import Entry
from levian.memory.db import Memory
from levian.sources.apps import App


@pytest.fixture(autouse=True)
def nothing_real(monkeypatch, tmp_path):
    """Test tidak pernah membuka, menutup, atau memindah apa pun milik user."""
    monkeypatch.setenv("LEVIAN_HOME", str(tmp_path / "rumah"))
    started = []
    monkeypatch.setattr(launch, "_spawn", lambda *a: started.append(a))
    monkeypatch.setattr(launch.os, "startfile", lambda p: started.append(("startfile", str(p))), raising=False)
    monkeypatch.setattr(launch, "_WAIT", 0.0)
    monkeypatch.setattr(launch, "alive", lambda apps: {})
    monkeypatch.setattr(work.win, "windows", lambda: [])
    monkeypatch.setattr(work.win, "processes", lambda: {})
    monkeypatch.setattr(work.win, "ask_to_end", lambda pids: started.append(("keluar", *pids)))
    monkeypatch.setattr(desktop.study, "spot", lambda name: tmp_path / "home" / name)
    monkeypatch.setattr(desktop.volume, "read", lambda: (50, False))
    monkeypatch.setattr(desktop.volume, "write", lambda level, muted: started.append(("suara", level, muted)))
    monkeypatch.setattr(desktop, "lock", lambda ctx, cmd: pytest.fail("layar sungguhan dikunci"))
    monkeypatch.setattr(work.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setattr(work.subprocess, "Popen", lambda *a, **k: pytest.fail("proses sungguhan dijalankan"))
    (tmp_path / "home/Downloads").mkdir(parents=True)
    (tmp_path / "home/Documents").mkdir()
    return started


@pytest.fixture
def ctx(tmp_path):
    from levian.actions.base import Context

    folder = tmp_path / "data"
    folder.mkdir()
    settings, memory = Settings(folder), Memory(folder / "levian.db")
    course = tmp_path / "kuliah/NLP"
    course.mkdir(parents=True)
    ctx = Context(settings, memory, boot="b1", private=lambda: settings["brain_mode"] == "privat")
    ctx.apps = {k: App(k, n, rf"c:\apps\{k}\{k}.exe", rf"c:\apps\{k}") for k, n in (("spotify", "Spotify"), ("discord", "Discord"), ("chrome", "Google Chrome"), ("steam", "Steam"), ("claude", "Claude"))}
    ctx.catalog.app = [Entry(a.id, a.name, ("chrome",) if a.id == "chrome" else ()) for a in ctx.apps.values()]
    ctx.courses, ctx.catalog.matkul = {"NLP": course}, [Entry("NLP", "NLP")]
    ctx.projects, ctx.catalog.proyek = {"toko": tmp_path}, [Entry("toko", "toko")]
    ctx.catalog.situs = [Entry("lms", "LMS"), Entry("gemini", "Gemini")]
    yield ctx
    memory.close()


@pytest.fixture
def document_at(ctx, tmp_path):
    def write(name, text):
        path = tmp_path / "home/Documents" / name
        path.write_text(text, encoding="utf-8")
        return path
    return write
