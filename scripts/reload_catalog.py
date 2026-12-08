"""Перечитывает каталог объединений и партнёров из fixtures в рабочую БД."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import SessionLocal  # noqa: E402
from app.seed import load_organizations, load_partners, load_vk_communities  # noqa: E402

with SessionLocal() as db:
    organizations = load_organizations(db)
    communities = load_vk_communities(db)
    partners = load_partners(db)

for partner in partners:
    print(f"{partner.name}: {partner.url} ({partner.status})")
print(f"объединений: {len(organizations)}, профбюро ВК: {len(communities)}, партнёров: {len(partners)}")
