"""Справки: подтверждает только человек, и только с основанием.

Наличие упоминания справки в публикации не равно подтверждённому статусу.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import CertificatePolicy, EditorUser, Event, Source
from ..schemas import CertificateIn
from ..timeutil import utcnow
from . import audit


class CertificateError(ValueError):
    """Недопустимое изменение статуса справки."""


def set_certificate(
    db: Session, event: Event, actor: EditorUser, payload: CertificateIn
) -> CertificatePolicy:
    if payload.status in ("confirmed_yes", "confirmed_no"):
        if not payload.evidence_source_id and not (payload.note and payload.note.strip()):
            raise CertificateError(
                "Для подтверждённого статуса нужен источник-основание или ссылка/пояснение в поле note"
            )
    if payload.evidence_source_id:
        if db.get(Source, payload.evidence_source_id) is None:
            raise CertificateError("Источник-основание не найден")

    policy = event.certificate
    if policy is None:
        policy = CertificatePolicy(event_id=event.id, status="unknown")
        db.add(policy)

    before = {
        "status": policy.status,
        "eligibility": policy.eligibility,
        "issuer": policy.issuer,
        "evidence_source_id": policy.evidence_source_id,
        "note": policy.note,
    }

    policy.status = payload.status
    policy.eligibility = payload.eligibility
    policy.issuer = payload.issuer
    policy.evidence_source_id = payload.evidence_source_id
    policy.note = payload.note
    policy.verified_by = actor.id
    policy.verified_at = utcnow() if payload.status != "unknown" else None
    policy.updated_at = utcnow()

    audit.record(
        db,
        actor_id=actor.id,
        action="certificate.update",
        entity="certificate_policy",
        entity_id=policy.id,
        before=before,
        after={
            "status": policy.status,
            "eligibility": policy.eligibility,
            "issuer": policy.issuer,
            "evidence_source_id": policy.evidence_source_id,
            "note": policy.note,
        },
    )
    db.commit()
    db.refresh(policy)
    return policy


def mark_for_recheck(db: Session, event: Event, actor_id: str | None, reason: str) -> None:
    """Перенос или существенное изменение условий сбрасывает подтверждение справки."""
    policy = event.certificate
    if policy is None or policy.status == "unknown":
        return
    before = {"status": policy.status}
    policy.status = "unknown"
    policy.verified_at = None
    policy.note = f"Требует повторной проверки: {reason}"
    audit.record(
        db,
        actor_id=actor_id,
        action="certificate.recheck_required",
        entity="certificate_policy",
        entity_id=policy.id,
        before=before,
        after={"status": policy.status, "reason": reason},
    )
