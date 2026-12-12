# Развёртывание и эксплуатация

## 1. Требования к серверу

- Linux, 2 vCPU / 2 ГБ RAM (при 30 участниках и нагрузочном тесте до 50 RPS).
- Docker 24+ и Docker Compose v2, домен, указывающий на сервер (A-запись).
- Открытые порты 80 и 443 (для Caddy).

## 2. Первый запуск

```bash
git clone <repo> campus-assistant && cd campus-assistant
cp .env.example .env
# отредактируйте .env: SEED_ADMIN_PASSWORD, DOMAIN, COOKIE_SECURE=true
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:8080/api/health
```

`/api/health` возвращает `{"status":"ok","database":"ok","ai_configured":<bool>}`.
Проверка встроена в `HEALTHCHECK` контейнера.

## 3. HTTPS

```bash
echo "DOMAIN=campus.example.ru" >> .env
docker compose --profile https up -d
```

Caddy получает сертификат Let's Encrypt автоматически и проксирует запросы в
`app:8000`. Для HTTPS обязательно `COOKIE_SECURE=true` в `.env` — иначе cookie
сессии не будет передаваться по защищённому соединению.

Проверка после выпуска:

```bash
curl -I https://campus.example.ru
curl -fsS https://campus.example.ru/api/health
```

## 4. Переменные окружения

| Переменная | Назначение |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:pass@db:5432/campus` (в compose задаётся автоматически) |
| `SEED_ADMIN_LOGIN`, `SEED_ADMIN_PASSWORD` | первый редактор при пустой БД |
| `COOKIE_SECURE` | `true` на HTTPS |
| `SESSION_TTL_HOURS` | срок жизни сессии редактора (по умолчанию 12 ч) |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | мультимодальный ИИ; без ключа — ручной режим |
| `SCHEDULE_PROVIDER` | `dmami` (реальное расписание) или `fixture` |
| `SCHEDULE_AUTO_SYNC` | догружать расписание выбранной группы по запросу |
| `AGENDA_AUTO_SYNC` | фоновый импорт афиши при старте сервера, по умолчанию `true` |
| `AGENDA_SYNC_INTERVAL_MINUTES` | интервал опроса источников (60 минут; минимум 5) |
| `VK_TOKEN` | необязательный токен для структурированных событий через официальный VK API |
| `IMPORT_ALLOWED_HOSTS` | белый список доменов для импорта по ссылке |
| `DEMO_DATA_ENABLED` | демонстрационные события; на реальном стенде `false` |
| `EVENT_DEFAULT_DURATION_MINUTES` | оценка длительности события без времени окончания (по умолчанию 120 минут; помечается в API и интерфейсе) |

Секреты хранятся только в `.env` и переменных окружения. В репозитории их нет;
`campus.db`, `media/` и `.env` исключены через `.gitignore`.

## 5. Резервное копирование

```bash
# Дамп базы
docker compose exec -T db pg_dump -U campus campus > backup-$(date +%F).sql

# Восстановление в чистую базу
docker compose exec -T db psql -U campus -d campus < backup-2026-12-01.sql
```

Загруженные афиши лежат в том `media`:

```bash
docker run --rm -v campus-assistant_media:/data -v "$PWD":/backup alpine \
  tar czf /backup/media-$(date +%F).tar.gz -C /data .
```

Рекомендуемый график: ежедневный дамп в 03:00 (cron), хранение 14 дней,
ежемесячная проверка восстановления на тестовой базе.

## 6. Обновление без потери данных

```bash
git pull
docker compose build app
docker compose up -d app
docker compose logs --tail=50 app
```

Схема создаётся идемпотентно при старте. Если меняется модель данных, добавьте
миграцию Alembic до выката — `create_all()` не изменяет существующие таблицы.

## 7. Мониторинг и журналы

- `docker compose logs -f app` — журнал приложения (без секретов: ключи и пароли
  не логируются).
- `/api/health` — для внешнего монитора (Uptime Kuma, Zabbix).
- Журнал импорта: `GET /api/admin/imports/jobs`; журнал действий:
  `GET /api/admin/audit-log`.
- Ошибки ИИ не ломают каталог: при сбое провайдера публикуются уже проверенные
  события, новые извлечения останавливаются с понятной ошибкой.

## 8. Регламент на случай сбоя

| Сбой | Действие |
|---|---|
| Недоступен `rasp.dmami.ru` | Календарь работает на последних сохранённых парах; конфликт показывается как `cannot_check` после 14 дней без обновления. Администратор может загрузить согласованный CSV (`provider=fixture`). |
| Недоступен ИИ | Импорт продолжает работать: черновик создаётся пустым, редактор заполняет вручную. |
| Упал контейнер | `docker compose up -d app`, затем проверка `/api/health` и восстановление из дампа при повреждении БД. |
| Подбор пароля в админку | Встроенный лимит 20 попыток/мин на IP; при инциденте сменить пароль и проверить `audit_log`. |

## 9. Ограничения текущей реализации

- Ограничение частоты запросов хранится в памяти процесса — при масштабировании
  на несколько воркеров нужен общий счётчик (Redis).
- Автоимпорт запускается в одном экземпляре backend (штатный Compose). При
  масштабировании оставьте `AGENDA_AUTO_SYNC=true` только на одном экземпляре
  или отключите цикл везде и вызывайте `python -m app.services.agenda` из
  `backend/` по cron в одном процессе. Проверка без записи: `--dry-run`.
  Статусы источников видны как задания `agenda:*` в журнале импорта.
- `PUBLIC API` не кешируется; при росте нагрузки добавьте кеш на `/api/events`.

## Перезапуск после перезагрузки VPS

Caddy живёт в отдельном контейнере `hostkey-happ-caddy-1` вне compose проекта.
Чтобы сайт поднимался автоматически после ребута, у контейнера должна быть политика перезапуска:

```bash
docker update --restart unless-stopped hostkey-happ-caddy-1
docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' hostkey-happ-caddy-1
```

Без этого после перезагрузки сервера порты 80/443 остаются закрытыми, хотя приложение и база работают.