import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pymongo import AsyncMongoClient
from redis.asyncio import Redis
from sqlalchemy import text

from app.audit import MongoAuditLog
from app.cache import RedisCache
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import audit, auth, tasks

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # For a real production system use Alembic migrations instead of create_all.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    mongo = AsyncMongoClient(settings.mongo_url)
    audit_log = MongoAuditLog(mongo[settings.mongo_db]["audit_events"])
    try:
        await audit_log.ensure_indexes()
    except Exception:
        logging.getLogger(__name__).warning("could not create mongo indexes", exc_info=True)

    app.state.cache = RedisCache(redis)
    app.state.audit = audit_log
    yield

    await redis.aclose()
    await mongo.close()
    await engine.dispose()


app = FastAPI(title=get_settings().app_name, version="1.0.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(audit.router)


@app.get("/health/live", tags=["health"])
async def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
async def ready() -> dict[str, str]:
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(503, "database unavailable") from exc
    return {"status": "ready"}
