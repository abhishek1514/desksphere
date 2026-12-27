import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_tenant_db, require_roles
from app.models.entities import (
    IdempotencyKey,
    OutboxEvent,
    Ticket,
    TicketAuditLog,
    TicketMessage,
    TicketPriority,
    TicketStatus,
    User,
    UserRole,
)
from app.schemas.ticket import (
    TicketAuditLogOut,
    TicketCreate,
    TicketMessageCreate,
    TicketMessageOut,
    TicketOut,
    TicketUpdate,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    if idempotency_key:
        existing = await db.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.tenant_id == current_user.tenant_id,
                IdempotencyKey.key == idempotency_key,
            )
        )
        cached = existing.scalar_one_or_none()
        if cached:
            return cached.response_body

    ticket = Ticket(
        tenant_id=current_user.tenant_id,
        subject=payload.subject,
        description=payload.description,
        priority=payload.priority,
        status=TicketStatus.OPEN,
        created_by_id=current_user.id,
    )
    db.add(ticket)
    await db.flush()

    db.add(
        TicketAuditLog(
            tenant_id=current_user.tenant_id,
            ticket_id=ticket.id,
            actor_id=current_user.id,
            action="ticket_created",
            old_value=None,
            new_value={
                "subject": ticket.subject,
                "status": ticket.status.value,
                "priority": ticket.priority.value,
            },
        )
    )

    db.add(
        OutboxEvent(
            tenant_id=current_user.tenant_id,
            event_type="ticket.created",
            payload={
                "ticket_id": str(ticket.id),
                "subject": ticket.subject,
                "priority": ticket.priority.value,
                "created_by_id": str(current_user.id),
            },
            processed=False,
            attempts=0,
        )
    )

    await db.flush()
    await db.refresh(ticket)

    if idempotency_key:
        ticket_data = TicketOut.model_validate(ticket).model_dump(mode="json")
        db.add(
            IdempotencyKey(
                tenant_id=current_user.tenant_id,
                key=idempotency_key,
                response_status=201,
                response_body=ticket_data,
            )
        )

    await db.commit()
    return ticket


@router.get("", response_model=list[TicketOut])
async def list_tickets(
    q: str | None = Query(default=None, description="Full-text search query"),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority_filter: TicketPriority | None = Query(default=None, alias="priority"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    stmt = select(Ticket)

    if status_filter:
        stmt = stmt.where(Ticket.status == status_filter)
    if priority_filter:
        stmt = stmt.where(Ticket.priority == priority_filter)
    if q and q.strip():
        ts_query = func.plainto_tsquery("english", q.strip())
        stmt = stmt.where(Ticket.search_vector.op("@@")(ts_query))

    stmt = stmt.order_by(Ticket.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(
    ticket_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


@router.patch("/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    ticket_id: uuid.UUID,
    payload: TicketUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return ticket

    old_values = {}
    new_values = {}
    for field, new_val in update_data.items():
        old_val = getattr(ticket, field)
        if old_val != new_val:
            old_values[field] = str(old_val.value if hasattr(old_val, "value") else old_val)
            new_values[field] = str(new_val.value if hasattr(new_val, "value") else new_val)
            setattr(ticket, field, new_val)

    if new_values:
        db.add(
            TicketAuditLog(
                tenant_id=current_user.tenant_id,
                ticket_id=ticket.id,
                actor_id=current_user.id,
                action="ticket_updated",
                old_value=old_values,
                new_value=new_values,
            )
        )

    await db.flush()
    await db.refresh(ticket)
    await db.commit()
    return ticket


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket(
    ticket_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.ORG_ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    await db.delete(ticket)
    await db.commit()


@router.post(
    "/{ticket_id}/messages",
    response_model=TicketMessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_ticket_message(
    ticket_id: uuid.UUID,
    payload: TicketMessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found"
        )

    message = TicketMessage(
        tenant_id=current_user.tenant_id,
        ticket_id=ticket.id,
        sender_id=current_user.id,
        body=payload.body,
        is_internal=payload.is_internal,
    )
    db.add(message)
    await db.flush()

    db.add(
        TicketAuditLog(
            tenant_id=current_user.tenant_id,
            ticket_id=ticket.id,
            actor_id=current_user.id,
            action="message_added",
            old_value=None,
            new_value={
                "message_id": str(message.id),
                "is_internal": message.is_internal,
            },
        )
    )

    await db.flush()
    await db.refresh(message)
    await db.commit()
    return message


@router.get("/{ticket_id}/messages", response_model=list[TicketMessageOut])
async def list_ticket_messages(
    ticket_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found"
        )

    stmt = (
        select(TicketMessage)
        .where(TicketMessage.ticket_id == ticket.id)
        .order_by(TicketMessage.created_at.asc())
    )
    messages_result = await db.execute(stmt)
    return messages_result.scalars().all()


@router.get("/{ticket_id}/audit-logs", response_model=list[TicketAuditLogOut])
async def list_ticket_audit_logs(
    ticket_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_tenant_db),
):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found"
        )

    stmt = (
        select(TicketAuditLog)
        .where(TicketAuditLog.ticket_id == ticket.id)
        .order_by(TicketAuditLog.created_at.desc())
    )
    logs_result = await db.execute(stmt)
    return logs_result.scalars().all()
