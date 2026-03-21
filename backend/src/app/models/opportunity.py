import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Float, Integer, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    one_liner: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(
        String(100), nullable=True, index=True
    )

    # Pain depth
    pain_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_voices: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    pain_frequency: Mapped[str | None] = mapped_column(Text, nullable=True)
    pain_severity: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Market judgment
    demand_evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    target_user: Mapped[str | None] = mapped_column(Text, nullable=True)
    market_size_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    willingness_to_pay: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Competitors
    competitors: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    competitive_landscape: Mapped[str | None] = mapped_column(Text, nullable=True)
    moat_possibility: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Feasibility
    technical_complexity: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_approach: Mapped[str | None] = mapped_column(Text, nullable=True)
    mvp_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_effort: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_risks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Monetization
    monetization_model: Mapped[str | None] = mapped_column(Text, nullable=True)
    monetization_strategy: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    pricing_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    revenue_potential: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Scores
    pain_score: Mapped[float] = mapped_column(Float, default=0.0)
    market_score: Mapped[float] = mapped_column(Float, default=0.0)
    feasibility_score: Mapped[float] = mapped_column(Float, default=0.0)
    competition_score: Mapped[float] = mapped_column(Float, default=0.0)
    timing_score: Mapped[float] = mapped_column(Float, default=0.0)
    monetization_score: Mapped[float] = mapped_column(Float, default=0.0)
    scoring_reasoning: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    action_plan: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    barriers: Mapped[str | None] = mapped_column(Text, nullable=True)
    differentiation_angle: Mapped[str | None] = mapped_column(Text, nullable=True)
    market_assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    preference_match_score: Mapped[float] = mapped_column(Float, default=0.0)
    preference_match_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevance_type: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # core_match, adjacent, discovery
    matched_fact_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    verdict: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Briefing fields
    signal_hook: Mapped[str | None] = mapped_column(Text, nullable=True)
    tldr: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Pain type classification
    pain_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)

    # Trend tracking
    first_seen_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    trend_direction: Mapped[str | None] = mapped_column(
        String(20), nullable=True, index=True
    )  # new, rising, stable, declining

    # Multi-platform
    source_platforms: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    cross_platform_count: Mapped[int] = mapped_column(Integer, default=1)

    # Meta
    status: Mapped[str] = mapped_column(
        String(50), default="new", index=True
    )
    source_posts: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Computed data signals from source posts
    data_signals: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
