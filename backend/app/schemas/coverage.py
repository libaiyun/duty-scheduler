from pydantic import BaseModel


class AssignmentIn(BaseModel):
    duty_shift_id: int
    assignee_id: int | None = None


class BatchAssignIn(BaseModel):
    assignments: list[AssignmentIn]


class ReassignIn(BaseModel):
    assignee_id: int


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


class CoverageOut(BaseModel):
    id: int
    duty_shift_id: int
    assignee_id: int
    status: str
    forced: bool

    model_config = {"from_attributes": True}
