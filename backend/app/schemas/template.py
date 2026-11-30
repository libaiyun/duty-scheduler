from datetime import date

from pydantic import BaseModel, Field


class SlotIn(BaseModel):
    day_index: int = Field(ge=1)
    shift_def_id: int
    person_id: int
    slot_index: int = Field(ge=0)


class TemplateIn(BaseModel):
    room_id: int | None = None
    cycle_days: int = Field(ge=1, le=60)
    effective_from: date
    slots: list[SlotIn]


class SlotOut(BaseModel):
    day_index: int
    shift_def_id: int
    person_id: int
    slot_index: int


class TemplateOut(BaseModel):
    id: int
    room_id: int
    version: int
    cycle_days: int
    effective_from: date
    status: str
    slots: list[SlotOut]
