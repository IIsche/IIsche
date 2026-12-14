$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "../../../..")
Set-Location $Root
& ".\.venv\Scripts\Activate.ps1"

if (-not $env:CLOUD_RU_API_KEY) {
    $SecureKey = Read-Host "Cloud.ru API key" -AsSecureString
    $env:CLOUD_RU_API_KEY = [System.Net.NetworkCredential]::new("", $SecureKey).Password
}
$env:CLOUD_RU_MODEL = "GigaChat/GigaChat-4-37B-A3"
$env:CLOUD_RU_BASE_URL = "https://foundation-models.api.cloud.ru/v1"
$env:AGENT_LLM = "on"
$env:GIGACHAT_TIMEOUT = "30"

Remove-Item Env:GIGACHAT_CREDENTIALS -ErrorAction SilentlyContinue
Remove-Item Env:GIGACHAT_ACCESS_TOKEN -ErrorAction SilentlyContinue

python -m uvicorn backend.agent.service:app --host 127.0.0.1 --port 8001 --log-level info
