"""Тесты security: генерация/хеширование токенов, подпись сессии."""

from __future__ import annotations

from app.core.security import generate_token, hash_token, sign_session, unsign_session


def test_generate_token_length_and_uniqueness() -> None:
    t1 = generate_token()
    t2 = generate_token()
    assert len(t1) >= 43  # base64url of 32 bytes
    assert t1 != t2


def test_hash_token_is_deterministic_and_one_way() -> None:
    token = "secret-token-123"
    h1 = hash_token(token)
    h2 = hash_token(token)
    assert h1 == h2
    assert len(h1) == 64  # sha256 hex
    assert h1 != token


def test_sign_and_unsign_session() -> None:
    value = "user_id=42"
    signed = sign_session(value)
    assert signed != value
    result = unsign_session(signed)
    assert result == value


def test_unsign_tampered_session_returns_none() -> None:
    signed = sign_session("user_id=42")
    tampered = signed[:-5] + "XXXXX"
    assert unsign_session(tampered) is None
