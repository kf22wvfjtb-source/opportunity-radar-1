import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_fact import UserFact


class FactRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_facts(self, user_id: uuid.UUID) -> list[UserFact]:
        """Get all active facts for a user, ordered by last_reinforced_at desc."""
        stmt = (
            select(UserFact)
            .where(UserFact.user_id == user_id, UserFact.is_active.is_(True))
            .order_by(UserFact.last_reinforced_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        user_id: uuid.UUID,
        fact: str,
        source: str,
        evidence_refs: list[dict] | None = None,
        category: str | None = None,
    ) -> UserFact:
        now = datetime.now(timezone.utc)
        uf = UserFact(
            user_id=user_id,
            fact=fact,
            source=source,
            category=category,
            created_at=now,
            last_reinforced_at=now,
            evidence_count=1,
            contradict_count=0,
            evidence_refs=evidence_refs or [],
            is_active=True,
        )
        self.session.add(uf)
        await self.session.commit()
        await self.session.refresh(uf)
        return uf

    async def create_many(self, facts: list[dict]) -> list[UserFact]:
        """Bulk create facts. Each dict must have: user_id, fact, source. Optional: evidence_refs, category, evidence_count."""
        now = datetime.now(timezone.utc)
        objs = []
        for f in facts:
            objs.append(UserFact(
                user_id=f["user_id"],
                fact=f["fact"],
                source=f["source"],
                category=f.get("category"),
                created_at=now,
                last_reinforced_at=now,
                evidence_count=f.get("evidence_count", 1),
                contradict_count=0,
                evidence_refs=f.get("evidence_refs", []),
                is_active=True,
            ))
        self.session.add_all(objs)
        await self.session.commit()
        for obj in objs:
            await self.session.refresh(obj)
        return objs

    async def reinforce(self, fact_id: uuid.UUID, new_ref: dict | None = None) -> UserFact | None:
        """Increment evidence_count and update last_reinforced_at."""
        fact = await self.get_by_id(fact_id)
        if not fact:
            return None
        fact.evidence_count += 1
        fact.last_reinforced_at = datetime.now(timezone.utc)
        if new_ref and isinstance(fact.evidence_refs, list):
            fact.evidence_refs = fact.evidence_refs + [new_ref]
        await self.session.commit()
        await self.session.refresh(fact)
        return fact

    async def add_contradiction(self, fact_id: uuid.UUID) -> UserFact | None:
        """Increment contradict_count."""
        fact = await self.get_by_id(fact_id)
        if not fact:
            return None
        fact.contradict_count += 1
        await self.session.commit()
        await self.session.refresh(fact)
        return fact

    async def deactivate(self, fact_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Soft-delete a fact (user-initiated). Returns True if found and deactivated."""
        stmt = (
            update(UserFact)
            .where(UserFact.id == fact_id, UserFact.user_id == user_id)
            .values(is_active=False)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def deactivate_all(self, user_id: uuid.UUID) -> int:
        """Soft-delete all active facts for a user. Returns count of deactivated facts."""
        stmt = (
            update(UserFact)
            .where(UserFact.user_id == user_id, UserFact.is_active.is_(True))
            .values(is_active=False)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount

    async def replace_all_active(self, user_id: uuid.UUID, new_facts: list[dict]) -> list[UserFact]:
        """Deactivate all existing facts and replace with new ones (used by consolidation)."""
        # Deactivate old
        stmt = (
            update(UserFact)
            .where(UserFact.user_id == user_id, UserFact.is_active.is_(True))
            .values(is_active=False)
        )
        await self.session.execute(stmt)
        # Create new
        result = await self.create_many(new_facts)
        return result

    async def get_by_id(self, fact_id: uuid.UUID) -> UserFact | None:
        stmt = select(UserFact).where(UserFact.id == fact_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def count_active(self, user_id: uuid.UUID) -> int:
        from sqlalchemy import func
        stmt = select(func.count(UserFact.id)).where(
            UserFact.user_id == user_id, UserFact.is_active.is_(True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update(self, fact_id: uuid.UUID, user_id: uuid.UUID, **kwargs) -> UserFact | None:
        """Update fact fields (fact text, category)."""
        result = await self.session.execute(
            select(UserFact).where(
                UserFact.id == fact_id,
                UserFact.user_id == user_id,
                UserFact.is_active == True,  # noqa: E712
            )
        )
        fact = result.scalar_one_or_none()
        if not fact:
            return None
        for key, value in kwargs.items():
            if hasattr(fact, key):
                setattr(fact, key, value)
        await self.session.commit()
        await self.session.refresh(fact)
        return fact

    @staticmethod
    def compute_confidence(fact: UserFact) -> float:
        """Compute confidence score for a fact."""
        now = datetime.now(timezone.utc)
        last = fact.last_reinforced_at
        if last and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        days_since = (now - last).days if last else 999
        if days_since <= 7:
            recency = 1.0
        elif days_since <= 30:
            recency = 0.8
        elif days_since <= 90:
            recency = 0.5
        else:
            recency = 0.3
        return fact.evidence_count * recency - fact.contradict_count * 2

    @staticmethod
    def compute_priority(confidence_score: float) -> str:
        if confidence_score >= 3.0:
            return "high"
        elif confidence_score >= 1.0:
            return "medium"
        return "low"
