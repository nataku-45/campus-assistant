# API и модель данных

Базовый URL локального стенда: `http://127.0.0.1:8010`.
Все даты — ISO 8601 с часовым поясом Москвы (`+03:00`), кроме `date`-параметров (`YYYY-MM-DD`).
Ошибки возвращаются как `{"detail": "текст"}` или `{"detail": {"errors": [...]}}` с кодом 4xx.

## Публичные методы (без авторизации)

| Метод | Путь | Параметры |
|---|---|---|
| GET | `/api/health` | — |
| GET | `/api/groups` | `q` |
| GET | `/api/groups/{group_id}/schedule` | `from`, `to` (`YYYY-MM-DD`, по умолчанию текущая неделя) |
| GET | `/api/events` | `from`, `to`, `q`, `category`, `scope=campus\|city`, `time_unknown=true` |
| GET | `/api/events/page` | `from`, `to`, `q`, `category`, `scope`, `include_undated`, `upcoming`, `limit`, `offset` |
| GET | `/api/events/{event_id}` | — |
| GET | `/api/events/{event_id}/calendar.ics` | `occurrence_id` (необязательно; 422, если время не подтверждено) |
| GET | `/api/organizations` | `q`, `category` — полный каталог объединений |
| GET | `/api/organizations/{organization_id}` | карточка + опубликованные события |
| GET | `/api/partners` | внешние проекты и партнёры (9 позиций) |
| GET | `/api/projects` | `q` — актуальные проекты текущей витрины Мосполитеха |
| GET | `/api/conflicts` | `eventId`, `groupId`, `occurrence_id` (необязательно) |
| POST | `/api/planner/recommendations` | JSON: группа, период и предпочтения |

### `GET /api/organizations`

Официальный каталог: 20 объединений из DOCX-каталога (проверен 27.10.2026) плюс
4 профбюро факультетов, подтянутых из VK 18.11.2026. Поле `events` пустое
в списке и заполняется в карточке `/api/organizations/{id}`.

```json
[
  {
    "id": "org_3e91dc6cca",
    "name": "Объединенный совет обучающихся (ОСО)",
    "category": "общественная",
    "description": "Представляет интересы студентов, работает с администрацией…",
    "contact_url": "https://vk.ru/osomospolytech",
    "telegram_url": "https://t.me/osomospolytech",
    "join_info": "Активистом можно стать в любое время…",
    "source_url": "https://vk.ru/@afishamospolytech-vneuchebnaya-deyatelnost-moskovskogo-politeha",
    "verified_at": "2026-10-27T00:00:00+03:00",
    "events_count": 1,
    "events": []
  }
]
```

Категории: `общественная`, `творческая`, `спортивная`, `научная`.

### `GET /api/partners`

Внешние проекты и партнёры из раздела 7 каталога. Они не входят в каталог
объединений вуза и показываются отдельным списком. `is_broken` — ссылка не
работает на дату проверки; такие ссылки интерфейс не делает кликабельными.
Сейчас все 9 ссылок рабочие (у «Больше, чем блогер» адрес исправлен на
`vk.ru/morethantrip`), флаг остаётся на случай устаревания.

```json
[
  {
    "id": "prt_1a2b3c4d5e",
    "name": "Стартап как диплом",
    "role": "Карьера и предпринимательство",
    "url": "https://vk.ru/skd_russia",
    "status": "работает",
    "is_broken": false,
    "verified_at": "2026-10-27T00:00:00+03:00"
  },
  {
    "id": "prt_9f8e7d6c5b",
    "name": "Медиапроект «Больше, чем блогер»",
    "role": "Внешний проект",
    "url": "https://vk.ru/morethantrip",
    "status": "работает",
    "is_broken": false,
    "verified_at": "2026-10-27T00:00:00+03:00"
  }
]
```

### `GET /api/events`

`from`/`to` — даты; возвращаются события, чьи интервалы пересекаются с диапазоном.
`scope=campus` — Мосполитех, `scope=city` — Москва; без фильтра выдаются оба
раздела, сначала кампус. `category` фильтрует категории, например `Концерты`
или `МЧС`. В ответе есть поле `scope`. События без известной даты запрашиваются
отдельно с `time_unknown=true` (параметры `from`/`to` игнорируются). Если известна
дата, но не время, `all_day=true` означает точность до дня; `end_at`, если
задан для такого события, обозначает исключительную верхнюю границу.

```json
[
  {
    "id": "evt_f6078cfbce",
    "title": "Турнир по шахматам",
    "summary": "Открытый турнир для студентов, подходит новичкам.",
    "description": null,
    "format": "Очно",
    "location": "Корпус ЛК, 3 этаж, ауд. 314",
    "registration_url": null,
    "status": "published",
    "is_demo": true,
    "updated_at": "2026-11-18T00:37:27+03:00",
    "organization": {"id": "org_0ff826928c", "name": "Научное общество", "category": "наука"},
    "source": {
      "id": "src_7513f40189",
      "kind": "fixture",
      "url": "https://example.org/demo/chess-tournament",
      "retrieved_at": "2026-11-18T00:37:27+03:00",
      "published_at": null
    },
    "certificate": {"status": "confirmed_no", "eligibility": null, "issuer": null,
                    "verified_at": "2026-11-18T00:37:27+03:00", "note": "..."},
    "occurrences": [
      {"id": "occ_c2672d0b32", "start_at": "2026-11-16T10:00:00+03:00", "end_at": "2026-11-16T11:30:00+03:00",
       "all_day": false, "time_unknown": false, "timezone": "Europe/Moscow"}
    ]
  }
]
```

`status`: `published` | `postponed` | `cancelled`. `certificate.status`: `confirmed_yes` |
`confirmed_no` | `unknown`. Поля могут быть `null` — клиент обязан это обрабатывать.

### `GET /api/events/page`

Возвращает `{items, total, categories}`. `limit` — от 1 до 60 (по умолчанию 30),
`offset` — число пропущенных карточек. События отсортированы по началу первого
сеанса в выбранном диапазоне; анонсы без даты идут последними и включаются
для кампуса только при `include_undated=true`. `upcoming=true` исключает уже
завершившиеся сеансы. `categories` доступны для текущего поиска и периода,
до применения фильтра `category`.

### `GET /api/groups/{id}/schedule`

Пары берутся из открытого сервиса расписания вуза `rasp.dmami.ru`
(адаптер `backend/app/integrations/mospolytech.py`). Если данные группы старше
`SCHEDULE_FRESH_HOURS` (24 ч), сервер сам обновляет их при запросе
(`SCHEDULE_AUTO_SYNC=true`); при недоступности источника возвращается то, что
сохранено, с честным `synced_at`. `source` показывает происхождение данных.
`state`: `ready`, `unavailable`, `stale` или `outside_coverage`. `coverage_from`
и `coverage_to` — включительные даты подтверждённого снимка. У старых импортов
без сохранявшихся границ одних строк занятий недостаточно для проверки.

```json
{
  "group": {"id": "group_261_338", "code": "261-338", "faculty": null,
            "schedule_synced_at": "2026-11-18T00:42:12+03:00"},
  "classes": [
    {"id": "cls_f9960c4d7b", "subject": "Введение в программирование",
     "start_at": "2026-11-16T10:40:00+03:00", "end_at": "2026-11-16T12:10:00+03:00",
     "room": "Пр2662, Пр2668", "kind": "Лаб. работа"}
  ],
  "synced_at": "2026-11-18T00:42:12+03:00",
  "source": "https://rasp.dmami.ru (261-338)",
  "state": "ready",
  "coverage_from": "2026-09-01",
  "coverage_to": "2026-12-31"
}
```

### `GET /api/conflicts`

При `occurrence_id` проверяется конкретный сеанс. Без параметра сохраняется
проверка всех сеансов карточки. Тот же идентификатор можно передать при скачивании `.ics`.

```json
{
  "event_id": "evt_f6078cfbce",
  "group_id": "group_261_338",
  "state": "conflict",
  "overlaps": [
    {"class_id": "cls_f9960c4d7b", "subject": "Линейная алгебра", "room": "ГК «Холл», ГК",
     "start_at": "2026-11-16T09:00:00+03:00", "end_at": "2026-11-16T10:30:00+03:00",
     "overlap_minutes": 30}
  ],
  "schedule_synced_at": "2026-11-18T00:37:27+03:00",
  "schedule_state": "ready",
  "coverage_from": "2026-09-01",
  "coverage_to": "2026-12-31",
  "message": "Мероприятие пересекается с 2 парами"
}
```

`state`: `conflict` | `no_conflict` | `cannot_check`. `cannot_check` — нет группы,
расписание не загружено/устарело, дата вне его покрытия, неизвестно начало события
или окончание проверено только по оценке без пересечений.
`no_conflict` возможен только когда известны оба конца интервала и расписание
подтверждено на даты сеанса. Интервалы полуоткрытые: событие 10:40 при паре до
10:40 конфликта не даёт.

Если известно только начало, сервис считает окончание по оценке
`EVENT_DEFAULT_DURATION_MINUTES` (по умолчанию 120 минут) и возвращает
`estimated_end: true`, `assumed_duration_minutes: 120`. Оценка не пишется в БД.
Если по оценке есть пересечение — `state: "conflict"` с пометкой «по оценке» и
`overlaps[].kind` (`overlap` | `ongoing` | `tight`); если пересечений нет —
`state: "cannot_check"` с текстом «пересечений за это время нет, но полная
проверка невозможна». Зелёного `no_conflict` для оценки не бывает.
`overlaps[].gap_minutes` показывает зазор для `tight`-конфликта.

### `POST /api/planner/recommendations`

Подбор предстоящих сеансов без пересечения с парами. `from` и `to` включительны
по Москве, от 1 до 31 дня. Полный период проверяется по официальной сетке
расписания; при её недоступности можно использовать свежую выгрузку из
`fixtures/` внутри её границ. Пробел между строками локальной БД сам по себе
не подтверждает отсутствие пар. Минимальный запрос:

```json
{"group_id":"group_261_338","from":"2026-11-23","to":"2026-11-29"}
```

Необязательные поля: `scope` (`all`, `campus`, `city`), `timing` (`any`, `window`,
`after_classes`, `free_day`), `categories` (список предпочтений), `query` (тема,
до 240 символов), `limit` (1–20, по умолчанию 10), `use_ai` (по умолчанию `false`).
`timing` и `categories` учитываются при упорядочивании, а `scope` ограничивает
афишу. Если `query` пуст после удаления пробелов, возвращается общий подбор.
Непустой `query` ограничивает результат тематическими совпадениями. Если среди
сеансов, проверенных по расписанию, их нет, `recommendations` будет пустым:
мероприятия на другие темы не подставляются.

Ответ содержит `schedule_state` (`ready`, `unavailable`, `stale`, `outside_coverage`),
`schedule_synced_at`, `schedule_source`, `ai_state` (`not_requested`, `used`, `fallback`),
`message`, счётчики исключённых сеансов `excluded.{conflict,unverified}`, число
рекомендаций с оценкой окончания `estimated` и список `recommendations`. Каждый
вариант содержит `event`, один подходящий `occurrence`, `timing` (`window`,
`after_classes`, `free_day`, `before_classes`), `reason`, `score` и
`estimated_end` (для событий без времени окончания).
Внешний ИИ вызывается только при `use_ai=true`, непустом `query` и наличии
кандидатов, уже проверенных по расписанию. Внешней модели отправляются тема,
названия и короткие публичные описания событий, но не группа и не расписание.
`ai_state=used` означает, что модель проверила соответствие теме (в том числе
если не нашла совпадений); `fallback` — что вместо неё использован поиск по
словам; `not_requested` — что обращения к ИИ не было. ИИ не может добавить
сеанс, не проверенный сервером. Для совпадений от ИИ сервер сверяет цитату
с названием или описанием. За один запрос ИИ проверяет до 120 кандидатов;
для остальных используется поиск по словам с учётом русских словоформ.

## Редакторские методы (cookie-сессия)

Вход: `POST /api/admin/login` `{"login": "editor", "password": "..."}` → ставит HttpOnly cookie
`ca_session`. Все дальнейшие запросы — с этой cookie. Без неё — `401`, без роли — `403`.

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/admin/logout` | завершить сессию |
| GET | `/api/admin/me` | текущий редактор |
| GET | `/api/admin/drafts` | `status`, `limit` |
| GET | `/api/admin/drafts/{id}` | черновик + текст источника |
| PATCH | `/api/admin/drafts/{id}` | `{"fields": {...}, "note": "..."}` |
| POST | `/api/admin/drafts/{id}/approve` | опубликовать (422 со списком причин) |
| POST | `/api/admin/drafts/{id}/reject` | `{"note": "..."}` |
| GET | `/api/admin/events` | `q`, `limit` (включая черновики и отменённые) |
| GET | `/api/admin/events/{id}` | карточка для редактора |
| PATCH | `/api/admin/events/{id}` | поля, `start_at`, `end_at`, `time_unknown`, `status` |
| PUT | `/api/admin/events/{id}/certificate` | статус справки |
| POST | `/api/admin/imports/text` | `{"text", "url", "published_at", "is_demo"}` |
| POST | `/api/admin/imports/poster` | multipart: `file`, `caption`, `is_demo` |
| POST | `/api/admin/imports/by-url` | `{"url"}` (SSRF-защита) |
| POST | `/api/admin/schedules/sync` | `{"group_code", "provider": "dmami"|"fixture", "source_file"}` — только admin |
| GET | `/api/admin/imports/jobs` | журнал импорта |
| GET | `/api/admin/audit-log` | журнал действий |
| GET | `/api/admin/sources/{id}/image` | исходная афиша |

### Черновик

```json
{
  "id": "drf_90790a591c",
  "status": "needs_review",
  "source_id": "src_c737526da2",
  "source": {"id": "src_c737526da2", "kind": "post", "url": null,
             "retrieved_at": "...", "published_at": null},
  "extraction": {
    "title": {"value": "Хакатон", "evidence": "Хакатон ..."},
    "start_at": {"value": null, "evidence": null},
    "end_at": {"value": null, "evidence": null},
    "registration_deadline": {"value": null, "evidence": null},
    "location": {"value": null, "evidence": null},
    "organizer": {"value": null, "evidence": null},
    "eligibility": {"value": null, "evidence": null},
    "format": {"value": null, "evidence": null},
    "registration_url": {"value": null, "evidence": null},
    "certificate_mentioned_in_source": {"value": null, "evidence": null},
    "summary": {"value": "...", "evidence": "..."}
  },
  "confidence_flags": ["missing:start_at", "needs_review"],
  "manually_edited": false,
  "review_note": null,
  "source_text": "исходный текст",
  "image_url": "/api/admin/sources/src_.../image",
  "deduplicated": false
}
```

Редактируемые поля: `title, start_at, end_at, registration_deadline, location, organizer,
eligibility, format, registration_url, certificate_mentioned_in_source, summary`.
После правки статус снова `needs_review`, `manually_edited=true`.

Публикация требует: `title`, `location`, распознаваемые `start_at`/`end_at`
(или время, помеченное как неизвестное). Иначе — `422 {"detail": {"errors": [...]}}`.

### Справка

```json
{"status": "confirmed_yes", "eligibility": "Студенты МосПолитеха",
 "issuer": "Организатор", "evidence_source_id": "src_...", "note": "подтверждено письмом"}
```

`confirmed_yes`/`confirmed_no` требуют `evidence_source_id` **или** непустой `note`,
иначе `422`. `unknown` — честное «не подтверждено».

### Импорт

`POST /api/admin/imports/text` возвращает черновик. Повторный импорт того же текста
не создаёт дубликат: возвращается существующий черновик с `deduplicated: true`.
Если `LLM_API_KEY` не задан, черновик создаётся с пустыми полями, статусом
`needs_review` и `confidence_flags: ["ai_unavailable"]` — редактор заполняет вручную.

## Формат расписания (согласованный экспорт)

CSV с разделителем `;` или `,`, колонки: `group;subject;date;start;end;room;kind`
(даты `YYYY-MM-DD` или `DD.MM.YYYY`, время `HH:MM`). JSON:
`{"classes": [{"group": "...", "subject": "...", "date": "...", "start": "...", "end": "...", "room": "...", "kind": "..."}]}`.

Файлы лежат в `fixtures/`; `POST /api/admin/schedules/sync` перечитывает файл,
заменяет пары группы за период и обновляет `synced_at`. Для реального расписания
используется `provider: "dmami"` (см. выше); CSV-режим остаётся запасным путём,
если сервис вуза недоступен.

## Демонстрационные данные

Демо-режим отключён (`DEMO_DATA_ENABLED=false`), демо-события удалены. На стенде
только события из постов ВК с `is_demo: false` и ссылкой на первоисточник.
Поле `is_demo` осталось в контракте: если демо-режим включат для обучения, такие
карточки будут подписаны «демонстрационные данные» и не выдадут себя за анонс вуза.
Очистка демо-данных: `python scripts/purge_demo.py --apply`.

Реальное расписание при этом настоящее и приходит из `rasp.dmami.ru`.
