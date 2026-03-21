import uuid
from datetime import datetime, timezone

from sqlalchemy import Integer, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class UserPreferenceProfile(Base):
    __tablename__ = "user_preference_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    user_stated_profile: Mapped[str | None] = mapped_column(Text, nullable=True)
    learned_profile: Mapped[str | None] = mapped_column(Text, nullable=True)
    merged_profile: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_weights: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    keyword_affinities: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    anti_patterns: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    generated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    narrative_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    narrative_generated_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
