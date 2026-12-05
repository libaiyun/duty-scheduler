from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ShiftGroupIn(BaseModel):
    persons: list[int]


class ShiftSequenceIn(BaseModel):
    shift_def_id: int
    sequence: list[ShiftGroupIn]


class VersionCreateIn(BaseModel):
    effective_from: str
    shifts: list[ShiftSequenceIn]
    change_note: str | None = None


class VersionUpdateIn(BaseModel):
    effective_from: str | None = None
    shifts: list[ShiftSequenceIn] | None = None
    change_note: str | None = None


class TemplateCreateIn(BaseModel):
    """Wizard 初始化时建模板 + v1（直接发布）。"""
    name: str
    description: str | None = None
    effective_from: str
    shifts: list[ShiftSequenceIn]
    change_note: str | None = None


# ---- 输出 ----

class ShiftGroupOut(BaseModel):
    persons: list[int]


class ShiftSequenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    shift_def_id: int
    sequence: list[ShiftGroupOut]


class TemplateVersionSummary(BaseModel):
    """版本摘要（不含 shifts 详情），用于列表/时间线。"""
    id: int
    template_id: int
    version_number: int
    parent_version_id: int | None
    effective_from: str
    cycle_days: int
    is_draft: bool
    is_current: bool
    change_note: str | None = None
    created_at: datetime | None = None


class TemplateVersionOut(TemplateVersionSummary):
    """版本详情（含 shifts 序列）。"""
    shifts: list[ShiftSequenceOut]


class TemplateOut(BaseModel):
    """模板（机房唯一）+ 版本摘要列表。"""
    id: int
    room_id: int
    name: str
    description: str | None
    current_version_id: int | None
    current_version: TemplateVersionSummary | None
    has_draft: bool
    draft_version: TemplateVersionSummary | None
    versions: list[TemplateVersionSummary]
