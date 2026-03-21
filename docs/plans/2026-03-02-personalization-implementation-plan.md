# Personalization Page Redesign - Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Redesign the Settings > Personalization page from a flat bullet list into a rich memory management experience with narrative summary, categorized facts with confidence visualization, personalization impact tracking, and enhanced self-description.

**Architecture:** Backend adds `category` field to facts, `matched_fact_ids` to opportunities, and `narrative_summary` to preferences. Three new API endpoints: narrative summary CRUD, personalization impact query, and fact editing. Frontend replaces PersonalizationTab with 4 new components: UnderstandingCard, MemoryManager, PersonalizationImpact, SelfDescription.

**Tech Stack:** FastAPI + SQLAlchemy async (backend), React + TypeScript + Tailwind + shadcn/ui (frontend), Alembic migrations, LLM prompts (fact categorization + narrative generation).

**Design Reference:** `docs/plans/personalization-v2-mockup.html` and `docs/plans/2026-03-02-personalization-redesign.md`

---

## Phase 1: Backend Model & Migration Changes

### Task 1: Add `category` field to UserFact model

**Files:**
- Modify: `backend/src/app/models/user_fact.py`

**Step 1: Add category field to model**

Add after the `source` field:

```python
category: Mapped[str | None] = mapped_column(String(32), nullable=True)
# Values: "interest", "preference", "skill", "exclusion"
```

**Step 2: Create Alembic migration**

Run: `cd backend && alembic revision --autogenerate -m "add_category_to_user_facts"`

**Step 3: Run migration**

Run: `cd backend && alembic upgrade head`

**Step 4: Commit**

```bash
git add backend/src/app/models/user_fact.py backend/alembic/versions/
git commit -m "feat: add category field to UserFact model"
```

---

### Task 2: Add `narrative_summary` fields to UserPreferenceProfile model

**Files:**
- Modify: `backend/src/app/models/preference.py`

**Step 1: Add narrative fields**

Add after `generated_at`:

```python
narrative_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
narrative_generated_at: Mapped[datetime | None] = mapped_column(
    TIMESTAMP(timezone=True), nullable=True
)
```

**Step 2: Create migration**

Run: `cd backend && alembic revision --autogenerate -m "add_narrative_summary_to_preferences"`

**Step 3: Run migration**

Run: `cd backend && alembic upgrade head`

**Step 4: Commit**

```bash
git add backend/src/app/models/preference.py backend/alembic/versions/
git commit -m "feat: add narrative_summary to UserPreferenceProfile"
```

---

### Task 3: Add `matched_fact_ids` field to Opportunity model

**Files:**
- Modify: `backend/src/app/models/opportunity.py`

**Step 1: Add matched_fact_ids field**

Add after `preference_match_reason`:

```python
matched_fact_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
```

**Step 2: Create migration**

Run: `cd backend && alembic revision --autogenerate -m "add_matched_fact_ids_to_opportunities"`

**Step 3: Run migration**

Run: `cd backend && alembic upgrade head`

**Step 4: Commit**

```bash
git add backend/src/app/models/opportunity.py backend/alembic/versions/
git commit -m "feat: add matched_fact_ids to Opportunity model"
```

---

## Phase 2: Backend Repository & Service Changes

### Task 4: Enhance FactRepo with confidence calculation and update method

**Files:**
- Modify: `backend/src/app/repos/fact_repo.py`

**Step 1: Add update method and confidence helpers**

Add these methods to the `FactRepo` class:

```python
async def update(self, fact_id: uuid.UUID, user_id: uuid.UUID, **kwargs) -> UserFact | None:
    """Update fact fields (fact text, category)."""
    result = await self.session.execute(
        select(UserFact).where(
            UserFact.id == fact_id,
            UserFact.user_id == user_id,
            UserFact.is_active == True,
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
    """Compute confidence score for a fact. Same algorithm as pipeline._build_fact_profile."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    days_since = (now - fact.last_reinforced_at).days if fact.last_reinforced_at else 999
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
    """Map confidence score to priority level for UI display."""
    if confidence_score >= 3.0:
        return "high"
    elif confidence_score >= 1.0:
        return "medium"
    return "low"
```

**Step 2: Commit**

```bash
git add backend/src/app/repos/fact_repo.py
git commit -m "feat: add update method and confidence calculation to FactRepo"
```

---

### Task 5: Add narrative summary methods to PreferenceRepo

**Files:**
- Modify: `backend/src/app/repos/preference_repo.py`

**Step 1: Add narrative update method**

Add to `PreferenceRepo` class:

```python
async def update_narrative(
    self, summary: str, user_id: uuid.UUID | None = None
) -> UserPreferenceProfile:
    """Update the narrative summary for the user's preference profile."""
    from datetime import datetime, timezone
    profile = await self.get_current(user_id)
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
```

**Step 2: Commit**

```bash
git add backend/src/app/repos/preference_repo.py
git commit -m "feat: add narrative summary update to PreferenceRepo"
```

---

### Task 6: Update FactExtractor to extract categories

**Files:**
- Modify: `backend/src/app/services/fact_extractor.py`

**Step 1: Update the LLM extraction prompt**

Find the prompt that instructs the LLM to extract facts. Update it to also return a `category` field per fact. The categories are: `"interest"`, `"preference"`, `"skill"`, `"exclusion"`.

Update the extraction prompt's JSON schema to include:
```json
{
  "new_facts": [
    {
      "fact": "...",
      "category": "interest | preference | skill | exclusion"
    }
  ]
}
```

**Step 2: Update the fact creation call to include category**

Where new facts are created via `fact_repo.create()`, pass the category:

```python
await self.fact_repo.create(
    user_id=user_id,
    fact=new_fact["fact"],
    source="learned",
    evidence_refs=[...],
    # Add: category from LLM response
)
```

Note: `fact_repo.create()` doesn't accept `category` yet — we need to update the `create` method in FactRepo to accept and store it. Add `category: str | None = None` parameter to `FactRepo.create()`:

```python
async def create(self, user_id, fact, source, evidence_refs=None, category=None):
    new_fact = UserFact(
        user_id=user_id,
        fact=fact,
        source=source,
        evidence_refs=evidence_refs,
        category=category,  # new
    )
    ...
```

Similarly update `create_many` to accept category in the dict.

**Step 3: Commit**

```bash
git add backend/src/app/services/fact_extractor.py backend/src/app/repos/fact_repo.py
git commit -m "feat: extract fact categories during feedback analysis"
```

---

### Task 7: Create narrative summary generation service

**Files:**
- Create: `backend/src/app/services/narrative_generator.py`

**Step 1: Create the service**

```python
"""Generate a user-facing narrative summary from active facts."""
from app.llm import LLMProvider
from app.repos.fact_repo import FactRepo
from app.repos.preference_repo import PreferenceRepo
import uuid


class NarrativeGenerator:
    def __init__(self, llm: LLMProvider, fact_repo: FactRepo, preference_repo: PreferenceRepo):
        self.llm = llm
        self.fact_repo = fact_repo
        self.preference_repo = preference_repo

    async def generate(self, user_id: uuid.UUID, language: str = "zh") -> str:
        """Generate a narrative summary from all active facts."""
        facts = await self.fact_repo.get_active_facts(user_id)
        if not facts:
            return ""

        # Sort by confidence
        sorted_facts = sorted(
            facts,
            key=lambda f: FactRepo.compute_confidence(f),
            reverse=True,
        )

        facts_text = "\n".join(
            f"- {f.fact} (source: {f.source}, evidence: {f.evidence_count}, category: {f.category or 'unknown'})"
            for f in sorted_facts
        )

        lang_instruction = "用中文回答。" if language == "zh" else f"Respond in {language}."

        prompt = f"""Based on the following known facts about a user, write a concise narrative summary (2-4 sentences) from the system's perspective describing what we understand about this user's preferences and background.

Use **bold** for key interests and preferences. Use ~~strikethrough~~ for things they explicitly don't want.

Facts:
{facts_text}

{lang_instruction}

Write ONLY the narrative paragraph, nothing else. Do not start with "Based on..." or "According to...". Start directly with describing the user (e.g., "你是一位..." or "You are a...")."""

        response = await self.llm.chat([{"role": "user", "content": prompt}])
        return response.strip()
```

**Step 2: Commit**

```bash
git add backend/src/app/services/narrative_generator.py
git commit -m "feat: add NarrativeGenerator service for preference summary"
```

---

### Task 8: Update Stage 3 analyzer to return matched fact IDs

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Update the fact profile format in pipeline.py**

In `_build_fact_profile()`, prefix each fact with its ID so the LLM can reference it:

```python
# Change the formatting to include fact IDs:
lines = []
for i, f in enumerate(top_facts):
    lines.append(f"[{str(f.id)[:8]}] {f.fact} ({f.evidence_count} evidence, {meta})")
profile_text = "\n".join(lines)
```

Also return the fact ID mapping for later use:

```python
async def _build_fact_profile(self, user_id) -> tuple[str, dict[str, str]]:
    # ... existing logic ...
    fact_id_map = {str(f.id)[:8]: str(f.id) for f in top_facts}
    return profile_text, fact_id_map
```

**Step 2: Update Stage 3 prompt**

In `STAGE3_PROMPT`, update the preference_match section to also request matched fact IDs:

```
"preference_match_score": 0.0 to 10.0,
"preference_match_reason": "...",
"matched_fact_ids": ["id1", "id2"]  // The [ID] prefixes of facts that influenced this score
```

**Step 3: Pass matched_fact_ids through to opportunity creation**

In `pipeline.py`, map the short IDs back to full UUIDs using the `fact_id_map`, then include `matched_fact_ids` in the opportunity dict passed to `opportunity_repo.create_many()`.

**Step 4: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/src/app/services/pipeline.py
git commit -m "feat: track matched_fact_ids in Stage 3 analysis"
```

---

## Phase 3: Backend API Endpoints

### Task 9: Enhance Facts API — enriched response + PATCH endpoint

**Files:**
- Modify: `backend/src/app/api/v1/facts.py`

**Step 1: Update _serialize_fact to include new fields**

```python
def _serialize_fact(f: UserFact) -> dict:
    confidence_score = FactRepo.compute_confidence(f)
    return {
        "id": str(f.id),
        "fact": f.fact,
        "source": f.source,
        "category": f.category,
        "evidence_count": f.evidence_count,
        "contradict_count": f.contradict_count,
        "last_reinforced_at": f.last_reinforced_at.isoformat(),
        "is_active": f.is_active,
        "confidence_score": round(confidence_score, 2),
        "priority": FactRepo.compute_priority(confidence_score),
    }
```

**Step 2: Add PATCH endpoint**

```python
class UpdateFactRequest(BaseModel):
    fact: str | None = None
    category: str | None = None

@router.patch("/{fact_id}")
async def update_fact(
    fact_id: str,
    body: UpdateFactRequest,
    user: User = Depends(get_current_user),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    kwargs = {}
    if body.fact is not None:
        kwargs["fact"] = body.fact
    if body.category is not None:
        if body.category not in ("interest", "preference", "skill", "exclusion"):
            raise HTTPException(400, "Invalid category")
        kwargs["category"] = body.category
    if not kwargs:
        raise HTTPException(400, "Nothing to update")

    updated = await fact_repo.update(uuid.UUID(fact_id), user.id, **kwargs)
    if not updated:
        raise HTTPException(404, "Fact not found")
    return _serialize_fact(updated)
```

**Step 3: Commit**

```bash
git add backend/src/app/api/v1/facts.py
git commit -m "feat: enhance facts API with confidence, category, and PATCH endpoint"
```

---

### Task 10: Add narrative summary endpoints to Preferences API

**Files:**
- Modify: `backend/src/app/api/v1/preferences.py`

**Step 1: Add GET /preferences/summary endpoint**

```python
@router.get("/summary")
async def get_summary(
    user: User = Depends(get_current_user),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    profile = await preference_repo.get_current(user.id)
    fact_count = await fact_repo.count_active(user.id)
    return {
        "summary": profile.narrative_summary if profile else None,
        "generated_at": profile.narrative_generated_at.isoformat() if profile and profile.narrative_generated_at else None,
        "fact_count": fact_count,
        "version": profile.version if profile else 0,
    }
```

**Step 2: Add PUT /preferences/summary endpoint**

```python
class UpdateSummaryRequest(BaseModel):
    summary: str

@router.put("/summary")
async def update_summary(
    body: UpdateSummaryRequest,
    user: User = Depends(get_current_user),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    profile = await preference_repo.update_narrative(body.summary, user.id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat() if profile.narrative_generated_at else None,
    }
```

**Step 3: Add POST /preferences/summary/generate endpoint to trigger LLM generation**

```python
@router.post("/summary/generate")
async def generate_summary(
    user: User = Depends(get_current_user),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    from app.llm import get_llm_provider
    from app.services.narrative_generator import NarrativeGenerator

    llm = get_llm_provider()
    generator = NarrativeGenerator(llm, fact_repo, preference_repo)
    summary = await generator.generate(user.id, language=user.language or "zh")
    profile = await preference_repo.update_narrative(summary, user.id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat(),
    }
```

**Step 4: Commit**

```bash
git add backend/src/app/api/v1/preferences.py
git commit -m "feat: add narrative summary CRUD endpoints"
```

---

### Task 11: Add personalization impact endpoint

**Files:**
- Modify: `backend/src/app/api/v1/preferences.py`

**Step 1: Add GET /preferences/impact endpoint**

This queries recent opportunities that have `matched_fact_ids` and builds impact examples:

```python
@router.get("/impact")
async def get_impact(
    user: User = Depends(get_current_user),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    # Get recent opportunities with preference matching
    opportunities = await opportunity_repo.list_opportunities(
        user_id=user.id,
        sort_by="analyzed_at",
        sort_desc=True,
        limit=20,
    )

    # Get all active facts for lookup
    facts = await fact_repo.get_active_facts(user.id)
    fact_map = {str(f.id): f.fact for f in facts}

    impacts = []
    for opp in opportunities:
        if not opp.matched_fact_ids or not opp.preference_match_score:
            continue

        impact_type = "boost" if opp.preference_match_score >= 6.0 else "suppress"
        matched_texts = [
            fact_map.get(fid, fid) for fid in (opp.matched_fact_ids or [])
        ]

        impacts.append({
            "type": impact_type,
            "opportunity_title": opp.title,
            "matched_facts": matched_texts,
            "matched_fact_ids": opp.matched_fact_ids,
            "preference_score": opp.preference_match_score,
            "overall_score": opp.overall_score,
            "report_date": opp.analyzed_at.isoformat() if opp.analyzed_at else None,
        })

    # Return top 5 impacts: 3 boosts + 2 suppressions (or whatever we have)
    boosts = [i for i in impacts if i["type"] == "boost"][:3]
    suppressions = [i for i in impacts if i["type"] == "suppress"][:2]
    return {"impacts": boosts + suppressions}
```

**Step 2: Commit**

```bash
git add backend/src/app/api/v1/preferences.py
git commit -m "feat: add personalization impact endpoint"
```

---

### Task 12: Backfill script — categorize existing facts

**Files:**
- Create: `backend/scripts/backfill_fact_categories.py`

**Step 1: Create the backfill script**

```python
"""One-time script: categorize existing uncategorized facts using LLM."""
import asyncio
import sys
sys.path.insert(0, "src")

from app.models import async_session
from app.repos.fact_repo import FactRepo
from app.llm import get_llm_provider
from app.llm.json_utils import extract_json


async def main():
    async with async_session() as session:
        repo = FactRepo(session)
        llm = get_llm_provider()

        # Get all uncategorized active facts
        from sqlalchemy import select
        from app.models.user_fact import UserFact
        result = await session.execute(
            select(UserFact).where(
                UserFact.is_active == True,
                UserFact.category == None,
            )
        )
        facts = result.scalars().all()
        print(f"Found {len(facts)} uncategorized facts")

        if not facts:
            return

        facts_text = "\n".join(f"[{f.id}] {f.fact}" for f in facts)
        prompt = f"""Categorize each fact into one of: interest, preference, skill, exclusion.

Facts:
{facts_text}

Return JSON array: [{{"id": "...", "category": "interest|preference|skill|exclusion"}}]"""

        response = await llm.chat([{"role": "user", "content": prompt}])
        categories = extract_json(response)

        for item in categories:
            fact_id = item["id"]
            category = item["category"]
            for f in facts:
                if str(f.id) == fact_id:
                    f.category = category
                    break

        await session.commit()
        print(f"Categorized {len(categories)} facts")


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: Run it**

Run: `cd backend && python scripts/backfill_fact_categories.py`

**Step 3: Commit**

```bash
git add backend/scripts/backfill_fact_categories.py
git commit -m "feat: add backfill script for fact categories"
```

---

## Phase 4: Frontend Types & API Client

### Task 13: Update TypeScript types

**Files:**
- Modify: `frontend/src/api/types.ts`

**Step 1: Update UserFact interface**

```typescript
export interface UserFact {
  id: string;
  fact: string;
  source: "stated" | "learned" | "onboarding";
  category: "interest" | "preference" | "skill" | "exclusion" | null;
  evidence_count: number;
  contradict_count: number;
  last_reinforced_at: string;
  is_active: boolean;
  confidence_score: number;
  priority: "high" | "medium" | "low";
}
```

**Step 2: Add new types**

```typescript
export interface NarrativeSummary {
  summary: string | null;
  generated_at: string | null;
  fact_count: number;
  version: number;
}

export interface PersonalizationImpact {
  type: "boost" | "suppress";
  opportunity_title: string;
  matched_facts: string[];
  matched_fact_ids: string[];
  preference_score: number;
  overall_score: number;
  report_date: string | null;
}

export interface ImpactResponse {
  impacts: PersonalizationImpact[];
}
```

**Step 3: Commit**

```bash
git add frontend/src/api/types.ts
git commit -m "feat: update TypeScript types for personalization redesign"
```

---

### Task 14: Update API endpoints

**Files:**
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add new endpoints**

```typescript
export const preferenceApi = {
  get: () => api.get<Preferences>("/preferences"),
  updateStated: (profile: string) => api.put("/preferences/stated", { profile }),
  getLearningStatus: () => api.get("/preferences/learning-status"),
  // New endpoints
  getSummary: () => api.get<NarrativeSummary>("/preferences/summary"),
  updateSummary: (summary: string) => api.put("/preferences/summary", { summary }),
  generateSummary: () => api.post<NarrativeSummary>("/preferences/summary/generate"),
  getImpact: () => api.get<ImpactResponse>("/preferences/impact"),
};

export const factApi = {
  list: () => api.get<UserFact[]>("/facts"),
  create: (facts: string[]) => api.post("/facts", { facts }),
  delete: (id: string) => api.delete(`/facts/${id}`),
  clearAll: () => api.delete("/facts"),
  // New endpoint
  update: (id: string, data: { fact?: string; category?: string }) =>
    api.patch(`/facts/${id}`, data),
};
```

**Step 2: Add imports for new types**

```typescript
import type { ..., NarrativeSummary, ImpactResponse } from "./types";
```

**Step 3: Commit**

```bash
git add frontend/src/api/endpoints.ts
git commit -m "feat: add new API endpoints for personalization"
```

---

## Phase 5: Frontend Components

### Task 15: Update i18n translations

**Files:**
- Modify: `frontend/src/i18n/zh.ts`
- Modify: `frontend/src/i18n/en.ts`

**Step 1: Add new settings keys to both zh.ts and en.ts**

Add inside the `settings` object. Keep existing keys, add new ones:

**zh.ts additions:**
```typescript
// Understanding card
understanding: {
  title: "系统对你的理解",
  edit: "编辑",
  save: "保存",
  cancel: "取消",
  depth: "理解深度",
  depthHint: "再提供 {{count}} 条反馈即可达到完整个性化，持续互动让推荐越来越精准",
  depthReached: "已达到完整个性化！系统正在持续优化你的推荐",
  basedOnFacts: "基于 {{count}} 条记忆合成",
  updatedAgo: "{{time}}前更新",
  generateBtn: "重新生成",
  generating: "生成中...",
  noSummary: "尚未生成理解摘要",
  noSummaryHint: "添加记忆或提供反馈后，系统将为你生成个性化摘要",
},
// Memory management
memory: {
  title: "记忆",
  addPlaceholder: "告诉系统关于你的新偏好...",
  addButton: "添加记忆",
  adding: "添加中...",
  categories: {
    interest: "兴趣领域",
    preference: "偏好特征",
    skill: "技能背景",
    exclusion: "排除项",
    uncategorized: "未分类",
  },
  sourceLabels: {
    learned: "从反馈学习",
    stated: "你说的",
    onboarding: "初始设置",
  },
  evidenceCount: "{{count}} 次印证",
  daysAgo: "{{days}}天前",
  userConfirmed: "用户确认",
  userDeclared: "用户声明",
},
// Personalization impact
impact: {
  title: "个性化如何影响你的推荐",
  because: "因为",
  boosted: "被提升到推荐列表前列",
  suppressed: "被从推荐列表中降低优先级",
  scoreChange: "匹配度提升到 {{score}}%",
  empty: "完成首次分析后，你将看到个性化如何影响推荐结果",
  emptyHint: "开始分析并对机会提供反馈来激活个性化",
},
// Self description (enhanced)
description: {
  title: "自我描述",
  hint: "用你自己的话描述你的背景、技能和感兴趣的方向。这会直接影响机会推荐的匹配度。",
  saveNote: "修改后系统会重新分析你的偏好",
},
```

**en.ts additions:** (same structure with English text)
```typescript
understanding: {
  title: "System Understanding",
  edit: "Edit",
  save: "Save",
  cancel: "Cancel",
  depth: "Understanding Depth",
  depthHint: "Provide {{count}} more feedback to reach full personalization",
  depthReached: "Full personalization reached! The system is continuously optimizing your recommendations",
  basedOnFacts: "Based on {{count}} memories",
  updatedAgo: "Updated {{time}} ago",
  generateBtn: "Regenerate",
  generating: "Generating...",
  noSummary: "No understanding summary yet",
  noSummaryHint: "Add memories or provide feedback to generate a personalized summary",
},
memory: {
  title: "Memory",
  addPlaceholder: "Tell the system about your preferences...",
  addButton: "Add Memory",
  adding: "Adding...",
  categories: {
    interest: "Interest Areas",
    preference: "Preference Traits",
    skill: "Skills & Background",
    exclusion: "Exclusions",
    uncategorized: "Uncategorized",
  },
  sourceLabels: {
    learned: "Learned",
    stated: "You said",
    onboarding: "Setup",
  },
  evidenceCount: "{{count}} evidence",
  daysAgo: "{{days}}d ago",
  userConfirmed: "Confirmed",
  userDeclared: "Declared",
},
impact: {
  title: "How personalization affects your recommendations",
  because: "Because",
  boosted: "was boosted to the top of recommendations",
  suppressed: "was deprioritized in recommendations",
  scoreChange: "match score increased to {{score}}%",
  empty: "After your first analysis, you'll see how personalization affects recommendations",
  emptyHint: "Run an analysis and provide feedback to activate personalization",
},
description: {
  title: "Self Description",
  hint: "Describe your background, skills, and interests. This directly affects opportunity matching.",
  saveNote: "System will re-analyze your preferences after saving",
},
```

**Step 2: Commit**

```bash
git add frontend/src/i18n/zh.ts frontend/src/i18n/en.ts
git commit -m "feat: add i18n keys for personalization redesign"
```

---

### Task 16: Create UnderstandingCard component

**Files:**
- Create: `frontend/src/components/settings/UnderstandingCard.tsx`

**What it does:**
- Displays the AI-generated narrative summary with markdown-style highlights
- Shows understanding depth progress bar
- "Edit" button toggles inline editing mode
- "Regenerate" button triggers LLM generation
- Meta info: fact count, last updated, version

**Key interactions:**
- Default: Read-only narrative display
- Click "编辑": Turns into a textarea, shows Save/Cancel buttons
- Click "重新生成": Calls `POST /preferences/summary/generate`, shows loading state
- The narrative text renders `**bold**` as gold-highlighted spans and `~~strikethrough~~` as dimmed strikethrough

**Use the `frontend-design` skill** when implementing this component for premium visual quality. Reference the mockup at `docs/plans/personalization-v2-mockup.html` for the gradient border, amber highlights, and understanding depth meter with glowing cursor.

**Step 1: Implement the component**

Props:
```typescript
interface UnderstandingCardProps {
  summary: NarrativeSummary | null;
  feedbackCount: number;
  threshold: number;
  onSummaryUpdate: (text: string) => Promise<void>;
  onRegenerate: () => Promise<void>;
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/settings/UnderstandingCard.tsx
git commit -m "feat: create UnderstandingCard component"
```

---

### Task 17: Create MemoryManager component

**Files:**
- Create: `frontend/src/components/settings/MemoryManager.tsx`

**What it does:**
- Groups facts by category (interest/preference/skill/exclusion/uncategorized)
- Each fact shows: priority bar (left), text, source tag, evidence info, confidence dots
- Hover shows delete button
- Bottom: "Add memory" input box
- Top right: "Clear all" button

**Key interactions:**
- Each fact row: hover reveals ✕ delete button (with confirm state)
- Confidence dots: 5-dot system based on evidence_count
- Priority bar: color intensity based on confidence_score (high/medium/low)
- "Add memory" input: Enter or click submits, creates fact with source="stated"
- "Clear all": Two-click confirmation (click → "确认?" → click again → clear)

**Reference:** mockup Section 2 for layout and spacing.

**Step 1: Implement the component**

Props:
```typescript
interface MemoryManagerProps {
  facts: UserFact[];
  onDeleteFact: (id: string) => Promise<void>;
  onClearAll: () => Promise<void>;
  onAddFact: (text: string) => Promise<void>;
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/settings/MemoryManager.tsx
git commit -m "feat: create MemoryManager component"
```

---

### Task 18: Create PersonalizationImpact component

**Files:**
- Create: `frontend/src/components/settings/PersonalizationImpact.tsx`

**What it does:**
- Displays a list of cause→effect cards showing how memories affected recommendations
- Each card: arrow icon (↑ for boost, ↓ for suppress), "因为「factA」+「factB」", result text
- Boost results in green text, suppress in gray
- Empty state: icon + hint text when no impacts available

**Reference:** mockup Section 3 for layout.

**Step 1: Implement the component**

Props:
```typescript
interface PersonalizationImpactProps {
  impacts: PersonalizationImpact[];
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/settings/PersonalizationImpact.tsx
git commit -m "feat: create PersonalizationImpact component"
```

---

### Task 19: Create SelfDescription component

**Files:**
- Create: `frontend/src/components/settings/SelfDescription.tsx`

**What it does:**
- Title + hint text + textarea + save button
- Footer shows "修改后系统会重新分析你的偏好"
- Save button transitions: "保存" → "保存中..." → "已保存" → back to "保存"

**Reference:** mockup Section 4.

**Step 1: Implement the component**

Props:
```typescript
interface SelfDescriptionProps {
  profileText: string;
  onProfileChange: (text: string) => void;
  onSave: () => Promise<void>;
  saving: boolean;
  saved: boolean;
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/settings/SelfDescription.tsx
git commit -m "feat: create SelfDescription component"
```

---

### Task 20: Rewrite PersonalizationTab in Settings.tsx

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Add new state and data fetching**

Add state for narrative summary and impacts:
```typescript
const [summary, setSummary] = useState<NarrativeSummary | null>(null);
const [impacts, setImpacts] = useState<PersonalizationImpact[]>([]);
```

In `fetchAll()`, add parallel calls:
```typescript
preferenceApi.getSummary().then(r => setSummary(r.data)).catch(() => {}),
preferenceApi.getImpact().then(r => setImpacts(r.data.impacts)).catch(() => {}),
```

**Step 2: Add handler functions**

```typescript
async function handleSummaryUpdate(text: string) {
  await preferenceApi.updateSummary(text);
  const res = await preferenceApi.getSummary();
  setSummary(res.data);
}

async function handleRegenerateSummary() {
  const res = await preferenceApi.generateSummary();
  setSummary(res.data);
}

async function handleAddFact(text: string) {
  await factApi.create([text]);
  const res = await factApi.list();
  setFacts(res.data);
}
```

**Step 3: Replace PersonalizationTab content**

Replace the current flat layout with the 4 new components:

```tsx
<UnderstandingCard
  summary={summary}
  feedbackCount={feedbackCount}
  threshold={threshold}
  onSummaryUpdate={handleSummaryUpdate}
  onRegenerate={handleRegenerateSummary}
/>

<MemoryManager
  facts={facts}
  onDeleteFact={handleDeleteFact}
  onClearAll={handleClearAllFacts}
  onAddFact={handleAddFact}
/>

{/* Divider */}
<div className="h-px bg-border my-8" />

<PersonalizationImpact impacts={impacts} />

{/* Divider */}
<div className="h-px bg-border my-8" />

<SelfDescription
  profileText={profileText}
  onProfileChange={setProfileText}
  onSave={handleSaveProfile}
  saving={savingProfile}
  saved={profileSaved}
/>
```

**Step 4: Remove old PersonalizationTab inline code**

Delete the old `PersonalizationTab` function component (lines ~744-976) and replace with the new composition.

**Step 5: Commit**

```bash
git add frontend/src/pages/Settings.tsx
git commit -m "feat: rewrite PersonalizationTab with new component architecture"
```

---

## Phase 6: Integration & Polish

### Task 21: Auto-generate narrative on fact changes

**Files:**
- Modify: `backend/src/app/api/v1/facts.py`

**Step 1: Trigger narrative regeneration after fact mutations**

After creating, deleting, or clearing facts, queue a narrative regeneration. Add a helper:

```python
async def _maybe_regenerate_narrative(user: User, fact_repo: FactRepo, preference_repo: PreferenceRepo):
    """Regenerate narrative summary if facts changed."""
    from app.llm import get_llm_provider
    from app.services.narrative_generator import NarrativeGenerator
    try:
        llm = get_llm_provider()
        gen = NarrativeGenerator(llm, fact_repo, preference_repo)
        summary = await gen.generate(user.id, language=user.language or "zh")
        await preference_repo.update_narrative(summary, user.id)
    except Exception:
        pass  # Non-critical, don't block the main operation
```

Call this at the end of `create_facts`, `delete_fact`, and `clear_all_facts` endpoints.

**Step 2: Commit**

```bash
git add backend/src/app/api/v1/facts.py
git commit -m "feat: auto-regenerate narrative summary on fact changes"
```

---

### Task 22: Visual polish pass with frontend-design skill

**Files:**
- Modify: All 4 new frontend components

**Step 1: Apply `frontend-design` skill**

Use the `frontend-design` skill to do a final polish pass on all components. Reference the mockup for:
- Understanding card: gradient border effect, gold highlights in narrative, depth meter glow
- Memory items: priority bar colors, confidence dots, smooth hover transitions
- Impact cards: up/down arrow styling, green/gray text differentiation
- Overall: consistent spacing, micro-animations, dark theme refinement

**Step 2: Commit**

```bash
git add frontend/src/components/settings/
git commit -m "feat: polish personalization components with premium styling"
```

---

### Task 23: End-to-end smoke test

**Step 1: Run backend**

Run: `cd backend && uvicorn src.app.main:app --reload`

**Step 2: Run frontend**

Run: `cd frontend && npm run dev`

**Step 3: Verify**

1. Navigate to Settings > Personalization
2. Verify understanding card shows narrative (or empty state)
3. Verify facts display grouped by category with correct metadata
4. Verify add memory works and narrative updates
5. Verify delete fact works
6. Verify impact section shows data (if analysis has been run) or empty state
7. Verify self description save works
8. Verify all i18n keys render correctly in both zh and en

**Step 4: Final commit**

```bash
git add -A
git commit -m "feat: complete personalization page redesign"
```
