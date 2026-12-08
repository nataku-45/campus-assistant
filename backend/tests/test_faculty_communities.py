"""Профбюро факультетов из VK: загрузка и присутствие в каталоге."""
from __future__ import annotations

from app.models import Organization
from app.seed import load_organizations, load_vk_communities


def test_faculty_communities_loaded_and_idempotent(db):
    communities = load_vk_communities(db)
    load_vk_communities(db)

    assert len(communities) == 4
    names = {org.name for org in communities}
    assert names == {
        "Профбюро факультета информационных технологий",
        "Профбюро факультета экономики и управления",
        "Профбюро ВШПиМ",
        "Профбюро Транспортного факультета",
    }
    assert all(org.description for org in communities)
    assert all(org.contact_url.startswith("https://vk.ru/") for org in communities)
    assert len(db.query(Organization).all()) == 4


def test_faculty_communities_join_catalog(client, db):
    load_organizations(db)
    load_vk_communities(db)

    listing = client.get("/api/organizations").json()
    names = [item["name"] for item in listing]

    assert len(listing) == 24
    assert "Профбюро факультета информационных технологий" in names
    assert "Профбюро Транспортного факультета" in names

    fit = next(item for item in listing if item["name"].startswith("Профбюро факультета информационных"))
    assert fit["category"] == "общественная"
    assert fit["contact_url"] == "https://vk.ru/fitmospolytech"
    assert fit["verified_at"] is not None
