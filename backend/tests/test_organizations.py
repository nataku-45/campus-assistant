"""Официальный каталог объединений: загрузка и публичное API."""
from __future__ import annotations

from app.models import Organization
from app.seed import load_organizations


def test_catalog_loads_twenty_real_organizations(db):
    organizations = load_organizations(db)

    assert len(organizations) == 20
    assert len(db.query(Organization).all()) == 20

    oso = organizations["Объединенный совет обучающихся (ОСО)"]
    assert oso.category == "общественная"
    assert oso.contact_url == "https://vk.ru/osomospolytech"
    assert oso.telegram_url == "https://t.me/osomospolytech"
    assert "Активистом можно стать" in (oso.join_info or "")
    assert oso.verified_at is not None
    assert oso.source_url is not None

    categories = {org.category for org in organizations.values()}
    assert categories == {"общественная", "творческая", "спортивная", "научная"}


def test_catalog_reload_is_idempotent(db):
    load_organizations(db)
    load_organizations(db)
    assert len(db.query(Organization).all()) == 20


def test_organizations_api(client, db):
    load_organizations(db)

    listing = client.get("/api/organizations").json()
    assert len(listing) == 20
    assert all(item["join_info"] for item in listing)
    assert all(item["verified_at"] for item in listing)

    filtered = client.get("/api/organizations", params={"category": "научная"}).json()
    assert [item["name"] for item in filtered] == ["Студенческое научное общество Московского Политеха"]

    search = client.get("/api/organizations", params={"q": "яхт"}).json()
    assert [item["name"] for item in search] == ["Яхт-клуб Московского Политеха"]

    org_id = listing[0]["id"]
    detail = client.get(f"/api/organizations/{org_id}").json()
    assert detail["id"] == org_id
    assert detail["events"] == []
    assert client.get("/api/organizations/org_missing").status_code == 404
