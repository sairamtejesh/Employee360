$ErrorActionPreference = "Stop"

$nodePath = "C:\Program Files\nodejs"
if (-not (Test-Path "$nodePath\node.exe")) {
    Write-Host "Node.js is not installed. Install it with:" -ForegroundColor Yellow
    Write-Host "winget install --id OpenJS.NodeJS.LTS -e --accept-package-agreements --accept-source-agreements"
    exit 1
}

$env:Path = "$nodePath;$env:Path"

Write-Host "Node: $(& node -v)" -ForegroundColor Green
Write-Host "npm:  $(& npm -v)" -ForegroundColor Green

Set-Location "$PSScriptRoot\frontend"

if (-not (Test-Path "node_modules")) {
    npm install
}

npm run dev
