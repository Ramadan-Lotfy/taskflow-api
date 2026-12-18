from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.audit import AuditLog, get_audit
from app.deps import CurrentUser
from app.schemas import AuditEvent

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=list[AuditEvent])
async def my_audit_events(
    user: CurrentUser,
    audit: Annotated[AuditLog, Depends(get_audit)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict]:
    return await audit.list_for_user(user.id, limit)
