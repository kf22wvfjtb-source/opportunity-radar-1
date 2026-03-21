import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.daily_report import DailyReport


class ReportRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> DailyReport:
        """Create a new daily report.

        Multiple reports per user per day are allowed.
        The latest one is shown on the "Today's Report" page.
        """
        report = DailyReport(**kwargs)
        self.session.add(report)
        await self.session.commit()
        await self.session.refresh(report)
        return report

    async def get_by_date(
        self, report_date: date, user_id: uuid.UUID | None = None
    ) -> DailyReport | None:
        """Get the latest report for a given date and user."""
        stmt = select(DailyReport).where(DailyReport.report_date == report_date)
        if user_id is not None:
            stmt = stmt.where(DailyReport.user_id == user_id)
        else:
            stmt = stmt.where(DailyReport.user_id.is_(None))
        stmt = stmt.order_by(DailyReport.created_at.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_public_report(self, language: str | None = None) -> DailyReport | None:
        """Get the most recent public report (user_id IS NULL), optionally filtered by language."""
        stmt = select(DailyReport).where(DailyReport.user_id.is_(None))
        if language:
            stmt = stmt.where(DailyReport.language == language)
        stmt = stmt.order_by(DailyReport.report_date.desc(), DailyReport.created_at.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_reports(
        self,
        user_id: uuid.UUID | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[DailyReport]:
        stmt = select(DailyReport)
        if user_id is not None:
            stmt = stmt.where(DailyReport.user_id == user_id)
        stmt = stmt.order_by(DailyReport.report_date.desc(), DailyReport.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, user_id: uuid.UUID | None = None) -> int:
        from sqlalchemy import func

        stmt = select(func.count(DailyReport.id))
        if user_id is not None:
            stmt = stmt.where(DailyReport.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()
