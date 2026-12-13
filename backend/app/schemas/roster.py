from datetime import date, time

from pydantic import BaseModel


class RosterItemOut(BaseModel):
    id: int
    duty_date: date
    shift_def_id: int
    slot_index: int
    shift_name: str
    start_time: time
    end_time: time
    required_count: int
    color: str
    original_person_id: int
    actual_person_id: int
    status: str
    mark: str
    leave_request_id: int | None
    coverage_id: int | None
    conflict_reason: str | None
    leave_status: str | None = None
    leave_id: int | None = None
    person_name: str = ""
    original_person_name: str | None = None

    model_config = {"from_attributes": True}


class ConflictResolveIn(BaseModel):
    action: str  # keep | apply
