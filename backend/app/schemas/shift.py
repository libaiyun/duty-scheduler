from datetime import time

from pydantic import BaseModel, Field


class ShiftIn(BaseModel):
    room_id: int | None = None
    name: str = Field(min_length=1, max_length=50)
    start_time: time
    end_time: time
    required_count: int = Field(ge=1)
    color: str = "#409eff"


class ShiftOut(BaseModel):
    id: int
    room_id: int
    name: str
    start_time: time
    end_time: time
    required_count: int
    color: str
    status: str

    model_config = {"from_attributes": True}
