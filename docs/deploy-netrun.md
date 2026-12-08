# Бесплатное размещение на Netrun

[Netrun Free](https://netrun.io/blog/besplatnyy-hosting-sayta-na-python) — не VPS: платформа запускает Docker-приложение, выдаёт HTTPS, сохраняет диск `/data` и будит сайт при обращении. Ноутбук для этого не нужен. Фоновая синхронизация во сне не выполняется.

Из каталога `C:\Users\Kozhra\Documents\PD\campus-assistant`:

```powershell
$py = 'C:\Users\Kozhra\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py 'C:\Users\Kozhra\Documents\PD\campus-assistant\scripts\package_netrun.py'
```

Копия SQLite создаётся через SQLite Backup API. Архив содержит данные проекта и хэши паролей редакторов; он предназначен для приватной загрузки в выбранный аккаунт, а не для GitHub или публичной ссылки. Архив не содержит локального `.env`, SSH-ключей и активных сессий редакторов. При выкладке поверх рабочей версии `/data/campus.db` не заменяется.

После входа в [Netrun](https://auth.netrun.io/login) создайте [ключ доступа](https://netrun.io/mcp/keys). Предоставьте его процессу локально или загрузите ZIP в личном кабинете. Вариант запуска в PowerShell с интерактивным вводом ключа:

```powershell
$secret = Read-Host 'Netrun access key' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $env:NETRUN_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    & 'C:\Users\Kozhra\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe' 'C:\Users\Kozhra\Documents\PD\campus-assistant\scripts\publish_netrun.py'
} finally {
    Remove-Item Env:NETRUN_API_KEY -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    $secret.Dispose()
}
```

`--check` проверяет только доступ и тариф. Без этого флага создаётся новый сайт только на Free и только если слот свободен; существующий одноимённый проект проверяется без обновления. При успешной публикации команда выводит URL календаря после проверки HTML, JS, базы и закрытого административного маршрута. При сбое смотрите журнал проекта в [кабинете](https://netrun.io/projects); не создавайте вторую копию наугад.

Для запуска агентом сохраните ключ локально в зашифрованном для текущего пользователя виде:

```powershell
Read-Host 'Netrun access key' -AsSecureString |
    ConvertFrom-SecureString |
    Set-Content -LiteralPath 'C:\Users\Kozhra\.dsh\netrun-campus.key.dpapi'
& 'C:\Users\Kozhra\Documents\PD\campus-assistant\scripts\publish_netrun.ps1' -Check
```

Без `-Check` этот же скрипт заново снимет актуальную копию базы и опубликует проект. Ключ не передаётся в аргументах командной строки и не добавляется в архив.

На Free фоновый импорт афиши выключен по умолчанию, чтобы при каждом пробуждении не опрашивать источники. Публикуется афиша из перенесённой базы; обновление расписания по запросу остаётся включённым. Можно установить `AGENDA_AUTO_SYNC=true`, но пока сайт спит, фоновой обработки всё равно не будет.

Откат публикации без удаления данных: в кабинете Netrun остановите проект и проверьте его новый статус. Локальный стенд эта публикация не отключает.
