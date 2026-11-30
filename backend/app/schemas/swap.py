from pydantic import BaseModel


class SwapPairIn(BaseModel):
    initiator_shift_id: int
    target_shift_id: int


class SwapCreateIn(BaseModel):
    target_id: int
    pairs: list[SwapPairIn]


class SwapOut(BaseModel):
    id: int
    initiator_id: int
    target_id: int
    status: str

    model_config = {"from_attributes": True}
