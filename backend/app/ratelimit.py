"""Простое ограничение частоты запросов в памяти процесса.

Для одного стенда этого достаточно; при нескольких воркерах лимит общий не будет —
это осознанное ограничение четырёхнедельного релиза (см. docs/deployment.md).
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def _client_key(request: Request, scope: str) -> str:
    client = request.client.host if request.client else "unknown"
    return f"{scope}:{client}"


def check_limit(request: Request, *, limit: int, scope: str, window_seconds: int = 60) -> None:
    now = time.monotonic()
    bucket = BUCKETS[_client_key(request, scope)]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много запросов. Попробуйте через минуту.",
        )
    bucket.append(now)


def public_limit(limit: int):
    async def dependency(request: Request) -> None:
        check_limit(request, limit=limit, scope="public")

    return dependency
