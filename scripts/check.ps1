param([switch]$Stage3Integration)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
Push-Location $root
try {
    & $python -m ruff check .
    if ($LASTEXITCODE -ne 0) { throw "Python lint failed" }
    & $python -m mypy
    if ($LASTEXITCODE -ne 0) { throw "Python type check failed" }
    & $python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Python tests failed" }
    foreach ($task in @("lint:web", "typecheck:web", "test:web", "build:web")) {
        & npm.cmd run $task
        if ($LASTEXITCODE -ne 0) { throw "$task failed" }
    }
    & $python scripts/smoke.py
    if ($LASTEXITCODE -ne 0) { throw "Foundation HTTP smoke failed" }
    & $python scripts/smoke_stage2.py
    if ($LASTEXITCODE -ne 0) { throw "Stage 2 HTTP smoke failed" }
    if ($Stage3Integration) {
        & $python scripts/smoke_stage3.py --regression --browser --browser-channel chrome
        if ($LASTEXITCODE -ne 0) { throw "Stage 3 infrastructure/browser smoke failed" }
    }
} finally {
    Pop-Location
}
