"""
业务测试：用户画像系统端到端验证

模拟 3 种典型用户角色，走完完整流程：
  注册 → Onboarding → 浏览机会 → 给反馈 → 验证事实提取 → 验证画像构建

运行方式：
  cd backend
  .venv/bin/python -m tests.business.test_user_profile_e2e

前置条件：
  1. PostgreSQL 运行中，且已有机会点数据（需要先跑过一次 pipeline）
  2. LLM Provider 可用（DeepSeek/Qwen/GPT，用于事实提取）
  3. backend/.env 配置正确
"""

import asyncio
import uuid
import json
from datetime import datetime, timezone
from textwrap import indent

from app.models.database import engine, async_session
from app.models.user_fact import UserFact
from app.repos.fact_repo import FactRepo
from app.services.fact_extractor import FactExtractor
from app.services.fact_consolidator import FactConsolidator
from app.llm import get_llm_provider
from sqlalchemy import text


# ════════════════════════════════════════════
# 测试用户角色定义
# ════════════════════════════════════════════

PERSONAS = [
    {
        "name": "Alice — 独立开发者",
        "description": "全栈独立开发者，擅长 SaaS 和开发工具，偏好技术驱动、可快速实现的产品。讨厌社交媒体和区块链类项目。",
        "onboarding": {
            "situation": "solo_dev",
            "interests": ["devtools", "saas", "ai_app"],
            "freetext": "我是全栈独立开发者，想找能快速 MVP 的技术产品机会，月入 $3k+ 就满意了",
        },
        "feedback_pattern": [
            # (category_filter, action, reason)  — 从数据库里找匹配的机会来操作
            ("devtools",    "interested", "开发工具是我最擅长的领域，市场需求也明确"),
            ("saas",        "interested", "SaaS 产品可以做订阅收入，符合我的目标"),
            ("ai_app",      "interested", "AI 应用是风口，技术门槛也在我能力范围内"),
            ("mobile_app",  "dismissed",  "不想做移动端，我没有 iOS/Android 经验"),
            ("automation",  "dismissed",  "自动化工具竞争太激烈了，差异化难"),
            ("devtools",    "interested", "又一个开发工具机会，持续看好这个方向"),
            ("browser_extension", "dismissed", "浏览器扩展变现太难了"),
        ],
        "expected_facts_keywords": [
            "开发工具", "devtools", "SaaS", "AI", "独立开发",
            "快速", "移动端", "mobile", "避免",
        ],
    },
    {
        "name": "Bob — 全职创业者",
        "description": "正在寻找下一个创业方向，关注市场规模和变现潜力。偏好 B2B SaaS，不看小众市场。",
        "onboarding": {
            "situation": "founder",
            "interests": ["saas", "productivity", "data_tool"],
            "freetext": "我是连续创业者，在找 B2B 方向，目标是 $10k MRR 以上的市场",
        },
        "feedback_pattern": [
            ("saas",         "interested", "SaaS 订阅模式利润高，这是我想做的"),
            ("productivity", "interested", "生产力工具 B2B 客户付费意愿强"),
            ("devtools",     "interested", "面向开发者的工具也可以做 B2B"),
            ("saas",         "interested", "又一个好的 SaaS 机会"),
            ("mobile_app",   "dismissed",  "移动应用获客成本太高，不适合小团队"),
            ("browser_extension", "dismissed", "扩展市场太小，达不到 10k MRR"),
            ("automation",   "interested", "自动化如果面向企业客户，有钱赚"),
        ],
        "expected_facts_keywords": [
            "SaaS", "B2B", "创业", "founder", "生产力", "productivity",
            "移动", "mobile", "扩展", "市场",
        ],
    },
    {
        "name": "Carol — 副业探索者",
        "description": "有全职工作，利用业余时间探索副业。偏好低投入、能自动化运营的项目。对 AI 和自动化特别感兴趣。",
        "onboarding": {
            "situation": "employed",
            "interests": ["ai_app", "automation", "browser_extension"],
            "freetext": "我有全职工作，想做不需要太多时间维护的自动化副业，最好是 AI 相关的",
        },
        "feedback_pattern": [
            ("ai_app",      "interested", "AI 工具门槛低，用 API 就能做"),
            ("automation",  "interested", "自动化工具可以一次构建、持续收益"),
            ("browser_extension", "interested", "浏览器扩展开发快，分发方便"),
            ("saas",        "dismissed",  "SaaS 需要持续运营和客服，我没时间"),
            ("devtools",    "dismissed",  "开发工具需要深入技术支持，时间成本高"),
            ("ai_app",      "interested", "再看一个 AI 机会，这个赛道确实适合副业"),
            ("productivity", "dismissed", "生产力工具竞争太激烈了"),
        ],
        "expected_facts_keywords": [
            "AI", "自动化", "automation", "副业", "浏览器",
            "时间", "SaaS", "避免", "维护",
        ],
    },
]


# ════════════════════════════════════════════
# 辅助函数
# ════════════════════════════════════════════

def print_section(title: str):
    print(f"\n{'═' * 60}")
    print(f"  {title}")
    print(f"{'═' * 60}")


def print_subsection(title: str):
    print(f"\n  ── {title} ──")


def print_facts(facts: list, label: str = "当前事实列表"):
    print(f"\n  📋 {label} ({len(facts)} 条):")
    if not facts:
        print("     (空)")
        return
    for i, f in enumerate(facts, 1):
        src = f.source if hasattr(f, 'source') else f.get('source', '?')
        ev = f.evidence_count if hasattr(f, 'evidence_count') else f.get('evidence_count', 0)
        ct = f.contradict_count if hasattr(f, 'contradict_count') else f.get('contradict_count', 0)
        fact_text = f.fact if hasattr(f, 'fact') else f.get('fact', '')
        print(f"     {i}. [{src}] {fact_text}")
        print(f"        (evidence={ev}, contradict={ct})")


async def get_opportunities_by_category(session, category: str, limit: int = 3):
    """从数据库获取指定类别的机会"""
    result = await session.execute(
        text("""
            SELECT id::text, title, one_liner, category, pain_type,
                   target_user, technical_complexity, overall_score
            FROM opportunities
            WHERE category = :cat
            ORDER BY overall_score DESC
            LIMIT :lim
        """),
        {"cat": category, "lim": limit},
    )
    rows = result.fetchall()
    return [
        {
            "id": row[0],
            "title": row[1],
            "one_liner": row[2] or "",
            "category": row[3],
            "pain_type": row[4] or "",
            "target_user": row[5] or "",
            "technical_complexity": row[6] or "",
            "overall_score": row[7],
        }
        for row in rows
    ]


async def build_fact_profile(fact_repo: FactRepo, user_id: uuid.UUID) -> str:
    """模拟 pipeline._build_fact_profile 的逻辑"""
    facts = await fact_repo.get_active_facts(user_id)
    if not facts:
        return "(空画像)"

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
        else:
            meta += f", {days}d ago"
        conf = confidence(f)
        lines.append(f"{i}. {f.fact} ({meta}, conf={conf:.1f})")

    return "\n".join(lines)


# ════════════════════════════════════════════
# 主测试流程
# ════════════════════════════════════════════

async def create_test_user(session, name: str) -> uuid.UUID:
    """在 users 表中创建临时测试用户，返回 user_id"""
    user_id = uuid.uuid4()
    safe_name = name.replace(" ", "_").replace("—", "-")
    email = f"test_{safe_name}_{str(user_id)[:8]}@test-profile.local"
    await session.execute(
        text("""
            INSERT INTO users (id, email, password_hash, display_name, language, is_active, created_at, updated_at)
            VALUES (:id, :email, :pw, :name, 'zh', true, now(), now())
        """),
        {"id": user_id, "email": email, "pw": "not-a-real-hash", "name": name},
    )
    await session.commit()
    return user_id


async def cleanup_test_user(session, user_id: uuid.UUID):
    """清理测试用户及其事实数据"""
    await session.execute(text("DELETE FROM user_facts WHERE user_id = :uid"), {"uid": user_id})
    await session.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
    await session.commit()


async def run_persona_test(persona: dict, llm, all_session):
    """针对单个角色执行完整测试流程"""
    print_section(f"🧑 {persona['name']}")
    print(f"  {persona['description']}")

    # 创建临时测试用户
    user_id = await create_test_user(all_session, persona["name"])
    print(f"  测试用户: {str(user_id)[:8]}..")
    fact_repo = FactRepo(all_session)
    extractor = FactExtractor(llm=llm, fact_repo=fact_repo)
    consolidator = FactConsolidator(llm=llm, fact_repo=fact_repo)

    # ── Step 1: Onboarding ──
    print_subsection("Step 1: Onboarding 入职")
    onboarding = persona["onboarding"]
    print(f"  身份: {onboarding['situation']}")
    print(f"  兴趣: {onboarding['interests']}")
    print(f"  自述: {onboarding['freetext']}")

    from app.api.v1.onboarding import SITUATION_MAP, INTEREST_MAP
    facts_data = []

    situation_text = SITUATION_MAP.get(onboarding["situation"])
    if situation_text:
        facts_data.append({"user_id": user_id, "fact": situation_text, "source": "onboarding"})

    interests = onboarding.get("interests", [])
    if interests and "open_to_anything" not in interests:
        names = [INTEREST_MAP.get(i, i) for i in interests if i in INTEREST_MAP]
        if names:
            facts_data.append({
                "user_id": user_id,
                "fact": f"User is interested in {', '.join(names)}",
                "source": "onboarding",
            })

    if onboarding.get("freetext"):
        facts_data.append({
            "user_id": user_id,
            "fact": onboarding["freetext"],
            "source": "stated",
        })

    created = await fact_repo.create_many(facts_data)
    print_facts(created, "Onboarding 后的初始事实")

    # ── Step 2: 模拟反馈行为 ──
    print_subsection("Step 2: 模拟反馈行为")

    for i, (category, action, reason) in enumerate(persona["feedback_pattern"], 1):
        # 从数据库找一个该类别的机会
        opps = await get_opportunities_by_category(all_session, category, limit=1)
        if not opps:
            print(f"  ⚠️  跳过: 数据库中没有 {category} 类别的机会")
            continue

        opp = opps[0]
        emoji = "👍" if action == "interested" else "👎"
        print(f"\n  {emoji} 反馈 {i}: [{action}] {opp['title'][:50]}...")
        print(f"     类别: {category} | 分数: {opp['overall_score']:.0f}")
        print(f"     原因: {reason}")

        # 调用 FactExtractor（这会真正调 LLM）
        new_facts = await extractor.extract_from_feedback(
            user_id=user_id,
            opportunity=opp,
            action=action,
            reason=reason,
        )

        if new_facts:
            print(f"     ✅ 提取了 {len(new_facts)} 条新事实:")
            for nf in new_facts:
                print(f"        → {nf['fact']}")
        else:
            print(f"     ℹ️  未提取新事实（可能强化了已有事实）")

    # ── Step 3: 查看事实列表 ──
    print_subsection("Step 3: 反馈后的完整事实列表")
    all_facts = await fact_repo.get_active_facts(user_id)
    print_facts(all_facts)

    # ── Step 4: 触发 Consolidation ──
    print_subsection("Step 4: 事实合并（Consolidation）")
    fact_count = await fact_repo.count_active(user_id)
    print(f"  当前事实数: {fact_count}")

    if fact_count > 3:
        print("  触发 LLM consolidation...")
        consolidated = await consolidator.consolidate(
            user_id, stated_profile=onboarding.get("freetext", "")
        )
        print(f"  合并后: {len(consolidated)} 条事实")
        post_facts = await fact_repo.get_active_facts(user_id)
        print_facts(post_facts, "合并后的事实列表")
    else:
        print("  事实数 ≤ 3，跳过合并")
        post_facts = all_facts

    # ── Step 5: 构建注入 Pipeline 的画像 ──
    print_subsection("Step 5: 生成 Pipeline 注入画像")
    profile = await build_fact_profile(fact_repo, user_id)
    print(f"\n{indent(profile, '  ')}")

    # ── Step 6: 验证 ──
    print_subsection("Step 6: 业务验证")
    final_facts = await fact_repo.get_active_facts(user_id)
    fact_texts = " ".join(f.fact for f in final_facts).lower()

    hits = 0
    misses = []
    for kw in persona["expected_facts_keywords"]:
        if kw.lower() in fact_texts:
            hits += 1
        else:
            misses.append(kw)

    total = len(persona["expected_facts_keywords"])
    coverage = hits / total * 100 if total > 0 else 0
    status = "✅ PASS" if coverage >= 50 else "❌ FAIL"

    print(f"  关键词覆盖率: {hits}/{total} ({coverage:.0f}%) {status}")
    if misses:
        print(f"  未匹配关键词: {', '.join(misses)}")
    print(f"  事实总数: {len(final_facts)}")

    # ── 清理测试数据 ──
    await cleanup_test_user(all_session, user_id)
    print(f"\n  🧹 已清理测试数据 (user_id={str(user_id)[:8]}..)")

    return {
        "persona": persona["name"],
        "fact_count": len(final_facts),
        "coverage": coverage,
        "status": status,
    }


async def main():
    print("\n" + "╔" + "═" * 58 + "╗")
    print("║  用户画像系统 — 端到端业务测试                           ║")
    print("║  模拟真实用户行为，验证事实提取 + 合并 + 画像构建        ║")
    print("╚" + "═" * 58 + "╝")

    # 初始化 LLM
    llm = get_llm_provider()
    print(f"\n  LLM Provider: {llm.__class__.__name__}")

    # 检查数据库
    async with async_session() as session:
        r = await session.execute(text("SELECT count(*) FROM opportunities"))
        opp_count = r.scalar()
        print(f"  数据库机会点: {opp_count}")

        if opp_count == 0:
            print("\n  ❌ 数据库中没有机会点数据！请先运行一次 pipeline。")
            return

        # 检查类别分布
        r = await session.execute(text(
            "SELECT category, count(*) FROM opportunities GROUP BY category ORDER BY count(*) DESC"
        ))
        print(f"\n  类别分布:")
        for row in r:
            print(f"    {row[0]}: {row[1]}")

    # 运行每个角色的测试
    results = []
    async with async_session() as session:
        for persona in PERSONAS:
            try:
                result = await run_persona_test(persona, llm, session)
                results.append(result)
            except Exception as e:
                print(f"\n  ❌ {persona['name']} 测试失败: {e}")
                import traceback
                traceback.print_exc()
                results.append({
                    "persona": persona["name"],
                    "fact_count": 0,
                    "coverage": 0,
                    "status": "❌ ERROR",
                })

    # 汇总报告
    print_section("📊 测试汇总")
    print(f"  {'角色':<25} {'事实数':>6} {'覆盖率':>8} {'结果':>8}")
    print(f"  {'─' * 25} {'─' * 6} {'─' * 8} {'─' * 8}")
    for r in results:
        print(f"  {r['persona']:<25} {r['fact_count']:>6} {r['coverage']:>7.0f}% {r['status']:>8}")

    passed = sum(1 for r in results if "PASS" in r["status"])
    print(f"\n  总计: {passed}/{len(results)} 通过")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
