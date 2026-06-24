import uuid

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.enums import Language, VerdictStatus
from models.user import enum_values


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False, index=True)
    language: Mapped[Language] = mapped_column(Enum(Language, name="language", values_callable=enum_values), nullable=False)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[VerdictStatus] = mapped_column(Enum(VerdictStatus, name="verdict_status", values_callable=enum_values), default=VerdictStatus.PENDING, nullable=False, index=True)
    verdict: Mapped[VerdictStatus | None] = mapped_column(Enum(VerdictStatus, name="verdict_status", values_callable=enum_values))
    runtime_ms: Mapped[int | None] = mapped_column(Integer)
    memory_used_mb: Mapped[float | None] = mapped_column(Float)
    error_message: Mapped[str | None] = mapped_column(Text)
    worker_id: Mapped[str | None] = mapped_column(String(50))
    submitted_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    judged_at = mapped_column(DateTime(timezone=True))
    updated_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="submissions")
    problem = relationship("Problem", back_populates="submissions")
    test_case_results = relationship("TestCaseResult", back_populates="submission", cascade="all, delete-orphan")


class TestCaseResult(Base):
    __tablename__ = "test_case_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    submission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    test_case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[VerdictStatus] = mapped_column(Enum(VerdictStatus, name="verdict_status", values_callable=enum_values), nullable=False)
    runtime_ms: Mapped[int | None] = mapped_column(Integer)
    memory_used_mb: Mapped[float | None] = mapped_column(Float)
    actual_output: Mapped[str | None] = mapped_column(Text)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    submission = relationship("Submission", back_populates="test_case_results")
