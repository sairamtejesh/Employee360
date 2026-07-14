$ErrorActionPreference = "Stop"

if (-not (Test-Path "$PSScriptRoot\.env")) {
    Copy-Item "$PSScriptRoot\.env.example" "$PSScriptRoot\.env"
}

Set-Location "$PSScriptRoot\backend"

python -m pip install -r requirements.txt
python manage.py migrate

$createAdmin = Read-Host "Create/update default admin sairam.prathipati@myhubtechnologies.com? [Y/n]"
if ($createAdmin -ne "n" -and $createAdmin -ne "N") {
    python manage.py seed_admin --email sairam.prathipati@myhubtechnologies.com --password Admin@123 --name "Sairam Prathipati"
}

python manage.py runserver
