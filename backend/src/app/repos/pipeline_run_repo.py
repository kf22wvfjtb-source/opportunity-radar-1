import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.pipeline_run import PipelineRun, PipelineUserRun

logger = logging.getLogger(__name__)


class PipelineRunRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ── PipelineRun (shared stages) ──────────────────────────────────

    async def create_run(self) -> PipelineRun:
        run = PipelineRun()
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        return run

    async def get_run(self, run_id: uuid.UUID) -> PipelineRun | None:
        stmt = select(PipelineRun).where(PipelineRun.id == run_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_run(self, run_id: uuid.UUID, **kwargs) -> None:
        stmt = update(PipelineRun).where(PipelineRun.id == run_id).values(**kwargs)
        await self.session.execute(stmt)
        await self.session.commit()

    async def mark_failed(
        self, run_id: uuid.UUID, stage: str, error: str,
        error_class: str = "transient",
    ) -> None:
        await self.update_run(
            run_id,
            status="failed",
            failed_stage=stage,
            error_message=error[:2000] if error else None,
            error_class=error_class,
        )

    async def mark_stage_done(self, run_id: uuid.UUID, stage: str, **kwargs) -> None:
        kwargs[f"{stage}_done_at"] = datetime.now(timezone.utc)
        await self.update_run(run_id, **kwargs)

    async def get_latest_run(self) -> PipelineRun | None:
        stmt = (
            select(PipelineRun)
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_failed_run(self) -> PipelineRun | None:
        stmt = (
            select(PipelineRun)
            .where(PipelineRun.status == "failed")
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_runs(self, offset: int = 0, limit: int = 20) -> list[PipelineRun]:
        stmt = (
            select(PipelineRun)
            .order_by(PipelineRun.started_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_runs(self) -> int:
        stmt = select(func.count()).select_from(PipelineRun)
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_user_runs_for_run(self, run_id: uuid.UUID) -> list[PipelineUserRun]:
        stmt = (
            select(PipelineUserRun)
            .where(PipelineUserRun.run_id == run_id)
            .order_by(PipelineUserRun.started_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ── PipelineUserRun (per-user stages) ────────────────────────────

    async def create_user_run(
        self, run_id: uuid.UUID, user_id: uuid.UUID
    ) -> PipelineUserRun:
        user_run = PipelineUserRun(run_id=run_id, user_id=user_id)
        self.session.add(user_run)
        await self.session.commit()
        await self.session.refresh(user_run)
        return user_run

    async def get_user_run(self, user_run_id: uuid.UUID) -> PipelineUserRun | None:
        stmt = select(PipelineUserRun).where(PipelineUserRun.id == user_run_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_run_by_run_and_user(
        self, run_id: uuid.UUID, user_id: uuid.UUID
    ) -> PipelineUserRun | None:
        stmt = select(PipelineUserRun).where(
            PipelineUserRun.run_id == run_id,
            PipelineUserRun.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_user_run(self, user_run_id: uuid.UUID, **kwargs) -> None:
        stmt = (
            update(PipelineUserRun)
            .where(PipelineUserRun.id == user_run_id)
            .values(**kwargs)
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def mark_user_failed(
        self, user_run_id: uuid.UUID, stage: str, error: str
    ) -> None:
        await self.update_user_run(
            user_run_id,
            status="failed",
            failed_stage=stage,
            error_message=error[:2000] if error else None,
        )

    async def mark_user_stage_done(
        self, user_run_id: uuid.UUID, stage: str, **kwargs
    ) -> None:
        kwargs[f"{stage}_done_at"] = datetime.now(timezone.utc)
        await self.update_user_run(user_run_id, **kwargs)

    # ── Singleton / error queries ─────────────────────────────────────

    _TERMINAL_STATUSES = ("completed", "failed")

    async def get_today_running_run(self) -> PipelineRun | None:
        """Find today's pipeline run that is still in a non-terminal state."""
        today_start = datetime.combine(
            datetime.now(timezone.utc).date(), datetime.min.time()
        ).replace(tzinfo=timezone.utc)
        stmt = (
            select(PipelineRun)
            .where(
                PipelineRun.status.not_in(self._TERMINAL_STATUSES),
                PipelineRun.started_at >= today_start,
            )
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_latest_completed_today(self) -> PipelineRun | None:
        """Get the most recent completed pipeline run within the last 24 hours.

        Uses a 24h window instead of UTC date boundary because the nightly
        pipeline runs at 03:00 Beijing time (19:00 UTC previous day), so
        a UTC-date check would miss it when the refresh job runs at 04:30 Beijing.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        stmt = (
            select(PipelineRun)
            .where(
                PipelineRun.status == "completed",
                PipelineRun.started_at >= cutoff,
            )
            .order_by(PipelineRun.started_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def mark_running_as_failed(
        self, error: str, error_class: str = "transient",
    ) -> uuid.UUID | None:
        """Find the latest running PipelineRun, infer its failed_stage, mark as failed.

        Returns the run_id if found, None otherwise.
        """
        run = await self.get_today_running_run()
        if not run:
            return None

        # Infer failed_stage from which stage timestamps are set
        # Each timestamp means that stage completed; the next stage is where it failed
        if run.research_done_at is not None:
            failed_stage = "analyzing"
        elif run.evidence_done_at is not None:
            failed_stage = "researching"
        elif run.stage2_done_at is not None:
            failed_stage = "researching"
        elif run.stage1_done_at is not None:
            failed_stage = "clustering"
        elif run.collection_done_at is not None:
            failed_stage = "filtering"
        else:
            failed_stage = "collecting"

        now = datetime.now(timezone.utc)
        await self.update_run(
            run.id,
            status="failed",
            failed_stage=failed_stage,
            error_message=error[:2000] if error else None,
            error_class=error_class,
            completed_at=now,
        )
        return run.id

    async def get_run_error_class(self, run_id: uuid.UUID) -> str | None:
        stmt = select(PipelineRun.error_class).where(PipelineRun.id == run_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ── Stale run cleanup ─────────────────────────────────────────────

    async def mark_stale_runs_failed(self, timeout_minutes: int = 40) -> int:
        """Mark pipeline runs and user runs stuck beyond timeout as failed.

        Returns the number of stale pipeline runs cleaned up.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=timeout_minutes)

        # 1. Find stale pipeline runs
        stmt = select(PipelineRun).where(
            PipelineRun.status.not_in(self._TERMINAL_STATUSES),
            PipelineRun.started_at < cutoff,
        )
        result = await self.session.execute(stmt)
        stale_runs = result.scalars().all()

        now = datetime.now(timezone.utc)
        cleaned = 0

        # 2. Mark stale pipeline runs as failed
        if stale_runs:
            stale_ids = [r.id for r in stale_runs]
            cleaned = len(stale_runs)

            await self.session.execute(
                update(PipelineRun)
                .where(PipelineRun.id.in_(stale_ids))
                .values(
                    status="failed",
                    failed_stage="timeout",
                    error_message=f"Exceeded {timeout_minutes} minute timeout",
                    completed_at=now,
                )
            )

            # 3. Mark their non-terminal user runs as failed too
            await self.session.execute(
                update(PipelineUserRun)
                .where(
                    PipelineUserRun.run_id.in_(stale_ids),
                    PipelineUserRun.status.not_in(self._TERMINAL_STATUSES),
                )
                .values(
                    status="failed",
                    failed_stage="timeout",
                    error_message=f"Parent run timed out after {timeout_minutes} minutes",
                    completed_at=now,
                )
            )

        # 4. Mark orphaned user runs (parent completed but user run stuck)
        result2 = await self.session.execute(
            update(PipelineUserRun)
            .where(
                PipelineUserRun.status.not_in(self._TERMINAL_STATUSES),
                PipelineUserRun.started_at < cutoff,
            )
            .values(
                status="failed",
                failed_stage="timeout",
                error_message=f"Exceeded {timeout_minutes} minute timeout",
                completed_at=now,
            )
        )
        orphaned = result2.rowcount

        await self.session.commit()

        if cleaned or orphaned:
            logger.info(
                f"Stale cleanup: {cleaned} pipeline run(s), "
                f"{orphaned} orphaned user run(s) "
                f"(timeout={timeout_minutes}min)"
            )
        return cleaned + orphaned
