# Запускает ssh-туннель Serveo в фоне и держит его до закрытия стандартного ввода.
# Применяется для процесса, стартованного с stdout/stderr, перенаправленными в файлы:
# ssh в этом случае ждёт EOF на stdin ровно один раз, этот скрипт отдаёт ему живой stdin.
# Использование: powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File scripts\run_tunnel.ps1

$root = Split-Path -Parent $PSScriptRoot
$ssh  = "C:\WINDOWS\System32\OpenSSH\ssh.exe"
$key  = Join-Path $root ".ssh\serveo"
$sub  = "vneuchebka-mp"
$log  = Join-Path $root "logs\tunnel-$(Get-Date -Format yyyyMMdd-HHmmss).out"

$p = Start-Process -FilePath $ssh -NoNewWindow -PassThru -RedirectStandardOutput $log -ArgumentList @(
    "-i", $key,
    "-o", "StrictHostKeyChecking=no",
    "-o", "UserKnownHostsFile=NUL",
    "-o", "LogLevel=ERROR",
    "-o", "ConnectTimeout=20",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ExitOnForwardFailure=yes",
    "-R", "${sub}:80:127.0.0.1:8010",
    "serveo.net"
)
$p.Id | Set-Content (Join-Path $root "logs\serveo.pid")

# Блокируемся, пока ssh жив: чей-то stdin открыт, ssh его не читает.
while (-not $p.HasExited) { Start-Sleep -Seconds 5 }
