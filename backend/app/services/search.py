"""Поиск по тексту без зависимости от регистра в конкретной СУБД.

SQLite не умеет регистронезависимый LIKE для кириллицы, поэтому поиск по
названиям и описаниям выполняем в Python — на объёмах каталога это дешево и
работает одинаково в SQLite и PostgreSQL.
"""
from __future__ import annotations


def matches(query: str | None, *values: str | None) -> bool:
    if not query or not query.strip():
        return True
    needle = query.strip().casefold()
    return any(needle in (value or "").casefold() for value in values)
