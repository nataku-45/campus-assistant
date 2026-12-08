"""Удаляет демонстрационные события, источники, черновики и задания импорта.

Оставляет только данные из реальных источников (ВКонтакте). Скрипт идемпотентен:
повторный запуск ничего не ломает. По умолчанию показывает план, удаляет с --apply.

    python scripts/purge_demo.py            # показать, что будет удалено
    python scripts/purge_demo.py --apply    # удалить
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    CertificatePolicy,
    Event,
    EventDraft,
    EventOccurrence,
    ImportJob,
    Source,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="действительно удалить")
    args = parser.parse_args()

    with SessionLocal() as db:
        demo_events = list(db.scalars(select(Event).where(Event.is_demo.is_(True))).all())
        demo_event_ids = [event.id for event in demo_events]

        demo_sources = list(db.scalars(select(Source).where(Source.is_demo.is_(True))).all())
        demo_source_ids = [source.id for source in demo_sources]

        demo_drafts = list(
            db.scalars(
                select(EventDraft).where(
                    EventDraft.source_id.in_(demo_source_ids) if demo_source_ids else False
                )
            ).all()
        )
        jobs = list(
            db.scalars(
                select(ImportJob).where(
                    ImportJob.source_id.in_(demo_source_ids) if demo_source_ids else False
                )
            ).all()
        )

        print(f"события (is_demo): {len(demo_events)}")
        for event in demo_events:
            print(f"  - {event.title} ({event.id})")
        print(f"источники (is_demo): {len(demo_sources)}")
        print(f"черновики демо-источников: {len(demo_drafts)}")
        print(f"задания импорта демо-источников: {len(jobs)}")

        if not args.apply:
            print("\nрежим просмотра: запустите с --apply, чтобы удалить")
            return 0

        for draft in demo_drafts:
            db.delete(draft)
        for job in jobs:
            db.delete(job)
        db.flush()

        for event in demo_events:
            # occurrences и справка удаляются каскадом отношения
            db.delete(event)
        db.flush()

        for source in demo_sources:
            db.delete(source)
        db.commit()

        print("\nудалено")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
