import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_note import OpportunityNote


class NoteRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(
        self, user_id: uuid.UUID, opportunity_id: uuid.UUID
    ) -> OpportunityNote | None:
        stmt = select(OpportunityNote).where(
            OpportunityNote.user_id == user_id,
            OpportunityNote.opportunity_id == opportunity_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert(
        self, user_id: uuid.UUID, opportunity_id: uuid.UUID, content: str
    ) -> OpportunityNote:
        note = await self.get(user_id, opportunity_id)
        if note:
            note.content = content
        else:
            note = OpportunityNote(
                user_id=user_id,
                opportunity_id=opportunity_id,
                content=content,
            )
            self.session.add(note)
        await self.session.commit()
        await self.session.refresh(note)
        return note

    async def list_by_user(self, user_id: uuid.UUID) -> list[OpportunityNote]:
        stmt = (
            select(OpportunityNote)
            .where(OpportunityNote.user_id == user_id)
            .order_by(OpportunityNote.updated_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
