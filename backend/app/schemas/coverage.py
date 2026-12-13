from datetime import date, datetime

from pydantic import BaseModel


class AssignmentIn(BaseModel):
    duty_shift_id: int
    assignee_id: int | None = None


class BatchAssignIn(BaseModel):
    assignments: list[AssignmentIn]


class ReassignIn(BaseModel):
    assignee_id: int


class CoverageBriefOut(BaseModel):
    id: int
    assignee_id: int
    assignee_name: str
    status: str
    forced: bool


class CandidateOut(BaseModel):
    person_id: int
    name: str
    coverage_30d: int
    holiday: bool
    conflict: bool


class ShiftCandidatesOut(BaseModel):
    duty_shift_id: int
    duty_date: str
    shift_name: str
    candidates: list[CandidateOut]
    coverage: CoverageBriefOut | None = None


class CoverageOut(BaseModel):
    id: int
    leave_request_id: int
    duty_shift_id: int
    assignee_id: int
    assigned_by: int
    forced: bool
    status: str
    confirmed_at: datetime | None
    duty_date: date | None
    shift_name: str
    start_time: str
    end_time: str
    leave_person_name: str
    leave_type: str
