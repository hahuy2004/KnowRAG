"""Owned PostgreSQL + Valkey + S3 + Celery + dispatcher + Vite integration, no user DB/volumes."""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import pymupdf
from smoke import free_port, stop_process, wait_for
from smoke_stage2 import smoke_database
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.core.security import now
from backend.jobs.models import JobOutbox
from backend.sources.models import StoredObject
from backend.sources.storage import ObjectStorage
from shared.common.config import Settings
from shared.common.db import make_engine

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def owned_retrieval(enabled):
    if not enabled:
        yield None
        return
    from backend.retrieval.config import index_name
    from backend.retrieval.elastic import ElasticIndex
    from backend.retrieval.embedding import OllamaEmbedding

    settings = Settings()
    settings = settings.model_copy(update={
        "embedding_revision": OllamaEmbedding(settings).model_digest(),
        "retrieval_index_prefix": "stage4-smoke-" + uuid4().hex[:10],
    })
    index = ElasticIndex(settings)
    try:
        index.initialize()
        yield settings
    finally:
        # Only the randomly named test index created above, never a user index or wildcard.
        with httpx.Client(trust_env=False, timeout=15, auth=(
            settings.search_username, settings.search_password.get_secret_value(),
        )) as client:
            response = client.delete(settings.search_url + "/" + index_name(settings))
            assert response.status_code in {200, 404}


@contextmanager
def owned_container(image, command, *, port, environment=None):
    name = "knowrag-stage3-test-" + uuid4().hex[:12]
    env = {**os.environ, **(environment or {})}
    args = ["docker", "run", "--detach", "--rm", "--pull", "never", "--name", name,
            "--label", "knowrag.test=stage3", "--memory", "768m",
            "--publish", f"127.0.0.1::{port}"]
    if "minio" in image:
        args.extend(["--tmpfs", "/data:rw,size=536870912"])
    for key in environment or {}:
        args.extend(["--env", key])
    result = subprocess.run([*args, image, *command], env=env, capture_output=True, text=True,
                            timeout=60, check=True)
    container = result.stdout.strip()
    try:
        metadata = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]
        assigned = int(metadata["NetworkSettings"]["Ports"][f"{port}/tcp"][0]["HostPort"])
        yield container, assigned
    finally:
        subprocess.run(["docker", "rm", "--force", container], capture_output=True, check=True, timeout=30)


def ready_storage(url):
    deadline = time.monotonic() + 60
    with httpx.Client(trust_env=False, timeout=3) as client:
        while time.monotonic() < deadline:
            try:
                if client.get(url + "/minio/health/ready").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
    raise TimeoutError("Owned object storage did not start")


def source_status(client, path, expected, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(path)
        assert response.status_code == 200, response.status_code
        item = response.json()
        if item["status"] in expected:
            return item
        if item["status"] == "failed":
            raise AssertionError(f"Unexpected ingestion failure: {item['error_code']}")
        time.sleep(0.2)
    raise TimeoutError("Document did not reach the expected stage")


async def make_dispatch_due(settings, *, cleanup=False):
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        async with async_sessionmaker(engine)() as db:
            await db.execute(update(JobOutbox).values(available_at=now() - 1))
            if cleanup:
                await db.execute(update(StoredObject).where(StoredObject.state != "active").values(not_before=now() - 1))
            await db.commit()
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--browser-channel")
    parser.add_argument("--regression", action="store_true")
    parser.add_argument("--retrieval", action="store_true", help="Also validate stage 4 with preinstalled local model/search")
    args = parser.parse_args()
    node = shutil.which("node")
    vite = ROOT / "node_modules/vite/bin/vite.js"
    if not node or not vite.exists() or not (ROOT / "frontend/dist/index.html").exists():
        raise RuntimeError("Install dependencies and run npm.cmd run build:web first")
    (ROOT / ".local").mkdir(exist_ok=True)
    password = secrets.token_urlsafe(24)
    access, secret = "syntheticstorage", secrets.token_urlsafe(32)
    backend_port, web_port = free_port(), free_port()
    backend, web = f"http://127.0.0.1:{backend_port}", f"http://127.0.0.1:{web_port}"
    processes, logs = {}, {}
    with smoke_database(True) as database_url, \
         owned_container("valkey/valkey:8.1.4-alpine", ["valkey-server", "--save", "", "--appendonly", "no"], port=6379) as (redis_container, redis_port), \
         owned_container("pgsty/minio:RELEASE.2026-08-04T00-00-00Z", ["server", "/data"], port=9000,
                          environment={"MINIO_ROOT_USER": access, "MINIO_ROOT_PASSWORD": secret}) as (_, storage_port), \
         owned_retrieval(args.retrieval) as retrieval_settings:
        storage_url = f"http://127.0.0.1:{storage_port}"
        ready_storage(storage_url)
        env = {
            **os.environ, "DA_ENVIRONMENT": "test", "DA_DATABASE_ENABLED": "true",
            "DA_DATABASE_URL": database_url, "DA_INGESTION_ENABLED": "true",
            "DA_REDIS_URL": f"redis://127.0.0.1:{redis_port}/0", "DA_REDIS_ENABLED": "true",
            "DA_STORAGE_URL": storage_url, "DA_STORAGE_ENABLED": "true",
            "DA_STORAGE_ACCESS_KEY": access, "DA_STORAGE_SECRET_KEY": secret,
            "DA_STORAGE_BUCKET": "stage3-synthetic", "DA_SEARCH_ENABLED": "false", "DA_RAG_ENABLED": "false",
            "DA_COOKIE_SECURE": "false", "DA_LOG_LEVEL": "WARNING", "DA_CORS_ORIGINS": json.dumps([web]),
            "BACKEND_URL": backend, "STAGE2_BASE_URL": web, "STAGE2_TEST_PASSWORD": password,
            "STAGE3_TEST_ENABLED": "1",
        }
        if args.retrieval:
            assert retrieval_settings is not None
            env.update({
                "DA_RETRIEVAL_ENABLED": "true", "DA_EMBEDDING_REVISION": retrieval_settings.embedding_revision,
                "DA_RETRIEVAL_INDEX_PREFIX": retrieval_settings.retrieval_index_prefix,
                "STAGE4_TEST_ENABLED": "1",
            })
        else:
            env["DA_RETRIEVAL_ENABLED"] = "false"
        if args.browser_channel:
            env["DA_BROWSER_CHANNEL"] = args.browser_channel
        settings = Settings(
            _env_file=None, environment="test", database_enabled=True, database_url=database_url,
            ingestion_enabled=True, storage_url=storage_url, storage_access_key=access,
            storage_secret_key=secret, storage_bucket="stage3-synthetic",
        )
        for operation in (["upgrade", "head"], ["downgrade", "0002_accounts_notebooks"], ["upgrade", "head"], ["check"]):
            subprocess.run([sys.executable, "-m", "alembic", *operation], cwd=ROOT, env=env, check=True)
        subprocess.run([sys.executable, "-m", "backend.jobs.cli", "init-storage"], cwd=ROOT, env=env, check=True)
        seed = (
            "import asyncio,os;from backend.cli import bootstrap_admin;"
            "from backend.users.schemas import UserCreate;"
            "asyncio.run(bootstrap_admin(UserCreate(username='synthetic-admin',display_name='Synthetic Admin',"
            "password=os.environ['STAGE2_TEST_PASSWORD'])))"
        )
        subprocess.run([sys.executable, "-c", seed], cwd=ROOT, env=env, check=True)
        if args.regression:
            subprocess.run(
                [sys.executable, "-m", "pytest", "tests/test_stage2.py", "tests/test_stage3.py",
                 *(["tests/test_stage4.py", "tests/test_stage4_recovery.py"] if args.retrieval else []), "-q", "--tb=short"],
                cwd=ROOT, env={**env, "DA_STAGE2_TEST_DATABASE_URL": database_url,
                               "DA_STAGE2_OWNED_TEST_DATABASE": "1",
                               "DA_CORS_ORIGINS": json.dumps(["http://127.0.0.1:3000", "http://localhost:3000"])},
                check=True,
            )
        commands = {
            "backend": [sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
                        "--host", "127.0.0.1", "--port", str(backend_port), "--loop", "asyncio",
                        "--no-access-log", "--no-proxy-headers", "--workers", "2"],
            "web": [node, str(vite), "preview", "frontend", "--host", "127.0.0.1", "--port", str(web_port)],
            "dispatcher": [sys.executable, "-m", "backend.jobs.dispatcher"],
            "worker": [sys.executable, "-m", "celery", "-A", "backend.jobs.celery_app:app", "worker",
                       "--pool=solo", "--concurrency=1", "--loglevel=WARNING", "--without-gossip", "--without-mingle"],
        }

        def start(name):
            if name not in logs:
                logs[name] = (ROOT / ".local" / f"stage3-smoke-{name}.log").open("wb")
            processes[name] = subprocess.Popen(commands[name], cwd=ROOT, env=env, stdout=logs[name], stderr=subprocess.STDOUT)
        try:
            start("backend")
            start("web")
            start("dispatcher")
            wait_for(backend + "/health/live", processes["backend"])
            wait_for(web, processes["web"])
            with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=35) as client:
                assert client.post("/api/v1/auth/login", json={"username": "synthetic-admin", "password": password}).status_code == 200
                client.headers["X-CSRF-Token"] = client.cookies["da_csrf"]
                notebook = client.post("/api/v1/notebooks", json={"title": "Stage 3 HTTP synthetic"}).json()["id"]
                base = f"/api/v1/notebooks/{notebook}/sources"
                key = str(uuid4())
                content = "# Tri thức\n\nNội dung tiếng Việt và 日本語 để kiểm tra nguồn.".encode()
                response = client.post(base, files={"files": ("synthetic.md", content, "text/markdown")},
                                       headers={"Idempotency-Key": key})
                assert response.status_code == 202, response.status_code
                item = response.json()["items"][0]
                source_path = base + "/" + item["id"]
                anonymous = httpx.get(
                    f"{storage_url}/{settings.storage_bucket}/originals/{item['id']}/{item['version_id']}",
                    timeout=5, trust_env=False,
                )
                assert anonymous.status_code == 403, "Original unexpectedly allowed anonymous access"
                assert client.get(source_path).json()["status"] == "queued"
                replay = client.post(base, files={"files": ("synthetic.md", content, "text/markdown")},
                                     headers={"Idempotency-Key": key})
                assert replay.json()["items"][0]["id"] == item["id"] and replay.json()["replayed"]
                assert client.post(source_path + "/cancel").json()["status"] == "cancelled"
                assert client.post(source_path + "/retry").json()["status"] == "queued"
                # Restart the owned API before processing; accepted job and session must survive.
                stop_process(processes["backend"])
                start("backend")
                wait_for(backend + "/health/live", processes["backend"])
                assert client.get("/api/v1/auth/me").status_code == 200
                assert client.get(source_path).json()["status"] == "queued"
                start("worker")
                source_status(client, source_path, {"ready"})
                if args.retrieval:
                    from retrieval_eval import evaluate

                    report, evaluation_sources = evaluate(client, notebook, ROOT / ".local/stage4-evaluation.json")
                    print(json.dumps({"stage4_evaluation": {
                        mode: {key: value for key, value in values.items() if key != "runs"}
                        for mode, values in report["modes"].items()
                    }}))
                    # Physical deletion eventually removes index data; ACLs fence it immediately.
                    deleted_source = evaluation_sources["solar"]
                    assert client.delete(base + "/" + deleted_source).status_code == 204
                    result = client.post(f"/api/v1/notebooks/{notebook}/search", json={
                        "query": "solar electricity", "mode": "dense",
                    })
                    assert result.status_code == 200, result.text
                    assert all(hit["source_id"] != deleted_source for hit in result.json()["results"])
                    # Exercise the actual cleanup adapter, only in this owned test database/index.
                    from backend.retrieval.dispatcher import tick as retrieval_tick
                    from backend.retrieval.elastic import ElasticIndex
                    from backend.retrieval.models import SearchCleanup
                    from backend.sources.models import SourceVersion

                    async def expire_search_cleanup():
                        engine = make_engine(database_url)
                        try:
                            async with async_sessionmaker(engine)() as db:
                                from backend.retrieval.models import RetrievalJob

                                build = await db.scalar(select(RetrievalJob.build_id).join(SourceVersion).where(
                                    SourceVersion.source_id == deleted_source,
                                ))
                                await db.execute(update(SearchCleanup).where(SearchCleanup.build_id == build)
                                                 .values(available_at=now() - 1))
                                await db.commit()
                        finally:
                            await engine.dispose()
                    asyncio.run(expire_search_cleanup())
                    cleanup_settings = retrieval_settings.model_copy(update={
                        "database_enabled": True, "database_url": settings.database_url, "retrieval_enabled": True,
                    })
                    cleanup = asyncio.run(retrieval_tick(cleanup_settings, sender=lambda _: None))
                    assert cleanup["cleaned"] >= 1
                    assert ElasticIndex(cleanup_settings).request("POST", "/_count", {
                        "query": {"term": {"source_id": deleted_source}},
                    })["count"] == 0

                    # A second owned API uses an unavailable local endpoint but the same embedding space.
                    # Verify real connection failure is explicit BM25 fallback, not a mock vector.
                    fallback_port = free_port()
                    fallback_log = (ROOT / ".local/stage4-fallback.log").open("wb")
                    fallback = subprocess.Popen([
                        sys.executable, "-m", "uvicorn", "backend.main:create_app", "--factory",
                        "--host", "127.0.0.1", "--port", str(fallback_port), "--loop", "asyncio",
                        "--no-access-log", "--no-proxy-headers",
                    ], cwd=ROOT, env={**env, "DA_EMBEDDING_URL": f"http://127.0.0.1:{free_port()}"},
                       stdout=fallback_log, stderr=subprocess.STDOUT)
                    try:
                        fallback_url = f"http://127.0.0.1:{fallback_port}"
                        wait_for(fallback_url + "/health/live", fallback)
                        with httpx.Client(base_url=fallback_url, cookies=httpx.Cookies(client.cookies),
                                          headers=dict(client.headers), trust_env=False, timeout=25) as degraded:
                            response = degraded.post(f"/api/v1/notebooks/{notebook}/search", json={
                                "query": "sao lưu dữ liệu", "mode": "hybrid",
                                "source_ids": list(evaluation_sources.values())[1:],
                            })
                            assert response.status_code == 200, response.text
                            value = response.json()
                            assert value["used_mode"] == "bm25" and value["degraded"] and value["results"]
                            assert "query_embedding_unavailable" in value["warnings"], value["warnings"]
                    finally:
                        stop_process(fallback)
                        fallback_log.close()
                chunks = client.get(source_path + "/chunks").json()
                assert chunks["total"] > 0 and chunks["version_id"] == item["version_id"]
                assert "日本語" in "".join(c["text"] for c in chunks["items"])
                assert client.get(source_path + "/download").content == content
                assert client.get(source_path + "/document").json()["total"] > 0
                with pymupdf.open() as pdf:
                    pdf.new_page().insert_text((72, 72), "Real S3 PDF text provenance.")
                    pdf_content = pdf.tobytes()
                bulk = client.post(base, files=[
                    ("files", ("text.pdf", pdf_content, "application/pdf")),
                    ("files", ("text.txt", "Văn bản TXT 日本語".encode(), "text/plain")),
                ], headers={"Idempotency-Key": str(uuid4())})
                assert bulk.status_code == 202
                for accepted in bulk.json()["items"]:
                    accepted_path = base + "/" + accepted["id"]
                    source_status(client, accepted_path, {"ready"})
                    if accepted["kind"] == "pdf":
                        pdf_chunks = client.get(accepted_path + "/chunks").json()["items"]
                        assert pdf_chunks[0]["page"] == 1 and len(pdf_chunks[0]["bbox"]) == 4
                        assert client.get(accepted_path + "/download").content == pdf_content
                race_key = str(uuid4())
                saved_cookies, saved_headers = httpx.Cookies(client.cookies), dict(client.headers)

                def concurrent_upload(_index):
                    with httpx.Client(base_url=web, cookies=httpx.Cookies(saved_cookies),
                                      headers=saved_headers, trust_env=False, timeout=35) as duplicate:
                        result = duplicate.post(base, files={"files": ("race.txt", b"Concurrent source identity.", "text/plain")},
                                                headers={"Idempotency-Key": race_key})
                        assert result.status_code == 202
                        return result.json()["items"][0]["id"]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    ids = list(pool.map(concurrent_upload, range(4)))
                assert len(set(ids)) == 1, "Two-worker upload race created duplicate sources"
                source_status(client, base + "/" + ids[0], {"ready"})
                assert client.patch(source_path, json={"title": "Renamed document"}).json()["title"] == "Renamed document"
                created = client.post("/api/v1/admin/users", json={
                    "username": "stage3-http-user", "display_name": "Synthetic User", "password": password,
                })
                assert created.status_code == 201
                with httpx.Client(base_url=web, trust_env=False, headers={"Origin": web}, timeout=15) as other:
                    assert other.post("/api/v1/auth/login", json={"username": "stage3-http-user", "password": password}).status_code == 200
                    for suffix in ("", "/chunks", "/document", "/download"):
                        assert other.get(source_path + suffix).status_code == 404
                    other.headers["X-CSRF-Token"] = other.cookies["da_csrf"]
                    own = other.post("/api/v1/notebooks", json={"title": "Private user"}).json()["id"]
                    private = other.post(f"/api/v1/notebooks/{own}/sources",
                                         files={"files": ("private.txt", b"Private synthetic content", "text/plain")},
                                         headers={"Idempotency-Key": str(uuid4())}).json()["items"][0]
                    assert client.get(f"/api/v1/notebooks/{own}/sources/{private['id']}").status_code == 404
                assert client.delete(source_path).status_code == 204
                assert client.get(source_path).status_code == 404
                # Advance only this owned test ledger's deletion deadlines; avoid a five-minute test sleep.
                asyncio.run(make_dispatch_due(settings, cleanup=True))
                storage = ObjectStorage(settings)
                deadline = time.monotonic() + 15
                original_key = f"originals/{item['id']}/{item['version_id']}"
                while time.monotonic() < deadline:
                    objects = storage.client.list_objects_v2(Bucket=settings.storage_bucket).get("Contents", [])
                    if original_key not in {obj["Key"] for obj in objects}:
                        break
                    time.sleep(0.2)
                else:
                    raise AssertionError("Deleted source was not physically cleaned")
                # Worker stop/start with accepted work queued: no in-memory-only job state.
                stop_process(processes["worker"])
                if args.regression:
                    subprocess.run(["docker", "pause", redis_container], capture_output=True, check=True, timeout=10)
                try:
                    pending = client.post(base, files={"files": ("restart.txt", b"Survives worker restart.", "text/plain")},
                                          headers={"Idempotency-Key": str(uuid4())}).json()["items"][0]
                    if args.regression:
                        probe = (
                            "import asyncio,json;from backend.jobs.dispatcher import tick;"
                            "from shared.common.config import get_settings;"
                            "print(json.dumps(asyncio.run(tick(get_settings()))))"
                        )
                        attempted = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, env=env,
                                                   capture_output=True, text=True, check=True, timeout=25)
                        assert json.loads(attempted.stdout)["dispatched"] == 0
                        assert client.get(base + "/" + pending["id"]).json()["status"] == "queued"
                finally:
                    if args.regression:
                        subprocess.run(["docker", "unpause", redis_container], capture_output=True, check=True, timeout=10)
                start("worker")
                asyncio.run(make_dispatch_due(settings))
                source_status(client, base + "/" + pending["id"], {"ready"})
                assert client.delete(f"/api/v1/notebooks/{notebook}").status_code == 204
                assert client.post("/api/v1/auth/logout").status_code == 204
            if args.browser:
                scan = ROOT / ".local" / "stage3-synthetic-scan.pdf"
                with pymupdf.open() as pdf:
                    page = pdf.new_page()
                    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20))
                    pixmap.clear_with(255)
                    page.insert_image(page.rect, stream=pixmap.tobytes("png"))
                    scan.write_bytes(pdf.tobytes())
                env["STAGE3_SCAN_FIXTURE"] = str(scan)
                try:
                    subprocess.run(
                        [node, str(ROOT / "node_modules/@playwright/test/cli.js"), "test",
                         *(["stage2.spec.ts"] if args.retrieval else []), "stage3.spec.ts",
                         "--config=playwright.config.ts"], cwd=ROOT / "frontend", env=env, check=True,
                    )
                finally:
                    scan.unlink(missing_ok=True)
                if args.retrieval:
                    subprocess.run(
                        [node, str(ROOT / "node_modules/@playwright/test/cli.js"), "test", "stage4.spec.ts",
                         "--config=playwright.config.ts"], cwd=ROOT / "frontend", env=env, check=True,
                    )
        finally:
            for process in reversed(list(processes.values())):
                stop_process(process)
            for log in logs.values():
                log.close()
    print(json.dumps({
        "result": "passed", "stage": 4 if args.retrieval else 3, "real_s3": True, "real_celery_valkey": True,
        "real_postgresql": True, "api_workers": 2, "browser": args.browser, "regression": args.regression,
        "broker_pause_recovery": args.regression,
        "owned_resources_cleaned": True,
        "stage4_real_embedding_elasticsearch": args.retrieval,
    }))


if __name__ == "__main__":
    main()
