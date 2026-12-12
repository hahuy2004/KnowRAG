"""Bounded HTTP smoke test using owned local processes and synthetic configuration.

Run after installing Python/npm dependencies and building the web application.
Does not contact Docker, models or a document corpus. Always stops its own servers.
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(url: str, method: str = "GET") -> tuple[int, bytes]:
    try:
        with OPENER.open(Request(url, method=method), timeout=5) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def wait_for(url: str, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("A smoke server exited; inspect .local/smoke-*.log")
        try:
            if request(url)[0] == 200:
                return
        except (URLError, TimeoutError, OSError):
            pass
        time.sleep(0.2)
    raise TimeoutError("Smoke server did not become live within 30 seconds")


def stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        # .venv's Windows python launcher may have its own Python child.
        # Stop only this smoke-owned PID and its descendants, not all Python/Node processes.
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def assert_backend_snapshot(snapshot: dict[str, Any]) -> list[str]:
    """Check current capabilities without confusing implemented code with enabled services."""
    live = snapshot["live"]
    info = snapshot["info"]
    ready = snapshot["ready"]
    assert live["available"] is True
    assert info["available"] is True
    assert ready["available"] is True
    assert live["data"]["service"] == info["data"]["service"] == ready["data"]["service"] == "backend"
    assert live["data"]["stage"] == info["data"]["stage"] == ready["data"]["stage"] == 4
    assert info["data"]["implementation"] == "hybrid_retrieval"
    assert info["data"]["ingestion_enabled"] is False
    assert info["data"]["retrieval_enabled"] is False
    implemented = sorted(feature["id"] for feature in info["data"]["features"]
                         if feature["status"] == "implemented")
    assert implemented == ["authentication", "hybrid_retrieval", "notebooks", "upload_ingestion"]
    assert ready["data"]["status"] == "not_ready"
    assert ready["data"]["business_features_ready"] is False
    assert all(item["status"] == "not_configured" for item in ready["data"]["checks"])
    return implemented


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Check Vite dev instead of built preview")
    args = parser.parse_args()
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required")
    vite_cli = ROOT / "node_modules/vite/bin/vite.js"
    if not vite_cli.is_file():
        vite_cli = ROOT / "frontend/node_modules/vite/bin/vite.js"
    if not vite_cli.is_file() or (
        not args.dev and not (ROOT / "frontend/dist/index.html").is_file()
    ):
        raise RuntimeError("Run npm ci and npm run build:web first")

    backend_port, rag_port, web_port = free_port(), free_port(), free_port()
    backend = f"http://127.0.0.1:{backend_port}"
    rag = f"http://127.0.0.1:{rag_port}"
    web = f"http://127.0.0.1:{web_port}"
    env = {
        **os.environ,
        "DA_ENVIRONMENT": "test",
        "DA_RAG_URL": rag,
        "DA_DATABASE_ENABLED": "false",
        "DA_REDIS_ENABLED": "false",
        "DA_SEARCH_ENABLED": "false",
        "DA_STORAGE_ENABLED": "false",
        "DA_RAG_ENABLED": "false",
        "DA_INGESTION_ENABLED": "false",
        "DA_RETRIEVAL_ENABLED": "false",
        "BACKEND_URL": backend,
    }
    commands = [
        [
            sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
            "--host", "127.0.0.1", "--port", str(backend_port), "--loop", "asyncio", "--no-access-log", "--no-proxy-headers",
        ],
        [
            sys.executable, "-m", "uvicorn", "rag.main:create_app", "--factory",
            "--host", "127.0.0.1", "--port", str(rag_port), "--loop", "asyncio", "--no-access-log", "--no-proxy-headers",
        ],
        [
            node, str(vite_cli), *([] if args.dev else ["preview"]), "frontend",
            "--host", "127.0.0.1", "--port", str(web_port),
        ],
    ]
    (ROOT / ".local").mkdir(exist_ok=True)
    processes = []
    logs = []
    try:
        for name, command in zip(("backend", "rag", "web"), commands, strict=True):
            log = (ROOT / ".local" / f"smoke-{name}.log").open("wb")
            logs.append(log)
            processes.append(
                subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            )
        wait_for(backend + "/health/live", processes[0])
        wait_for(rag + "/health/live", processes[1])
        wait_for(web, processes[2])
        assert json.loads(request(backend + "/health/live")[1])["service"] == "backend"
        assert json.loads(request(rag + "/health/live")[1])["service"] == "rag"
        assert request(backend + "/health/ready")[0] == 503
        assert request(rag + "/health/ready")[0] == 503
        assert request(backend + "/api/v1/notebooks", "POST")[0] == 503
        assert b"AuthorizedScope" in request(backend + "/api/v1/system/contracts")[1]
        html = request(web)[1]
        assert b'<div id="root"></div>' in html
        assert (b"/src/main.tsx" if args.dev else b"/assets/") in html
        asset_path = "/src/main.tsx" if args.dev else html.decode().split('src="')[1].split('"')[0]
        assert request(web + asset_path)[0] == 200
        assert request(web + "/nested-spa-route")[0] == 200
        status, data = request(web + "/api/v1/system/status")
        snapshot = json.loads(data)
        assert status == 200
        implemented = assert_backend_snapshot(snapshot)
        print(json.dumps({
            "result": "passed",
            "scope": "real local HTTP: Vite -> proxy -> backend; RAG liveness; no external infra",
            "frontend_mode": "dev" if args.dev else "built_preview",
            "implemented_features": implemented,
            "retrieval_enabled": False,
            "retrieval_integration_tested": False,
            "rag_pipeline_implemented": False,
            "docker_integration_tested": False,
        }))
    finally:
        for process in reversed(processes):
            stop_process(process)
        for log in logs:
            log.close()


if __name__ == "__main__":
    main()
