$ErrorActionPreference = "Stop"

$backendPath = Join-Path $PSScriptRoot "backend"
$envPath = Join-Path $PSScriptRoot ".env"
$psql = "C:\Program Files\PostgreSQL\16\bin\psql.exe"

if (-not (Test-Path $envPath)) {
    Copy-Item (Join-Path $PSScriptRoot ".env.example") $envPath
}

if (-not (Test-Path $psql)) {
    Write-Host "psql.exe was not found at $psql" -ForegroundColor Yellow
    Write-Host "Install PostgreSQL or add its bin folder to PATH, then rerun this script."
    exit 1
}

$dbName = Read-Host "Database name [office_work_tracker]"
if ([string]::IsNullOrWhiteSpace($dbName)) { $dbName = "office_work_tracker" }

$dbUser = Read-Host "PostgreSQL user [postgres]"
if ([string]::IsNullOrWhiteSpace($dbUser)) { $dbUser = "postgres" }

$securePassword = Read-Host "PostgreSQL password for $dbUser" -AsSecureString
$plainPassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
    [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
)

$content = Get-Content $envPath
$replacements = @{
    "DB_NAME" = $dbName
    "DB_USER" = $dbUser
    "DB_PASSWORD" = $plainPassword
    "DB_HOST" = "localhost"
    "DB_PORT" = "5432"
}

foreach ($key in $replacements.Keys) {
    $value = $replacements[$key]
    $line = "$key=$value"
    $found = $false
    for ($i = 0; $i -lt $content.Count; $i++) {
        if ($content[$i] -match "^$key=") {
            $content[$i] = $line
            $found = $true
        }
    }
    if (-not $found) {
        $content += $line
    }
}
$content | Set-Content $envPath -Encoding UTF8

$env:PGPASSWORD = $plainPassword
$exists = & $psql -U $dbUser -h localhost -p 5432 -tAc "SELECT 1 FROM pg_database WHERE datname='$dbName'"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Could not login to PostgreSQL. Check the password and rerun this script." -ForegroundColor Red
    exit 1
}

if ($exists.Trim() -ne "1") {
    & $psql -U $dbUser -h localhost -p 5432 -c "CREATE DATABASE $dbName"
}

Write-Host "Database settings updated and database is ready." -ForegroundColor Green
