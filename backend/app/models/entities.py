from datetime import date, datetime, time

from sqlalchemy import (
    Boolean, Date, DateTime, Enum as SAEnum, ForeignKey, Integer, JSON, String, Text, Time,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import (
    CoverageStatus, DutyMark, DutyStatus, LeaveStatus, LogConclusion, PersonStatus, Role,
    ShiftDefStatus, SubstituteStatus, SwapStatus,
)


class Station(Base, TimestampMixin):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="active")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="active")


class Person(Base, TimestampMixin):
    __tablename__ = "persons"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(50))
    employee_no: Mapped[str | None] = mapped_column(String(50), nullable=True)
    role: Mapped[Role] = mapped_column(SAEnum(Role), default=Role.operator)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[PersonStatus] = mapped_column(SAEnum(PersonStatus), default=PersonStatus.active)
    username: Mapped[str | None] = mapped_column(String(50), unique=True, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    openid: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)


class ShiftDefinition(Base, TimestampMixin):
    __tablename__ = "shift_definitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    name: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    required_count: Mapped[int] = mapped_column(Integer, default=1)
    color: Mapped[str] = mapped_column(String(20), default="#409eff")
    status: Mapped[ShiftDefStatus] = mapped_column(SAEnum(ShiftDefStatus), default=ShiftDefStatus.active)


class CycleTemplate(Base, TimestampMixin):
    """机房排班配方（每个机房唯一）。配方本身不含序列数据，序列存在 CycleTemplateVersion 上。"""
    __tablename__ = "cycle_templates"
    __table_args__ = (UniqueConstraint("room_id", name="uq_template_room"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("cycle_template_versions.id", name="fk_template_current_version"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)


class CycleTemplateVersion(Base, TimestampMixin):
    """模板的一个版本快照（线性链 v1→v2→v3）。只有 current 版本用于生成排班。"""
    __tablename__ = "cycle_template_versions"
    __table_args__ = (
        UniqueConstraint("template_id", "version_number", name="uq_version_template_number"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("cycle_templates.id"))
    version_number: Mapped[int] = mapped_column(Integer)
    parent_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("cycle_template_versions.id", name="fk_version_parent"), nullable=True
    )
    effective_from: Mapped[date] = mapped_column(Date)
    cycle_days: Mapped[int] = mapped_column(Integer)  # LCM
    is_draft: Mapped[bool] = mapped_column(Boolean, default=True)  # true=草稿未发布
    change_note: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 变更说明
    created_by: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)


class CycleTemplateSlot(Base):
    """某个版本下、每个班次的序列配置：sequence_index=第几组, person_index=组内第几个人。
    展开第 d 天（相对 version.effective_from 的偏移）时，取 sequence_index = offset % len(sequence)。"""
    __tablename__ = "cycle_template_slots"
    __table_args__ = (
        UniqueConstraint("version_id", "shift_def_id", "sequence_index", "person_index",
                         name="uq_tpl_shift_seq_person"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("cycle_template_versions.id"))
    shift_def_id: Mapped[int] = mapped_column(ForeignKey("shift_definitions.id"))
    sequence_index: Mapped[int] = mapped_column(Integer)  # 第几个组（0-based）
    person_index: Mapped[int] = mapped_column(Integer, default=0)  # 组内第几个人（0-based）
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))


class DutyShift(Base, TimestampMixin):
    __tablename__ = "duty_shifts"
    __table_args__ = (
        UniqueConstraint("room_id", "duty_date", "shift_def_id", "slot_index", name="uq_duty_slot"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    duty_date: Mapped[date] = mapped_column(Date, index=True)
    shift_def_id: Mapped[int] = mapped_column(ForeignKey("shift_definitions.id"))
    slot_index: Mapped[int] = mapped_column(Integer, default=0)
    shift_name: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    required_count: Mapped[int] = mapped_column(Integer, default=1)
    color: Mapped[str] = mapped_column(String(20), default="#409eff")
    template_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("cycle_template_versions.id", name="fk_duty_shifts_template_version_id"), nullable=True
    )
    original_person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    actual_person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    status: Mapped[DutyStatus] = mapped_column(SAEnum(DutyStatus), default=DutyStatus.scheduled)
    mark: Mapped[DutyMark] = mapped_column(SAEnum(DutyMark), default=DutyMark.none)
    leave_request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"), nullable=True)
    coverage_id: Mapped[int | None] = mapped_column(
        ForeignKey("coverages.id", name="fk_duty_shifts_coverage_id"), nullable=True
    )
    swap_request_id: Mapped[int | None] = mapped_column(ForeignKey("swap_requests.id"), nullable=True)
    substitute_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("substitute_requests.id", name="fk_duty_shifts_substitute_request_id"), nullable=True
    )
    conflict_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class LeaveRequest(Base, TimestampMixin):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    leave_type: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(Text)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    status: Mapped[LeaveStatus] = mapped_column(SAEnum(LeaveStatus), default=LeaveStatus.pending)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class LeaveRequestItem(Base):
    __tablename__ = "leave_request_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))


class Coverage(Base, TimestampMixin):
    __tablename__ = "coverages"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_request_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    assignee_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    assigned_by: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    forced: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[CoverageStatus] = mapped_column(SAEnum(CoverageStatus), default=CoverageStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SwapRequest(Base, TimestampMixin):
    __tablename__ = "swap_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    initiator_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    status: Mapped[SwapStatus] = mapped_column(SAEnum(SwapStatus), default=SwapStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SwapItem(Base):
    __tablename__ = "swap_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    swap_request_id: Mapped[int] = mapped_column(ForeignKey("swap_requests.id"), index=True)
    initiator_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    target_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))


class SubstituteRequest(Base, TimestampMixin):
    __tablename__ = "substitute_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    requester_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    substitute_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"))
    status: Mapped[SubstituteStatus] = mapped_column(SAEnum(SubstituteStatus), default=SubstituteStatus.pending)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DutyLog(Base, TimestampMixin):
    __tablename__ = "duty_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    duty_shift_id: Mapped[int] = mapped_column(ForeignKey("duty_shifts.id"), unique=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    conclusion: Mapped[LogConclusion] = mapped_column(SAEnum(LogConclusion))
    equipment_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    issues_handling: Mapped[str | None] = mapped_column(Text, nullable=True)
    handover: Mapped[str | None] = mapped_column(Text, nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    has_broadcast_incident: Mapped[bool] = mapped_column(Boolean, default=False)


class Message(Base, TimestampMixin):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    ref_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=__import__("sqlalchemy").func.now())


class Holiday(Base):
    __tablename__ = "holidays"
    id: Mapped[int] = mapped_column(primary_key=True)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True)
    name: Mapped[str] = mapped_column(String(50))
    type: Mapped[str] = mapped_column(String(20), default="holiday")


class MiniappBindCode(Base):
    __tablename__ = "miniapp_bind_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"), index=True)
    code: Mapped[str] = mapped_column(String(6), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class LeaveEvent(Base):
    __tablename__ = "leave_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    leave_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("persons.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
