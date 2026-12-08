#!/usr/bin/env python3
"""Сбор постов VK и (опционально) импорт их в «Внеучебку» как черновики.

Работает только через официальный VK API и требует токен. Пароль от личного
аккаунта не используется: подойдёт токен сообщества (Управление → Работа с API)
или пользовательский токен standalone-приложения со scope `wall`.

По умолчанию — dry-run: посты складываются в JSON, в базу ничего не пишется.
Импорт включается флагом --import и идёт через редакторский эндпоинт
POST /api/admin/imports/text (дедупликация и модерация — на стороне backend).

Примеры:
    set VK_TOKEN=vk1.a....
    python scripts/vk_collect.py --groups mospolytech,mos_politech_stud --limit 20
    python scripts/vk_collect.py --groups mospolytech --import --api-base http://127.0.0.1:8010

Токен также можно передать через --token (не коммитьте его в репозиторий).
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

VK_API = "https://api.vk.com/method"
VK_VERSION = "5.199"
MSK = timezone(timedelta(hours=3))
USER_AGENT = "CampusAssistant/1.0 (+editorial import; contact: campus)"


class VkError(RuntimeError):
    """Ошибка VK API или импорта."""


def vk_call(method: str, token: str, **params: Any) -> Any:
    params.update(access_token=token, v=VK_VERSION)
    url = f"{VK_API}/{method}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        raise VkError(f"VK API HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise VkError(f"VK API недоступен: {exc.reason}") from exc
    if isinstance(payload, dict) and "error" in payload:
        error = payload["error"]
        code = error.get("error_code")
        message = error.get("error_msg", "unknown error")
        if code == 5:
            raise VkError("VK отклонил токен (error 5). Проверьте срок действия и scope `wall`.")
        if code == 15:
            raise VkError("VK требует токен (error 15). Передайте --token или VK_TOKEN.")
        raise VkError(f"VK API error {code}: {message}")
    return payload.get("response")


def resolve_group(token: str, name: str) -> tuple[int, str]:
    raw = name.strip().rstrip("/").split("/")[-1].lstrip("@")
    if raw.lstrip("-").isdigit():
        return int(raw.lstrip("-")), raw

    # groups.getById работает и с сервисным ключом, и с пользовательским токеном.
    try:
        response = vk_call("groups.getById", token, group_id=raw)
        groups = (response or {}).get("groups") or []
        if groups:
            group = groups[0]
            return int(group["id"]), group.get("screen_name") or raw
    except VkError:
        pass

    response = vk_call("utils.resolveScreenName", token, screen_name=raw)
    if not response or response.get("type") not in {"group", "page", "public"}:
        raise VkError(f"Не удалось найти сообщество «{name}»")
    return int(response["object_id"]), raw


def post_date(unix_ts: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(unix_ts), tz=MSK).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def post_text(post: dict[str, Any]) -> str:
    parts: list[str] = []
    text = (post.get("text") or "").strip()
    if text:
        parts.append(text)
    for attachment in post.get("attachments") or []:
        kind = attachment.get("type")
        if kind == "link":
            link = attachment.get("link") or {}
            title = (link.get("title") or "").strip()
            url = (link.get("url") or "").strip()
            if title or url:
                parts.append("Ссылка: " + " — ".join(item for item in (title, url) if item))
        elif kind == "photo":
            parts.append("[афиша/фото в посте]")
        elif kind == "video":
            parts.append("[видео в посте]")
        elif kind == "doc":
            parts.append("[документ в посте]")
    return "\n".join(parts).strip()


def normalize_post(post: dict[str, Any], owner_id: int) -> dict[str, Any] | None:
    text = post_text(post)
    if len(text) < 10:
        return None
    post_id = post.get("id")
    return {
        "id": post_id,
        "owner_id": owner_id,
        "url": f"https://vk.com/wall{owner_id}_{post_id}",
        "published_at": post_date(post.get("date")),
        "text": text,
        "likes": (post.get("likes") or {}).get("count"),
        "views": (post.get("views") or {}).get("count"),
        "is_pinned": bool(post.get("is_pinned")),
    }


def fetch_posts(token: str, group_id: int, limit: int) -> list[dict[str, Any]]:
    response = vk_call(
        "wall.get",
        token,
        owner_id=-abs(group_id),
        count=min(max(limit, 1), 100),
        filter="all",
    )
    items = (response or {}).get("items") or []
    normalized = []
    for item in items:
        post = normalize_post(item, -abs(group_id))
        if post:
            normalized.append(post)
    return normalized


class AdminSession:
    """Cookie-сессия редактора для POST /api/admin/imports/text."""

    def __init__(self, api_base: str) -> None:
        self.api_base = api_base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def login(self, login: str, password: str) -> None:
        body = json.dumps({"login": login, "password": password}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.api_base}/api/admin/login",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise VkError(f"Вход редактора не удался ({exc.code}): {detail}") from exc

    def import_text(self, text: str, url: str, published_at: str | None, is_demo: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "text": text[:20000],
            "url": url,
            "is_demo": is_demo,
        }
        if published_at:
            payload["published_at"] = published_at
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.api_base}/api/admin/imports/text",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with self.opener.open(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise VkError(f"Импорт не удался ({exc.code}): {detail}") from exc


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Сбор постов публичных сообществ VK и импорт черновиков в «Внеучебку».",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--groups", required=True, help="screen_name или id сообществ через запятую")
    parser.add_argument("--limit", type=int, default=20, help="постов с сообщества (1–100)")
    parser.add_argument(
        "--token",
        default=os.environ.get("VK_TOKEN") or os.environ.get("VK_SERVICE_TOKEN"),
        help="токен VK: сервисный ключ, ключ сообщества или пользовательский токен (или VK_TOKEN)",
    )
    parser.add_argument("--out", default="fixtures/vk/vk_posts.json", help="куда сохранить выгрузку")
    parser.add_argument("--import", dest="do_import", action="store_true", help="импортировать в backend")
    parser.add_argument("--api-base", default="http://127.0.0.1:8010", help="адрес backend")
    parser.add_argument("--editor-login", default=os.environ.get("CA_EDITOR_LOGIN"))
    parser.add_argument("--editor-password", default=os.environ.get("CA_EDITOR_PASSWORD"))
    parser.add_argument("--real", action="store_true", help="не помечать импорт как демо-данные")
    parser.add_argument("--sleep", type=float, default=0.4, help="пауза между запросами к VK, сек")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if not args.token:
        print(
            "Нет токена VK.\n"
            "Самый простой путь (без пароля и QR): dev.vk.com → ваше приложение →\n"
            "«Сервисный ключ доступа» → скопировать в VK_TOKEN.\n"
            "Если метод wall.get недоступен сервисному ключу — выпустите пользовательский\n"
            "токен standalone-приложения со scope `wall` либо ключ сообщества.\n"
            "Задайте VK_TOKEN в окружении (не коммитьте) или передайте --token.\n",
            file=sys.stderr,
        )
        return 2

    groups = [item.strip() for item in args.groups.split(",") if item.strip()]
    if not groups:
        print("Список сообществ пуст.", file=sys.stderr)
        return 2

    is_demo = not args.real
    collected: list[dict[str, Any]] = []
    try:
        for index, name in enumerate(groups):
            group_id, screen_name = resolve_group(args.token, name)
            posts = fetch_posts(args.token, group_id, args.limit)
            print(f"{screen_name}: {len(posts)} постов", file=sys.stderr)
            collected.extend(posts)
            if index < len(groups) - 1:
                time.sleep(args.sleep)
    except VkError as exc:
        print(f"Ошибка VK: {exc}", file=sys.stderr)
        return 1

    output = Path(args.out)
    output.write_text(
        json.dumps(
            {"groups": groups, "is_demo": is_demo, "collected_at": datetime.now(MSK).isoformat(), "posts": collected},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Выгружено постов: {len(collected)} → {output}", file=sys.stderr)

    if not args.do_import:
        print("Dry-run: в базу ничего не записано. Для импорта добавьте --import.", file=sys.stderr)
        return 0

    if not args.editor_login or not args.editor_password:
        print(
            "Для --import нужны учётные данные редактора: --editor-login/--editor-password "
            "или CA_EDITOR_LOGIN/CA_EDITOR_PASSWORD.",
            file=sys.stderr,
        )
        return 2

    session = AdminSession(args.api_base)
    try:
        session.login(args.editor_login, args.editor_password)
    except VkError as exc:
        print(f"Ошибка входа: {exc}", file=sys.stderr)
        return 1

    created = duplicates = failed = 0
    for post in collected:
        try:
            result = session.import_text(post["text"], post["url"], post["published_at"], is_demo)
        except VkError as exc:
            failed += 1
            print(f"  ! {post['url']}: {exc}", file=sys.stderr)
            continue
        if result.get("deduplicated"):
            duplicates += 1
        else:
            created += 1
        time.sleep(0.2)

    print(
        f"Импорт: создано {created}, дубликатов {duplicates}, ошибок {failed}. "
        f"Черновики ждут проверки в /admin.",
        file=sys.stderr,
    )
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
