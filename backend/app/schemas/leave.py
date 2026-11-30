from datetime import date

from pydantic import BaseModel, Field


class LeaveCreateIn(BaseModel):
    leave_type: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    shift_ids: list[int] | None = None
    date_from: date | None = None
    date_to: date | None = None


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
    leave_type: str
    reason: str
    date_from: date
    date_to: date
    status: str
    items: list[LeaveItemOut]
