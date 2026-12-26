
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GitHubCommitStatusPublication(Base):
    __tablename__ = "github_commit_status_publications"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'publishing', 'submitted', 'failed', 'unknown')",
            name="ck_github_commit_status_publications_status",
        ),
        CheckConstraint(
            "published_state IN ('error', 'failure', 'pending', 'success')",
            name="ck_github_commit_status_publications_published_state",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_github_commit_status_publications_attempt_count",
        ),
        UniqueConstraint(
            "code_review_id",
            "reviewed_head_sha",
            "context",
            "published_state",
            "request_hash",
            name="uq_github_commit_status_publications_request",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    code_review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("code_reviews.id", ondelete="CASCADE"),
        nullable=False,
    )

    reviewed_head_sha: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    context: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    published_state: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        String(140),
        nullable=False,
    )

    target_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    github_status_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    github_status_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    request_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    submission_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __init__(self, **kwargs):
        kwargs.setdefault("id", uuid.uuid4())
        kwargs.setdefault("status", "pending")
        kwargs.setdefault("attempt_count", 0)
        super().__init__(**kwargs)
