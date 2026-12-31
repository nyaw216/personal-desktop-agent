"""Yang dihapus user benar-benar hilang, dan yang lama hilang sendiri."""

from datetime import datetime, timedelta

from levian.config import RETENTION_DAYS
from levian.contracts import Guess
from levian.memory.db import Memory
from tests.test_engine import SURE, engine


def _on_disk(folder, word):
    return any(word.encode() in f.read_bytes() for f in folder.rglob("*") if f.is_file())


def test_deleted_chat_leaves_no_copy_anywhere(ctx, tmp_path):
    ctx.memory = Memory(tmp_path / "uji" / "levian.db") if (tmp_path / "uji").mkdir() is None else None
    e = engine(ctx, Guess("cek_tugas", confidence=SURE))
    e.command("ada tugas zamrudkhatulistiwa ga")
    assert _on_disk(tmp_path / "uji", "zamrudkhatulistiwa")
    e.forget_chat(e.talk.chat)
    assert not ctx.memory._run("SELECT 1 FROM history") and not _on_disk(tmp_path / "uji", "zamrudkhatulistiwa")


def test_deleting_one_chat_keeps_the_others(ctx):
    e = engine(ctx, Guess("cek_tugas", confidence=SURE))
    e.command("tugas satu")
    first = e.talk.chat
    e.open_chat(None)
    e.command("tugas dua")
    e.forget_chat(first)
    assert [r["text"] for r in ctx.memory._run("SELECT text FROM history")] == ["tugas dua"] and len(ctx.memory.chats()) == 1


def test_old_words_leave_even_when_the_chat_is_still_used(ctx):
    chat = ctx.memory.new_chat("lama")
    ctx.memory.say(chat, "user", "lama sekali")
    ctx.memory._run("UPDATE messages SET at=?", (datetime.now() - timedelta(days=RETENTION_DAYS + 1)).isoformat())
    ctx.memory.say(chat, "user", "baru")
    ctx.memory.prune()
    assert [m["text"] for m in ctx.memory.messages(chat)] == ["baru"]
