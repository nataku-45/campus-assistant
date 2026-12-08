# Запускает backend и публичный туннель Serveo, печатает ссылку.
# Использование: powershell -ExecutionPolicy Bypass -File scripts\share_public.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$python = "C:\Users\Kozhra\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if (-not (Test-Path $python)) { throw "Не найден Python: $python" }

$ssh = "C:\WINDOWS\System32\OpenSSH\ssh.exe"
if (-not (Test-Path $ssh)) { throw "Не найден ssh.exe" }

$key = Join-Path $root ".ssh\serveo"
if (-not (Test-Path $key)) { throw "Не найден ключ Serveo: $key" }
$subdomain = "vneuchebka-mp"

# 1. Backend
$listening = Get-NetTCPConnection -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    Write-Host "Запускаю backend на 127.0.0.1:8010..."
    Start-Process -FilePath $python `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1") `
        -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "uvicorn.out") `
        -RedirectStandardError (Join-Path $logs "uvicorn.err")
    Start-Sleep -Seconds 8
} else {
    Write-Host "Backend уже слушает 8010 (pid $($listening.OwningProcess))"
}

try {
    $health = Invoke-WebRequest -Uri "http://127.0.0.1:8010/api/health" -UseBasicParsing -TimeoutSec 10
    Write-Host "Health: $($health.Content)"
} catch {
    throw "Backend не отвечает: $($_.Exception.Message)"
}

# 2. Туннель (перезапускаем, чтобы получить свежий URL)
Get-Process ssh -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

Write-Host "Запускаю туннель Serveo..."
Start-Process -FilePath $ssh `
    -ArgumentList @("-i", $key, "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3", "-o", "TCPKeepAlive=yes", "-o", "ExitOnForwardFailure=yes", "-R", "${subdomain}:80:127.0.0.1:8010", "serveo.net") `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logs "serveo.out") `
    -RedirectStandardError (Join-Path $logs "serveo.err")

$url = $null
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 2
    $out = Get-Content (Join-Path $logs "serveo.out") -Raw -ErrorAction SilentlyContinue
    if ($out -match "https://[a-z0-9-]+\.serveousercontent\.com") {
        $url = $Matches[0]
        break
    }
}

if (-not $url) { throw "Не удалось получить URL туннеля. Смотрите logs/serveo.err" }

$share = "$url/calendar?serveo-skip-browser-warning=true&group=261-338"
$share | Set-Content (Join-Path $logs "public-url.txt") -Encoding UTF8

Write-Host ""
Write-Host "Публичная ссылка:" -ForegroundColor Green
Write-Host $share
Write-Host ""
Write-Host "Ссылка меняется при каждом перезапуске туннеля."
