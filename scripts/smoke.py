"""Bounded HTTP smoke test using owned local processes and synthetic configuration.

Run after installing Python/npm dependencies and building the web application.
Does not contact Docker, models or a document corpus. Always stops its own servers.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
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


def main() -> None:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("Node.js is required")
    next_cli = ROOT / "node_modules/next/dist/bin/next"
    if not next_cli.is_file():
        next_cli = ROOT / "apps/web/node_modules/next/dist/bin/next"
    if not next_cli.is_file() or not (ROOT / "apps/web/.next/BUILD_ID").is_file():
        raise RuntimeError("Run npm install and npm run build:web first")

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
        "BACKEND_URL": backend,
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    commands = [
        [
            sys.executable, "-m", "uvicorn", "doc_assistant.backend.main:create_app", "--factory",
            "--host", "127.0.0.1", "--port", str(backend_port), "--loop", "asyncio", "--no-access-log",
        ],
        [
            sys.executable, "-m", "uvicorn", "doc_assistant.rag.main:create_app", "--factory",
            "--host", "127.0.0.1", "--port", str(rag_port), "--loop", "asyncio", "--no-access-log",
        ],
        [node, str(next_cli), "start", "apps/web", "--hostname", "127.0.0.1", "--port", str(web_port)],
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
        assert request(backend + "/api/v1/notebooks", "POST")[0] == 404
        assert b"AuthorizedScope" in request(backend + "/api/v1/system/contracts")[1]
        assert b"Foundation only" in request(web)[1]
        status, data = request(web + "/api/system")
        snapshot = json.loads(data)
        assert status == 200
        assert snapshot["live"]["available"] is True
        assert snapshot["info"]["data"]["implementation"] == "foundation_only"
        assert snapshot["ready"]["data"]["status"] == "not_ready"
        assert snapshot["ready"]["data"]["business_features_ready"] is False
        assert all(item["status"] == "not_configured" for item in snapshot["ready"]["data"]["checks"])
        print(json.dumps({
            "result": "passed",
            "scope": "real local HTTP: web -> proxy -> backend; RAG liveness; no external infra",
            "business_features_implemented": False,
            "docker_integration_tested": False,
        }))
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        for log in logs:
            log.close()


if __name__ == "__main__":
    main()
