import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.preference import UserPreferenceProfile


class PreferenceRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_current(self, user_id: uuid.UUID | None = None) -> UserPreferenceProfile | None:
        """Get the latest preference profile, optionally filtered by user."""
        stmt = select(UserPreferenceProfile).order_by(
            UserPreferenceProfile.version.desc()
        )
        if user_id is not None:
            stmt = stmt.where(UserPreferenceProfile.user_id == user_id)
        stmt = stmt.limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> UserPreferenceProfile:
        profile = UserPreferenceProfile(**kwargs)
        self.session.add(profile)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def update_stated_profile(
        self, text: str, user_id: uuid.UUID | None = None
    ) -> UserPreferenceProfile:
        """Update the user's self-described profile. Creates new version."""
        current = await self.get_current(user_id=user_id)
        new_version = (current.version + 1) if current else 1
        profile = UserPreferenceProfile(
            user_id=user_id,
            version=new_version,
            user_stated_profile=text,
            learned_profile=current.learned_profile if current else None,
            merged_profile=None,
            category_weights=current.category_weights if current else None,
            keyword_affinities=current.keyword_affinities if current else None,
            anti_patterns=current.anti_patterns if current else None,
            sample_size=current.sample_size if current else 0,
        )
        self.session.add(profile)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def update_learned_profile(
        self,
        learned_profile: str,
        merged_profile: str,
        category_weights: dict,
        keyword_affinities: dict,
        anti_patterns: dict,
        sample_size: int,
        user_id: uuid.UUID | None = None,
    ) -> UserPreferenceProfile:
        """Update the system-learned profile. Creates new version."""
        current = await self.get_current(user_id=user_id)
        new_version = (current.version + 1) if current else 1
        profile = UserPreferenceProfile(
            user_id=user_id,
            version=new_version,
            user_stated_profile=current.user_stated_profile if current else None,
            learned_profile=learned_profile,
            merged_profile=merged_profile,
            category_weights=category_weights,
            keyword_affinities=keyword_affinities,
            anti_patterns=anti_patterns,
            sample_size=sample_size,
        )
        self.session.add(profile)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def update_narrative(
        self, summary: str, user_id: uuid.UUID
    ) -> UserPreferenceProfile:
        """Update the narrative summary text (user edit or LLM regeneration)."""
        profile = await self.get_current(user_id=user_id)
        if not profile:
            profile = await self.create(
                user_id=user_id,
                narrative_summary=summary,
                narrative_generated_at=datetime.now(timezone.utc),
            )
        else:
            profile.narrative_summary = summary
            profile.narrative_generated_at = datetime.now(timezone.utc)
            await self.session.commit()
            await self.session.refresh(profile)
        return profile
