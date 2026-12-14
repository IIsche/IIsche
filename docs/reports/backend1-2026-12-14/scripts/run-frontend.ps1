$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "../../../..")
Set-Location (Join-Path $Root "site")

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

npm run dev -- --host 127.0.0.1 --port 5173
