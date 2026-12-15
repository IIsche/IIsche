$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "../../../..")
Set-Location $Root

python -m venv .venv
& ".\.venv\Scripts\Activate.ps1"
python -m pip install --upgrade pip
python -m pip install --no-cache-dir -r requirements.txt
python -m pip check

Set-Location (Join-Path $Root "site")
npm ci
Set-Location $Root

Write-Host "Setup complete. Open three terminals and run run-agent.ps1, run-shop.ps1 and run-frontend.ps1."
