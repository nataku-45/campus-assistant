# Watchdog публичного туннеля.
# Каждые 5 минут: проверяет ссылку (это ещё и keep-alive трафик),
# при обрыве перезапускает backend/туннель и обновляет logs/public-url.txt.
# Запускается планировщиком CampusAssistantShare.

$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$python = "C:\Users\Kozhra\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
$ssh = "C:\WINDOWS\System32\OpenSSH\ssh.exe"
$key = Join-Path $root ".ssh\serveo"
$subdomain = "vneuchebka-mp"
$urlFile = Join-Path $logs "public-url.txt"

function Get-ShareUrl {
    if (-not (Test-Path $urlFile)) { return $null }
    $value = (Get-Content $urlFile -Raw).Trim()
    if ($value -match "^https://") { return $value }
    return $null
}

function Test-ShareUrl([string]$url) {
    if (-not $url) { return $false }
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 20
        return ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400)
    } catch {
        return $false
    }
}

$current = Get-ShareUrl
if (Test-ShareUrl $current) {
    # Туннель жив: запрос выше уже сгенерировал трафик и не дал ему заснуть.
    exit 0
}

# 1. Backend
$listening = Get-NetTCPConnection -LocalPort 8010 -State Listen
if (-not $listening) {
    Start-Process -FilePath $python `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1") `
        -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "uvicorn.out") `
        -RedirectStandardError (Join-Path $logs "uvicorn.err")
    Start-Sleep -Seconds 8
}

# 2. Туннель
Get-Process ssh -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1
Start-Process -FilePath $ssh `
    -ArgumentList @("-i", $key, "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3", "-o", "TCPKeepAlive=yes", "-o", "ExitOnForwardFailure=yes", "-R", "${subdomain}:80:127.0.0.1:8010", "serveo.net") `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logs "serveo.out") `
    -RedirectStandardError (Join-Path $logs "serveo.err")

for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    $out = Get-Content (Join-Path $logs "serveo.out") -Raw
    if ($out -match "https://[a-z0-9-]+\.serveousercontent\.com") {
        $base = $Matches[0]
        $share = "$base/calendar?serveo-skip-browser-warning=true&group=261-338"
        $share | Set-Content $urlFile -Encoding UTF8
        Add-Content (Join-Path $logs "watchdog.log") "$(Get-Date -Format s) restart -> $share"
        exit 0
    }
}

Add-Content (Join-Path $logs "watchdog.log") "$(Get-Date -Format s) restart FAILED"
exit 1
