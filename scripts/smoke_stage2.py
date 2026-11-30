"""Stage 2 HTTP/browser smoke with disposable SQLite or an exclusively owned PostgreSQL container."""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import httpx
from smoke import free_port, stop_process, wait_for
from sqlalchemy import select

from backend.core.security import digest
from backend.db.models import LoginBucket
from shared.common.db import make_engine

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def temporary_database() -> Iterator[str]:
    directory = tempfile.TemporaryDirectory(prefix="stage2-smoke-", dir=ROOT / ".local")
    try:
        yield directory.name
    finally:
        # Windows may release native SQLite handles slightly after process exit.
        # Retry only this script-owned directory; never ignore a final cleanup failure.
        for attempt in range(20):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.1)


@contextmanager
def smoke_database(postgres: bool, resource: dict[str, str] | None = None) -> Iterator[str]:
    if not postgres:
        with temporary_database() as directory:
            yield f"sqlite+aiosqlite:///{Path(directory) / 'synthetic.db'}"
        return
    name = f"knowrag-stage2-test-{uuid4().hex[:12]}"
    env = {**os.environ, "POSTGRES_PASSWORD": secrets.token_urlsafe(24)}
    # Random loopback port and tmpfs: never reuse .env, an existing database or named volume.
    result = subprocess.run(
        ["docker", "run", "--detach", "--rm", "--pull", "never", "--name", name,
         "--label", "knowrag.test=stage2", "--memory", "768m",
         "--env", "POSTGRES_PASSWORD", "--env", "POSTGRES_USER=assistant",
         "--env", "POSTGRES_DB=stage2_smoke", "--publish", "127.0.0.1::5432",
         "--tmpfs", "/var/lib/postgresql/data:rw,size=536870912", "postgres:17.7-alpine"],
        env=env, check=True, capture_output=True, text=True, timeout=60,
    )
    container = result.stdout.strip()
    if resource is not None:
        resource["container"] = container
    try:
        deadline = time.monotonic() + 60
        while True:
            ready = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                 "-U", "assistant", "-d", "stage2_smoke"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False,
            )
            if ready.returncode == 0:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Owned PostgreSQL test container did not become ready")
            time.sleep(0.2)
        port = subprocess.run(
            ["docker", "inspect", "--format",
             '{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostPort}}', container],
            capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip()
        yield f"postgresql+asyncpg://assistant:{env['POSTGRES_PASSWORD']}@127.0.0.1:{int(port)}/stage2_smoke"
    finally:
        # Remove only the ID returned by this run; never prune or down unrelated services.
        subprocess.run(["docker", "rm", "--force", container],
                       capture_output=True, check=True, timeout=30)


def assert_concurrent_refresh(web: str, password: str) -> None:
    with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}) as initial:
        response = initial.post("/api/v1/auth/login", json={
            "username": "synthetic-admin", "password": password,
        })
        assert response.status_code == 200
        saved = httpx.Cookies(initial.cookies)
        csrf = saved["da_csrf"]
        barrier = Barrier(2)

        def rotate() -> tuple[int, httpx.Cookies]:
            with httpx.Client(base_url=web, trust_env=False, cookies=httpx.Cookies(saved),
                              headers={"Origin": web, "X-CSRF-Token": csrf}, timeout=10) as client:
                barrier.wait(timeout=10)
                response = client.post("/api/v1/auth/refresh")
                return response.status_code, httpx.Cookies(client.cookies)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: rotate(), range(2)))
        assert sorted(status for status, _ in results) == [200, 401], "Concurrent refresh did not fail closed"
        winner = next(cookies for status, cookies in results if status == 200)
        initial.cookies = winner
        assert initial.get("/api/v1/auth/me").status_code == 401, "Refresh replay did not revoke the session"


def assert_login_burst(web: str, password: str) -> None:
    barrier = Barrier(12)
    username = "burst-" + uuid4().hex[:16]

    def attempt(_index: int) -> int:
        with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=15) as client:
            barrier.wait(timeout=10)
            return client.post("/api/v1/auth/login", json={"username": username, "password": password}).status_code
    with ThreadPoolExecutor(max_workers=12) as executor:
        statuses = list(executor.map(attempt, range(12)))
    assert statuses.count(401) == 10 and statuses.count(429) == 2, "Concurrent rate counter lost or rejected attempts"


def assert_mutation_races(web: str, password: str) -> None:
    with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=15) as admin:
        assert admin.post("/api/v1/auth/login", json={"username": "synthetic-admin", "password": password}).status_code == 200
        admin.headers["X-CSRF-Token"] = admin.cookies["da_csrf"]
        created = admin.post("/api/v1/admin/users", json={
            "username": "race-user", "display_name": "Race User", "password": password,
        })
        assert created.status_code == 201
        user_id = created.json()["id"]
        for _ in range(5):
            with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=15) as user:
                assert user.post("/api/v1/auth/login", json={"username": "race-user", "password": password}).status_code == 200
                user.headers["X-CSRF-Token"] = user.cookies["da_csrf"]
                barrier = Barrier(2)

                def rotate(barrier=barrier, user=user):
                    barrier.wait(timeout=10)
                    return user.post("/api/v1/auth/refresh").status_code

                def disable(barrier=barrier):
                    barrier.wait(timeout=10)
                    return admin.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": False}).status_code
                with ThreadPoolExecutor(max_workers=2) as executor:
                    first, second = executor.submit(rotate), executor.submit(disable)
                    assert first.result() in {200, 401}
                    assert second.result() == 200
                assert user.get("/api/v1/auth/me").status_code == 401
                assert admin.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": True}).status_code == 200
                assert user.get("/api/v1/auth/me").status_code == 401
        for _ in range(5):
            item = admin.post("/api/v1/notebooks", json={"title": "Concurrent mutation"})
            assert item.status_code == 201
            path = f"/api/v1/notebooks/{item.json()['id']}"
            barrier = Barrier(2)

            def mutate(method: str, barrier=barrier, path=path) -> int:
                with httpx.Client(base_url=web, trust_env=False, cookies=httpx.Cookies(admin.cookies),
                                  headers=dict(admin.headers), timeout=15) as client:
                    barrier.wait(timeout=10)
                    return client.request(method, path, **({"json": {"title": "Changed"}} if method == "PUT" else {})).status_code
            with ThreadPoolExecutor(max_workers=2) as executor:
                first, second = executor.submit(mutate, "PUT"), executor.submit(mutate, "DELETE")
                assert first.result() in {200, 404}
                assert second.result() == 204
            assert admin.get(path).status_code == 404
        assert admin.post("/api/v1/auth/logout").status_code == 204


def assert_database_recovery(web: str, password: str, container: str) -> None:
    with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=15) as client:
        assert client.post("/api/v1/auth/login", json={"username": "synthetic-admin", "password": password}).status_code == 200
        subprocess.run(["docker", "pause", container], capture_output=True, check=True, timeout=10)
        try:
            assert client.get("/api/v1/notebooks").status_code == 503, "DB timeout did not return a safe 503"
        finally:
            subprocess.run(["docker", "unpause", container], capture_output=True, check=True, timeout=10)
        assert client.get("/api/v1/auth/me").status_code == 200, "Connection pool did not recover"
        client.headers["X-CSRF-Token"] = client.cookies["da_csrf"]
        assert client.post("/api/v1/auth/logout").status_code == 204


def assert_forwarded_ip_ignored(web: str, password: str, database_url: str) -> None:
    with httpx.Client(base_url=web, trust_env=False, headers={
        "Origin": web, "X-Forwarded-For": "203.0.113.42",
    }) as client:
        assert client.post("/api/v1/auth/login", json={
            "username": "forwarded-probe", "password": password,
        }).status_code == 401

    async def inspect_bucket() -> None:
        engine = make_engine(database_url)
        try:
            async with engine.connect() as connection:
                assert (await connection.execute(select(LoginBucket.key).where(
                    LoginBucket.key == digest("ip:203.0.113.42"),
                ))).scalar() is None, "Untrusted forwarded IP affected the rate-limit bucket"
        finally:
            await engine.dispose()
    asyncio.run(inspect_bucket())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--browser-channel", help="Use an already installed chrome/msedge instead of downloading a browser")
    parser.add_argument("--postgres", action="store_true", help="Use a fresh PostgreSQL Docker container; requires postgres:17.7-alpine")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--regression", action="store_true", help="Run deeper races and stage 2 account tests in isolated PostgreSQL databases")
    args = parser.parse_args()
    if args.regression and not args.postgres:
        parser.error("--regression requires --postgres")
    node = shutil.which("node")
    vite = ROOT / "node_modules/vite/bin/vite.js"
    if not vite.exists():
        vite = ROOT / "frontend/node_modules/vite/bin/vite.js"
    if not node or not vite.exists() or not (ROOT / "frontend/dist/index.html").exists():
        raise RuntimeError("Install dependencies and run npm run build:web first")
    backend_port, web_port = free_port(), free_port()
    web = f"http://127.0.0.1:{web_port}"
    backend = f"http://127.0.0.1:{backend_port}"
    (ROOT / ".local").mkdir(exist_ok=True)
    password = secrets.token_urlsafe(24)
    resource: dict[str, str] = {}
    with smoke_database(args.postgres, resource) as database_url:
        env = {
            **os.environ, "DA_ENVIRONMENT": "test", "DA_DATABASE_ENABLED": "true",
            "DA_DATABASE_URL": database_url,
            "DA_REDIS_ENABLED": "false", "DA_STORAGE_ENABLED": "false",
            "DA_RAG_ENABLED": "false", "DA_SEARCH_ENABLED": "false",
            "DA_COOKIE_SECURE": "false", "DA_CORS_ORIGINS": json.dumps([web]),
            "BACKEND_URL": backend, "STAGE2_BASE_URL": web, "STAGE2_TEST_PASSWORD": password,
        }
        if args.browser_channel:
            env["DA_BROWSER_CHANNEL"] = args.browser_channel
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
        if args.postgres:
            # Safe only because this is an empty DB in a container created by this script.
            subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0001_foundation"], cwd=ROOT, env=env, check=True)
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
            subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=ROOT, env=env, check=True)
        # No credentials in command-line arguments, files, reports, or source defaults.
        seed = (
            "import asyncio, os; from backend.cli import bootstrap_admin; "
            "from backend.users.schemas import UserCreate; "
            "asyncio.run(bootstrap_admin(UserCreate(username='synthetic-admin', "
            "display_name='Synthetic Admin', password=os.environ['STAGE2_TEST_PASSWORD'])))"
        )
        subprocess.run([sys.executable, "-c", seed], cwd=ROOT, env=env, check=True)
        if args.regression:
            subprocess.run(
                [sys.executable, "-m", "pytest", "tests/test_stage2.py", "-q", "--tb=short"],
                cwd=ROOT, env={**env, "DA_STAGE2_TEST_DATABASE_URL": database_url,
                               "DA_STAGE2_OWNED_TEST_DATABASE": "1",
                               "DA_CORS_ORIGINS": json.dumps(["http://127.0.0.1:3000", "http://localhost:3000"])},
                check=True,
            )
        commands = [
            [sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
              "--host", "127.0.0.1", "--port", str(backend_port), "--loop", "asyncio",
              "--no-access-log", "--no-proxy-headers", "--workers", str(args.workers)],
            [node, str(vite), "preview", "frontend", "--host", "127.0.0.1", "--port", str(web_port)],
        ]
        processes = []
        logs = []
        try:
            for name, command in zip(("backend", "web"), commands, strict=True):
                log = (ROOT / ".local" / f"stage2-smoke-{name}.log").open("wb")
                logs.append(log)
                processes.append(subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT))
            wait_for(backend + "/health/live", processes[0])
            wait_for(web, processes[1])
            with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}) as client:
                response = client.post("/api/v1/auth/login", json={"username": "synthetic-admin", "password": password})
                assert response.status_code == 200
                client.headers["X-CSRF-Token"] = client.cookies["da_csrf"]
                created = client.post("/api/v1/notebooks", json={"title": "Synthetic HTTP notebook"})
                assert created.status_code == 201
                identifier = created.json()["id"]
                assert client.get(f"/api/v1/notebooks/{identifier}").status_code == 200
                assert client.put(f"/api/v1/notebooks/{identifier}", json={"title": "Renamed HTTP notebook"}).status_code == 200
                assert client.get("/api/v1/notebooks", params={"q": "Renamed HTTP"}).json()["total"] == 1
                assert client.post("/api/v1/notebooks", json={"title": "Forbidden"},
                                   headers={"X-CSRF-Token": "forged"}).status_code == 403
                user = client.post("/api/v1/admin/users", json={
                    "username": "http-user", "display_name": "HTTP User", "password": password,
                })
                assert user.status_code == 201
                with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}) as other:
                    assert other.post("/api/v1/auth/login", json={
                        "username": "http-user", "password": password,
                    }).status_code == 200
                    other.headers["X-CSRF-Token"] = other.cookies["da_csrf"]
                    assert other.get("/api/v1/admin/users").status_code == 403
                    assert other.get("/api/v1/notebooks").json()["total"] == 0
                    foreign = f"/api/v1/notebooks/{identifier}"
                    assert other.get(foreign).status_code == 404
                    assert other.put(foreign, json={"title": "Forbidden"}).status_code == 404
                    assert other.delete(foreign).status_code == 404
                    own = other.post("/api/v1/notebooks", json={"title": "Private HTTP user notebook"})
                    assert own.status_code == 201
                    foreign = f"/api/v1/notebooks/{own.json()['id']}"
                    # Admin must not bypass another user's notebook ownership either.
                    assert client.get(foreign).status_code == 404
                    assert client.put(foreign, json={"title": "Forbidden"}).status_code == 404
                    assert client.delete(foreign).status_code == 404
                    assert other.delete(foreign).status_code == 204
                    assert other.post("/api/v1/auth/logout").status_code == 204
                assert client.post("/api/v1/auth/refresh").status_code == 200
                checks = client.get("/api/v1/system/status").json()["ready"]["data"]["checks"]
                assert next(item for item in checks if item["name"] == "database")["status"] == "ok"
                assert client.delete(f"/api/v1/notebooks/{identifier}").status_code == 204
                saved = httpx.Cookies(client.cookies)
                assert client.post("/api/v1/auth/logout").status_code == 204
                client.cookies = saved
                assert client.get("/api/v1/notebooks").status_code == 401
            if args.postgres:
                assert_concurrent_refresh(web, password)
            if args.regression:
                assert_login_burst(web, password)
                assert_forwarded_ip_ignored(web, password, database_url)
                assert_mutation_races(web, password)
                assert_database_recovery(web, password, resource["container"])
                with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}) as persistent:
                    assert persistent.post("/api/v1/auth/login", json={
                        "username": "synthetic-admin", "password": password,
                    }).status_code == 200
                    stop_process(processes[0])
                    processes[0] = subprocess.Popen(
                        commands[0], cwd=ROOT, env=env, stdout=logs[0], stderr=subprocess.STDOUT,
                    )
                    wait_for(backend + "/health/live", processes[0])
                    assert persistent.get("/api/v1/auth/me").status_code == 200, "Session did not survive BE restart"
                    persistent.headers["X-CSRF-Token"] = persistent.cookies["da_csrf"]
                    assert persistent.post("/api/v1/auth/logout").status_code == 204
            if args.browser:
                playwright = ROOT / "node_modules/@playwright/test/cli.js"
                if not playwright.exists():
                    playwright = ROOT / "frontend/node_modules/@playwright/test/cli.js"
                subprocess.run([node, str(playwright), "test", "--config=playwright.config.ts"],
                               cwd=ROOT / "frontend", env=env, check=True)
        finally:
            for process in reversed(processes):
                stop_process(process)
            for log in logs:
                log.close()
    # Report success only after owned servers and the test DB/container have been removed.
    print(json.dumps({
        "result": "passed", "real_http": True, "real_browser": args.browser,
        "database": "disposable PostgreSQL container" if args.postgres else "disposable SQLite",
        "postgresql_tested": args.postgres, "concurrent_refresh_tested": args.postgres,
        "migration_roundtrip_and_schema_check": args.postgres,
        "workers": args.workers, "deep_regression": args.regression,
        "db_outage_recovery_and_be_restart": args.regression,
        "scope": "Vite proxy -> login -> CRUD/search -> bidirectional owner isolation/CSRF -> refresh -> logout/replay rejection",
    }))


if __name__ == "__main__":
    main()
