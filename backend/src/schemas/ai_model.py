from pydantic import BaseModel


class ModelCreate(BaseModel):
    name: str
    model_key: str
    model_type: str
    params: str | None = None


class ModelOut(ModelCreate):
    id: int
    owner_id: int

    class Config:
        from_attributes = True
