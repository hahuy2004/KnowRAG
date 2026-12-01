param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("backend", "rag", "web")]
    [string]$Service
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if ($Service -eq "web") {
        & npm.cmd run dev:web
    } else {
        $python = Join-Path $root ".venv\Scripts\python.exe"
        if (-not (Test-Path -LiteralPath $python)) {
            throw "Missing .venv. Follow docs/stage3/01_local_setup.md first."
        }
        $port = if ($Service -eq "backend") { 8000 } else { 8001 }
        & $python -m uvicorn "$Service.main:create_app" --factory --host 127.0.0.1 --port $port --reload --loop asyncio --no-access-log --no-proxy-headers
    }
    if ($LASTEXITCODE -ne 0) { throw "Service exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
