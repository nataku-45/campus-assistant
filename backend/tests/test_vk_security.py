"""Секреты не должны отдаваться через API и статику."""
from __future__ import annotations

import pytest

from app.config import REPO_ROOT


def test_vk_token_is_not_served_by_frontend_fallback(client):
    token_path = REPO_ROOT / "vk.txt"
    if not token_path.exists():
        pytest.skip("локальный vk.txt отсутствует")
    token = token_path.read_text(encoding="utf-8").strip()
    if not token:
        pytest.skip("vk.txt пуст")

    assert client.get("/vk.txt").status_code == 404
    for path in ("/frontend/vk.txt", "/assets/vk.txt"):
        response = client.get(path)
        assert token not in response.text, f"токен утёк по {path}"


def test_health_does_not_expose_secrets(client):
    body = client.get("/api/health")
    assert body.status_code == 200
    payload = body.text.lower()
    for marker in ("token", "secret", "password", "vk_token"):
        assert marker not in payload
