import asyncio
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from threading import Barrier, Lock
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.cli import bootstrap_admin, purge_expired_sessions
from backend.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    PASSWORD_HASHER,
    REFRESH_COOKIE,
    digest,
    now,
)
from backend.db.models import AuthSession, LoginBucket, RefreshToken, User
from backend.main import create_app
from backend.users.schemas import UserCreate
from shared.common.config import get_settings
from shared.common.db import make_engine

ORIGIN = {"Origin": "http://127.0.0.1:3000"}
PASSWORD = "Synthetic-test-only-9182"
ROOT = Path(__file__).resolve().parents[1]


@lru_cache
def password_hash():
    return PASSWORD_HASHER.hash(PASSWORD)


@pytest.fixture
def account_app(tmp_path, monkeypatch, settings_factory):
    with isolated_account_database(tmp_path) as url:
        monkeypatch.setenv("DA_DATABASE_URL", url)
        monkeypatch.setenv("DA_DATABASE_ENABLED", "true")
        get_settings.cache_clear()
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")

        async def seed():
            engine = make_engine(url)
            try:
                async with async_sessionmaker(engine)() as db:
                    for name in ("admin", "alice", "bob"):
                        db.add(User(
                            username=name, display_name=name.title(), password_hash=password_hash(),
                            role="admin" if name == "admin" else "user", is_active=True, created_at=now(),
                        ))
                    await db.commit()
            finally:
                await engine.dispose()

        asyncio.run(seed())
        app = create_app(settings_factory(database_enabled=True, database_url=url))
        try:
            with TestClient(app) as client:
                yield client, url
        finally:
            get_settings.cache_clear()


@contextmanager
def isolated_account_database(tmp_path):
    master = os.environ.get("DA_STAGE2_TEST_DATABASE_URL")
    if not master:
        yield f"sqlite+aiosqlite:///{tmp_path / 'accounts.db'}"
        return
    parsed = make_url(master)
    if os.environ.get("DA_STAGE2_OWNED_TEST_DATABASE") != "1" or parsed.host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("PostgreSQL regression requires an explicitly owned local test container")
    name = "stage2_case_" + uuid4().hex

    async def database_command(sql):
        engine = make_engine(master)
        try:
            async with engine.connect() as connection:
                await (await connection.execution_options(isolation_level="AUTOCOMMIT")).execute(text(sql))
        finally:
            await engine.dispose()
    asyncio.run(database_command(f'CREATE DATABASE "{name}"'))
    try:
        yield parsed.set(database=name).render_as_string(hide_password=False)
    finally:
        # Only this randomly named database was created here. Never reset a supplied DB.
        asyncio.run(database_command(f'DROP DATABASE "{name}"'))


def login(client, username="alice"):
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response


def headers(client):
    return {**ORIGIN, "X-CSRF-Token": client.cookies.get(CSRF_COOKIE, "")}


def test_login_me_cookie_security_and_safe_storage(account_app):
    client, url = account_app
    response = login(client)
    assert response.json()["user"]["username"] == "alice"
    assert client.get("/api/v1/auth/me").json()["user"]["role"] == "user"
    cookies = response.headers.get_list("set-cookie")
    assert any("da_access=" in c and "HttpOnly" in c and "Path=/api" in c and "SameSite=lax" in c for c in cookies)
    assert any("da_refresh=" in c and "HttpOnly" in c and "Path=/api/v1/auth" in c for c in cookies)
    assert PASSWORD not in response.text and "password_hash" not in response.text

    async def inspect():
        engine = make_engine(url)
        async with engine.connect() as conn:
            encoded = (await conn.execute(text("SELECT password_hash FROM users LIMIT 1"))).scalar()
            access = (await conn.execute(text("SELECT access_digest FROM auth_sessions"))).scalar()
        await engine.dispose()
        return encoded, access
    encoded, access = asyncio.run(inspect())
    assert encoded.startswith("$argon2id$")
    assert access == digest(client.cookies[ACCESS_COOKIE])
    assert client.cookies[ACCESS_COOKIE] not in response.text


def test_login_errors_and_no_public_signup(account_app):
    client, _url = account_app
    for name in ("alice", "nobody"):
        response = client.post("/api/v1/auth/login", json={"username": name, "password": "wrong"}, headers=ORIGIN)
        assert response.status_code == 401
        assert "wrong" not in response.text
    assert client.post("/api/v1/auth/register", json={}).status_code == 404
    assert client.get("/api/v1/notebooks").status_code == 401


def test_origin_and_csrf_are_enforced(account_app):
    client, _url = account_app
    assert client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}).status_code == 403
    login(client)
    for extra in ({}, {"X-CSRF-Token": "wrong"}, {"Origin": "https://evil.example", "X-CSRF-Token": client.cookies[CSRF_COOKIE]}):
        assert client.post("/api/v1/notebooks", json={"title": "No"}, headers=extra).status_code == 403
    assert client.post("/api/v1/notebooks", json={"title": "Yes"}, headers=headers(client)).status_code == 201
    # Matching attacker-chosen cookie/header is still rejected by the session-bound digest.
    saved = httpx.Cookies(client.cookies)
    client.cookies.clear()
    client.cookies.update({ACCESS_COOKIE: saved[ACCESS_COOKIE], CSRF_COOKIE: "forged"})
    assert client.post("/api/v1/notebooks", json={"title": "No"}, headers=headers(client)).status_code == 403


def test_non_ascii_csrf_is_rejected_instead_of_crashing(account_app):
    client, _url = account_app
    login(client)
    assert client.post("/api/v1/notebooks", json={"title": "No"},
                       headers={**ORIGIN, "X-CSRF-Token": b"\xff"}).status_code == 403


def test_extreme_page_is_validation_error_not_database_failure(account_app):
    client, _url = account_app
    login(client)
    assert client.get("/api/v1/notebooks", params={"page": "9" * 100}).status_code == 422
    login(client, "admin")
    assert client.get("/api/v1/admin/users", params={"page": "9" * 100}).status_code == 422


def test_notebook_crud_search_pagination_and_strict_input(account_app):
    client, _url = account_app
    login(client)
    created = client.post("/api/v1/notebooks", json={"title": "  Research %  ", "description": "Synthetic"}, headers=headers(client))
    assert created.status_code == 201
    item = created.json()
    assert item["title"] == "Research %"
    assert client.get(f"/api/v1/notebooks/{item['id']}").json()["description"] == "Synthetic"
    assert client.get("/api/v1/notebooks?q=%25").json()["total"] == 1
    assert client.get("/api/v1/notebooks?q=missing").json()["total"] == 0
    assert client.get("/api/v1/notebooks?page=2&page_size=1").json()["items"] == []
    assert client.get("/api/v1/notebooks?page_size=101").status_code == 422
    assert client.post("/api/v1/notebooks", json={"title": "bad", "owner_id": str(uuid4())}, headers=headers(client)).status_code == 422
    assert client.post("/api/v1/notebooks", json={"title": " "}, headers=headers(client)).status_code == 422
    path = f"/api/v1/notebooks/{item['id']}"
    assert client.put(path, json={"title": "Renamed"}, headers=headers(client)).json()["title"] == "Renamed"
    assert client.delete(path, headers=headers(client)).status_code == 204
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("other", ["bob", "admin"])
def test_notebook_isolation_also_applies_to_admin(account_app, other):
    client, _url = account_app
    login(client)
    identifier = client.post("/api/v1/notebooks", json={"title": "Private Alice"}, headers=headers(client)).json()["id"]
    login(client, other)
    assert client.get("/api/v1/notebooks").json()["total"] == 0
    path = f"/api/v1/notebooks/{identifier}"
    assert client.get(path).status_code == 404
    assert client.put(path, json={"title": "Stolen"}, headers=headers(client)).status_code == 404
    assert client.delete(path, headers=headers(client)).status_code == 404


def test_refresh_rotates_and_replay_revokes_entire_session(account_app):
    client, _url = account_app
    login(client)
    before = httpx.Cookies(client.cookies)
    response = client.post("/api/v1/auth/refresh", headers=headers(client))
    assert response.status_code == 200, response.text
    after = httpx.Cookies(client.cookies)
    assert before[REFRESH_COOKIE] != after[REFRESH_COOKIE]
    assert before[ACCESS_COOKIE] != after[ACCESS_COOKIE]
    client.cookies = before
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 401
    client.cookies = after
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 401


def test_expired_access_can_refresh_but_expired_session_cannot(account_app):
    client, url = account_app
    login(client)

    async def expire(session=False):
        engine = make_engine(url)
        async with async_sessionmaker(engine)() as db:
            await db.execute(update(AuthSession).values(
                **({"expires_at": now() - 1} if session else {"access_expires_at": now() - 1})
            ))
            await db.commit()
        await engine.dispose()
    asyncio.run(expire())
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 200
    asyncio.run(expire(True))
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 401


def test_logout_revokes_server_side_not_only_cookies(account_app):
    client, _url = account_app
    login(client)
    saved = httpx.Cookies(client.cookies)
    assert client.post("/api/v1/auth/logout", headers=headers(client)).status_code == 204
    assert ACCESS_COOKIE not in client.cookies and REFRESH_COOKIE not in client.cookies
    client.cookies = saved
    assert client.get("/api/v1/notebooks").status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 401


def test_admin_create_disable_reenable_and_no_role_escalation(account_app):
    client, _url = account_app
    login(client)
    body = {"username": "charlie", "display_name": "Charlie", "password": PASSWORD}
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.post("/api/v1/admin/users", json=body, headers=headers(client)).status_code == 403
    assert client.patch(f"/api/v1/admin/users/{uuid4()}", json={"is_active": False},
                        headers=headers(client)).status_code == 403
    login(client, "admin")
    assert client.post("/api/v1/admin/users", json={**body, "role": "admin"}, headers=headers(client)).status_code == 422
    response = client.post("/api/v1/admin/users", json=body, headers=headers(client))
    assert response.status_code == 201
    user_id = response.json()["id"]
    assert response.json()["role"] == "user"
    assert client.post("/api/v1/admin/users", json=body, headers=headers(client)).status_code == 409
    admin_cookies = httpx.Cookies(client.cookies)
    login(client, "charlie")
    charlie_cookies = httpx.Cookies(client.cookies)
    client.cookies = admin_cookies
    assert client.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": False}, headers=headers(client)).status_code == 200
    client.cookies = charlie_cookies
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies = admin_cookies
    assert client.patch(f"/api/v1/admin/users/{user_id}", json={"is_active": True}, headers=headers(client)).status_code == 200
    client.cookies = charlie_cookies
    assert client.get("/api/v1/auth/me").status_code == 401


def test_user_can_only_revoke_own_sessions(account_app):
    client, _url = account_app
    login(client)
    session = client.get("/api/v1/auth/sessions").json()["items"][0]
    alice = httpx.Cookies(client.cookies)
    login(client, "bob")
    assert client.delete(f"/api/v1/auth/sessions/{session['id']}", headers=headers(client)).status_code == 404
    client.cookies = alice
    assert client.delete(f"/api/v1/auth/sessions/{session['id']}", headers=headers(client)).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_login_attempt_limit_persists_in_database(account_app):
    client, _url = account_app
    for _ in range(10):
        assert client.post("/api/v1/auth/login", json={"username": "alice", "password": "wrong"}, headers=ORIGIN).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}, headers=ORIGIN).status_code == 429


def test_login_limit_opens_again_after_its_window(account_app):
    client, url = account_app
    login(client)

    async def expire():
        engine = make_engine(url)
        try:
            async with async_sessionmaker(engine)() as db:
                await db.execute(update(LoginBucket).values(attempts=50, expires_at=now() - 1))
                await db.commit()
        finally:
            await engine.dispose()
    asyncio.run(expire())
    assert login(client).status_code == 200


def test_password_verification_parallelism_is_bounded(account_app, monkeypatch):
    client, _url = account_app
    lock, barrier = Lock(), Barrier(6)
    active, maximum = 0, 0

    def verify(_encoded, _password):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
        try:
            time.sleep(0.03)
            return True
        finally:
            with lock:
                active -= 1
    monkeypatch.setattr("backend.auth.service.verify_password", verify)

    def attempt(_index):
        barrier.wait(timeout=10)
        return client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}, headers=ORIGIN).status_code
    with ThreadPoolExecutor(max_workers=6) as executor:
        assert list(executor.map(attempt, range(6))) == [200] * 6
    assert maximum == 2


def test_missing_database_returns_safe_503(settings_factory):
    with TestClient(create_app(settings_factory())) as client:
        response = client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}, headers=ORIGIN)
    assert response.status_code == 503


def test_session_cleanup_failure_is_also_a_safe_503(settings_factory):
    class BrokenSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            raise SQLAlchemyError("PRIVATE_CLEANUP_SECRET")

        async def execute(self, *_args):
            raise SQLAlchemyError("PRIVATE_QUERY_SECRET")

    app = create_app(settings_factory())
    with TestClient(app) as client:
        app.state.session_factory = BrokenSession
        client.cookies[ACCESS_COOKIE] = "a" * 43
        response = client.get("/api/v1/notebooks")
    assert response.status_code == 503
    assert "PRIVATE" not in response.text


def test_access_and_refresh_tokens_cannot_be_interchanged(account_app):
    client, _url = account_app
    login(client)
    access, refresh, csrf = client.cookies[ACCESS_COOKIE], client.cookies[REFRESH_COOKIE], client.cookies[CSRF_COOKIE]
    client.cookies.clear()
    client.cookies.update({ACCESS_COOKIE: refresh, REFRESH_COOKIE: access, CSRF_COOKIE: csrf})
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 401


def test_secure_cookie_flag_and_ttl_are_enforced(account_app):
    client, _url = account_app
    client.app.state.settings.cookie_secure = True
    client.base_url = "https://testserver"
    response = login(client)
    assert all("Secure" in value for value in response.headers.get_list("set-cookie"))
    body = response.json()
    assert 0 < body["access_expires_at"] - now() <= 900
    assert 0 < body["session_expires_at"] - now() <= 604800
    assert client.get("/api/v1/auth/me").status_code == 200


def test_missing_migrations_returns_safe_503(tmp_path, settings_factory):
    url = f"sqlite+aiosqlite:///{tmp_path / 'empty.db'}"
    with TestClient(create_app(settings_factory(database_enabled=True, database_url=url))) as client:
        response = client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}, headers=ORIGIN)
    assert response.status_code == 503
    assert "empty.db" not in response.text and PASSWORD not in response.text


def test_bootstrap_is_explicit_one_time_and_password_is_hashed(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{tmp_path / 'bootstrap.db'}"
    monkeypatch.setenv("DA_DATABASE_URL", url)
    monkeypatch.setenv("DA_DATABASE_ENABLED", "true")
    get_settings.cache_clear()
    try:
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        body = UserCreate(username="first-admin", display_name="First Admin", password=PASSWORD)
        identifier = asyncio.run(bootstrap_admin(body))
        assert identifier
        with pytest.raises(ValueError, match="already exists"):
            asyncio.run(bootstrap_admin(body))
        with TestClient(create_app(get_settings())) as client:
            response = client.post("/api/v1/auth/login", json={"username": "first-admin", "password": PASSWORD}, headers=ORIGIN)
            assert response.status_code == 200
            assert response.json()["user"]["role"] == "admin"
    finally:
        get_settings.cache_clear()


def test_cleanup_removes_only_expired_session_data(account_app):
    client, url = account_app
    login(client)
    assert client.post("/api/v1/auth/refresh", headers=headers(client)).status_code == 200

    async def snapshot(expire=False):
        engine = make_engine(url)
        try:
            async with async_sessionmaker(engine)() as db:
                if expire:
                    await db.execute(update(AuthSession).values(expires_at=now() - 1))
                    await db.commit()
                return (await db.scalar(select(func.count()).select_from(AuthSession)),
                        await db.scalar(select(func.count()).select_from(RefreshToken)))
        finally:
            await engine.dispose()

    # Even consumed refresh digests remain while the session has not expired.
    asyncio.run(purge_expired_sessions())
    assert asyncio.run(snapshot()) == (1, 2)
    asyncio.run(snapshot(True))
    asyncio.run(purge_expired_sessions())
    assert asyncio.run(snapshot()) == (0, 0)


def test_inactive_user_cannot_login_and_admin_cannot_disable_admin(account_app):
    client, _url = account_app
    response = login(client, "admin")
    admin_id = response.json()["user"]["id"]
    assert client.patch(f"/api/v1/admin/users/{admin_id}", json={"is_active": False}, headers=headers(client)).status_code == 403
    bob_id = next(u["id"] for u in client.get("/api/v1/admin/users").json()["items"] if u["username"] == "bob")
    assert client.patch(f"/api/v1/admin/users/{bob_id}", json={"is_active": False}, headers=headers(client)).status_code == 200
    client.cookies.clear()
    assert client.post("/api/v1/auth/login", json={"username": "bob", "password": PASSWORD}, headers=ORIGIN).status_code == 401
