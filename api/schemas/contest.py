from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ContestCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str | None = None
    starts_at: datetime
    ends_at: datetime
    is_published: bool = False


class ContestRead(BaseModel):
    id: UUID
    title: str
    description: str | None
    starts_at: datetime
    ends_at: datetime
    is_published: bool

    model_config = ConfigDict(from_attributes=True)
