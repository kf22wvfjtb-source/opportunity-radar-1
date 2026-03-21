import uuid
import string
import secrets
from datetime import datetime, timezone

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invite_code import InviteCode

# Characters excluding ambiguous: 0/O, 1/I/L
_CODE_CHARS = "".join(
    c for c in string.ascii_uppercase + string.digits
    if c not in "01OIL"
)


class InviteCodeRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, code: str, channel: str, created_by: uuid.UUID,
                     max_uses: int | None = None, expires_at: datetime | None = None) -> InviteCode:
        ic = InviteCode(code=code.upper(), channel=channel, max_uses=max_uses,
                        expires_at=expires_at, created_by=created_by)
        self.session.add(ic)
        await self.session.commit()
        await self.session.refresh(ic)
        return ic

    async def get_by_id(self, code_id: uuid.UUID) -> InviteCode | None:
        stmt = select(InviteCode).where(InviteCode.id == code_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> InviteCode | None:
        stmt = select(InviteCode).where(InviteCode.code == code.upper())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, is_active: bool | None = None) -> list[InviteCode]:
        stmt = select(InviteCode).order_by(InviteCode.created_at.desc())
        if is_active is not None:
            stmt = stmt.where(InviteCode.is_active == is_active)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(self, code_id: uuid.UUID, **kwargs) -> InviteCode | None:
        ic = await self.get_by_id(code_id)
        if not ic:
            return None
        for key, value in kwargs.items():
            if hasattr(ic, key) and key not in ("id", "code", "created_by", "created_at"):
                setattr(ic, key, value)
        ic.updated_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(ic)
        return ic

    async def try_use(self, code_id: uuid.UUID) -> bool:
        """Atomically increment used_count. Returns False if code is full."""
        stmt = (
            update(InviteCode)
            .where(InviteCode.id == code_id, InviteCode.is_active.is_(True))
            .where((InviteCode.max_uses.is_(None)) | (InviteCode.used_count < InviteCode.max_uses))
            .values(used_count=InviteCode.used_count + 1)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def has_any_codes(self) -> bool:
        stmt = select(func.count(InviteCode.id))
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    @staticmethod
    def generate_random_code(length: int = 8) -> str:
        return "".join(secrets.choice(_CODE_CHARS) for _ in range(length))
