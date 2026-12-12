"""Публичный контракт подбора мероприятий относительно расписания."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import StudentGroup
from ..ratelimit import check_limit
from ..schemas import EventOut, OccurrenceOut, event_out, occurrence_out
from ..services.planner import AIState, Scope, Timing, TimingPreference, recommend
from ..services.schedule import ScheduleState
from ..timeutil import iso

router = APIRouter(prefix="/api/planner", tags=["planner"])
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class PlannerIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    group_id: str = Field(min_length=1, max_length=48)
    first: date = Field(alias="from")
    last: date = Field(alias="to")
    scope: Scope = "all"
    categories: list[Category] = Field(default_factory=list, max_length=10)
    timing: TimingPreference = "any"
    query: str = Field(default="", max_length=240)
    limit: int = Field(default=10, ge=1, le=20, strict=True)
    use_ai: bool = Field(default=False, strict=True)

    @field_validator("first", "last", mode="before")
    @classmethod
    def require_iso_date(cls, value: object) -> date:
        if isinstance(value, str) and len(value) == 10:
            try:
                day = date.fromisoformat(value)
                if day.isoformat() == value and date.min < day < date.max:
                    return day
            except ValueError:
                pass
        raise ValueError("Даты должны быть в формате YYYY-MM-DD")

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        duration = (self.last - self.first).days
        if not 0 <= duration < 31:
            raise ValueError("Период должен содержать от 1 до 31 дня")
        return self


class RecommendationOut(BaseModel):
    event: EventOut
    occurrence: OccurrenceOut
    timing: Timing
    reason: str
    score: int
    estimated_end: bool = False
    assumed_duration_minutes: int | None = None


class ExcludedOut(BaseModel):
    conflict: int
    unverified: int


class PlannerOut(BaseModel):
    group_id: str
    first: date = Field(serialization_alias="from")
    last: date = Field(serialization_alias="to")
    schedule_state: ScheduleState
    schedule_synced_at: str | None
    schedule_source: str | None
    ai_state: AIState
    message: str
    recommendations: list[RecommendationOut]
    excluded: ExcludedOut
    estimated: int = 0


async def planner_limit(request: Request) -> None:
    check_limit(request, limit=min(12, settings.rate_limit_per_minute), scope="planner")


@router.post("/recommendations", response_model=PlannerOut, dependencies=[Depends(planner_limit)])
def recommendations(body: PlannerIn, db: Session = Depends(get_db)) -> PlannerOut:
    group = db.get(StudentGroup, body.group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Группа не найдена")
    result = recommend(
        db, group, body.first, body.last, scope=body.scope, categories=body.categories,
        timing=body.timing, query=body.query, limit=body.limit, use_ai=body.use_ai,
    )
    items = []
    for item in result.recommendations:
        occurrence = occurrence_out(item.occurrence)
        event = event_out(item.occurrence.event, include_description=False)
        event.occurrences = [occurrence]
        items.append(RecommendationOut(
            event=event, occurrence=occurrence, timing=item.timing, reason=item.reason,
            score=item.score, estimated_end=item.estimated_end,
            assumed_duration_minutes=settings.event_default_duration_minutes if item.estimated_end else None,
        ))
    return PlannerOut(
        group_id=group.id, first=body.first, last=body.last,
        schedule_state=result.schedule.state, schedule_synced_at=iso(result.schedule.synced_at),
        schedule_source=result.schedule.source, ai_state=result.ai_state, message=result.message,
        recommendations=items, excluded=ExcludedOut(conflict=result.conflicts, unverified=result.unverified),
        estimated=result.estimated,
    )
