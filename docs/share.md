# Публичный доступ для демонстрации

Сервис работает на этом компьютере, наружу отдаётся через Serveo. Поддомен
закреплён за SSH-ключом, поэтому **ссылка больше не меняется** при перезапуске
туннеля.

## Ссылка

```
https://vneuchebka-mp.serveousercontent.com/calendar?serveo-skip-browser-warning=true&group=261-338
```

- `serveo-skip-browser-warning=true` — убирает предупреждающую страницу Serveo;
- `group=261-338` — сразу выбирает группу, календарь открывается с расписанием;
- путь `/calendar`, а не корень: корень редиректит и теряет query-параметры.

## Что запущено

| Процесс | Порт | Назначение |
|---|---|---|
| `uvicorn app.main:app` | `127.0.0.1:8010` | API и собранный frontend |
| `ssh -R vneuchebka-mp:80:...` | — | публичный HTTPS-туннель |
| `cloudflared` | — | не используется: сеть блокирует порт 7844 |

Логи: `logs/uvicorn.out`, `logs/uvicorn.err`, `logs/serveo.out`, `logs/serveo.err`,
`logs/watchdog.log`. Актуальная ссылка — `logs/public-url.txt`.

## Поддомен

- Имя: `vneuchebka-mp` (просто `vneuchebka` уже занято другим пользователем).
- Ключ: `.ssh/serveo` (приватный) и `.ssh/serveo.pub` (публичный, добавлен в
  аккаунт Serveo).
- Бесплатный план отдаёт поддомен в зоне `serveousercontent.com`; зона
  `serveo.net` и отключение предупреждения — на платном плане.

## Watchdog

Задача планировщика **CampusAssistantShare** каждые 5 минут открывает публичную
ссылку:

- ссылка отвечает → запрос работает как keep-alive, туннель не засыпает;
- ссылка не отвечает → поднимает backend, перезапускает SSH-туннель с тем же
  поддоменом, ссылка остаётся прежней.

```powershell
schtasks /Query /TN "CampusAssistantShare"
schtasks /Run   /TN "CampusAssistantShare"
Get-Content logs\public-url.txt
schtasks /Delete /TN "CampusAssistantShare" /F
```

## Перезапуск после выключения ПК

```powershell
cd C:\Users\Kozhra\Documents\PD\campus-assistant
powershell -ExecutionPolicy Bypass -File scripts\share_public.ps1
```

Скрипт поднимет backend, туннель с закреплённым именем и напечатает ту же ссылку.

## Доступ редактора

Логин `editor`, пароль — в `C:\Users\Kozhra\Documents\PD\admin_credentials.txt`.
Пароль изменён с дефолтного; cookie сессии `Secure` + `HttpOnly`, вход ограничен
по частоте. **Не публикуйте пароль в общем чате.**

## Ограничения

- Ссылка живёт, пока компьютер включён и процессы запущены; сон ПК её остановит
  (watchdog поднимет после пробуждения).
- Бесплатный Serveo может менять правила и лимиты; если поддомен освободят,
  ссылку придётся заменить.
- Для приёмки на месяц нужен собственный сервер: `docs/deployment.md`.
