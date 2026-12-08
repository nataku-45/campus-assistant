"""Безопасная загрузка внешних публикаций (защита от SSRF) и извлечение текста."""
from __future__ import annotations

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from ..config import settings


class SourceFetchError(ValueError):
    pass


class _TextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
        if tag in {"p", "br", "div", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        if tag in {"p", "div", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def _is_public_ip(host: str) -> bool:
    infos = socket.getaddrinfo(host, None)
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            return False
    return True


def validate_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise SourceFetchError("Разрешены только http(s)-ссылки")
    host = parsed.hostname
    if not host:
        raise SourceFetchError("В ссылке не указан домен")
    if settings.allowed_import_hosts and host.lower() not in settings.allowed_import_hosts:
        raise SourceFetchError(f"Домен {host} не входит в разрешённый список IMPORT_ALLOWED_HOSTS")
    try:
        if not _is_public_ip(host):
            raise SourceFetchError("Ссылка указывает на внутренний или непубличный адрес")
    except socket.gaierror as exc:
        raise SourceFetchError("Не удалось разрешить имя домена") from exc
    return parsed.geturl()


def fetch_text(url: str) -> tuple[str, str]:
    """Возвращает (канонический_url, текст). Редиректы проверяются отдельно."""
    current = validate_url(url)
    for _ in range(4):
        try:
            response = httpx.get(
                current,
                timeout=settings.import_timeout_seconds,
                follow_redirects=False,
                headers={"User-Agent": "CampusAssistant/1.0 (+editorial import)"},
            )
        except httpx.HTTPError as exc:
            raise SourceFetchError(f"Не удалось загрузить страницу: {exc.__class__.__name__}") from exc

        if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location", "")
            if not location:
                raise SourceFetchError("Редирект без адреса назначения")
            current = validate_url(str(httpx.URL(current).join(location)))
            continue

        if response.status_code != 200:
            raise SourceFetchError(f"Источник ответил кодом {response.status_code}")

        content_type = response.headers.get("content-type", "")
        if not any(kind in content_type for kind in ("text/html", "text/plain", "application/xhtml")):
            raise SourceFetchError(f"Неподдерживаемый тип содержимого: {content_type or 'неизвестен'}")

        if len(response.content) > settings.import_max_bytes:
            raise SourceFetchError("Страница больше допустимого размера")

        if "html" in content_type:
            parser = _TextExtractor()
            parser.feed(response.text)
            text = "".join(parser.parts)
        else:
            text = response.text

        normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        if len(normalized) < 20:
            raise SourceFetchError("На странице не нашлось текста публикации")
        return current, normalized[:20000]

    raise SourceFetchError("Слишком много перенаправлений")
