import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.translation import Translation


class TranslationRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(
        self, entity_type: str, entity_id: uuid.UUID, language: str
    ) -> Translation | None:
        stmt = select(Translation).where(
            Translation.entity_type == entity_type,
            Translation.entity_id == entity_id,
            Translation.language == language,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Translation:
        """Insert a translation, silently skipping if it already exists."""
        stmt = pg_insert(Translation).values(**kwargs).on_conflict_do_nothing(
            constraint="uq_translation_entity_language",
        )
        await self.session.execute(stmt)
        await self.session.commit()
        return Translation(**kwargs)
