from pydantic import BaseModel


class SubstituteCreateIn(BaseModel):
    substitute_id: int
    duty_shift_id: int


class SubstituteOut(BaseModel):
    id: int
    requester_id: int
    substitute_id: int
    duty_shift_id: int
    status: str

    model_config = {"from_attributes": True}


class SubstituteCandidateOut(BaseModel):
    person_id: int
    name: str
    conflict: bool
