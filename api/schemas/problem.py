from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from models.enums import DifficultyLevel


class TestCaseCreate(BaseModel):
    input: str
    expected_output: str
    is_sample: bool = False
    order_index: int = 0


class TestCaseRead(BaseModel):
    id: UUID
    input: str
    expected_output: str
    is_sample: bool
    order_index: int

    model_config = ConfigDict(from_attributes=True)


class ProblemCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    slug: str = Field(min_length=3, max_length=255, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str = Field(min_length=10)
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    time_limit_ms: int = Field(default=2000, ge=100, le=30000)
    memory_limit_mb: int = Field(default=256, ge=32, le=2048)
    is_published: bool = False
    test_cases: list[TestCaseCreate] = Field(default_factory=list)


class ProblemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    slug: str | None = Field(default=None, min_length=3, max_length=255, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, min_length=10)
    difficulty: DifficultyLevel | None = None
    time_limit_ms: int | None = Field(default=None, ge=100, le=30000)
    memory_limit_mb: int | None = Field(default=None, ge=32, le=2048)
    is_published: bool | None = None


class ProblemRead(BaseModel):
    id: UUID
    title: str
    slug: str
    description: str
    difficulty: DifficultyLevel
    time_limit_ms: int
    memory_limit_mb: int
    is_published: bool
    test_cases: list[TestCaseRead] = []

    model_config = ConfigDict(from_attributes=True)
