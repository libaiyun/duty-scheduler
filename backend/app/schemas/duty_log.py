from datetime import date

from pydantic import BaseModel, Field

_CONCLUSION = "^(normal|abnormal)$"


class DutyLogIn(BaseModel):
    duty_shift_id: int
    conclusion: str = Field(pattern=_CONCLUSION)
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool = False


class DutyLogPatchIn(BaseModel):
    conclusion: str | None = Field(default=None, pattern=_CONCLUSION)
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool | None = None


class DutyLogOut(BaseModel):
    id: int
    duty_shift_id: int
    duty_date: date
    shift_name: str
    author_id: int
    author_name: str | None = None
    conclusion: str
    equipment_status: str | None = None
    issues_handling: str | None = None
    handover: str | None = None
    remark: str | None = None
    has_broadcast_incident: bool
    editable: bool
