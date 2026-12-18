from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import AuditLog, get_audit
from app.cache import Cache, get_cache
from app.config import get_settings
from app.deps import CurrentUser, DbSession
from app.models import Task, TaskStatus
from app.schemas import TaskCreate, TaskOut, TaskPage, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])

CacheDep = Annotated[Cache, Depends(get_cache)]
AuditDep = Annotated[AuditLog, Depends(get_audit)]


def _cache_key(user_id: int, task_id: int) -> str:
    # The user id is part of the key so one user can never read another's cached task.
    return f"task:{user_id}:{task_id}"


async def _get_owned_task(db: AsyncSession, task_id: int, user_id: int) -> Task:
    task = await db.get(Task, task_id)
    if task is None or task.owner_id != user_id:
        # 404 (not 403) so we don't leak which task ids exist.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, user: CurrentUser, db: DbSession, audit: AuditDep) -> Task:
    task = Task(**payload.model_dump(), owner_id=user.id)
    db.add(task)
    await db.commit()
    await db.refresh(task)
    await audit.record(user.id, "task.created", task.id, {"title": task.title})
    return task


@router.get("", response_model=TaskPage)
async def list_tasks(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskPage:
    conditions = [Task.owner_id == user.id]
    if status_filter:
        conditions.append(Task.status == status_filter)

    total = await db.scalar(select(func.count()).select_from(Task).where(*conditions))
    rows = await db.scalars(
        select(Task).where(*conditions).order_by(Task.id.desc()).limit(limit).offset(offset)
    )
    return TaskPage(
        items=[TaskOut.model_validate(t) for t in rows], total=total or 0, limit=limit, offset=offset
    )


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, user: CurrentUser, db: DbSession, cache: CacheDep) -> TaskOut:
    key = _cache_key(user.id, task_id)
    cached = await cache.get(key)
    if cached:
        return TaskOut.model_validate_json(cached)

    task = await _get_owned_task(db, task_id, user.id)
    out = TaskOut.model_validate(task)
    await cache.set(key, out.model_dump_json(), get_settings().cache_ttl_seconds)
    return out


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    user: CurrentUser,
    db: DbSession,
    cache: CacheDep,
    audit: AuditDep,
) -> Task:
    task = await _get_owned_task(db, task_id, user.id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(task, field, value)
    await db.commit()
    await db.refresh(task)
    await cache.delete(_cache_key(user.id, task_id))  # invalidate on write
    await audit.record(user.id, "task.updated", task.id, {"fields": sorted(changes)})
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int, user: CurrentUser, db: DbSession, cache: CacheDep, audit: AuditDep
) -> Response:
    task = await _get_owned_task(db, task_id, user.id)
    await db.delete(task)
    await db.commit()
    await cache.delete(_cache_key(user.id, task_id))
    await audit.record(user.id, "task.deleted", task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
