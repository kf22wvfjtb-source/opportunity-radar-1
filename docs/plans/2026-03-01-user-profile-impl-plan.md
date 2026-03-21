# User Profile Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the current merged-profile preference system with a ChatGPT Memory-style fact list that drives confidence-based progressive matching.

**Architecture:** New `UserFact` model + `FactRepo` for storage. New `FactExtractor` service uses LLM(fast) to extract facts from feedback events in real-time. `FactConsolidator` periodically merges/deduplicates. Pipeline injects top-N facts sorted by confidence into Stage 3 prompt. Frontend adds onboarding questionnaire, fact management in Settings, and match explanation in opportunity detail.

**Tech Stack:** Python/FastAPI/SQLAlchemy async (backend), React/TypeScript/shadcn-ui (frontend), Alembic (migrations), PostgreSQL (database)

---

### Task 1: Database — UserFact Model + Migration

**Files:**
- Create: `backend/src/app/models/user_fact.py`
- Modify: `backend/src/app/models/__init__.py`
- Create: `backend/alembic/versions/004_user_fact_system.py`
- Modify: `backend/alembic/env.py`

**Step 1: Create the UserFact model**

Create `backend/src/app/models/user_fact.py`:

```python
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Integer, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class UserFact(Base):
    __tablename__ = "user_facts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    fact: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # stated | learned | onboarding
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_reinforced_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    evidence_count: Mapped[int] = mapped_column(Integer, default=1)
    contradict_count: Mapped[int] = mapped_column(Integer, default=0)
    evidence_refs: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
```

**Step 2: Register the model in `__init__.py`**

Add to `backend/src/app/models/__init__.py`:
```python
from app.models.user_fact import UserFact
```
And add `"UserFact"` to `__all__`.

**Step 3: Add import to `alembic/env.py`**

Add after the other model imports:
```python
from app.models.user_fact import UserFact  # noqa: F401
```

**Step 4: Create the migration**

Create `backend/alembic/versions/004_user_fact_system.py`:

```python
"""Add user_facts table and preference_match_reason to opportunities"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_facts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("fact", sa.Text(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_at", TIMESTAMP(timezone=True), nullable=False),
        sa.Column("last_reinforced_at", TIMESTAMP(timezone=True), nullable=False),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("contradict_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evidence_refs", JSONB(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
    )

    # Add preference_match_reason to opportunities table
    op.add_column("opportunities", sa.Column("preference_match_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("opportunities", "preference_match_reason")
    op.drop_table("user_facts")
```

**Step 5: Run migration**

Run: `cd backend && alembic upgrade head`
Expected: Migration applies, `user_facts` table created, `preference_match_reason` column added.

**Step 6: Commit**

```bash
git add backend/src/app/models/user_fact.py backend/src/app/models/__init__.py backend/alembic/versions/004_user_fact_system.py backend/alembic/env.py
git commit -m "feat: add UserFact model and migration for fact-list profile system"
```

---

### Task 2: Backend — FactRepo (Data Access)

**Files:**
- Create: `backend/src/app/repos/fact_repo.py`
- Modify: `backend/src/app/api/deps.py`

**Step 1: Create FactRepo**

Create `backend/src/app/repos/fact_repo.py`:

```python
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
    ) -> UserFact:
        now = datetime.now(timezone.utc)
        uf = UserFact(
            user_id=user_id,
            fact=fact,
            source=source,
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
        """Bulk create facts. Each dict must have: user_id, fact, source. Optional: evidence_refs."""
        now = datetime.now(timezone.utc)
        objs = []
        for f in facts:
            objs.append(UserFact(
                user_id=f["user_id"],
                fact=f["fact"],
                source=f["source"],
                created_at=now,
                last_reinforced_at=now,
                evidence_count=1,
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
```

**Step 2: Add dependency injection**

Add to `backend/src/app/api/deps.py`:

```python
from app.repos.fact_repo import FactRepo

async def get_fact_repo(db: AsyncSession = Depends(get_db)) -> FactRepo:
    return FactRepo(db)
```

**Step 3: Commit**

```bash
git add backend/src/app/repos/fact_repo.py backend/src/app/api/deps.py
git commit -m "feat: add FactRepo for user fact CRUD operations"
```

---

### Task 3: Backend — FactExtractor Service (Real-time Fact Extraction)

**Files:**
- Create: `backend/src/app/services/fact_extractor.py`

**Step 1: Create the FactExtractor service**

Create `backend/src/app/services/fact_extractor.py`:

```python
"""
Extracts preference facts from user feedback events using LLM.
Real-time: called on each interested/dismissed/building action.
"""

import uuid
import logging
from datetime import datetime, timezone

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo

logger = logging.getLogger(__name__)

EXTRACT_SYSTEM_PROMPT = (
    "You extract user preference facts from their feedback on product opportunities. "
    "Be specific and evidence-based. Each fact should be a single, clear statement."
)

EXTRACT_PROMPT = """A user just marked an opportunity as "{action}".

## Opportunity
Title: {title}
Category: {category}
One-liner: {one_liner}
Pain type: {pain_type}
Target user: {target_user}
Technical complexity: {technical_complexity}

## User's reason (if provided)
{reason}

## Existing user facts
{existing_facts}

Based on this action, extract 0-2 NEW preference facts about this user.
- If the action is "interested" or "building", extract what the user LIKES
- If the action is "dismissed", extract what the user AVOIDS
- Do NOT repeat or rephrase existing facts
- If this action doesn't reveal anything new, return an empty list
- Each fact should be a standalone sentence about the user's preferences

Respond ONLY with valid JSON:
{{
  "new_facts": ["fact1", "fact2"],
  "reinforce_indices": [0],
  "contradict_indices": []
}}

- new_facts: list of 0-2 new fact strings (empty if nothing new to learn)
- reinforce_indices: indices (0-based) of existing facts that this action supports
- contradict_indices: indices (0-based) of existing facts that this action contradicts
"""


class FactExtractor:
    def __init__(self, llm, fact_repo: FactRepo):
        self.llm = llm
        self.fact_repo = fact_repo

    async def extract_from_feedback(
        self,
        user_id: uuid.UUID,
        opportunity: dict,
        action: str,
        reason: str | None = None,
    ) -> list[dict]:
        """Extract and persist new facts from a feedback event. Returns list of new fact dicts."""
        try:
            existing = await self.fact_repo.get_active_facts(user_id)
            existing_text = "\n".join(
                f"[{i}] {f.fact}" for i, f in enumerate(existing)
            ) or "No existing facts yet."

            prompt = EXTRACT_PROMPT.format(
                action=action,
                title=opportunity.get("title", ""),
                category=opportunity.get("category", ""),
                one_liner=opportunity.get("one_liner", ""),
                pain_type=opportunity.get("pain_type", ""),
                target_user=opportunity.get("target_user", ""),
                technical_complexity=opportunity.get("technical_complexity", ""),
                reason=reason or "No reason provided.",
                existing_facts=existing_text,
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=EXTRACT_SYSTEM_PROMPT,
            )

            data = extract_json(response)
            if not data:
                return []

            # Reinforce existing facts
            for idx in data.get("reinforce_indices", []):
                if 0 <= idx < len(existing):
                    ref = {
                        "action": action,
                        "opportunity_title": opportunity.get("title", ""),
                    }
                    await self.fact_repo.reinforce(existing[idx].id, new_ref=ref)

            # Add contradictions
            for idx in data.get("contradict_indices", []):
                if 0 <= idx < len(existing):
                    await self.fact_repo.add_contradiction(existing[idx].id)

            # Create new facts
            new_facts = data.get("new_facts", [])
            created = []
            for fact_text in new_facts[:2]:  # Cap at 2
                if not fact_text or not isinstance(fact_text, str):
                    continue
                ref = {
                    "action": action,
                    "opportunity_title": opportunity.get("title", ""),
                }
                fact = await self.fact_repo.create(
                    user_id=user_id,
                    fact=fact_text.strip(),
                    source="learned",
                    evidence_refs=[ref],
                )
                created.append({"id": str(fact.id), "fact": fact.fact})

            return created

        except Exception as e:
            logger.warning(f"Fact extraction failed (non-critical): {e}")
            return []
```

**Step 2: Commit**

```bash
git add backend/src/app/services/fact_extractor.py
git commit -m "feat: add FactExtractor for real-time preference fact extraction"
```

---

### Task 4: Backend — FactConsolidator Service (Periodic Merge)

**Files:**
- Create: `backend/src/app/services/fact_consolidator.py`

**Step 1: Create the FactConsolidator service**

Create `backend/src/app/services/fact_consolidator.py`:

```python
"""
Periodically consolidates user facts: merges duplicates, resolves contradictions,
retires stale facts. Runs every 10 new feedbacks or before each pipeline run.
"""

import uuid
import logging

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo

logger = logging.getLogger(__name__)

CONSOLIDATION_THRESHOLD = 10  # Consolidate after this many new feedbacks

CONSOLIDATE_SYSTEM_PROMPT = (
    "You are consolidating a user's preference facts. Merge duplicates, resolve "
    "contradictions, and retire stale facts. Output a clean, deduplicated list."
)

CONSOLIDATE_PROMPT = """Review and consolidate these user preference facts.
Each fact has metadata: evidence_count (how many feedbacks support it),
contradict_count (how many feedbacks contradict it), and recency.

## Current Facts
{facts_text}

## User's Self-Description (HIGHEST PRIORITY — always preserved)
{stated_profile}

Rules:
1. Merge semantically duplicate facts into one (combine evidence counts)
2. If a fact has high contradict_count relative to evidence_count, retire it
3. If two facts contradict each other, keep the one with more recent evidence
4. User's self-description facts always take precedence over learned facts
5. Keep the list concise: max 20 facts
6. Preserve the factual content — only improve wording for clarity

Respond ONLY with valid JSON:
{{
  "consolidated_facts": [
    {{
      "fact": "the consolidated fact text",
      "source": "stated or learned or onboarding",
      "evidence_count": 5
    }}
  ]
}}
"""


class FactConsolidator:
    def __init__(self, llm, fact_repo: FactRepo):
        self.llm = llm
        self.fact_repo = fact_repo

    async def consolidate(
        self, user_id: uuid.UUID, stated_profile: str = ""
    ) -> list[dict]:
        """Consolidate all active facts for a user. Returns new fact list."""
        try:
            existing = await self.fact_repo.get_active_facts(user_id)
            if len(existing) <= 3:
                return [{"fact": f.fact, "source": f.source} for f in existing]

            facts_text = "\n".join(
                f"[{i}] (source={f.source}, evidence={f.evidence_count}, "
                f"contradictions={f.contradict_count}, "
                f"last_reinforced={f.last_reinforced_at.strftime('%Y-%m-%d')}): {f.fact}"
                for i, f in enumerate(existing)
            )

            prompt = CONSOLIDATE_PROMPT.format(
                facts_text=facts_text,
                stated_profile=stated_profile or "No self-description provided.",
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=CONSOLIDATE_SYSTEM_PROMPT,
            )

            data = extract_json(response)
            if not data or "consolidated_facts" not in data:
                logger.warning("Consolidation LLM returned invalid JSON, skipping")
                return []

            new_facts = []
            for item in data["consolidated_facts"][:20]:
                new_facts.append({
                    "user_id": user_id,
                    "fact": item["fact"],
                    "source": item.get("source", "learned"),
                    "evidence_refs": [],
                })

            await self.fact_repo.replace_all_active(user_id, new_facts)
            return data["consolidated_facts"]

        except Exception as e:
            logger.warning(f"Fact consolidation failed (non-critical): {e}")
            return []
```

**Step 2: Commit**

```bash
git add backend/src/app/services/fact_consolidator.py
git commit -m "feat: add FactConsolidator for periodic fact merge and dedup"
```

---

### Task 5: Backend — Facts API Endpoints

**Files:**
- Create: `backend/src/app/api/v1/facts.py`
- Modify: `backend/src/app/api/v1/__init__.py` (or wherever routers are registered)

**Step 1: Find router registration**

Run: `grep -r "include_router" backend/src/app/ --include="*.py" | head -20`
to find where API routers are mounted.

**Step 2: Create the facts API**

Create `backend/src/app/api/v1/facts.py`:

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_fact_repo
from app.auth import get_current_user_id
from app.repos.fact_repo import FactRepo

router = APIRouter(prefix="/facts", tags=["facts"])


class CreateFactRequest(BaseModel):
    facts: list[str]  # For onboarding: list of fact strings


class FactResponse(BaseModel):
    id: str
    fact: str
    source: str
    evidence_count: int
    contradict_count: int
    last_reinforced_at: str
    is_active: bool


def _serialize_fact(f) -> dict:
    return {
        "id": str(f.id),
        "fact": f.fact,
        "source": f.source,
        "evidence_count": f.evidence_count,
        "contradict_count": f.contradict_count,
        "last_reinforced_at": f.last_reinforced_at.isoformat(),
        "is_active": f.is_active,
    }


@router.get("")
async def list_facts(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: FactRepo = Depends(get_fact_repo),
):
    """Get all active facts for the current user."""
    facts = await repo.get_active_facts(user_id)
    return [_serialize_fact(f) for f in facts]


@router.post("")
async def create_facts(
    body: CreateFactRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: FactRepo = Depends(get_fact_repo),
):
    """Create facts from onboarding or stated profile."""
    facts_data = [
        {"user_id": user_id, "fact": text.strip(), "source": "onboarding"}
        for text in body.facts
        if text.strip()
    ]
    if not facts_data:
        return []
    created = await repo.create_many(facts_data)
    return [_serialize_fact(f) for f in created]


@router.delete("/{fact_id}")
async def delete_fact(
    fact_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: FactRepo = Depends(get_fact_repo),
):
    """Soft-delete a fact (user-initiated)."""
    success = await repo.deactivate(fact_id, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Fact not found")
    return {"status": "deleted"}
```

**Step 3: Register the router**

Find the file that registers routers (likely `backend/src/app/main.py` or `backend/src/app/api/v1/__init__.py`) and add:

```python
from app.api.v1.facts import router as facts_router
app.include_router(facts_router, prefix="/api/v1")
```

**Step 4: Commit**

```bash
git add backend/src/app/api/v1/facts.py
git commit -m "feat: add facts API endpoints (list, create, delete)"
```

---

### Task 6: Backend — Wire Fact Extraction into Feedback Flow

**Files:**
- Modify: `backend/src/app/api/v1/opportunities.py` (the PATCH endpoint)

**Step 1: Add fact extraction to the feedback flow**

In the `update_opportunity_status` endpoint in `backend/src/app/api/v1/opportunities.py`, after the feedback is created, trigger fact extraction as a background task:

Add imports at top:
```python
from fastapi import BackgroundTasks
from app.repos.fact_repo import FactRepo
from app.api.deps import get_fact_repo
```

Modify the PATCH endpoint signature to add `background_tasks: BackgroundTasks` and `fact_repo: FactRepo = Depends(get_fact_repo)`.

After `await feedback_repo.create(...)`, add:

```python
# Trigger async fact extraction (non-blocking)
background_tasks.add_task(
    _extract_facts_from_feedback,
    user_id=user_id,
    opportunity=serialize_opportunity(opp),
    action=body.status,
    reason=body.reason,
)
```

Add helper function in the same file:

```python
async def _extract_facts_from_feedback(
    user_id: uuid.UUID,
    opportunity: dict,
    action: str,
    reason: str | None,
):
    """Background task: extract preference facts from feedback."""
    from app.llm import get_llm_provider
    from app.models.database import async_session
    from app.services.fact_extractor import FactExtractor
    from app.repos.fact_repo import FactRepo

    try:
        async with async_session() as session:
            fact_repo = FactRepo(session)
            llm = get_llm_provider()
            extractor = FactExtractor(llm=llm, fact_repo=fact_repo)
            await extractor.extract_from_feedback(
                user_id=user_id,
                opportunity=opportunity,
                action=action,
                reason=reason,
            )
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Background fact extraction failed: {e}")
```

**Step 2: Commit**

```bash
git add backend/src/app/api/v1/opportunities.py
git commit -m "feat: wire fact extraction into feedback flow as background task"
```

---

### Task 7: Backend — Wire Facts into Pipeline (Stage 3 Prompt Injection)

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (preference fetch in `run_for_user`)
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py` (prompt + output schema)
- Modify: `backend/src/app/models/opportunity.py` (add `preference_match_reason` field)

**Step 1: Add `preference_match_reason` to Opportunity model**

In `backend/src/app/models/opportunity.py`, after the `preference_match_score` line, add:

```python
preference_match_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
```

**Step 2: Build fact-based profile in pipeline.py**

In `backend/src/app/services/pipeline.py`, replace the preference fetch block (around lines 259-264) in `run_for_user()`:

Replace:
```python
preference = await self.preference_repo.get_current(user_id=user_id)
preference_profile = (
    preference.merged_profile
    if preference and preference.merged_profile
    else ""
)
```

With:
```python
# Build preference profile from fact list
preference_profile = await self._build_fact_profile(user_id)
```

Add a new method to `AnalysisPipeline`:

```python
async def _build_fact_profile(self, user_id) -> str:
    """Build a preference profile string from the user's fact list, sorted by confidence."""
    from datetime import datetime, timezone, timedelta

    facts = await self.fact_repo.get_active_facts(user_id)
    if not facts:
        return ""

    now = datetime.now(timezone.utc)

    def confidence(f):
        days_since = (now - f.last_reinforced_at).days
        if days_since <= 7:
            recency = 1.0
        elif days_since <= 30:
            recency = 0.8
        elif days_since <= 90:
            recency = 0.5
        else:
            recency = 0.3
        return f.evidence_count * recency - f.contradict_count * 2

    sorted_facts = sorted(facts, key=confidence, reverse=True)
    top_facts = sorted_facts[:20]

    lines = []
    for i, f in enumerate(top_facts, 1):
        meta = f"{f.evidence_count} evidence"
        days = (now - f.last_reinforced_at).days
        if days <= 7:
            meta += ", recent"
        elif days <= 30:
            meta += f", {days}d ago"
        else:
            meta += f", {days}d ago"
        lines.append(f"{i}. {f.fact} ({meta})")

    return "\n".join(lines)
```

Note: This requires `self.fact_repo`. Add `fact_repo: FactRepo` to the `AnalysisPipeline.__init__()` parameters and wire it in `pipeline_factory.py`.

**Step 3: Update Stage 3 prompt**

In `backend/src/app/analyzers/stage3_deep_analysis.py`, update the `STAGE3_PROMPT`:

Find the `## User Preference Profile` section and replace `{preference_profile}` with:

```
## User Preference Profile

Known facts about this user (ordered by confidence):
{preference_profile}
```

In the JSON response schema part of the prompt, add after `preference_match_score`:

```
"preference_match_reason": "1-2 sentence explanation of which user facts influenced this score and why",
```

Update the scoring guidance text:
```
- preference_match_score: How well does this match the user's known preferences?
  Consider ALL listed facts. (10 = perfect match to known preferences, 5 = neutral if no facts available, 0 = directly contradicts preferences)
```

**Step 4: Update analyze_cluster to pass through preference_match_reason**

In the `analyze_cluster()` method, after parsing the JSON, the `preference_match_reason` field will naturally be included in the returned dict since we read it from the LLM response.

**Step 5: Wire FactRepo into pipeline_factory.py**

In `backend/src/app/services/pipeline_factory.py`, in `create_pipeline()`:

Add import:
```python
from app.repos.fact_repo import FactRepo
```

Add to the AnalysisPipeline constructor call:
```python
fact_repo=FactRepo(session),
```

**Step 6: Commit**

```bash
git add backend/src/app/models/opportunity.py backend/src/app/services/pipeline.py backend/src/app/analyzers/stage3_deep_analysis.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: inject fact-based profile into Stage 3 analysis with match reason"
```

---

### Task 8: Backend — Onboarding Facts from Questionnaire Answers

**Files:**
- Create: `backend/src/app/api/v1/onboarding.py`

**Step 1: Create onboarding endpoint**

Create `backend/src/app/api/v1/onboarding.py`:

```python
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_fact_repo
from app.auth import get_current_user_id
from app.repos.fact_repo import FactRepo

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


class OnboardingAnswers(BaseModel):
    situation: str       # "solo_dev" | "founder" | "employed" | "curious"
    interests: list[str] # ["devtools", "productivity", "ai_app", ...]
    freetext: str | None = None


SITUATION_MAP = {
    "solo_dev": "User is a solo developer looking for side project opportunities",
    "founder": "User is a full-time founder exploring product directions",
    "employed": "User is employed and looking for side income opportunities",
    "curious": "User is exploring the space out of curiosity, no specific commitment yet",
}

INTEREST_MAP = {
    "devtools": "developer tools",
    "productivity": "productivity tools",
    "ai_app": "AI applications",
    "saas": "SaaS products",
    "browser_extension": "browser extensions",
    "api_service": "API services",
    "automation": "automation tools",
    "data_tool": "data tools",
    "mobile_app": "mobile apps",
}


@router.post("/complete")
async def complete_onboarding(
    body: OnboardingAnswers,
    user_id: uuid.UUID = Depends(get_current_user_id),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Convert onboarding answers into initial user facts."""
    facts_data = []

    # Situation fact
    situation_text = SITUATION_MAP.get(body.situation)
    if situation_text:
        facts_data.append({
            "user_id": user_id,
            "fact": situation_text,
            "source": "onboarding",
        })

    # Interest facts
    if body.interests and "open_to_anything" not in body.interests:
        interest_names = [INTEREST_MAP.get(i, i) for i in body.interests if i in INTEREST_MAP]
        if interest_names:
            facts_data.append({
                "user_id": user_id,
                "fact": f"User is interested in {', '.join(interest_names)}",
                "source": "onboarding",
            })

    # Free text fact
    if body.freetext and body.freetext.strip():
        facts_data.append({
            "user_id": user_id,
            "fact": body.freetext.strip(),
            "source": "stated",
        })

    created = await fact_repo.create_many(facts_data) if facts_data else []

    return {
        "facts_created": len(created),
        "facts": [{"id": str(f.id), "fact": f.fact} for f in created],
    }


@router.get("/status")
async def get_onboarding_status(
    user_id: uuid.UUID = Depends(get_current_user_id),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Check if user has completed onboarding (has any facts)."""
    count = await fact_repo.count_active(user_id)
    return {"completed": count > 0, "fact_count": count}
```

**Step 2: Register the router**

Add to the same file that registers other routers:
```python
from app.api.v1.onboarding import router as onboarding_router
app.include_router(onboarding_router, prefix="/api/v1")
```

**Step 3: Commit**

```bash
git add backend/src/app/api/v1/onboarding.py
git commit -m "feat: add onboarding endpoint to convert questionnaire answers into facts"
```

---

### Task 9: Backend — Consolidation Trigger in Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py`
- Modify: `backend/src/app/services/pipeline_factory.py`

**Step 1: Run consolidation before analysis**

In `pipeline.py`'s `run_for_user()`, before building the fact profile, add:

```python
# Consolidate facts if needed (before analysis)
if self.fact_consolidator:
    fact_count = await self.fact_repo.count_active(user_id)
    if fact_count > 10:  # Only consolidate if enough facts to warrant it
        preference = await self.preference_repo.get_current(user_id=user_id)
        stated = preference.user_stated_profile if preference else ""
        await self.fact_consolidator.consolidate(user_id, stated_profile=stated)
```

**Step 2: Wire FactConsolidator into pipeline_factory.py**

Add import and create instance in `create_pipeline()`:
```python
from app.services.fact_consolidator import FactConsolidator

# In create_pipeline():
fact_consolidator=FactConsolidator(llm=llm, fact_repo=FactRepo(session)),
```

Add `fact_consolidator` parameter to `AnalysisPipeline.__init__()`.

**Step 3: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: trigger fact consolidation before pipeline analysis"
```

---

### Task 10: Frontend — API Client Updates

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add TypeScript types**

Add to `frontend/src/api/types.ts`:

```typescript
export interface UserFact {
  id: string;
  fact: string;
  source: "stated" | "learned" | "onboarding";
  evidence_count: number;
  contradict_count: number;
  last_reinforced_at: string;
  is_active: boolean;
}

export interface OnboardingAnswers {
  situation: string;
  interests: string[];
  freetext?: string;
}

export interface OnboardingStatus {
  completed: boolean;
  fact_count: number;
}
```

Add `preference_match_reason?: string` to the `Opportunity` type.

**Step 2: Add API functions**

Add to `frontend/src/api/endpoints.ts`:

```typescript
export const factApi = {
  list: () => client.get<UserFact[]>("/facts"),
  create: (facts: string[]) => client.post("/facts", { facts }),
  delete: (id: string) => client.delete(`/facts/${id}`),
};

export const onboardingApi = {
  complete: (data: OnboardingAnswers) => client.post("/onboarding/complete", data),
  status: () => client.get<OnboardingStatus>("/onboarding/status"),
};
```

**Step 3: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/api/endpoints.ts
git commit -m "feat: add frontend API types and endpoints for facts and onboarding"
```

---

### Task 11: Frontend — Onboarding Questionnaire Component

**Files:**
- Create: `frontend/src/components/onboarding-dialog.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx` (show dialog for new users)

**Step 1: Create the onboarding dialog**

Create `frontend/src/components/onboarding-dialog.tsx`:

A multi-step dialog with:
- Step 1: "What's your current situation?" — 4 radio options (solo_dev, founder, employed, curious)
- Step 2: "What types of products interest you?" — multi-select checkboxes (devtools, productivity, ai_app, saas, browser_extension, open_to_anything)
- Step 3: "Anything else?" — optional textarea
- Submit button calls `onboardingApi.complete(answers)`
- Uses shadcn Dialog, RadioGroup, Checkbox, Textarea, Button components
- i18n keys for all text

**Step 2: Wire into DailyReport.tsx**

In `DailyReport.tsx`, on mount:
```typescript
const [showOnboarding, setShowOnboarding] = useState(false);

useEffect(() => {
  onboardingApi.status().then(res => {
    if (!res.data.completed) setShowOnboarding(true);
  });
}, []);
```

Render: `<OnboardingDialog open={showOnboarding} onComplete={() => setShowOnboarding(false)} />`

**Step 3: Commit**

```bash
git add frontend/src/components/onboarding-dialog.tsx frontend/src/pages/DailyReport.tsx
git commit -m "feat: add onboarding questionnaire dialog for new users"
```

---

### Task 12: Frontend — Facts Display in Settings

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Add facts section to Settings**

Replace or supplement the current "Preference Profile" section with a "What we know about you" section that:
- Fetches facts via `factApi.list()` on mount
- Displays each fact as a card/row with:
  - Fact text
  - Source badge (stated/learned/onboarding)
  - Evidence count + last reinforced date
  - Delete (×) button → calls `factApi.delete(id)` → removes from local state
- Keep the existing stated_profile textarea (it now generates `source=stated` facts via the existing preference API, or we can convert it to generate facts instead)

**Step 2: Add i18n keys**

Add to both `en.ts` and `zh.ts`:
```
whatWeKnow: "What we know about you"
whatWeKnowDesc: "These are preferences we've learned from your feedback. Delete any that don't seem right."
noFactsYet: "No preferences learned yet. Mark some opportunities as interested or dismissed!"
factSource: { stated: "You said", learned: "We learned", onboarding: "Setup" }
evidenceCount: "{{count}} evidence"
```

**Step 3: Commit**

```bash
git add frontend/src/pages/Settings.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: display user fact list in Settings with delete capability"
```

---

### Task 13: Frontend — Match Explanation in Opportunity Detail

**Files:**
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Step 1: Add match reason section**

In `opportunity-detail.tsx`, in the Scores section (where preference_match_score is shown), add a new block after the preference match score bar:

```tsx
{opp.preference_match_reason && (
  <div className="mt-3 rounded-lg bg-muted/50 p-3">
    <p className="text-xs font-medium text-muted-foreground mb-1">
      {t("detail.matchReason")}
    </p>
    <p className="text-sm">{opp.preference_match_reason}</p>
  </div>
)}
```

**Step 2: Add i18n keys**

```
matchReason: "Why this matches you"
// zh: "为什么匹配你"
```

**Step 3: Commit**

```bash
git add frontend/src/components/opportunity-detail.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: show preference match explanation in opportunity detail"
```

---

### Task 14: Frontend — First Report Feedback Guidance

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

**Step 1: Add first-time guidance banner**

In `DailyReport.tsx`, when the report is loaded and the user has no or few facts, show a dismissable banner above the opportunities:

```tsx
{factCount <= 2 && report && (
  <div className="mb-4 rounded-lg border border-primary/20 bg-primary/5 p-4">
    <p className="text-sm font-medium">{t("dailyReport.firstTimeGuidance")}</p>
    <p className="text-xs text-muted-foreground mt-1">
      {t("dailyReport.firstTimeGuidanceDesc")}
    </p>
  </div>
)}
```

Fetch fact count on mount:
```typescript
const [factCount, setFactCount] = useState<number | null>(null);
useEffect(() => {
  onboardingApi.status().then(res => setFactCount(res.data.fact_count));
}, []);
```

**Step 2: Add i18n keys**

```
firstTimeGuidance: "Help us understand your preferences"
firstTimeGuidanceDesc: "Mark a few opportunities as interested or dismissed — we'll learn what matters to you."
// zh equivalents
```

**Step 3: Commit**

```bash
git add frontend/src/pages/DailyReport.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: add first-time feedback guidance banner on report page"
```

---

### Task 15: Backend — Stated Profile → Facts Conversion

**Files:**
- Modify: `backend/src/app/api/v1/preferences.py`

**Step 1: When user updates stated profile, also create a fact**

In the `update_stated_profile` endpoint, after saving the profile, also create a `source=stated` fact:

```python
from app.api.deps import get_fact_repo
from app.repos.fact_repo import FactRepo

# Add fact_repo to the endpoint dependencies
# After repo.update_stated_profile():
if body.profile.strip():
    await fact_repo.create(
        user_id=user_id,
        fact=body.profile.strip(),
        source="stated",
    )
```

**Step 2: Commit**

```bash
git add backend/src/app/api/v1/preferences.py
git commit -m "feat: convert stated profile updates into user facts"
```

---

### Task 16: Integration Testing

**Files:**
- Modify: `backend/tests/` (relevant test files)

**Step 1: Test fact extraction flow**

Test the full flow:
1. Create a user with onboarding facts
2. Trigger feedback → verify fact extraction
3. Verify facts appear in pipeline profile
4. Verify `preference_match_reason` in Stage 3 output

**Step 2: Test consolidation**

1. Create 15+ facts with some duplicates and contradictions
2. Run consolidation
3. Verify deduplication and contradiction resolution

**Step 3: Test API endpoints**

1. `GET /facts` returns facts
2. `POST /facts` creates facts
3. `DELETE /facts/{id}` deactivates
4. `POST /onboarding/complete` creates from answers
5. `GET /onboarding/status` returns correct status

**Step 4: Commit**

```bash
git add backend/tests/
git commit -m "test: add integration tests for user fact system"
```

---

## Task Dependency Graph

```
Task 1 (DB model + migration)
   │
   ├──→ Task 2 (FactRepo)
   │       │
   │       ├──→ Task 3 (FactExtractor)
   │       │       │
   │       │       └──→ Task 6 (Wire into feedback flow)
   │       │
   │       ├──→ Task 4 (FactConsolidator)
   │       │       │
   │       │       └──→ Task 9 (Wire into pipeline)
   │       │
   │       ├──→ Task 5 (Facts API)
   │       │
   │       ├──→ Task 7 (Stage 3 prompt injection)  ──→ Task 9
   │       │
   │       └──→ Task 8 (Onboarding endpoint)
   │
   └──→ Task 10 (Frontend API types)
           │
           ├──→ Task 11 (Onboarding dialog)
           ├──→ Task 12 (Settings facts display)
           ├──→ Task 13 (Match explanation)
           └──→ Task 14 (First report guidance)

Task 15 (Stated profile → facts) depends on Task 2
Task 16 (Integration tests) depends on all above
```

## Execution Order (Serial)

1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15 → 16

Tasks 3, 4, 5, 8 can run in parallel after Task 2.
Tasks 11, 12, 13, 14 can run in parallel after Task 10.
