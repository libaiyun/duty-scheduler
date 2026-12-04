from pydantic import BaseModel, ConfigDict, Field


class PersonGroupIn(BaseModel):
    """序列里的一个组，对应班次的 required_count 个值班人"""
    persons: list[int] = Field(..., min_length=1, description="该组值班人的 person_id 列表，长度须等于班次 required_count")


class ShiftSequenceIn(BaseModel):
    shift_def_id: int
    sequence: list[PersonGroupIn] = Field(..., min_length=1, description="班次序列：[组1, 组2, ...]，每个组是一组人")


class TemplateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    effective_from: str
    shifts: list[ShiftSequenceIn] = Field(..., min_length=1)


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    effective_from: str | None = Field(default=None)
    shifts: list[ShiftSequenceIn] | None = Field(default=None, description="如果传了，整体重写该模板的序列")


class ShiftSequenceOut(BaseModel):
    shift_def_id: int
    cycle_length: int
    groups: list[list[int]]  # [[pid, pid], [pid, pid], ...]


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_id: int
    name: str
    description: str | None
    cycle_days: int  # LCM 自动计算
    effective_from: str
    is_active: bool
    roster_in_sync: bool
    created_by: int | None
    shifts: list[ShiftSequenceOut]
