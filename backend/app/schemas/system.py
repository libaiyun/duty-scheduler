from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HolidayIn(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=50)
    type: str = "holiday"


class HolidaySyncIn(BaseModel):
    source: Literal["builtin", "url", "file"] = "builtin"
    year: int = Field(ge=2000, le=2100)
    url: str | None = Field(default=None, max_length=500)
    content: str | None = None


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holiday_date: date
    name: str
    type: str
