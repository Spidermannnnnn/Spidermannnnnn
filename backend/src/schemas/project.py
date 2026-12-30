from pydantic import BaseModel


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None


class ProjectOut(ProjectCreate):
    id: int
    owner_id: int

    class Config:
        from_attributes = True
