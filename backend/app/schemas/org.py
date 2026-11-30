from pydantic import BaseModel, Field


class StationIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class StationOut(BaseModel):
    id: int
    name: str
    status: str

    model_config = {"from_attributes": True}


class RoomIn(BaseModel):
    station_id: int
    name: str = Field(min_length=1, max_length=100)


class RoomOut(BaseModel):
    id: int
    station_id: int
    name: str
    status: str

    model_config = {"from_attributes": True}
