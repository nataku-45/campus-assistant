"""Серверный адаптер к мультимодальному ИИ. Ключ никогда не попадает на клиент.

Контракт: модель возвращает только JSON, каждое поле — {value, evidence}.
Отсутствующее значение — null. Всё, что не проходит валидацию, уходит человеку.
"""
from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..timeutil import parse_iso_datetime

SYSTEM_PROMPT = """Ты — аккуратный извлекатель фактов из публикаций студенческого кампуса.
Твоя задача — вернуть ТОЛЬКО JSON-объект по заданной схеме, без пояснений и без markdown.

Жёсткие правила:
1. Используй исключительно текст и изображение, которые тебе переданы. Не добавляй сведения,
   которых там нет: ни типичное место, ни обычное время, ни «скорее всего, справка будет».
2. Для каждого поля верни объект {"value": <строка|null>, "evidence": <точная цитата|null>}.
   Если факта нет — value: null и evidence: null. Никогда не угадывай.
3. Даты и время — в формате ISO 8601 с часовым поясом, например 2026-12-03T12:20:00+03:00.
   Если указана только дата без времени — start_at = эта дата в 00:00 с time_unknown ниже.
4. Различай «приходите 21 ноября» (дата мероприятия) и «заявки до 21 ноября» (дедлайн).
   Дедлайн всегда кладётся в registration_deadline.
5. Относительные даты («в следующую пятницу») интерпретируй от даты публикации, которая дана
   в тексте; если это невозможно — value: null и needs_review: true.
6. summary — 1–2 предложения только из подтверждённых фактов, без рекламных формулировок.
7. certificate_mentioned_in_source — только если в источнике явно сказано про справку.
   Это упоминание, а не подтверждение: не пиши «справка есть».
8. needs_review: true, если хотя бы одно критическое поле (время, место, условия) неоднозначно.

Схема ответа:
{
  "title": {"value": null, "evidence": null},
  "start_at": {"value": null, "evidence": null},
  "end_at": {"value": null, "evidence": null},
  "registration_deadline": {"value": null, "evidence": null},
  "location": {"value": null, "evidence": null},
  "organizer": {"value": null, "evidence": null},
  "eligibility": {"value": null, "evidence": null},
  "format": {"value": null, "evidence": null},
  "registration_url": {"value": null, "evidence": null},
  "certificate_mentioned_in_source": {"value": null, "evidence": null},
  "summary": {"value": null, "evidence": null},
  "needs_review": true
}
"""

TEXT_FIELDS = (
    "title",
    "start_at",
    "end_at",
    "registration_deadline",
    "location",
    "organizer",
    "eligibility",
    "format",
    "registration_url",
    "certificate_mentioned_in_source",
    "summary",
)
DATE_FIELDS = ("start_at", "end_at", "registration_deadline")

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


class FieldValue(BaseModel):
    value: str | None = None
    evidence: str | None = None

    @field_validator("value", "evidence", mode="before")
    @classmethod
    def _to_str(cls, raw):
        if raw is None:
            return None
        if isinstance(raw, bool):
            return "да" if raw else None
        return str(raw).strip() or None


class Extraction(BaseModel):
    title: FieldValue = Field(default_factory=FieldValue)
    start_at: FieldValue = Field(default_factory=FieldValue)
    end_at: FieldValue = Field(default_factory=FieldValue)
    registration_deadline: FieldValue = Field(default_factory=FieldValue)
    location: FieldValue = Field(default_factory=FieldValue)
    organizer: FieldValue = Field(default_factory=FieldValue)
    eligibility: FieldValue = Field(default_factory=FieldValue)
    format: FieldValue = Field(default_factory=FieldValue)
    registration_url: FieldValue = Field(default_factory=FieldValue)
    certificate_mentioned_in_source: FieldValue = Field(default_factory=FieldValue)
    summary: FieldValue = Field(default_factory=FieldValue)
    needs_review: bool = True


@dataclass
class ExtractionResult:
    status: str  # ok | unavailable | invalid
    extraction: dict = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def _empty_extraction() -> dict:
    return {name: {"value": None, "evidence": None} for name in TEXT_FIELDS}


def _parse_json_payload(content: str) -> dict:
    text = content.strip()
    fenced = _FENCE_RE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("В ответе модели нет JSON-объекта")
    return json.loads(text[start : end + 1])


def normalize(extraction: Extraction) -> tuple[dict, list[str]]:
    """Приводит ответ модели к {поле: {value, evidence}} и собирает флаги проверки."""
    data: dict[str, dict] = {}
    flags: list[str] = []
    for name in TEXT_FIELDS:
        item = getattr(extraction, name)
        value, evidence = item.value, item.evidence
        if name in DATE_FIELDS and value:
            parsed = parse_iso_datetime(value)
            if parsed is None:
                flags.append(f"date_unparsed:{name}")
                value = None
                evidence = None
        data[name] = {"value": value, "evidence": evidence}

    if extraction.needs_review:
        flags.append("needs_review")

    for name in ("title", "location"):
        if not data[name]["value"]:
            flags.append(f"missing:{name}")
    if not data["start_at"]["value"]:
        flags.append("missing:start_at")

    return data, flags


def _image_part(image_bytes: bytes, content_type: str) -> dict:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{encoded}"}}


def extract(
    text: str | None,
    *,
    image_bytes: bytes | None = None,
    content_type: str = "image/png",
    source_hint: str | None = None,
) -> ExtractionResult:
    if not settings.llm_api_key:
        return ExtractionResult(
            status="unavailable",
            extraction=_empty_extraction(),
            flags=["ai_unavailable"],
            error="ИИ не настроен: задайте LLM_API_KEY на сервере",
        )
    if not text and not image_bytes:
        return ExtractionResult(status="invalid", extraction=_empty_extraction(), error="Нет данных для извлечения")

    user_text = "Извлеки факты из источника."
    if source_hint:
        user_text += f"\nДата публикации (для относительных дат): {source_hint}."
    if text:
        user_text += f"\n\nТекст источника:\n---\n{text[:20000]}\n---"
    if image_bytes:
        user_text += "\n\nНа изображении — афиша. Прочитай текст на ней."

    content: list[dict] | str = user_text
    if image_bytes:
        content = [{"type": "text", "text": user_text}, _image_part(image_bytes, content_type)]

    payload = {
        "model": settings.llm_model,
        "temperature": 0,
        "max_tokens": 1200,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"}
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"

    last_error = "неизвестная ошибка"
    for attempt in range(1, max(1, settings.llm_max_attempts) + 1):
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=settings.llm_timeout_seconds)
        except httpx.HTTPError as exc:
            last_error = f"Сеть недоступна: {exc.__class__.__name__}"
            time.sleep(min(attempt, 2))
            continue

        if response.status_code in (401, 403):
            return ExtractionResult(
                status="unavailable",
                extraction=_empty_extraction(),
                flags=["ai_unavailable"],
                error="Ключ ИИ отклонён сервером — проверьте LLM_API_KEY",
            )
        if response.status_code == 400:
            return ExtractionResult(
                status="invalid", extraction=_empty_extraction(), error="Провайдер отклонил запрос (400)"
            )
        if response.status_code >= 500 or response.status_code == 429:
            last_error = f"Провайдер вернул {response.status_code}"
            time.sleep(min(attempt, 2))
            continue
        if response.status_code != 200:
            return ExtractionResult(
                status="invalid",
                extraction=_empty_extraction(),
                error=f"Неожиданный ответ провайдера: {response.status_code}",
            )

        try:
            body = response.json()
            raw_content = body["choices"][0]["message"]["content"]
            parsed = _parse_json_payload(raw_content)
            model = Extraction.model_validate(parsed)
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            return ExtractionResult(
                status="invalid", extraction=_empty_extraction(), error=f"Некорректный JSON от модели: {exc}"
            )

        data, flags = normalize(model)
        return ExtractionResult(status="ok", extraction=data, flags=flags)

    return ExtractionResult(
        status="unavailable",
        extraction=_empty_extraction(),
        flags=["ai_unavailable"],
        error=last_error,
    )
