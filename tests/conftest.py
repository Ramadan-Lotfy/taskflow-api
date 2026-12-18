from datetime import UTC, datetime

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.audit import get_audit
from app.cache import get_cache
from app.database import Base, get_db
from app.main import app


class FakeCache:
    def __init__(self):
        self.store: dict[str, str] = {}
        self.gets = 0

    async def get(self, key):
        self.gets += 1
        return self.store.get(key)

    async def set(self, key, value, ttl):
        self.store[key] = value

    async def delete(self, key):
        self.store.pop(key, None)


class FakeAudit:
    def __init__(self):
        self.events: list[dict] = []

    async def record(self, user_id, action, resource_id=None, details=None):
        self.events.append(
            {
                "user_id": user_id,
                "action": action,
                "resource_id": resource_id,
                "details": details or {},
                "timestamp": datetime.now(UTC),
            }
        )

    async def list_for_user(self, user_id, limit=50):
        return [e for e in reversed(self.events) if e["user_id"] == user_id][:limit]


@pytest_asyncio.fixture
async def fake_cache():
    return FakeCache()


@pytest_asyncio.fixture
async def fake_audit():
    return FakeAudit()


@pytest_asyncio.fixture
async def client(fake_cache, fake_audit):
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def override_db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_cache] = lambda: fake_cache
    app.dependency_overrides[get_audit] = lambda: fake_audit

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    await engine.dispose()


async def register_and_login(client: AsyncClient, email: str = "ramadan@example.com") -> dict:
    password = "supersecret123"
    r = await client.post("/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    r = await client.post("/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
