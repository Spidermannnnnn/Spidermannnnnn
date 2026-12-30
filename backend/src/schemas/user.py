from pydantic import BaseModel
from typing import Optional


class UserCreate(BaseModel):
    username: str
    password: str
    nickname: Optional[str] = None
    role: str = "user"  # admin | user


class UserUpdate(BaseModel):
    nickname: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None


class UserOut(BaseModel):
    id: int
    username: str
    nickname: Optional[str] = None
    role: str
    role_name: str
    is_superuser: bool
    is_active: bool
    created_at: Optional[object] = None

    class Config:
        from_attributes = True
