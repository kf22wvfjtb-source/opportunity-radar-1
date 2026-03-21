import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.notification import Notification
from app.models.opportunity_note import OpportunityNote
from app.models.user_fact import UserFact
from app.models.feedback import OpportunityFeedback
from app.models.opportunity import Opportunity
from app.models.daily_report import DailyReport
from app.models.preference import UserPreferenceProfile
from app.models.source import Source
from app.models.user_interaction import UserInteraction


class UserRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> User:
        user = User(**kwargs)
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update(self, user_id: uuid.UUID, **kwargs) -> User | None:
        user = await self.get_by_id(user_id)
        if not user:
            return None
        for key, value in kwargs.items():
            setattr(user, key, value)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def list_active(self) -> list[User]:
        """List all active users. Used by pipeline to iterate users."""
        stmt = select(User).where(User.is_active == True).order_by(User.created_at.asc())  # noqa: E712
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_eligible_for_nightly(self, dormant_days: int = 7) -> list[User]:
        """List active users eligible for nightly pipeline (exclude dormant)."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=dormant_days)
        stmt = (
            select(User)
            .where(
                User.is_active == True,  # noqa: E712
                (User.last_login_at >= cutoff) | (User.last_login_at.is_(None)),
            )
            .order_by(User.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_invite_code(self, invite_code_id: uuid.UUID) -> list:
        """List users who registered with a given invite code."""
        stmt = (
            select(User)
            .where(User.invite_code_id == invite_code_id)
            .order_by(User.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_with_data(self, user_id: uuid.UUID) -> None:
        """Delete a user and all their related data in FK-safe order."""
        # Tables with NOT NULL user_id FK (must delete first)
        await self.session.execute(
            delete(Notification).where(Notification.user_id == user_id)
        )
        await self.session.execute(
            delete(OpportunityNote).where(OpportunityNote.user_id == user_id)
        )
        await self.session.execute(
            delete(UserFact).where(UserFact.user_id == user_id)
        )
        await self.session.execute(
            delete(UserInteraction).where(UserInteraction.user_id == user_id)
        )
        # Tables with nullable user_id FK
        await self.session.execute(
            delete(OpportunityFeedback).where(OpportunityFeedback.user_id == user_id)
        )
        await self.session.execute(
            delete(DailyReport).where(DailyReport.user_id == user_id)
        )
        # opportunity_links has CASCADE on opportunities.id, so deleting
        # opportunities will auto-delete related links
        await self.session.execute(
            delete(Opportunity).where(Opportunity.user_id == user_id)
        )
        await self.session.execute(
            delete(UserPreferenceProfile).where(UserPreferenceProfile.user_id == user_id)
        )
        await self.session.execute(
            delete(Source).where(Source.user_id == user_id)
        )
        # Finally delete the user itself
        await self.session.execute(
            delete(User).where(User.id == user_id)
        )
        await self.session.commit()
