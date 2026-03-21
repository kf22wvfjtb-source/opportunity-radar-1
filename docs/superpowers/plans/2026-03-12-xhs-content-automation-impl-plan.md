# XHS Content Automation Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an independent service that auto-generates ready-to-publish Xiaohongshu content packages from pipeline opportunity data.

**Architecture:** Independent `XHSContentService` with its own scheduler job (05:00 Beijing time), separate from the analysis pipeline. Two-step LLM generation (title + body), with anti-AI-detection prompt strategies. Full CRUD API for draft management.

**Tech Stack:** FastAPI, SQLAlchemy async, PostgreSQL, Alembic, Qwen/DeepSeek LLM, APScheduler, React + TypeScript frontend.

**Spec:** `docs/superpowers/specs/2026-03-12-xhs-content-automation-design.md`

---

## File Structure

### Backend (Create)
| File | Responsibility |
|------|---------------|
| `src/app/models/xhs_draft.py` | XHSDraft ORM model |
| `src/app/repos/xhs_draft_repo.py` | XHSDraftRepo with CRUD + listing |
| `src/app/services/xhs_prompts.py` | All prompt templates (topic selection, title, body, visual, hashtag) |
| `src/app/services/xhs_content.py` | XHSContentService + `run_xhs_daily_generation()` factory |
| `src/app/api/v1/xhs.py` | API routes for draft management |
| `tests/test_xhs_draft_repo.py` | Repo unit tests |
| `tests/test_xhs_content_service.py` | Service unit tests |
| `tests/api/test_xhs.py` | API endpoint tests |

### Backend (Modify)
| File | Change |
|------|--------|
| `src/app/config.py` | Add `xhs_*` config fields |
| `src/app/repos/opportunity_repo.py` | Add `exclude_ids` param to `list_opportunities()` |
| `src/app/api/deps.py` | Add `get_xhs_draft_repo` + `get_xhs_content_service` |
| `src/app/main.py` | Register XHS router |
| `src/app/services/scheduler.py` | Add `xhs_daily_content` job |
| `alembic/env.py` | Import `XHSDraft` model |

### Frontend (Create)
| File | Responsibility |
|------|---------------|
| `src/api/types.ts` | XHSDraft type definition |
| `src/api/endpoints.ts` | xhsApi endpoint wrappers |
| `src/pages/XHSDrafts.tsx` | Draft list page |
| `src/pages/XHSDraftDetail.tsx` | Draft detail page with copy/regenerate |
| `src/components/xhs/DraftCard.tsx` | Draft preview card |

---

## Chunk 1: Data Layer (Model + Repo + Migration + Config)

### Task 1: Add XHS config fields

**Files:**
- Modify: `backend/src/app/config.py:101-126`

- [ ] **Step 1: Add config fields**

In `config.py`, add these fields after the tracked refresh config block (after line 116):

```python
    # XHS content generation
    xhs_content_daily_count: int = 2           # topics to generate per day
    xhs_content_candidate_count: int = 10      # top N opportunities to consider
    xhs_content_schedule_hour: int = 5         # Beijing time
    xhs_content_schedule_timezone: str = "Asia/Shanghai"
```

- [ ] **Step 2: Verify server starts**

Run: `cd backend && source .venv/bin/activate && python -c "from app.config import settings; print(settings.xhs_content_daily_count)"`
Expected: `2`

- [ ] **Step 3: Commit**

```bash
git add src/app/config.py
git commit -m "feat(xhs): add content generation config fields"
```

### Task 2: Create XHSDraft model

**Files:**
- Create: `backend/src/app/models/xhs_draft.py`
- Modify: `backend/alembic/env.py` (after last model import)

- [ ] **Step 1: Write the model**

Create `backend/src/app/models/xhs_draft.py`:

```python
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class XHSDraft(Base):
    __tablename__ = "xhs_drafts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("opportunities.id", ondelete="SET NULL"),
        nullable=True, index=True
    )
    topic_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="opportunity"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", index=True
    )
    content_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="single_image"
    )

    # Copy (paste directly to XHS)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    hashtags: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    # Cover image assets
    cover_text_main: Mapped[str | None] = mapped_column(String(50), nullable=True)
    cover_text_sub: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cover_style: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Carousel assets (nullable for single_image)
    carousel_pages: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    carousel_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Topic data snapshot (point-in-time, won't update)
    topic_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    variant_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Generation metadata
    generation_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Publish tracking
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    xhs_note_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    engagement: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
```

- [ ] **Step 2: Register in alembic/env.py**

Add after the last model import line in `alembic/env.py` (after `from app.models.opportunity_embedding import ...` or whichever is last):

```python
from app.models.xhs_draft import XHSDraft  # noqa: F401
```

- [ ] **Step 3: Generate migration**

Run: `cd backend && alembic revision --autogenerate -m "add xhs_drafts table"`
Expected: New migration file created in `alembic/versions/`

- [ ] **Step 4: Apply migration**

Run: `cd backend && alembic upgrade head`
Expected: `OK` or successful upgrade message

- [ ] **Step 5: Commit**

```bash
git add src/app/models/xhs_draft.py alembic/env.py alembic/versions/
git commit -m "feat(xhs): add XHSDraft model and migration"
```

### Task 3: Create XHSDraftRepo

**Files:**
- Create: `backend/src/app/repos/xhs_draft_repo.py`
- Create: `backend/tests/test_xhs_draft_repo.py`

- [ ] **Step 1: Write failing tests**

Create `backend/tests/test_xhs_draft_repo.py`:

```python
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repos.xhs_draft_repo import XHSDraftRepo


def _make_draft(**overrides):
    draft = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "opportunity_id": uuid.uuid4(),
        "topic_type": "opportunity",
        "status": "draft",
        "content_type": "single_image",
        "title": "Test Title",
        "body": "Test body content",
        "hashtags": ["test"],
        "cover_text_main": "Main",
        "cover_text_sub": "Sub",
        "cover_style": "dark",
        "cover_prompt": "prompt",
        "carousel_pages": None,
        "carousel_prompt": None,
        "topic_data": {"pain_description": "test"},
        "variant_index": 0,
        "generation_metadata": None,
        "published_at": None,
        "xhs_note_id": None,
        "engagement": None,
        "created_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(draft, k, v)
    return draft


@pytest.mark.anyio
async def test_create_draft():
    session = AsyncMock()
    repo = XHSDraftRepo(session)
    draft = await repo.create(
        user_id=uuid.uuid4(),
        opportunity_id=uuid.uuid4(),
        title="Test",
        body="Body",
        hashtags=["tag1"],
    )
    session.add.assert_called_once()
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once()


@pytest.mark.anyio
async def test_list_by_user():
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [_make_draft()]
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    drafts = await repo.list_by_user(uuid.uuid4())
    assert len(drafts) == 1


@pytest.mark.anyio
async def test_get_by_user_found():
    session = AsyncMock()
    mock_draft = _make_draft()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_draft
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    result = await repo.get_by_user(mock_draft.id, mock_draft.user_id)
    assert result == mock_draft


@pytest.mark.anyio
async def test_get_by_user_not_found():
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    result = await repo.get_by_user(uuid.uuid4(), uuid.uuid4())
    assert result is None


@pytest.mark.anyio
async def test_list_drafted_opportunity_ids():
    session = AsyncMock()
    opp_id1 = uuid.uuid4()
    opp_id2 = uuid.uuid4()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [opp_id1, opp_id2]
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    ids = await repo.list_drafted_opportunity_ids(uuid.uuid4())
    assert set(ids) == {opp_id1, opp_id2}


@pytest.mark.anyio
async def test_update_status():
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.rowcount = 1
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    ok = await repo.update_status(uuid.uuid4(), uuid.uuid4(), "approved")
    assert ok is True


@pytest.mark.anyio
async def test_delete_draft():
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.rowcount = 1
    session.execute.return_value = mock_result

    repo = XHSDraftRepo(session)
    ok = await repo.delete(uuid.uuid4(), uuid.uuid4())
    assert ok is True
```

- [ ] **Step 2: Run tests, verify they fail**

Run: `cd backend && python -m pytest tests/test_xhs_draft_repo.py -v`
Expected: ImportError — `app.repos.xhs_draft_repo` does not exist

- [ ] **Step 3: Write XHSDraftRepo**

Create `backend/src/app/repos/xhs_draft_repo.py`:

```python
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.xhs_draft import XHSDraft


class XHSDraftRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        title: str,
        body: str,
        hashtags: list[str],
        opportunity_id: uuid.UUID | None = None,
        topic_type: str = "opportunity",
        content_type: str = "single_image",
        cover_text_main: str | None = None,
        cover_text_sub: str | None = None,
        cover_style: str | None = None,
        cover_prompt: str | None = None,
        carousel_pages: list | None = None,
        carousel_prompt: str | None = None,
        topic_data: dict | None = None,
        variant_index: int = 0,
        generation_metadata: dict | None = None,
    ) -> XHSDraft:
        draft = XHSDraft(
            user_id=user_id,
            opportunity_id=opportunity_id,
            topic_type=topic_type,
            content_type=content_type,
            title=title,
            body=body,
            hashtags=hashtags,
            cover_text_main=cover_text_main,
            cover_text_sub=cover_text_sub,
            cover_style=cover_style,
            cover_prompt=cover_prompt,
            carousel_pages=carousel_pages,
            carousel_prompt=carousel_prompt,
            topic_data=topic_data,
            variant_index=variant_index,
            generation_metadata=generation_metadata,
        )
        self.session.add(draft)
        await self.session.commit()
        await self.session.refresh(draft)
        return draft

    async def bulk_create(self, drafts: list[dict], user_id: uuid.UUID) -> list[XHSDraft]:
        objs = [XHSDraft(user_id=user_id, **d) for d in drafts]
        self.session.add_all(objs)
        await self.session.commit()
        for obj in objs:
            await self.session.refresh(obj)
        return objs

    async def get_by_user(
        self, draft_id: uuid.UUID, user_id: uuid.UUID
    ) -> XHSDraft | None:
        stmt = select(XHSDraft).where(
            XHSDraft.id == draft_id, XHSDraft.user_id == user_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: uuid.UUID,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[XHSDraft]:
        stmt = (
            select(XHSDraft)
            .where(XHSDraft.user_id == user_id)
            .order_by(XHSDraft.created_at.desc())
        )
        if status:
            stmt = stmt.where(XHSDraft.status == status)
        stmt = stmt.limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_drafted_opportunity_ids(
        self, user_id: uuid.UUID, re_draft_after_days: int = 7
    ) -> list[uuid.UUID]:
        """Return opportunity_ids that already have drafts for this user.

        Excludes opportunities whose most recent draft is older than
        re_draft_after_days (allows re-drafting rising trends).
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=re_draft_after_days)
        # Opportunities drafted recently — should be excluded
        stmt = (
            select(XHSDraft.opportunity_id)
            .where(
                XHSDraft.user_id == user_id,
                XHSDraft.opportunity_id.isnot(None),
                XHSDraft.created_at >= cutoff,
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(
        self, draft_id: uuid.UUID, user_id: uuid.UUID, status: str
    ) -> bool:
        stmt = (
            update(XHSDraft)
            .where(XHSDraft.id == draft_id, XHSDraft.user_id == user_id)
            .values(status=status)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def update_fields(
        self, draft_id: uuid.UUID, user_id: uuid.UUID, **fields
    ) -> bool:
        stmt = (
            update(XHSDraft)
            .where(XHSDraft.id == draft_id, XHSDraft.user_id == user_id)
            .values(**fields)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def update_cover(
        self, draft_id: uuid.UUID, user_id: uuid.UUID, cover_data: dict
    ) -> bool:
        stmt = (
            update(XHSDraft)
            .where(XHSDraft.id == draft_id, XHSDraft.user_id == user_id)
            .values(
                cover_text_main=cover_data.get("cover_text_main"),
                cover_text_sub=cover_data.get("cover_text_sub"),
                cover_style=cover_data.get("cover_style"),
                cover_prompt=cover_data.get("cover_prompt"),
            )
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def delete(self, draft_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        stmt = delete(XHSDraft).where(
            XHSDraft.id == draft_id, XHSDraft.user_id == user_id
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0
```

- [ ] **Step 4: Run tests, verify they pass**

Run: `cd backend && python -m pytest tests/test_xhs_draft_repo.py -v`
Expected: All 7 tests pass

- [ ] **Step 5: Commit**

```bash
git add src/app/repos/xhs_draft_repo.py tests/test_xhs_draft_repo.py
git commit -m "feat(xhs): add XHSDraftRepo with CRUD operations"
```

### Task 4: Add exclude_ids to OpportunityRepo

**Files:**
- Modify: `backend/src/app/repos/opportunity_repo.py:60-100`

- [ ] **Step 1: Add exclude_ids parameter**

In `opportunity_repo.py`, update the `list_opportunities` method signature to add `exclude_ids` after `trend_direction`:

```python
    async def list_opportunities(
        self,
        user_id: uuid.UUID | None = None,
        category: str | None = None,
        status: str | None = None,
        min_score: float | None = None,
        pain_type: str | None = None,
        platform: str | None = None,
        trend_direction: str | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
        sort_by: str = "overall_score",
        sort_desc: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Opportunity]:
```

And add after the `platform` filter block (after line 90):

```python
        if exclude_ids:
            stmt = stmt.where(~Opportunity.id.in_(exclude_ids))
```

- [ ] **Step 2: Verify existing tests still pass**

Run: `cd backend && python -m pytest tests/ -v -k "opportunity" --timeout=30`
Expected: All existing opportunity tests pass

- [ ] **Step 3: Commit**

```bash
git add src/app/repos/opportunity_repo.py
git commit -m "feat(xhs): add exclude_ids param to OpportunityRepo.list_opportunities"
```

### Task 5: Wire up dependency injection

**Files:**
- Modify: `backend/src/app/api/deps.py`

- [ ] **Step 1: Add XHS deps**

At the end of `deps.py`, add:

```python
from app.repos.xhs_draft_repo import XHSDraftRepo


async def get_xhs_draft_repo(db: AsyncSession = Depends(get_db)) -> XHSDraftRepo:
    return XHSDraftRepo(db)


async def get_xhs_content_service(db: AsyncSession = Depends(get_db)):
    from app.llm import get_llm_provider
    from app.services.xhs_content import XHSContentService

    llm = get_llm_provider()
    return XHSContentService(llm, OpportunityRepo(db), XHSDraftRepo(db))
```

- [ ] **Step 2: Commit**

```bash
git add src/app/api/deps.py
git commit -m "feat(xhs): add XHS dependency injection"
```

---

## Chunk 2: Service Layer (Prompts + Content Service)

### Task 6: Create XHS prompt templates

**Files:**
- Create: `backend/src/app/services/xhs_prompts.py`

- [ ] **Step 1: Write prompt templates**

Create `backend/src/app/services/xhs_prompts.py`:

```python
"""
Centralized prompt templates for XHS (小红书) content generation.

All prompts are constants here so they can be iterated on without
touching business logic in xhs_content.py.
"""


TOPIC_SELECTION_SYSTEM = """你是一个小红书内容策划专家。你需要从一批商业机会数据中，挑选最适合在小红书上发布的话题。

评判维度和权重：
- 情绪共鸣度（30%）：能否让非技术人群感到"这也是我的痛点"
- 数据冲击力（25%）：有没有具体数字/用户原声可以做震撼开头
- 标题潜力（20%）：能否浓缩成 ≤20 字的吸睛标题
- 受众广度（15%）：纯程序员话题 vs 普通人也能共鸣
- 话题时效性（10%）：是否跟当前热点相关"""


TOPIC_SELECTION_USER = """从以下 {count} 个商业机会中，选出最适合在小红书上发布的 {pick_count} 个。

机会列表：
{opportunities_text}

对每个选中的机会，返回 JSON 数组：
```json
[
  {{
    "opportunity_index": 0,
    "reason": "选题理由（1-2句）",
    "content_type": "single_image 或 carousel",
    "angle": "建议的内容切入角度"
  }}
]
```

content_type 判断规则：
- 数据密集型（多个数据点、对比、多平台验证）→ carousel
- 故事/观点型 → single_image

只返回 JSON，不要其他内容。"""


TITLE_GENERATION_SYSTEM = """你是一个小红书标题写作专家。你会使用"二极管标题法"来创作爆款标题。

二极管标题法：
- 正面刺激：[方法] + 只需 [短期] + 便可 [逆天效果]
- 负面刺激：你不 XX + 绝对会后悔 + [紧迫感]

标题硬约束：
1. ≤20 个汉字（含标点和数字）
2. 前 18 个字符必须包含核心关键词
3. 不带 emoji
4. 必须包含至少一个数字
5. 不要在句首和句末添加引号"""


TITLE_GENERATION_USER = """为以下话题生成 3 个小红书标题候选。

话题：{topic_title}
一句话描述：{one_liner}
痛点：{pain_description}
切入角度：{angle}

返回 JSON 数组，每个元素是一个标题字符串：
```json
["标题1", "标题2", "标题3"]
```

只返回 JSON，不要其他内容。"""


BODY_GENERATION_SYSTEM = """你是一个混迹 Reddit、HackerNews、V2EX 等技术社区多年的独立开发者。你表达能力一般，但很真诚，喜欢把自己看到的有意思的东西分享给朋友。

写作规则（必须严格遵守）：
1. 第一人称"我"全篇，像是在跟朋友聊天
2. 禁止使用以下过渡词：首先、其次、最后、综上所述、总而言之、不仅...而且、此外、然而、因此、事实上、显然、基于
3. 禁止使用以下企业词汇：矩阵、输出、生态链路、赋能、闭环、抓手
4. 多用口语化语气词：emmm、啊这、绝了、真的假的、离谱、救命
5. 每段话短于3行，长段必须拆开
6. emoji 放在段首和段尾和关键转折处，同一个 emoji 不要重复使用
7. 结尾必须有一个开放式问题引导评论
8. 正文中不要使用 # 和 * 符号
9. 正文中不要出现标签（hashtag）
10. 不要出现"作为一个AI"或任何暴露身份的表达
11. 结构要散乱一些，段落过渡要自然，逻辑不要太清晰，可以适当出现思维跳跃

数据引用规则：
- 用户原声引用格式：有个老哥说："xxx" 或 一个做了X年的开发者吐槽
- 数据引用格式：我扒了一下发现... 或 翻了翻数据发现
- 竞品提及格式：目前做得最好的是... （不要用表格）
- 绝不编造数据，只使用输入中提供的数据点"""


BODY_GENERATION_USER = """用以下数据写一篇小红书笔记正文。

标题候选（请从中选出最好的一个作为最终标题）：
{titles}

机会数据：
- 话题：{topic_title}
- 痛点描述：{pain_description}
- 用户原声：{user_voices}
- 来源平台数：{cross_platform_count} 个平台
- 相关帖子数：{post_count} 条
- 竞品情况：{competitors}
- 切入角度：{angle}

要求：
- 600-700 字
- 数据冲击感开头（从以下模板选最合适的）：
  1. 数字震撼型："刷了X条帖子，发现一个被忽略的机会..."
  2. 反常识型："所有人都在卷XX，但真正赚到钱的竟然是..."
  3. 痛点共鸣型："又一个人受不了了。这次不是吐槽，而是..."
  4. 紧迫感型："这个风口窗口期不长，再不上车就晚了"

输出格式（严格遵守）：
第一行写你选定的标题，第二行空行，后面写正文。不要任何解释。"""


VISUAL_GENERATION_SYSTEM = """你是一个小红书视觉设计专家。你需要为笔记生成封面图素材和生图提示词。

封面设计原则（科技/干货类）：
- 尺寸：1080x1440 (3:4 竖屏)
- 纯色底 + 大字标题
- 高对比度确保文字可读
- 冷色调/深色背景/现代无衬线字体
- 主标题 ≤10 个字，副标题 ≤15 个字"""


VISUAL_GENERATION_USER = """为以下小红书笔记生成封面素材。

标题：{title}
正文主题：{topic_title}
内容类型：{content_type}

返回 JSON：
```json
{{
  "cover_text_main": "封面主标题（≤10字，大字）",
  "cover_text_sub": "副标题（≤15字）",
  "cover_style": "风格描述（配色、字体、排版方向）",
  "cover_prompt": "完整的 Canva AI / Midjourney 生图提示词，包含尺寸、风格、颜色、字体、排版的详细描述"
}}
```

只返回 JSON，不要其他内容。"""


CAROUSEL_GENERATION_USER = """为以下小红书笔记生成轮播图内容。

标题：{title}
痛点描述：{pain_description}
用户原声：{user_voices}
数据点：来自 {cross_platform_count} 个平台的 {post_count} 条帖子
竞品：{competitors}

生成 6-9 页轮播图内容，遵循以下结构：
- 第 1 页：Hook（封面，最强标题）
- 第 2-3 页：痛点/问题场景
- 第 4-6 页：数据/发现/解决方案
- 最后 1-2 页：总结 + CTA

返回 JSON：
```json
{{
  "pages": [
    {{"page_title": "...", "key_points": ["...", "..."], "data_highlight": "..."}},
    ...
  ],
  "carousel_prompt": "整体轮播图风格提示词（统一配色、字体、排版规则）"
}}
```

只返回 JSON，不要其他内容。"""


CAROUSEL_GENERATION_SYSTEM = """你是一个小红书轮播图内容策划专家。你需要把数据密集型的话题拆解成 6-9 页轮播图内容。

轮播图结构原则：
- 第 1 页：Hook 封面，最强标题，吸引划停
- 第 2-3 页：痛点/问题场景，引发共鸣
- 第 4-6 页：数据/发现/解决方案，干货密集
- 最后 1-2 页：总结 + CTA（引导评论/收藏）
- 每页主标题 ≤10 字，要点 2-3 条，数据亮点 1 条
- 整体风格统一"""


HASHTAG_GENERATION_SYSTEM = """你是一个小红书运营专家。为笔记生成 3-5 个话题标签。

标签策略：
- 1-2 个热门大标签（增加曝光）
- 2-3 个垂直标签（精准受众）
- 不要加 # 符号，只返回标签文字"""


HASHTAG_GENERATION_USER = """为以下小红书笔记生成话题标签。

标题：{title}
类别：{category}
核心话题：{topic_title}

返回 JSON 数组：
```json
["标签1", "标签2", "标签3", "标签4"]
```

只返回 JSON，不要其他内容。"""
```

- [ ] **Step 2: Verify import works**

Run: `cd backend && python -c "from app.services.xhs_prompts import TOPIC_SELECTION_SYSTEM; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/app/services/xhs_prompts.py
git commit -m "feat(xhs): add all prompt templates for content generation"
```

### Task 7: Create XHSContentService

**Files:**
- Create: `backend/src/app/services/xhs_content.py`
- Create: `backend/tests/test_xhs_content_service.py`

- [ ] **Step 1: Write failing tests**

Create `backend/tests/test_xhs_content_service.py`:

```python
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.xhs_content import XHSContentService


def _make_opp(**overrides):
    opp = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "title": "AI Privacy-First Budgeting",
        "one_liner": "Offline AI budgeting app",
        "category": "fintech",
        "pain_description": "Users tired of apps harvesting data",
        "user_voices": [{"quote": "I got tired of budgeting apps harvesting my data", "source": "reddit"}],
        "cross_platform_count": 3,
        "source_posts": [{"url": "https://reddit.com/r/test/1"}],
        "overall_score": 8.5,
        "pain_score": 9.0,
        "competitors": [{"name": "YNAB"}],
        "source_platforms": {"reddit": 5, "hn": 3},
        "trend_direction": "rising",
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(opp, k, v)
    return opp


@pytest.fixture
def service():
    llm = AsyncMock()
    opp_repo = AsyncMock()
    draft_repo = AsyncMock()
    return XHSContentService(llm, opp_repo, draft_repo)


@pytest.mark.anyio
async def test_select_topics(service):
    """Topic selection returns parsed JSON from LLM."""
    opps = [_make_opp() for _ in range(5)]
    service._llm.analyze.return_value = json.dumps([
        {"opportunity_index": 0, "reason": "High resonance", "content_type": "single_image", "angle": "Pain story"}
    ])
    result = await service._select_topics(opps, pick_count=1)
    assert len(result) == 1
    assert result[0]["opportunity"] == opps[0]


@pytest.mark.anyio
async def test_generate_titles(service):
    """Title generation returns 3 candidates."""
    service._llm.analyze.return_value = json.dumps(["Title A", "Title B", "Title C"])
    opp = _make_opp()
    titles = await service._generate_titles(opp, "Pain story angle")
    assert len(titles) == 3


@pytest.mark.anyio
async def test_generate_body(service):
    """Body generation returns (title, body) tuple."""
    service._llm.analyze.return_value = "Selected Title\n\nThis is a test body content with emojis 🎯"
    opp = _make_opp()
    title, body = await service._generate_body(["Title A", "Title B"], opp, "Pain story angle")
    assert title == "Selected Title"
    assert "test body" in body.lower()


@pytest.mark.anyio
async def test_generate_visual(service):
    """Visual generation returns cover data dict."""
    service._llm.analyze.return_value = json.dumps({
        "cover_text_main": "Main text",
        "cover_text_sub": "Sub text",
        "cover_style": "Dark blue",
        "cover_prompt": "A prompt for Canva"
    })
    result = await service._generate_visual("Test Title", "Topic", "single_image")
    assert result["cover_text_main"] == "Main text"


@pytest.mark.anyio
async def test_generate_hashtags(service):
    """Hashtag generation returns list of strings."""
    service._llm.analyze.return_value = json.dumps(["独立开发", "AI创业"])
    tags = await service._generate_hashtags("Test Title", "fintech", "AI Budget App")
    assert tags == ["独立开发", "AI创业"]


@pytest.mark.anyio
async def test_generate_daily_full_flow(service):
    """Full daily generation flow: select → titles → body → visual → hashtags → save."""
    user_id = uuid.uuid4()
    opps = [_make_opp() for _ in range(3)]

    # Mock repo calls
    service._draft_repo.list_drafted_opportunity_ids.return_value = []
    service._opp_repo.list_opportunities.return_value = opps
    service._draft_repo.bulk_create.return_value = [MagicMock(), MagicMock()]

    # Mock LLM responses in sequence
    service._llm.analyze.side_effect = [
        # 1. Topic selection
        json.dumps([
            {"opportunity_index": 0, "reason": "Great", "content_type": "single_image", "angle": "Angle 1"},
            {"opportunity_index": 1, "reason": "Good", "content_type": "carousel", "angle": "Angle 2"},
        ]),
        # 2. Titles for topic 1
        json.dumps(["Title 1A", "Title 1B", "Title 1C"]),
        # 3. Body for topic 1 (first line = selected title, rest = body)
        "Title 1A\n\nBody content for topic 1",
        # 4. Visual for topic 1
        json.dumps({"cover_text_main": "M1", "cover_text_sub": "S1", "cover_style": "Dark", "cover_prompt": "P1"}),
        # 5. Hashtags for topic 1
        json.dumps(["tag1", "tag2"]),
        # 6. Titles for topic 2
        json.dumps(["Title 2A", "Title 2B", "Title 2C"]),
        # 7. Body for topic 2 (first line = selected title, rest = body)
        "Title 2A\n\nBody content for topic 2",
        # 8. Visual for topic 2
        json.dumps({"cover_text_main": "M2", "cover_text_sub": "S2", "cover_style": "Light", "cover_prompt": "P2"}),
        # 9. Carousel for topic 2
        json.dumps({"pages": [{"page_title": "P1", "key_points": ["k"], "data_highlight": "d"}], "carousel_prompt": "CP"}),
        # 10. Hashtags for topic 2
        json.dumps(["tag3", "tag4"]),
    ]

    drafts = await service.generate_daily(user_id)
    service._draft_repo.bulk_create.assert_awaited_once()
    # Verify bulk_create was called with 2 draft dicts
    call_args = service._draft_repo.bulk_create.call_args
    assert call_args[0][1] == user_id  # user_id arg
    assert len(call_args[0][0]) == 2   # 2 draft dicts
```

- [ ] **Step 2: Run tests, verify they fail**

Run: `cd backend && python -m pytest tests/test_xhs_content_service.py -v`
Expected: ImportError — `app.services.xhs_content` does not exist

- [ ] **Step 3: Write XHSContentService**

Create `backend/src/app/services/xhs_content.py`:

```python
import json
import logging
import time
import uuid

from langfuse.decorators import observe

from app.config import settings
from app.llm.base import LLMProvider
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.xhs_draft_repo import XHSDraftRepo
from app.services.xhs_prompts import (
    TOPIC_SELECTION_SYSTEM,
    TOPIC_SELECTION_USER,
    TITLE_GENERATION_SYSTEM,
    TITLE_GENERATION_USER,
    BODY_GENERATION_SYSTEM,
    BODY_GENERATION_USER,
    VISUAL_GENERATION_SYSTEM,
    VISUAL_GENERATION_USER,
    CAROUSEL_GENERATION_SYSTEM,
    CAROUSEL_GENERATION_USER,
    HASHTAG_GENERATION_SYSTEM,
    HASHTAG_GENERATION_USER,
)

logger = logging.getLogger(__name__)


class XHSContentService:
    def __init__(
        self,
        llm: LLMProvider,
        opp_repo: OpportunityRepo,
        draft_repo: XHSDraftRepo,
    ):
        self._llm = llm
        self._opp_repo = opp_repo
        self._draft_repo = draft_repo

    @observe(name="xhs_generate_daily")
    async def generate_daily(self, user_id: uuid.UUID) -> list:
        """Auto-generate daily XHS drafts from top opportunities."""
        drafted_ids = await self._draft_repo.list_drafted_opportunity_ids(user_id)
        opportunities = await self._opp_repo.list_opportunities(
            user_id=user_id,
            sort_by="overall_score",
            limit=settings.xhs_content_candidate_count,
            exclude_ids=drafted_ids if drafted_ids else None,
        )
        if not opportunities:
            logger.info("No opportunities available for XHS content generation")
            return []

        selected = await self._select_topics(
            opportunities, pick_count=settings.xhs_content_daily_count
        )
        if not selected:
            logger.warning("Topic selection returned empty results")
            return []

        draft_dicts = []
        for topic in selected:
            try:
                draft_dict = await self._generate_single_draft(topic)
                draft_dicts.append(draft_dict)
            except Exception:
                logger.exception(
                    "Failed to generate draft for: %s", topic.get("opportunity_title", "unknown")
                )

        if not draft_dicts:
            return []

        return await self._draft_repo.bulk_create(draft_dicts, user_id)

    @observe(name="xhs_generate_for_opportunity")
    async def generate_for_opportunity(
        self, user_id: uuid.UUID, opportunity_id: uuid.UUID
    ) -> list:
        """Generate XHS content for a specific opportunity."""
        opp = await self._opp_repo.get_by_id_for_user(opportunity_id, user_id)
        if not opp:
            raise ValueError("Opportunity not found")

        topic = {
            "opportunity": opp,
            "opportunity_index": 0,
            "reason": "User-selected",
            "content_type": "single_image",
            "angle": "用户指定",
        }
        draft_dict = await self._generate_single_draft(topic)
        return await self._draft_repo.bulk_create([draft_dict], user_id)

    @observe(name="xhs_regenerate")
    async def regenerate(self, user_id: uuid.UUID, draft_id: uuid.UUID) -> list:
        """Regenerate a draft with a new angle."""
        draft = await self._draft_repo.get_by_user(draft_id, user_id)
        if not draft:
            raise ValueError("Draft not found")
        if not draft.opportunity_id:
            raise ValueError("Source opportunity no longer exists")

        opp = await self._opp_repo.get_by_id(draft.opportunity_id)
        if not opp:
            raise ValueError("Source opportunity no longer exists")

        topic = {
            "opportunity": opp,
            "opportunity_index": 0,
            "reason": "Regeneration",
            "content_type": draft.content_type,
            "angle": "换一个全新的角度",
        }
        draft_dict = await self._generate_single_draft(topic)
        draft_dict["variant_index"] = draft.variant_index + 1
        return await self._draft_repo.bulk_create([draft_dict], user_id)

    @observe(name="xhs_regenerate_cover")
    async def regenerate_cover(self, user_id: uuid.UUID, draft_id: uuid.UUID) -> bool:
        """Regenerate only the cover/visual assets."""
        draft = await self._draft_repo.get_by_user(draft_id, user_id)
        if not draft:
            raise ValueError("Draft not found")

        visual = await self._generate_visual(
            draft.title, draft.topic_data.get("topic_title", draft.title) if draft.topic_data else draft.title,
            draft.content_type,
        )

        cover_data = {
            "cover_text_main": visual.get("cover_text_main"),
            "cover_text_sub": visual.get("cover_text_sub"),
            "cover_style": visual.get("cover_style"),
            "cover_prompt": visual.get("cover_prompt"),
        }
        return await self._draft_repo.update_cover(draft_id, user_id, cover_data)

    # ── Internal methods ─────────────────────────────────────────

    async def _generate_single_draft(self, topic: dict) -> dict:
        """Generate a complete draft dict for one topic."""
        start = time.time()
        opp = topic["opportunity"]
        angle = topic.get("angle", "")
        content_type = topic.get("content_type", "single_image")

        # Step 1: Generate title candidates
        titles = await self._generate_titles(opp, angle)

        # Step 2: Generate body (LLM picks best title from candidates)
        title, body = await self._generate_body(titles, opp, angle)

        # Step 3: Generate visual assets
        visual = await self._generate_visual(title, opp.title, content_type)

        # Step 4: Generate carousel if needed
        carousel_pages = None
        carousel_prompt = None
        if content_type == "carousel":
            carousel = await self._generate_carousel(title, opp)
            carousel_pages = carousel.get("pages")
            carousel_prompt = carousel.get("carousel_prompt")

        # Step 5: Generate hashtags
        hashtags = await self._generate_hashtags(
            title, getattr(opp, "category", ""), opp.title
        )

        # Step 6: Build topic data snapshot
        topic_data = {
            "topic_title": opp.title,
            "pain_description": getattr(opp, "pain_description", ""),
            "user_voices": getattr(opp, "user_voices", []),
            "source_platforms": list((getattr(opp, "source_platforms", {}) or {}).keys()),
            "cross_platform_count": getattr(opp, "cross_platform_count", 0),
            "post_count": sum((getattr(opp, "source_platforms", {}) or {}).values()),
            "overall_score": getattr(opp, "overall_score", 0),
            "pain_score": getattr(opp, "pain_score", 0),
            "category": getattr(opp, "category", ""),
            "competitors": getattr(opp, "competitors", []),
        }

        elapsed = time.time() - start
        return {
            "opportunity_id": opp.id,
            "topic_type": "opportunity",
            "content_type": content_type,
            "title": title,
            "body": body,
            "hashtags": hashtags,
            "cover_text_main": visual.get("cover_text_main"),
            "cover_text_sub": visual.get("cover_text_sub"),
            "cover_style": visual.get("cover_style"),
            "cover_prompt": visual.get("cover_prompt"),
            "carousel_pages": carousel_pages,
            "carousel_prompt": carousel_prompt,
            "topic_data": topic_data,
            "variant_index": 0,
            "generation_metadata": {
                "elapsed_seconds": round(elapsed, 1),
                "angle": angle,
                "selection_reason": topic.get("reason", ""),
            },
        }

    @observe(name="xhs_select_topics")
    async def _select_topics(
        self, opportunities: list, pick_count: int = 2
    ) -> list[dict]:
        """Use LLM to select the best topics for XHS from candidates."""
        opp_texts = []
        for i, opp in enumerate(opportunities):
            voices = getattr(opp, "user_voices", []) or []
            voice_str = "; ".join(
                v.get("quote", "") if isinstance(v, dict) else str(v)
                for v in voices[:3]
            )
            opp_texts.append(
                f"[{i}] {opp.title}\n"
                f"    一句话: {getattr(opp, 'one_liner', '')}\n"
                f"    痛点: {getattr(opp, 'pain_description', '')}\n"
                f"    用户原声: {voice_str}\n"
                f"    跨平台数: {getattr(opp, 'cross_platform_count', 0)}\n"
                f"    评分: {getattr(opp, 'overall_score', 0)}"
            )

        prompt = TOPIC_SELECTION_USER.format(
            count=len(opportunities),
            pick_count=pick_count,
            opportunities_text="\n\n".join(opp_texts),
        )
        raw = await self._llm.analyze(
            prompt, model="fast", system_prompt=TOPIC_SELECTION_SYSTEM
        )
        parsed = _parse_json(raw)
        if not isinstance(parsed, list):
            logger.error("Topic selection returned non-list: %s", raw[:200])
            return []

        results = []
        for item in parsed:
            idx = item.get("opportunity_index", 0)
            if 0 <= idx < len(opportunities):
                item["opportunity"] = opportunities[idx]
                results.append(item)
        return results

    @observe(name="xhs_generate_titles")
    async def _generate_titles(self, opp, angle: str) -> list[str]:
        prompt = TITLE_GENERATION_USER.format(
            topic_title=opp.title,
            one_liner=getattr(opp, "one_liner", ""),
            pain_description=getattr(opp, "pain_description", ""),
            angle=angle,
        )
        raw = await self._llm.analyze(
            prompt, model="fast", system_prompt=TITLE_GENERATION_SYSTEM,
            temperature=0.9,
        )
        parsed = _parse_json(raw)
        if isinstance(parsed, list) and all(isinstance(t, str) for t in parsed):
            return parsed
        logger.warning("Title generation returned unexpected format: %s", raw[:200])
        return [opp.title]

    @observe(name="xhs_generate_body")
    async def _generate_body(self, titles: list[str], opp, angle: str) -> tuple[str, str]:
        """Generate body text. LLM picks best title from candidates.
        Returns (selected_title, body_text)."""
        voices = getattr(opp, "user_voices", []) or []
        voice_str = "\n".join(
            f"  - \"{v.get('quote', '')}\" (来自 {v.get('source', '未知')})"
            if isinstance(v, dict) else f"  - \"{v}\""
            for v in voices[:5]
        )
        platforms = getattr(opp, "source_platforms", {}) or {}
        post_count = sum(platforms.values()) if platforms else 0

        competitors = getattr(opp, "competitors", []) or []
        comp_str = ", ".join(
            c.get("name", "") if isinstance(c, dict) else str(c)
            for c in competitors[:5]
        ) or "暂无明显竞品"

        titles_str = "\n".join(f"  {i+1}. {t}" for i, t in enumerate(titles))
        prompt = BODY_GENERATION_USER.format(
            titles=titles_str,
            topic_title=opp.title,
            pain_description=getattr(opp, "pain_description", ""),
            user_voices=voice_str,
            cross_platform_count=getattr(opp, "cross_platform_count", 0),
            post_count=post_count,
            competitors=comp_str,
            angle=angle,
        )
        raw = await self._llm.analyze(
            prompt, model="standard", system_prompt=BODY_GENERATION_SYSTEM,
            temperature=0.7,
        )
        # Parse: first line = selected title, rest = body
        lines = raw.strip().split("\n", 1)
        selected_title = lines[0].strip() if lines else titles[0]
        body = lines[1].strip() if len(lines) > 1 else raw
        return selected_title, body

    @observe(name="xhs_generate_visual")
    async def _generate_visual(
        self, title: str, topic_title: str, content_type: str
    ) -> dict:
        prompt = VISUAL_GENERATION_USER.format(
            title=title, topic_title=topic_title, content_type=content_type
        )
        raw = await self._llm.analyze(
            prompt, model="fast", system_prompt=VISUAL_GENERATION_SYSTEM,
            temperature=0.7,
        )
        parsed = _parse_json(raw)
        if isinstance(parsed, dict):
            return parsed
        logger.warning("Visual generation returned unexpected format: %s", raw[:200])
        return {
            "cover_text_main": title[:10],
            "cover_text_sub": "",
            "cover_style": "深蓝底 + 白色无衬线大字",
            "cover_prompt": f"1080x1440, dark blue background, white sans-serif title: {title}",
        }

    @observe(name="xhs_generate_carousel")
    async def _generate_carousel(self, title: str, opp) -> dict:
        voices = getattr(opp, "user_voices", []) or []
        voice_str = "; ".join(
            v.get("quote", "") if isinstance(v, dict) else str(v)
            for v in voices[:5]
        )
        platforms = getattr(opp, "source_platforms", {}) or {}
        competitors = getattr(opp, "competitors", []) or []
        comp_str = ", ".join(
            c.get("name", "") if isinstance(c, dict) else str(c)
            for c in competitors[:5]
        ) or "暂无"

        prompt = CAROUSEL_GENERATION_USER.format(
            title=title,
            pain_description=getattr(opp, "pain_description", ""),
            user_voices=voice_str,
            cross_platform_count=getattr(opp, "cross_platform_count", 0),
            post_count=sum(platforms.values()) if platforms else 0,
            competitors=comp_str,
        )
        raw = await self._llm.analyze(
            prompt, model="fast", system_prompt=CAROUSEL_GENERATION_SYSTEM,
            temperature=0.7,
        )
        parsed = _parse_json(raw)
        if isinstance(parsed, dict):
            return parsed
        return {"pages": [], "carousel_prompt": ""}

    @observe(name="xhs_generate_hashtags")
    async def _generate_hashtags(
        self, title: str, category: str, topic_title: str
    ) -> list[str]:
        prompt = HASHTAG_GENERATION_USER.format(
            title=title, category=category, topic_title=topic_title
        )
        raw = await self._llm.analyze(
            prompt, model="fast", system_prompt=HASHTAG_GENERATION_SYSTEM,
        )
        parsed = _parse_json(raw)
        if isinstance(parsed, list):
            return [str(t) for t in parsed]
        return []


# ── Scheduler entry point ────────────────────────────────────────

async def run_xhs_daily_generation():
    """Top-level entry for scheduler. Creates session, runs for all eligible users."""
    from app.models.database import async_session
    from app.llm import get_llm_provider
    from app.repos.user_repo import UserRepo
    from app.repos.notification_repo import NotificationRepo

    logger.info("Starting daily XHS content generation")
    async with async_session() as session:
        llm = get_llm_provider()
        service = XHSContentService(llm, OpportunityRepo(session), XHSDraftRepo(session))
        user_repo = UserRepo(session)
        notification_repo = NotificationRepo(session)

        users = await user_repo.list_active()
        for user in users:
            try:
                drafts = await service.generate_daily(user.id)
                if drafts:
                    await notification_repo.create(
                        user_id=user.id,
                        type="xhs_drafts_ready",
                        title="小红书草稿已生成",
                        message=None,
                        data={
                            "count": len(drafts),
                            "draft_ids": [str(d.id) for d in drafts],
                        },
                    )
                await session.commit()
                logger.info("XHS drafts generated for user %s: %d", user.id, len(drafts))
            except Exception:
                logger.exception("XHS generation failed for user %s", user.id)
                await session.rollback()

    logger.info("Daily XHS content generation complete")


# ── Helpers ──────────────────────────────────────────────────────

def _parse_json(text: str):
    """Extract and parse JSON from LLM output (handles ```json blocks)."""
    text = text.strip()
    if "```json" in text:
        text = text.split("```json", 1)[1]
        text = text.split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1]
        text = text.split("```", 1)[0]
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Failed to parse JSON from LLM output: %s", text[:200])
        return None
```

- [ ] **Step 4: Run tests, verify they pass**

Run: `cd backend && python -m pytest tests/test_xhs_content_service.py -v`
Expected: All 6 tests pass

- [ ] **Step 5: Commit**

```bash
git add src/app/services/xhs_content.py tests/test_xhs_content_service.py
git commit -m "feat(xhs): add XHSContentService with full generation pipeline"
```

---

## Chunk 3: API Layer + Scheduler

### Task 8: Create API routes

**Files:**
- Create: `backend/src/app/api/v1/xhs.py`
- Create: `backend/tests/api/test_xhs.py`

- [ ] **Step 1: Write failing tests**

Create `backend/tests/api/test_xhs.py`:

```python
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id
from app.api.deps import get_xhs_draft_repo, get_xhs_content_service

TEST_USER_ID = uuid.uuid4()


def _make_draft(**overrides):
    draft = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "user_id": TEST_USER_ID,
        "opportunity_id": uuid.uuid4(),
        "topic_type": "opportunity",
        "status": "draft",
        "content_type": "single_image",
        "title": "Test XHS Title",
        "body": "Test body",
        "hashtags": ["tag1", "tag2"],
        "cover_text_main": "Main",
        "cover_text_sub": "Sub",
        "cover_style": "Dark blue",
        "cover_prompt": "A prompt",
        "carousel_pages": None,
        "carousel_prompt": None,
        "topic_data": {"pain_description": "test"},
        "variant_index": 0,
        "generation_metadata": {"elapsed_seconds": 5.2},
        "published_at": None,
        "xhs_note_id": None,
        "engagement": None,
        "created_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 12, 10, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(draft, k, v)
    return draft


@pytest.fixture
def mock_xhs_draft_repo():
    return AsyncMock()


@pytest.fixture
def mock_xhs_content_service():
    return AsyncMock()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(mock_xhs_draft_repo, mock_xhs_content_service):
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_xhs_draft_repo] = lambda: mock_xhs_draft_repo
    app.dependency_overrides[get_xhs_content_service] = lambda: mock_xhs_content_service

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_drafts(client, mock_xhs_draft_repo):
    mock_xhs_draft_repo.list_by_user.return_value = [_make_draft(), _make_draft()]
    response = await client.get("/api/v1/xhs/drafts")
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 2


@pytest.mark.anyio
async def test_get_draft(client, mock_xhs_draft_repo):
    draft = _make_draft()
    mock_xhs_draft_repo.get_by_user.return_value = draft
    response = await client.get(f"/api/v1/xhs/drafts/{draft.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test XHS Title"
    assert data["cover_prompt"] == "A prompt"


@pytest.mark.anyio
async def test_get_draft_not_found(client, mock_xhs_draft_repo):
    mock_xhs_draft_repo.get_by_user.return_value = None
    response = await client.get(f"/api/v1/xhs/drafts/{uuid.uuid4()}")
    assert response.status_code == 404


@pytest.mark.anyio
async def test_delete_draft(client, mock_xhs_draft_repo):
    mock_xhs_draft_repo.delete.return_value = True
    response = await client.delete(f"/api/v1/xhs/drafts/{uuid.uuid4()}")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_approve_draft(client, mock_xhs_draft_repo):
    mock_xhs_draft_repo.update_status.return_value = True
    response = await client.post(f"/api/v1/xhs/drafts/{uuid.uuid4()}/approve")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_publish_draft(client, mock_xhs_draft_repo):
    mock_xhs_draft_repo.update_fields.return_value = True
    response = await client.post(
        f"/api/v1/xhs/drafts/{uuid.uuid4()}/publish",
        json={"xhs_note_id": "abc123"},
    )
    assert response.status_code == 200


@pytest.mark.anyio
async def test_generate(client, mock_xhs_content_service):
    mock_xhs_content_service.generate_daily.return_value = [_make_draft()]
    response = await client.post("/api/v1/xhs/generate")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1


@pytest.mark.anyio
async def test_regenerate(client, mock_xhs_content_service):
    mock_xhs_content_service.regenerate.return_value = [_make_draft()]
    response = await client.post(f"/api/v1/xhs/drafts/{uuid.uuid4()}/regenerate")
    assert response.status_code == 200


@pytest.mark.anyio
async def test_regenerate_cover(client, mock_xhs_content_service):
    mock_xhs_content_service.regenerate_cover.return_value = True
    response = await client.post(f"/api/v1/xhs/drafts/{uuid.uuid4()}/regenerate-cover")
    assert response.status_code == 200
```

- [ ] **Step 2: Run tests, verify they fail**

Run: `cd backend && python -m pytest tests/api/test_xhs.py -v`
Expected: ImportError — `app.api.v1.xhs` does not exist

- [ ] **Step 3: Write API routes**

Create `backend/src/app/api/v1/xhs.py`:

```python
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app.api.deps import get_xhs_draft_repo, get_xhs_content_service
from app.auth import get_current_user_id
from app.repos.xhs_draft_repo import XHSDraftRepo
from app.services.xhs_content import XHSContentService

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

router = APIRouter(prefix="/xhs", tags=["xhs"])


def _serialize_draft(d) -> dict:
    return {
        "id": str(d.id),
        "opportunity_id": str(d.opportunity_id) if d.opportunity_id else None,
        "topic_type": d.topic_type,
        "status": d.status,
        "content_type": d.content_type,
        "title": d.title,
        "body": d.body,
        "hashtags": d.hashtags,
        "cover_text_main": d.cover_text_main,
        "cover_text_sub": d.cover_text_sub,
        "cover_style": d.cover_style,
        "cover_prompt": d.cover_prompt,
        "carousel_pages": d.carousel_pages,
        "carousel_prompt": d.carousel_prompt,
        "topic_data": d.topic_data,
        "variant_index": d.variant_index,
        "generation_metadata": d.generation_metadata,
        "published_at": d.published_at.isoformat() if d.published_at else None,
        "xhs_note_id": d.xhs_note_id,
        "engagement": d.engagement,
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }


@router.get("/drafts")
async def list_drafts(
    status: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    drafts = await repo.list_by_user(user_id, status=status, limit=limit, offset=offset)
    return {"items": [_serialize_draft(d) for d in drafts]}


@router.get("/drafts/{draft_id}")
async def get_draft(
    draft_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    draft = await repo.get_by_user(draft_id, user_id)
    if not draft:
        raise HTTPException(404, "Draft not found")
    return _serialize_draft(draft)


@router.patch("/drafts/{draft_id}")
async def update_draft(
    draft_id: uuid.UUID,
    body: dict,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    allowed = {"title", "body", "hashtags", "cover_text_main", "cover_text_sub", "cover_style", "cover_prompt"}
    fields = {k: v for k, v in body.items() if k in allowed}
    if not fields:
        raise HTTPException(400, "No valid fields to update")
    ok = await repo.update_fields(draft_id, user_id, **fields)
    if not ok:
        raise HTTPException(404, "Draft not found")
    return {"status": "ok"}


@router.delete("/drafts/{draft_id}")
async def delete_draft(
    draft_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    ok = await repo.delete(draft_id, user_id)
    if not ok:
        raise HTTPException(404, "Draft not found")
    return {"status": "ok"}


@router.post("/drafts/{draft_id}/approve")
async def approve_draft(
    draft_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    ok = await repo.update_status(draft_id, user_id, "approved")
    if not ok:
        raise HTTPException(404, "Draft not found")
    return {"status": "ok"}


class PublishRequest(BaseModel):
    xhs_note_id: str | None = None


@router.post("/drafts/{draft_id}/publish")
async def publish_draft(
    draft_id: uuid.UUID,
    body: PublishRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    ok = await repo.update_fields(
        draft_id, user_id,
        status="published",
        published_at=datetime.now(timezone.utc),
        xhs_note_id=body.xhs_note_id,
    )
    if not ok:
        raise HTTPException(404, "Draft not found")
    return {"status": "ok"}


class EngagementRequest(BaseModel):
    likes: int = 0
    saves: int = 0
    comments: int = 0
    shares: int = 0


@router.patch("/drafts/{draft_id}/engagement")
async def update_engagement(
    draft_id: uuid.UUID,
    body: EngagementRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: XHSDraftRepo = Depends(get_xhs_draft_repo),
):
    ok = await repo.update_fields(
        draft_id, user_id,
        engagement=body.model_dump(),
    )
    if not ok:
        raise HTTPException(404, "Draft not found")
    return {"status": "ok"}


class GenerateRequest(BaseModel):
    opportunity_id: str | None = None


@router.post("/generate")
@limiter.limit("5/hour")
async def generate(
    request: Request,
    body: GenerateRequest = GenerateRequest(),
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: XHSContentService = Depends(get_xhs_content_service),
):
    if body.opportunity_id:
        drafts = await service.generate_for_opportunity(
            user_id, uuid.UUID(body.opportunity_id)
        )
    else:
        drafts = await service.generate_daily(user_id)
    return {"count": len(drafts), "draft_ids": [str(d.id) for d in drafts]}


@router.post("/drafts/{draft_id}/regenerate")
@limiter.limit("5/hour")
async def regenerate(
    request: Request,
    draft_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: XHSContentService = Depends(get_xhs_content_service),
):
    drafts = await service.regenerate(user_id, draft_id)
    return {"count": len(drafts), "draft_ids": [str(d.id) for d in drafts]}


@router.post("/drafts/{draft_id}/regenerate-cover")
async def regenerate_cover(
    draft_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    service: XHSContentService = Depends(get_xhs_content_service),
):
    ok = await service.regenerate_cover(user_id, draft_id)
    return {"status": "ok" if ok else "failed"}
```

- [ ] **Step 4: Register router in main.py**

In `backend/src/app/main.py`, add `xhs` to the import tuple (after `admin_invite_codes`):

```python
from app.api.v1 import (
    reports, opportunities, sources, preferences, analyze, stats, trends,
    auth, me, schedule, facts, onboarding, notifications, admin_sources,
    interactions, admin_pipeline, admin_users, admin_data, admin_invite_codes, xhs,
)
```

And add after the last `include_router` line (`admin_invite_codes.router`):

```python
app.include_router(xhs.router, prefix="/api/v1")
```

- [ ] **Step 5: Run tests, verify they pass**

Run: `cd backend && python -m pytest tests/api/test_xhs.py -v`
Expected: All 10 tests pass

- [ ] **Step 6: Commit**

```bash
git add src/app/api/v1/xhs.py tests/api/test_xhs.py src/app/main.py
git commit -m "feat(xhs): add API routes for draft management"
```

### Task 9: Add scheduler job

**Files:**
- Modify: `backend/src/app/services/scheduler.py`

- [ ] **Step 1: Add job ID constant**

At the top of `scheduler.py` (after line 16), add:

```python
JOB_ID_XHS_CONTENT = "xhs_daily_content"
```

- [ ] **Step 2: Add job setup function**

After the `_add_tracked_refresh_job` function, add:

```python
def _add_xhs_content_job():
    """Add the daily XHS content generation cron job."""
    trigger = CronTrigger(
        hour=settings.xhs_content_schedule_hour,
        minute=0,
        timezone=settings.xhs_content_schedule_timezone,
    )
    scheduler.add_job(
        _run_xhs_content,
        trigger=trigger,
        id=JOB_ID_XHS_CONTENT,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    logger.info(
        "XHS content job scheduled at %02d:00 %s",
        settings.xhs_content_schedule_hour,
        settings.xhs_content_schedule_timezone,
    )


async def _run_xhs_content():
    """Worker for XHS content generation job."""
    from app.services.xhs_content import run_xhs_daily_generation

    logger.info("Starting XHS content generation job")
    try:
        await run_xhs_daily_generation()
    except Exception:
        logger.exception("XHS content generation job failed")
```

- [ ] **Step 3: Register in init_scheduler**

In `init_scheduler()`, add after `_add_tracked_refresh_job()`:

```python
    _add_xhs_content_job()
```

- [ ] **Step 4: Verify server starts without errors**

Run: `cd backend && timeout 5 python -c "from app.services.scheduler import init_scheduler; print('OK')" || true`
Expected: `OK` (or import succeeds)

- [ ] **Step 5: Commit**

```bash
git add src/app/services/scheduler.py
git commit -m "feat(xhs): add daily content generation scheduler job"
```

---

## Chunk 4: Frontend

### Task 10: Add XHS API types and endpoints

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

- [ ] **Step 1: Add TypeScript types**

In `frontend/src/api/types.ts`, add at the end:

```typescript
// --- XHS Drafts ---

export interface XHSDraft {
  id: string;
  opportunity_id: string | null;
  topic_type: string;
  status: "draft" | "approved" | "published" | "archived";
  content_type: "single_image" | "carousel";
  title: string;
  body: string;
  hashtags: string[];
  cover_text_main: string | null;
  cover_text_sub: string | null;
  cover_style: string | null;
  cover_prompt: string | null;
  carousel_pages: Array<{
    page_title: string;
    key_points: string[];
    data_highlight: string;
  }> | null;
  carousel_prompt: string | null;
  topic_data: Record<string, any> | null;
  variant_index: number;
  generation_metadata: Record<string, any> | null;
  published_at: string | null;
  xhs_note_id: string | null;
  engagement: { likes: number; saves: number; comments: number; shares: number } | null;
  created_at: string;
  updated_at: string;
}

export interface XHSDraftListResponse {
  items: XHSDraft[];
}

export interface XHSGenerateResponse {
  count: number;
  draft_ids: string[];
}
```

- [ ] **Step 2: Add API endpoint wrappers**

In `frontend/src/api/endpoints.ts`, add at the end:

```typescript
// --- XHS Content ---

export const xhsApi = {
  listDrafts: (params?: { status?: string; limit?: number; offset?: number }) =>
    api.get<XHSDraftListResponse>("/xhs/drafts", { params }).then(r => r.data),
  getDraft: (id: string) =>
    api.get<XHSDraft>(`/xhs/drafts/${id}`).then(r => r.data),
  updateDraft: (id: string, data: Partial<Pick<XHSDraft, "title" | "body" | "hashtags" | "cover_text_main" | "cover_text_sub" | "cover_style" | "cover_prompt">>) =>
    api.patch(`/xhs/drafts/${id}`, data).then(r => r.data),
  deleteDraft: (id: string) =>
    api.delete(`/xhs/drafts/${id}`).then(r => r.data),
  approveDraft: (id: string) =>
    api.post(`/xhs/drafts/${id}/approve`).then(r => r.data),
  publishDraft: (id: string, data?: { xhs_note_id?: string }) =>
    api.post(`/xhs/drafts/${id}/publish`, data || {}).then(r => r.data),
  updateEngagement: (id: string, data: { likes: number; saves: number; comments: number; shares: number }) =>
    api.patch(`/xhs/drafts/${id}/engagement`, data).then(r => r.data),
  generate: (opportunityId?: string) =>
    api.post<XHSGenerateResponse>("/xhs/generate", { opportunity_id: opportunityId }).then(r => r.data),
  regenerate: (id: string) =>
    api.post<XHSGenerateResponse>(`/xhs/drafts/${id}/regenerate`).then(r => r.data),
  regenerateCover: (id: string) =>
    api.post(`/xhs/drafts/${id}/regenerate-cover`).then(r => r.data),
};
```

Add the necessary type imports at the top of `endpoints.ts`.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/api/endpoints.ts
git commit -m "feat(xhs): add frontend API types and endpoints"
```

### Task 11: Create XHS Draft List page

**Files:**
- Create: `frontend/src/pages/XHSDrafts.tsx`
- Create: `frontend/src/components/xhs/DraftCard.tsx`

- [ ] **Step 1: Create DraftCard component**

Create `frontend/src/components/xhs/DraftCard.tsx` — a card showing title, body preview (first 100 chars), status badge, content_type badge, created_at date, and action buttons (View / Regenerate / Delete).

Use existing shadcn/ui components: `Card`, `Badge`, `Button`. Follow the project's existing component patterns (check `components/briefing/` for reference).

- [ ] **Step 2: Create XHSDrafts list page**

Create `frontend/src/pages/XHSDrafts.tsx` — the main page with:
- Header with "小红书内容" title and [生成新内容] button
- Status filter tabs (All / Draft / Approved / Published)
- List of DraftCard components
- Empty state when no drafts
- Loading/error states using existing patterns

Use `xhsApi.listDrafts()` for data, `xhsApi.generate()` for the generate button, `xhsApi.deleteDraft()` for delete.

- [ ] **Step 3: Add route in `frontend/src/App.tsx`**

Add lazy import at the top (after other lazy imports):
```typescript
const XHSDrafts = lazy(() => import("./pages/XHSDrafts"));
```

Add route before the redirect routes (before `{/* Redirects for old URLs */}`):
```tsx
<Route
  path="/xhs"
  element={
    <RequireAuth>
      <AppLayout>
        <XHSDrafts />
      </AppLayout>
    </RequireAuth>
  }
/>
```

- [ ] **Step 4: Add sidebar navigation entry in `frontend/src/components/app-sidebar.tsx`**

Import an icon (e.g., `BookOpen` from lucide-react) and add to the nav items array (after the Explore entry):
```typescript
{ path: "/xhs", labelKey: "nav.xhsDrafts", icon: BookOpen },
```

Add i18n keys in `frontend/src/i18n/en.ts` and `zh.ts`:
- en: `"nav.xhsDrafts": "XHS Content"`
- zh: `"nav.xhsDrafts": "小红书内容"`

- [ ] **Step 5: Verify page loads**

Run: `cd frontend && npm run dev`
Navigate to `/xhs` and verify the page renders (empty state is fine).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/XHSDrafts.tsx frontend/src/components/xhs/DraftCard.tsx
git commit -m "feat(xhs): add draft list page with DraftCard component"
```

### Task 12: Create XHS Draft Detail page

**Files:**
- Create: `frontend/src/pages/XHSDraftDetail.tsx`

- [ ] **Step 1: Create detail page**

Create `frontend/src/pages/XHSDraftDetail.tsx` with these sections:

**Section 1: Copy Area** (editable)
- Title field (editable input)
- Body field (editable textarea, preserving emojis)
- Hashtags (displayed as `#tag1 #tag2`, editable)
- [复制全部文案] button — copies `title\n\nbody\n\n#tag1 #tag2` to clipboard
- [保存修改] button (calls `xhsApi.updateDraft`)

**Section 2: Cover Area**
- Display cover_text_main, cover_text_sub, cover_style
- [复制生图提示词] button — copies `cover_prompt` to clipboard
- [重新生成封面] button — calls `xhsApi.regenerateCover`

**Section 3: Carousel Area** (only shown when content_type = "carousel")
- List of carousel_pages with page_title, key_points, data_highlight
- [复制轮播提示词] button — copies `carousel_prompt` to clipboard

**Section 4: Raw Data** (collapsible)
- JSON display of topic_data

**Bottom Action Bar:**
- [整篇重新生成] button — calls `xhsApi.regenerate`
- [标记已发布] button — opens modal to optionally enter xhs_note_id, calls `xhsApi.publishDraft`
- [删除] button

Use `useParams` to get draft_id, `xhsApi.getDraft(id)` for data.

For clipboard: use `navigator.clipboard.writeText()`.

- [ ] **Step 2: Add route in `frontend/src/App.tsx`**

Add lazy import:
```typescript
const XHSDraftDetail = lazy(() => import("./pages/XHSDraftDetail"));
```

Add route after the `/xhs` route:
```tsx
<Route
  path="/xhs/:id"
  element={
    <RequireAuth>
      <AppLayout>
        <XHSDraftDetail />
      </AppLayout>
    </RequireAuth>
  }
/>
```

- [ ] **Step 3: Verify page works end-to-end**

Run frontend dev server, navigate to a draft detail page. Verify:
- All sections render
- Copy buttons work
- Regenerate/publish actions call the correct API

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/XHSDraftDetail.tsx
git commit -m "feat(xhs): add draft detail page with copy/regenerate/publish"
```

---

## Final Verification

### Task 13: Run all tests and verify

- [ ] **Step 1: Run all backend tests**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass, including new XHS tests

- [ ] **Step 2: Run frontend build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no TypeScript errors

- [ ] **Step 3: Final commit**

If any fixes were needed, commit them:
```bash
git add -A
git commit -m "fix(xhs): address test/build issues"
```
