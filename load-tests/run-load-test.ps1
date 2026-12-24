#requires -Version 5.1
<#
.SYNOPSIS
    Поднимает нагрузочный стенд: отдельная БД, backend без агрегатора, данные и k6.

.EXAMPLE
    .\run-load-test.ps1
    .\run-load-test.ps1 -Users 100 -Updates 1000000
    .\run-load-test.ps1 -Script smoke.js -SkipBuild -NoReset
#>
param(
    [int]$Users = 50,
    [int]$TripsPerUser = 20,
    [int]$Updates = 200000,
    [int]$Days = 365,
    [int]$Port = 8080,
    [string]$Script = 'load.js',
    [string]$Database = 'spb_transit_load',
    [string]$K6Image = 'grafana/k6:latest',
    [switch]$NoReset,
    [switch]$SkipBuild,
    [switch]$Short
)

$ErrorActionPreference = 'Stop'

$loadDir = $PSScriptRoot
$root = Split-Path -Parent $loadDir
$backend = Join-Path $root 'backend'
$resultsDir = Join-Path $loadDir 'results'
$container = 'spb-transit-postgres'

New-Item -ItemType Directory -Force -Path $resultsDir | Out-Null

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker не найден. Установите Docker Desktop и повторите запуск.'
}

function Read-DotEnv([string]$path) {
    $values = @{}
    if (Test-Path $path) {
        Get-Content $path | ForEach-Object {
            if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
                $values[$matches[1]] = $matches[2].Trim('"').Trim("'")
            }
        }
    }
    return $values
}

$dotenv = Read-DotEnv (Join-Path $root '.env')

function Get-EnvValue([string]$name, [string]$fallback) {
    if ($dotenv.ContainsKey($name) -and $dotenv[$name]) { return $dotenv[$name] }
    return $fallback
}

$pgUser = Get-EnvValue 'POSTGRES_USER' 'spb_app'
$pgPort = Get-EnvValue 'POSTGRES_PORT' '5432'
$dbUser = Get-EnvValue 'DB_USER' $pgUser
$dbPassword = Get-EnvValue 'DB_PASSWORD' 'spb_app'

function Invoke-Docker([string[]]$arguments) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker @arguments
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($exitCode -ne 0) {
        throw "docker $($arguments -join ' ') завершился с кодом $exitCode"
    }
}

function Test-PostgresReady {
    $output = & docker exec $container pg_isready -U $pgUser -d postgres 2>$null
    return [bool]($output -match 'accepting connections')
}

function Test-Health([int]$port) {
    try {
        $response = Invoke-RestMethod -Uri "http://localhost:$port/actuator/health" -TimeoutSec 2
        return $response.status -eq 'UP'
    } catch {
        return $false
    }
}

function Test-DatabaseExists([string]$name) {
    $output = & docker exec $container psql -U $pgUser -d postgres -tAc `
        "SELECT 1 FROM pg_database WHERE datname = '$name'" 2>$null
    return (($output | Out-String).Trim() -eq '1')
}

$app = $null
$appPid = $null

try {
    Write-Host '[1/6] PostgreSQL через docker compose...'
    Invoke-Docker @('compose', '-f', (Join-Path $root 'docker-compose.yml'), 'up', '-d', 'postgres')

    $deadline = (Get-Date).AddSeconds(60)
    while (-not (Test-PostgresReady)) {
        if ((Get-Date) -gt $deadline) { throw 'PostgreSQL не поднялся за 60 секунд' }
        Start-Sleep -Seconds 2
    }

    Write-Host '[2/6] Подготовка базы данных...'
    if ((Test-DatabaseExists $Database) -and -not $NoReset) {
        Write-Host "      Пересоздаю $Database"
        Invoke-Docker @('exec', $container, 'psql', '-U', $pgUser, '-d', 'postgres', '-c',
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$Database' AND pid <> pg_backend_pid()") | Out-Null
        Invoke-Docker @('exec', $container, 'psql', '-U', $pgUser, '-d', 'postgres', '-c',
            "DROP DATABASE IF EXISTS $Database") | Out-Null
    }

    if (-not (Test-DatabaseExists $Database)) {
        Invoke-Docker @('exec', $container, 'psql', '-U', $pgUser, '-d', 'postgres', '-c',
            "CREATE DATABASE $Database") | Out-Null
    }

    if (Test-Health $Port) {
        throw "Порт $Port уже занят запущенным приложением. Укажите другой -Port."
    }

    Write-Host '[3/6] Сборка backend...'
    if (-not $SkipBuild) {
        Push-Location $backend
        try {
            & .\mvnw.cmd -q '-Dmaven.test.skip=true' package
            if ($LASTEXITCODE -ne 0) { throw 'Сборка backend завершилась с ошибкой' }
        } finally {
            Pop-Location
        }
    }

    $jar = Get-ChildItem (Join-Path $backend 'target\*.jar') |
        Where-Object { $_.Name -notlike '*.original' } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $jar) { throw 'Не найден jar. Запустите без -SkipBuild.' }

    Write-Host "[4/6] Запуск backend на порту $Port..."
    $env:DB_URL = "jdbc:postgresql://localhost:$pgPort/$Database"
    $env:DB_USER = $dbUser
    $env:DB_PASSWORD = $dbPassword
    $env:APP_AGGREGATOR_ENABLED = 'false'
    $env:APP_DEMO_USER_ENABLED = 'false'
    $env:SERVER_PORT = "$Port"

    $appLog = Join-Path $resultsDir 'app.log'
    $appErr = Join-Path $resultsDir 'app.err.log'
    Remove-Item $appLog, $appErr -ErrorAction SilentlyContinue

    $app = Start-Process -FilePath 'java' `
        -ArgumentList @('-jar', $jar.FullName) `
        -WorkingDirectory $backend `
        -RedirectStandardOutput $appLog `
        -RedirectStandardError $appErr `
        -PassThru -WindowStyle Hidden

    $deadline = (Get-Date).AddSeconds(120)
    while (-not (Test-Health $Port)) {
        if ($app.HasExited) {
            $tail = Get-Content $appLog -Tail 20 -ErrorAction SilentlyContinue
            throw "Приложение завершилось при старте. Лог: $appLog`n$($tail -join "`n")"
        }
        if ((Get-Date) -gt $deadline) { throw "Приложение не поднялось за 120 секунд. Лог: $appLog" }
        Start-Sleep -Seconds 2
    }

    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    $appPid = if ($listener) { [int]$listener.OwningProcess } elseif ($app) { $app.Id } else { $null }

    Write-Host '[5/6] Загрузка тестовых данных...'
    $seedFile = Join-Path $loadDir 'data\seed-load.sql'
    Invoke-Docker @('cp', $seedFile, "${container}:/tmp/seed-load.sql")
    Invoke-Docker @('exec', '-e', 'PGCLIENTENCODING=UTF8', $container, 'psql',
        '-v', 'ON_ERROR_STOP=1',
        '-v', "users=$Users",
        '-v', "trips_per_user=$TripsPerUser",
        '-v', "updates=$Updates",
        '-v', "days=$Days",
        '-U', $dbUser, '-d', $Database, '-f', '/tmp/seed-load.sql')
    Invoke-Docker @('exec', $container, 'rm', '-f', '/tmp/seed-load.sql') | Out-Null

    Write-Host "[6/6] k6: $Script"
    $k6Dir = Join-Path $loadDir 'k6'
    $summary = Join-Path $resultsDir 'summary.json'

    if (Get-Command k6 -ErrorAction SilentlyContinue) {
        $env:BASE_URL = "http://localhost:$Port"
        $env:USERS = "$Users"
        $env:PASS = 'secret'
        if ($Short) { $env:SHORT = '1' } else { Remove-Item Env:SHORT -ErrorAction SilentlyContinue }
        & k6 run --summary-export $summary (Join-Path $k6Dir $Script)
    } else {
        $shortEnv = if ($Short) { @('-e', 'SHORT=1') } else { @() }
        & docker run --rm -i `
            -v "${loadDir}:/load" `
            -e "BASE_URL=http://host.docker.internal:$Port" `
            -e "USERS=$Users" `
            -e 'PASS=secret' `
            @shortEnv `
            $K6Image run --summary-export /load/results/summary.json "/load/k6/$Script"
    }

    $k6Exit = $LASTEXITCODE
    Write-Host ''
    Write-Host "Готово. Сводка: $summary"
    Write-Host "Лог приложения: $appLog"
    exit $k6Exit
}
finally {
    if ($appPid) {
        & taskkill /PID $appPid /T /F 2>$null | Out-Null
        Start-Sleep -Milliseconds 500
    }
    if ($app -and -not $app.HasExited) {
        Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue
    }
    if ($appPid) { Write-Host 'Backend остановлен.' }
}