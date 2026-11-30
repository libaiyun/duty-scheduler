from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class HolidayIn(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=50)
    type: str = "holiday"


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holiday_date: date
    name: str
    type: str
