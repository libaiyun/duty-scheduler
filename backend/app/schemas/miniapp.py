from pydantic import BaseModel, Field


class BindIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class MiniappLoginOut(BaseModel):
    status: str
    access_token: str | None = None
    refresh_token: str | None = None
    person_id: int | None = None
    role: str | None = None
    room_id: int | None = None
