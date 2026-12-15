$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "../../../..")
Set-Location $Root
& ".\.venv\Scripts\Activate.ps1"

$env:AGENT_BASE_URL = "http://127.0.0.1:8001"
$env:SHOP_DATABASE_URL = "sqlite:///./shop.db"
$env:CLAIMS_DB_PATH = "claims.sqlite3"
$env:AGENT_DB_PATH = "agent.sqlite"
$env:AGENT_TIMEOUT_SECONDS = "30"

python -m uvicorn backend.shop.main:create_app --factory --host 127.0.0.1 --port 8000
