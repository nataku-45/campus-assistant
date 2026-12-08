"""Загрузка афиши: валидация изображения, сохранение оригинала, черновик."""
from __future__ import annotations

from pathlib import Path

from app.config import REPO_ROOT

POSTER = REPO_ROOT / "fixtures" / "posters" / "hackathon.png"


def test_poster_import_creates_draft(client, editor):
    assert POSTER.is_file(), "нужна демонстрационная афиша fixtures/posters/hackathon.png"

    with POSTER.open("rb") as handle:
        response = client.post(
            "/api/admin/imports/poster",
            files={"file": ("hackathon.png", handle.read(), "image/png")},
            data={"caption": "Хакатон по веб-разработке, 21 ноября, А-100"},
        )

    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["source"]["kind"] == "poster"
    assert draft["image_url"].startswith("/api/admin/sources/")
    assert draft["status"] == "needs_review"

    # Афиша доступна только редактору.
    image_url = draft["image_url"]
    assert client.get(image_url).status_code == 200


def test_poster_rejects_non_image(client, editor):
    response = client.post(
        "/api/admin/imports/poster",
        files={"file": ("payload.png", b"not an image at all", "image/png")},
    )
    assert response.status_code == 415


def test_poster_rejects_wrong_mime(client, editor):
    response = client.post(
        "/api/admin/imports/poster",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert response.status_code == 415


def test_image_endpoint_requires_auth(client, editor):
    client.cookies.clear()
    assert client.get("/api/admin/sources/src_missing/image").status_code == 401
