"""AI luar yang didukung. Bentuk permintaan dan jawabannya berbeda; pagarnya sama dan ada di `gateway`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

MAX_TOKENS = 200


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    url: str
    key_header: str
    key_pattern: str
    usd_in: float
    usd_out: float
    trains: bool
    """Penyedianya boleh memakai isi kiriman. Isi file tidak pernah dikirim ke sini, dengan izin sekalipun."""
    build: Callable[[str, str, dict[str, Any] | None], dict[str, Any]]
    read: Callable[[dict[str, Any]], tuple[str, int, int, bool]]
    """Jawaban → (teks, token masuk, token keluar, selesai wajar)."""
    headers: tuple[tuple[str, str], ...] = ()


def _haiku(text: str, system: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    payload: dict[str, Any] = {"model": "claude-haiku-5-5", "max_tokens": MAX_TOKENS, "thinking": {"type": "disabled"}, "messages": [{"role": "user", "content": text}]}
    if system:
        payload["system"] = system
    if schema:
        payload["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    return payload


def _read_haiku(reply: dict[str, Any]) -> tuple[str, int, int, bool]:
    usage = reply["usage"]
    return next((b["text"] for b in reply["content"] if b["type"] == "text"), ""), usage["input_tokens"], usage["output_tokens"], reply["stop_reason"] == "end_turn"


def _gemini(text: str, system: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    shape = {"responseMimeType": "application/json", "responseJsonSchema": schema} if schema else {}
    payload: dict[str, Any] = {"contents": [{"role": "user", "parts": [{"text": text}]}],
                               "generationConfig": {"maxOutputTokens": MAX_TOKENS, "thinkingConfig": {"thinkingLevel": "minimal"}, **shape}}
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    return payload


def _read_gemini(reply: dict[str, Any]) -> tuple[str, int, int, bool]:
    usage, first = reply["usageMetadata"], reply["candidates"][0]
    text = "".join(p.get("text", "") for p in first.get("content", {}).get("parts", ()))
    return text, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0), first.get("finishReason") == "STOP"


# Biaya Gemini dihitung dengan harga berbayar, supaya batas bulanan tetap menjaga bila kuncinya ternyata berbayar.
ALL = {p.id: p for p in (
    Provider("haiku", "Haiku", "https://api.anthropic.com/v1/messages", "x-api-key", r"sk-ant-[\w-]{20,200}", 0.10 / 1e6, 0.50 / 1e6, False, _haiku, _read_haiku, (("anthropic-version", "2026-10-21"),)),
    Provider("gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent", "x-goog-api-key", r"(?:AIza|AQ\.)[\w-]{20,200}",
             0.30 / 1e6, 2.50 / 1e6, True, _gemini, _read_gemini),
)}
