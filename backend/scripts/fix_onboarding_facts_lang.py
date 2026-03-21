"""Fix onboarding facts language: translate English facts to Chinese for zh-language users.

One-time migration script. Safe to re-run (skips already-Chinese facts).

Usage: cd backend && python scripts/fix_onboarding_facts_lang.py [--dry-run]
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# English → Chinese direct mappings (situation & goal)
FACT_TRANSLATION = {
    # Situation
    "User is a solo developer looking for side project opportunities": "用户是独立开发者，寻找副业项目机会",
    "User is a full-time founder exploring product directions": "用户是创业者，正在探索产品方向和市场机会",
    "User is employed and looking for side income opportunities": "用户是在职开发者，寻找额外收入来源",
    "User is exploring the space out of curiosity, no specific commitment yet": "用户在随便看看，暂时没有具体计划",
    "User is a student exploring the tech opportunity space": "用户是学生，探索技术领域的创业机会",
    # Goal
    "User wants to quickly build and ship small projects": "用户想找能快速做出来的小项目",
    "User wants to build a sustainable business with growth potential": "用户想发现值得全力投入的大机会",
    "User is in exploration mode, open to discovering opportunities": "用户处于探索阶段，想了解市场痛点和灵感",
}

# Interest name mappings for compound "User is interested in ..." facts
INTEREST_TRANSLATION = {
    "consumer and lifestyle products": "日常消费与生活",
    "food, dining, and hospitality": "餐饮美食",
    "family, parenting, and childcare": "家庭与育儿",
    "travel and local exploration": "旅行出行",
    "health and wellness": "健康与养生",
    "social and community platforms": "社交与社区",
    "local business and services": "本地商业服务",
    "creator economy and freelancing": "创作者经济",
    "education and learning": "教育学习",
    "finance and money management": "金融理财",
    "productivity tools": "效率工具",
    "AI applications": "AI 应用",
    "SaaS products": "SaaS 产品",
    "mobile apps": "移动应用",
    "developer tools": "开发者工具",
    "automation tools": "自动化工具",
}

INTEREST_PREFIX_EN = "User is interested in "
INTEREST_PREFIX_ZH = "用户感兴趣的领域："


def translate_interest_fact(fact_text: str) -> str | None:
    """Translate 'User is interested in X, Y, Z' to Chinese."""
    if not fact_text.startswith(INTEREST_PREFIX_EN):
        return None
    interests_str = fact_text[len(INTEREST_PREFIX_EN):]
    parts = [p.strip() for p in interests_str.split(",")]
    translated = []
    for part in parts:
        zh = INTEREST_TRANSLATION.get(part)
        if zh:
            translated.append(zh)
        else:
            translated.append(part)  # keep original if no mapping
    return f"{INTEREST_PREFIX_ZH}{'、'.join(translated)}"


async def main():
    dry_run = "--dry-run" in sys.argv

    from app.models.database import async_session
    from app.models.user import User
    from app.models.user_fact import UserFact
    from sqlalchemy import select, update

    async with async_session() as session:
        # Find all zh-language users
        stmt = select(User.id).where(User.language == "zh")
        result = await session.execute(stmt)
        zh_user_ids = [row[0] for row in result.all()]
        print(f"Found {len(zh_user_ids)} Chinese-language users")

        if not zh_user_ids:
            print("Nothing to do.")
            return

        # Find their onboarding facts that are in English
        stmt = (
            select(UserFact)
            .where(
                UserFact.user_id.in_(zh_user_ids),
                UserFact.source == "onboarding",
                UserFact.is_active == True,
            )
        )
        result = await session.execute(stmt)
        facts = result.scalars().all()
        print(f"Found {len(facts)} onboarding facts for zh users")

        updated = 0
        skipped = 0
        for fact in facts:
            # Skip if already contains Chinese characters
            if any('\u4e00' <= c <= '\u9fff' for c in fact.fact):
                skipped += 1
                continue

            # Try direct translation
            new_text = FACT_TRANSLATION.get(fact.fact)

            # Try interest translation
            if not new_text:
                new_text = translate_interest_fact(fact.fact)

            if new_text:
                print(f"  [{fact.id}] {fact.fact}")
                print(f"       → {new_text}")
                if not dry_run:
                    fact.fact = new_text
                updated += 1
            else:
                print(f"  [{fact.id}] NO MAPPING: {fact.fact}")

        if not dry_run and updated > 0:
            await session.commit()

        mode = "DRY RUN" if dry_run else "COMMITTED"
        print(f"\n{mode}: {updated} facts translated, {skipped} already in Chinese")


if __name__ == "__main__":
    asyncio.run(main())
