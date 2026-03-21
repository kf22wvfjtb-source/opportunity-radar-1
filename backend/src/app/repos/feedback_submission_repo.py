from __future__ import annotations

import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback_submission import FeedbackSubmission
from app.models.user import User


class FeedbackSubmissionRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        type: str,
        title: str,
        content: str,
        screenshots: list[str] | None = None,
    ) -> FeedbackSubmission:
        fb = FeedbackSubmission(
            user_id=user_id,
            type=type,
            title=title,
            content=content,
            screenshots=screenshots,
        )
        self.session.add(fb)
        await self.session.commit()
        await self.session.refresh(fb)
        return fb

    async def get_by_id(self, fb_id: uuid.UUID) -> FeedbackSubmission | None:
        result = await self.session.execute(
            select(FeedbackSubmission).where(FeedbackSubmission.id == fb_id)
        )
        return result.scalar_one_or_none()

    async def list(
        self,
        status: str | None = None,
        type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[FeedbackSubmission]:
        stmt = select(FeedbackSubmission)
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        stmt = stmt.order_by(FeedbackSubmission.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(
        self,
        status: str | None = None,
        type: str | None = None,
    ) -> int:
        stmt = select(func.count(FeedbackSubmission.id))
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update(
        self,
        fb_id: uuid.UUID,
        status: str | None = None,
        admin_note: str | None = None,
    ) -> FeedbackSubmission | None:
        fb = await self.get_by_id(fb_id)
        if not fb:
            return None
        if status is not None:
            fb.status = status
        if admin_note is not None:
            fb.admin_note = admin_note
        await self.session.commit()
        await self.session.refresh(fb)
        return fb

    async def list_with_users(
        self,
        status: str | None = None,
        type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[tuple[FeedbackSubmission, str, str]]:
        """List feedback with user email and display_name (for admin view)."""
        stmt = (
            select(FeedbackSubmission, User.email, User.display_name)
            .join(User, FeedbackSubmission.user_id == User.id)
        )
        if status:
            stmt = stmt.where(FeedbackSubmission.status == status)
        if type:
            stmt = stmt.where(FeedbackSubmission.type == type)
        stmt = stmt.order_by(FeedbackSubmission.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return result.all()
