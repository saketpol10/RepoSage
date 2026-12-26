from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
from typing import Optional, List, Any


class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    username: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class RepoCreate(BaseModel):
    name: str
    description: str = ""
    github_url: str


class RepoOut(BaseModel):
    id: int
    name: str
    description: str
    github_url: Optional[str]
    status: str
    file_count: int
    chunk_count: int
    is_example: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    sources: List[Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionOut(BaseModel):
    id: int
    repo_id: int
    created_at: datetime
    messages: List[MessageOut] = []

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    repo_id: int
    query: str = Field(min_length=1, max_length=4000)
    session_id: Optional[int] = None
