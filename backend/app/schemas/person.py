from pydantic import BaseModel, Field

from app.models.enums import Role


class PersonCreateIn(BaseModel):
    room_id: int | None = None
    name: str = Field(min_length=1, max_length=50)
    employee_no: str | None = None
    role: Role = Role.operator
    phone: str | None = None
    username: str | None = None
    password: str | None = Field(default=None, min_length=6)


class PersonUpdateIn(BaseModel):
    name: str | None = None
    role: Role | None = None
    phone: str | None = None
    room_id: int | None = None
    password: str | None = Field(default=None, min_length=6)


class PersonOut(BaseModel):
    id: int
    room_id: int | None
    name: str
    employee_no: str | None
    role: Role
    phone: str | None
    status: str
    username: str | None

    model_config = {"from_attributes": True}
