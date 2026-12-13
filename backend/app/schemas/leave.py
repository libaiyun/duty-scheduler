from datetime import date, datetime

from pydantic import BaseModel, Field


class LeaveCreateIn(BaseModel):
    leave_type: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    shift_ids: list[int] | None = None
    date_from: date | None = None
    date_to: date | None = None


class LeaveRejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


class LeaveOptionOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str
    start_time: str
    end_time: str
    reason: str | None = None


class LeaveItemOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str

    model_config = {"from_attributes": False}


class LeaveOut(BaseModel):
    id: int
    person_id: int
    person_name: str
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    reject_reason: str | None
    total_shifts: int
    covered_shifts: int
    created_at: datetime | None
    items: list[LeaveItemOut]


class LeaveItemDetailOut(BaseModel):
    duty_shift_id: int
    duty_date: date
    shift_name: str
    start_time: str
    end_time: str
    started: bool
    coverage_id: int | None
    coverage_status: str | None
    assignee_id: int | None
    assignee_name: str | None
    forced: bool


class LeaveEventOut(BaseModel):
    id: int
    type: str
    actor_id: int | None
    actor_name: str | None
    note: str | None
    created_at: datetime


class LeaveDetailOut(BaseModel):
    id: int
    person_id: int
    person_name: str
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    reject_reason: str | None
    approved_at: datetime | None
    created_at: datetime | None
    total_shifts: int
    covered_shifts: int
    items: list[LeaveItemDetailOut]
    events: list[LeaveEventOut]
