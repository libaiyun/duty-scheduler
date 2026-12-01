from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_person, require_roles
from app.core.errors import AppError, not_found
from app.db.session import get_session
from app.models import Coverage, DutyShift, LeaveRequest, LeaveRequestItem, Person
from app.models.enums import Role
from app.schemas.coverage import (
    BatchAssignIn, CandidateOut, CoverageOut, ReassignIn, ShiftCandidatesOut,
)
from app.services import coverage as svc

router = APIRouter(tags=["coverage"])
director = require_roles(Role.director, Role.admin)


@router.get("/leaves/{leave_id}/coverage-candidates", response_model=list[ShiftCandidatesOut])
async def candidates(leave_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if actor.role != Role.admin and leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    items = (await db.execute(
        select(LeaveRequestItem).where(LeaveRequestItem.leave_request_id == leave_id)
    )).scalars().all()
    out = []
    for it in items:
        ds = await db.get(DutyShift, it.duty_shift_id)
        if ds.status.value == "covered":
            continue
        cands = await svc.shift_candidates(db, ds)
        out.append(ShiftCandidatesOut(
            duty_shift_id=ds.id, duty_date=str(ds.duty_date), shift_name=ds.shift_name,
            candidates=[CandidateOut(**c) for c in cands],
        ))
    return out


@router.get("/leaves/{leave_id}/coverages", response_model=list[CoverageOut])
async def leave_coverages(leave_id: int, db: AsyncSession = Depends(get_session),
                          actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if actor.role != Role.admin and leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    rows = (await db.execute(
        select(Coverage).where(Coverage.leave_request_id == leave_id).order_by(Coverage.id)
    )).scalars().all()
    return list(rows)


@router.post("/leaves/{leave_id}/coverages/batch-assign")
async def batch_assign(leave_id: int, body: BatchAssignIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    leave = await db.get(LeaveRequest, leave_id)
    if not leave:
        raise not_found("请假单不存在")
    if actor.role != Role.admin and leave.room_id != actor.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    succeeded, failed = [], []
    for a in body.assignments:
        if a.assignee_id is None:
            continue
        ds = await db.get(DutyShift, a.duty_shift_id)
        try:
            cov = await svc.assign_one(db, leave, ds, a.assignee_id, actor)
            succeeded.append(cov.id)
        except AppError as e:
            failed.append({"duty_shift_id": a.duty_shift_id, "reason": e.detail.get("message")})
    await db.commit()
    return {"succeeded": succeeded, "failed": failed}


@router.patch("/coverages/{coverage_id}/reassign", response_model=CoverageOut)
async def reassign(coverage_id: int, body: ReassignIn, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.reassign(db, cov, body.assignee_id, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/confirm", response_model=CoverageOut)
async def confirm(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.confirm(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/reject", response_model=CoverageOut)
async def reject(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(get_current_person)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.reject(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/force", response_model=CoverageOut)
async def force(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.force(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.post("/coverages/{coverage_id}/revoke", response_model=CoverageOut)
async def revoke(coverage_id: int, db: AsyncSession = Depends(get_session), actor: Person = Depends(director)):
    cov = await db.get(Coverage, coverage_id)
    if not cov:
        raise not_found("顶班任务不存在")
    await svc.revoke(db, cov, actor)
    await db.commit()
    await db.refresh(cov)
    return cov


@router.get("/coverages/mine", response_model=list[CoverageOut])
async def my_coverages(db: AsyncSession = Depends(get_session),
                       actor: Person = Depends(get_current_person)):
    rows = (await db.execute(
        select(Coverage).where(Coverage.assignee_id == actor.id).order_by(Coverage.id.desc())
    )).scalars().all()
    return list(rows)
