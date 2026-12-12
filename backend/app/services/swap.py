from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    DutyShift, LeaveRequest, LeaveRequestItem, Person, SubstituteRequest, SwapItem, SwapRequest,
)
from app.models.enums import (
    DutyMark, DutyStatus, LeaveStatus, Role, SubstituteStatus, SwapStatus,
)
from app.services.leave import notify
from collections.abc import Sequence

from app.schemas.swap import SwapShiftBrief

TZ = ZoneInfo("Asia/Shanghai")


async def _valid_shift(db: AsyncSession, shift_id: int, owner_id: int) -> DutyShift:
    ds = await db.get(DutyShift, shift_id)
    if not ds:
        raise AppError("invalid_shift", "班次不存在", 400)
    if ds.original_person_id != owner_id:
        raise AppError("not_yours", "班次不属于该人员", 403)
    now = datetime.now(TZ)
    end_dt = datetime.combine(ds.duty_date, ds.end_time or time.max, tzinfo=TZ)
    if ds.end_time and ds.start_time and ds.end_time <= ds.start_time:
        end_dt += timedelta(days=1)
    if now >= end_dt or ds.status != DutyStatus.scheduled \
            or ds.leave_request_id or ds.swap_request_id or ds.substitute_request_id:
        raise AppError("shift_unavailable", "班次不可换班（已结束或已占用）", 409)
    return ds


async def create_swap(db: AsyncSession, initiator: Person, target_id: int, pairs) -> SwapRequest:
    if target_id == initiator.id:
        raise AppError("self_swap", "不可与自己换班", 400)
    if not pairs or len({p.initiator_shift_id for p in pairs}) != len(pairs):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    initiator_ids = {p.initiator_shift_id for p in pairs}
    target_ids = {p.target_shift_id for p in pairs}
    # 两侧必须各自不重复且数量相等，否则无法构成一次等量互换
    if len(target_ids) != len(pairs) or len(initiator_ids) != len(target_ids):
        raise AppError("bad_pairs", "换班班次数量需一致且不可重复", 400)
    if initiator_ids & target_ids:
        raise AppError("overlap", "双方班次不得重叠", 400)
    for p in pairs:
        await _valid_shift(db, p.initiator_shift_id, initiator.id)
        await _valid_shift(db, p.target_shift_id, target_id)
    dup = (await db.execute(
        select(SwapRequest.id)
        .join(SwapItem, SwapItem.swap_request_id == SwapRequest.id)
        .where(
            SwapRequest.status == SwapStatus.pending,
            SwapRequest.initiator_id == initiator.id,
            SwapItem.initiator_shift_id.in_(initiator_ids),
        )
    )).scalars().first()
    if dup is not None:
        raise AppError("duplicate_swap", "该班次已有待确认的换班申请", 409)
    all_ids = initiator_ids | target_ids
    pending_sub = (await db.execute(
        select(SubstituteRequest.id).where(
            SubstituteRequest.status == SubstituteStatus.pending,
            SubstituteRequest.duty_shift_id.in_(all_ids),
        )
    )).scalars().first()
    if pending_sub is not None:
        raise AppError("shift_unavailable", "所选班次已有待确认的代班申请", 409)
    pending_leave = (await db.execute(
        select(LeaveRequestItem.id)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestItem.leave_request_id)
        .where(
            LeaveRequest.status.in_((LeaveStatus.pending, LeaveStatus.awaiting_coverage, LeaveStatus.approved)),
            LeaveRequestItem.duty_shift_id.in_(all_ids),
        )
    )).scalars().first()
    if pending_leave is not None:
        raise AppError("shift_unavailable", "所选班次已有待审批/生效中的请假", 409)
    sw = SwapRequest(room_id=initiator.room_id, initiator_id=initiator.id, target_id=target_id)
    db.add(sw)
    await db.flush()
    for p in pairs:
        db.add(SwapItem(swap_request_id=sw.id, initiator_shift_id=p.initiator_shift_id,
                        target_shift_id=p.target_shift_id))
    await notify(db, target_id, "swap_pending", "换班待确认", f"{initiator.name} 向你发起换班", "swap", sw.id)
    await db.flush()
    return sw


async def confirm(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id != sw.target_id:
        raise AppError("forbidden", "仅对方可确认", 403)
    if sw.status != SwapStatus.pending:
        raise AppError("bad_state", "该换班不可确认", 409)
    items = (await db.execute(select(SwapItem).where(SwapItem.swap_request_id == sw.id))).scalars().all()
    for it in items:
        a = await db.get(DutyShift, it.initiator_shift_id)
        b = await db.get(DutyShift, it.target_shift_id)
        a.actual_person_id, b.actual_person_id = sw.target_id, sw.initiator_id
        a.mark = b.mark = DutyMark.swap
        a.swap_request_id = b.swap_request_id = sw.id
        a.status = b.status = DutyStatus.scheduled
    sw.status = SwapStatus.effective
    directors = (await db.execute(
        select(Person.id).where(Person.room_id == sw.room_id, Person.role == Role.director)
    )).scalars().all()
    for did in directors:
        await notify(db, did, "swap_effective", "换班已生效", f"换班 #{sw.id} 已生效", "swap", sw.id)
    await notify(db, sw.initiator_id, "swap_effective", "换班已生效",
                 f"换班 #{sw.id} 已由对方确认，排班已互换", "swap", sw.id)
    await db.flush()


async def _revert(db: AsyncSession, sw: SwapRequest) -> None:
    items = (await db.execute(select(SwapItem).where(SwapItem.swap_request_id == sw.id))).scalars().all()
    for it in items:
        a = await db.get(DutyShift, it.initiator_shift_id)
        b = await db.get(DutyShift, it.target_shift_id)
        a.actual_person_id, b.actual_person_id = sw.initiator_id, sw.target_id
        a.mark = b.mark = DutyMark.none
        a.swap_request_id = b.swap_request_id = None
    await db.flush()


async def reject(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id != sw.target_id or sw.status != SwapStatus.pending:
        raise AppError("bad_state", "不可拒绝", 409)
    sw.status = SwapStatus.rejected
    await notify(db, sw.initiator_id, "swap_rejected", "换班被拒绝", f"换班 #{sw.id} 被拒绝", "swap", sw.id)
    await db.flush()


async def director_reject(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.room_id != sw.room_id:
        raise AppError("forbidden", "无权操作其他机房", 403)
    if sw.status == SwapStatus.effective:
        await _revert(db, sw)
    elif sw.status != SwapStatus.pending:
        raise AppError("bad_state", "当前状态不可驳回", 409)
    sw.status = SwapStatus.director_rejected
    for pid in (sw.initiator_id, sw.target_id):
        await notify(db, pid, "swap_director_rejected", "换班被主任驳回", f"换班 #{sw.id} 已被驳回", "swap", sw.id)
    await db.flush()


async def cancel(db: AsyncSession, sw: SwapRequest, actor: Person) -> None:
    if actor.id not in (sw.initiator_id, sw.target_id) and actor.role != Role.director:
        raise AppError("forbidden", "无权取消", 403)
    if sw.status == SwapStatus.effective:
        await _revert(db, sw)
    elif sw.status != SwapStatus.pending:
        raise AppError("bad_state", "当前状态不可取消", 409)
    sw.status = SwapStatus.cancelled
    await db.flush()


async def load_briefs(
    db: AsyncSession, swaps: Sequence[SwapRequest]
) -> dict[int, tuple[list[SwapShiftBrief], list[SwapShiftBrief]]]:
    """批量装载换班单两侧的班次摘要，固定三次 IN 查询，不随单据数量增长。"""
    if not swaps:
        return {}
    ids = [s.id for s in swaps]
    result: dict[int, tuple[list[SwapShiftBrief], list[SwapShiftBrief]]] = {i: ([], []) for i in ids}

    items = (
        await db.execute(select(SwapItem).where(SwapItem.swap_request_id.in_(ids)))
    ).scalars().all()
    if not items:
        return result

    shift_ids = {it.initiator_shift_id for it in items} | {it.target_shift_id for it in items}
    shifts = {
        ds.id: ds
        for ds in (await db.execute(select(DutyShift).where(DutyShift.id.in_(shift_ids)))).scalars().all()
    }

    person_ids = {ds.original_person_id for ds in shifts.values() if ds.original_person_id}
    names: dict[int, str] = {}
    if person_ids:
        names = {
            p.id: p.name
            for p in (await db.execute(select(Person).where(Person.id.in_(person_ids)))).scalars().all()
        }

    def _brief(ds: DutyShift) -> SwapShiftBrief:
        return SwapShiftBrief(
            id=ds.id,
            duty_date=ds.duty_date,
            shift_name=ds.shift_name,
            start_time=ds.start_time,
            end_time=ds.end_time,
            person_id=ds.original_person_id,
            person_name=names.get(ds.original_person_id, "") if ds.original_person_id else "",
        )

    for it in items:
        init, tgt = result[it.swap_request_id]
        a = shifts.get(it.initiator_shift_id)
        b = shifts.get(it.target_shift_id)
        if a:
            init.append(_brief(a))
        if b:
            tgt.append(_brief(b))

    for init, tgt in result.values():
        init.sort(key=lambda x: (x.duty_date, x.start_time or time.min))
        tgt.sort(key=lambda x: (x.duty_date, x.start_time or time.min))
    return result
