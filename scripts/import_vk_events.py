#!/usr/bin/env python3
"""Импорт разобранных событий VK в «Внеучебку» с автопроверкой перед публикацией.

Пайплайн:
1. событие всегда сначала превращается в черновик (POST /api/admin/imports/text);
2. проверяются дата/время, место, ссылка на источник и ссылка регистрации;
3. только валидное событие публикуется (POST .../approve);
4. невалидное остаётся черновиком с причиной в review_note;
5. статус справки не трогается — остаётся unknown до подтверждения организатором.

По умолчанию публикует валидные события. Для ручной проверки:
    python scripts/import_vk_events.py --input fixtures/vk/vk_events.json --drafts-only
Проверить JSON без обращений к API:
    python scripts/import_vk_events.py --input fixtures/vk/vk_events.json --validate-only
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

FIELDS = (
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
VK_HOSTS = ("vk.com", "vk.ru")


class ImportError_(RuntimeError):
    pass


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json; charset=utf-8", "Accept": "application/json"},
        )
        try:
            with self.opener.open(request, timeout=90) as response:
                body = response.read().decode("utf-8")
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:800]
            raise ImportError_(f"{method} {path} → {exc.code}: {detail}") from exc

    def login(self, login: str, password: str) -> None:
        self.call("POST", "/api/admin/login", {"login": login, "password": password})


def parse_moment(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        value = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    return value if value.tzinfo is not None else None


def is_http_url(raw: Any) -> bool:
    if not isinstance(raw, str) or not raw.strip():
        return False
    parsed = urllib.parse.urlparse(raw.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def is_vk_url(raw: Any) -> bool:
    if not is_http_url(raw):
        return False
    host = (urllib.parse.urlparse(str(raw).strip()).hostname or "").lower()
    return any(host == allowed or host.endswith(f".{allowed}") for allowed in VK_HOSTS)


def validate_event(event: dict[str, Any], now: datetime | None = None) -> list[str]:
    """Возвращает причины, по которым событие нельзя публиковать автоматически."""
    now = now or datetime.now().astimezone()
    errors: list[str] = []

    title = str(event.get("title") or "").strip()
    if len(title) < 3:
        errors.append("не заполнено название")

    source_text = str(event.get("source_text") or "").strip()
    if len(source_text) < 20:
        errors.append("слишком короткий исходный текст")

    if not is_vk_url(event.get("source_url")):
        errors.append("ссылка на источник должна быть валидным http(s)-адресом vk.com/vk.ru")

    published_at = parse_moment(event.get("published_at"))
    if event.get("published_at") and published_at is None:
        errors.append("published_at должен быть ISO-датой с часовым поясом")

    start = parse_moment(event.get("start_at"))
    if start is None:
        errors.append("start_at отсутствует или не ISO-дата с часовым поясом")
    elif start < now - timedelta(minutes=5):
        errors.append("дата начала уже прошла")

    end = parse_moment(event.get("end_at"))
    if event.get("end_at") and end is None:
        errors.append("end_at не ISO-дата с часовым поясом")
    if start and end and end <= start:
        errors.append("окончание не позже начала")

    deadline = parse_moment(event.get("registration_deadline"))
    if event.get("registration_deadline") and deadline is None:
        errors.append("registration_deadline не ISO-дата с часовым поясом")
    if start and deadline and deadline > start:
        errors.append("дедлайн регистрации позже начала мероприятия")

    if not str(event.get("location") or "").strip():
        errors.append("не указано место")

    if event.get("registration_url") and not is_http_url(event.get("registration_url")):
        errors.append("ссылка регистрации должна быть http(s)")

    return errors


def build_fields(event: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name in FIELDS:
        value = event.get(name)
        fields[name] = str(value).strip() if isinstance(value, str) and value.strip() else None
    # Справка не подтверждается импортом: статус остаётся unknown на backend.
    fields["certificate_mentioned_in_source"] = None
    return fields


def import_event(
    api: Api,
    event: dict[str, Any],
    publish: bool,
    now: datetime | None = None,
) -> tuple[str, str, list[str]]:
    text = str(event.get("source_text") or "").strip()
    draft = api.call(
        "POST",
        "/api/admin/imports/text",
        {
            "text": text[:20000],
            "url": event.get("source_url"),
            "published_at": event.get("published_at"),
            "is_demo": bool(event.get("is_demo", False)),
        },
    )
    draft_id = draft["id"]
    current = api.call("GET", f"/api/admin/drafts/{draft_id}")
    if current.get("status") in {"approved", "rejected"}:
        return draft_id, current["status"], []

    errors = validate_event(event, now=now)
    note = "Импорт из VK"
    if errors:
        note += ". Автопроверка не пройдена: " + "; ".join(errors)
    api.call(
        "PATCH",
        f"/api/admin/drafts/{draft_id}",
        {"fields": build_fields(event), "note": note},
    )

    if errors:
        return draft_id, "needs_review", errors
    if not publish:
        return draft_id, "needs_review", []

    published = api.call("POST", f"/api/admin/drafts/{draft_id}/approve")
    return draft_id, f"published:{published['id']}", []


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", default="vk_events.json")
    parser.add_argument("--api-base", default="http://127.0.0.1:8010")
    parser.add_argument("--editor-login", default=os.environ.get("CA_EDITOR_LOGIN", "editor"))
    parser.add_argument("--editor-password", default=os.environ.get("CA_EDITOR_PASSWORD"))
    parser.add_argument("--drafts-only", action="store_true", help="только черновики, без публикации")
    parser.add_argument("--validate-only", action="store_true", help="проверить JSON, не обращаясь к API")
    parser.add_argument("--approve", action="store_true", help="устарело: валидные публикуются по умолчанию")
    args = parser.parse_args(argv)

    events = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if not isinstance(events, list) or not events:
        print("В файле нет массива событий", file=sys.stderr)
        return 2

    if args.validate_only:
        failed = 0
        for event in events:
            errors = validate_event(event)
            label = event.get("title", "без названия")
            if errors:
                failed += 1
                print(f"INVALID {label}: {'; '.join(errors)}", file=sys.stderr)
            else:
                print(f"OK      {label}", file=sys.stderr)
        return 0 if failed == 0 else 1

    if not args.editor_password:
        print("Нужен пароль редактора: --editor-password или CA_EDITOR_PASSWORD", file=sys.stderr)
        return 2

    api = Api(args.api_base)
    try:
        api.login(args.editor_login, args.editor_password)
    except ImportError_ as exc:
        print(f"Вход не удался: {exc}", file=sys.stderr)
        return 1

    publish = not args.drafts_only
    failed = 0
    for event in events:
        title = event.get("title", "без названия")
        try:
            draft_id, status, errors = import_event(api, event, publish)
            if errors:
                print(f"DRAFT   {title}\n         draft={draft_id} не опубликовано: {'; '.join(errors)}", file=sys.stderr)
            else:
                print(f"OK      {title}\n         draft={draft_id} status={status}", file=sys.stderr)
        except ImportError_ as exc:
            failed += 1
            print(f"ERR     {title}: {exc}", file=sys.stderr)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
