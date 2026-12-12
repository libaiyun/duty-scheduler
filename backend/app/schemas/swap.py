from datetime import date, time

from pydantic import BaseModel


class SwapPairIn(BaseModel):
    initiator_shift_id: int
    target_shift_id: int


class SwapCreateIn(BaseModel):
    target_id: int
    pairs: list[SwapPairIn]


class SwapShiftBrief(BaseModel):
    id: int
    duty_date: date
    shift_name: str
    start_time: time
    end_time: time
    person_id: int | None = None
    person_name: str = ""


class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str
    initiator_shifts: list[SwapShiftBrief] = []
    target_shifts: list[SwapShiftBrief] = []

    model_config = {"from_attributes": True}
