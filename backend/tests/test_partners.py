"""Внешние проекты и партнёры: отдельный список и проверенные ссылки."""
from __future__ import annotations

from app.models import Partner
from app.seed import load_partners


def test_partners_loaded_and_idempotent(db):
    partners = load_partners(db)
    load_partners(db)

    assert len(partners) == 9
    assert len(db.query(Partner).all()) == 9

    names = [partner.name for partner in partners]
    assert names[0] == "Стартап как диплом"
    assert names[-1] == "Медиапроект «Больше, чем блогер»"


def test_partner_links_are_working(db):
    partners = load_partners(db)

    assert all(partner.is_broken is False for partner in partners)
    bloger = partners[-1]
    # Ссылка была исправлена: morethantrip, а не morethanstrip.
    assert bloger.url == "https://vk.ru/morethantrip"
    assert bloger.status == "работает"


def test_partners_api(client, db):
    load_partners(db)

    listing = client.get("/api/partners").json()

    assert len(listing) == 9
    assert listing[0]["name"] == "Стартап как диплом"
    assert listing[0]["role"] == "Карьера и предпринимательство"
    assert listing[0]["verified_at"] is not None
    assert all(item["is_broken"] is False for item in listing)
    assert listing[-1]["url"] == "https://vk.ru/morethantrip"


def test_partners_are_separate_from_organizations(client, db):
    from app.seed import load_organizations

    load_organizations(db)
    load_partners(db)

    assert len(client.get("/api/organizations").json()) == 20
    assert len(client.get("/api/partners").json()) == 9
