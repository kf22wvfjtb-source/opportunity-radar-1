"""One-off script: pick a top opportunity and generate monetization_strategy via LLM."""
import asyncio
import json
import sys
sys.path.insert(0, "src")

import asyncpg
from app.config import settings
from app.llm import get_llm_provider


DB_URL = settings.database_url.replace("+asyncpg", "")


async def main():
    conn = await asyncpg.connect(DB_URL)

    # 1. Pick the highest-scored opportunity
    row = await conn.fetchrow("""
        SELECT id, title, one_liner, monetization_model, willingness_to_pay,
               pricing_reference, revenue_potential, target_user, competitors,
               scoring_reasoning, pain_description
        FROM opportunities
        ORDER BY overall_score DESC
        LIMIT 1
    """)
    if not row:
        print("No opportunities found")
        await conn.close()
        return

    opp_id = row["id"]
    print(f"Selected: {row['title']} (id={opp_id})")
    print(f"  model: {row['monetization_model']}")
    print(f"  wtp: {(row['willingness_to_pay'] or '')[:100]}")
    print()

    # 2. Build prompt for LLM
    competitors = row["competitors"] or []
    if isinstance(competitors, str):
        competitors = json.loads(competitors)

    comp_info = ""
    for c in competitors[:5]:
        comp_info += f"- {c.get('name', '?')}: {c.get('pricing', 'N/A')}\n"

    sr = row["scoring_reasoning"] or {}
    if isinstance(sr, str):
        sr = json.loads(sr)

    prompt = f"""Based on the following opportunity, generate a monetization strategy guide in Chinese (简体中文).

## Opportunity
Title: {row['title']}
Description: {row['one_liner']}
Pain Point: {(row['pain_description'] or '')[:200]}
Target User: {row['target_user']}
Current Monetization Model: {row['monetization_model']}
Willingness to Pay: {row['willingness_to_pay'] or 'N/A'}

## Competitor Pricing
{comp_info or 'No competitor data'}

## Existing Monetization Reasoning
{sr.get('monetization', 'N/A')}

## Task
Generate a structured monetization strategy as JSON with exactly this format:

{{
  "monetization_strategy": {{
    "why": "1-2 sentences: why this business model fits this opportunity and target users",
    "pricing": "1-2 sentences: specific pricing recommendation referencing competitor data",
    "conversion": "1-2 sentences: how to convert free users to paid",
    "revenue": "1 sentence: realistic year-1 revenue estimate with key assumptions"
  }}
}}

Be specific with numbers. All content in 简体中文."""

    # 3. Call LLM
    llm = get_llm_provider()
    print("Calling LLM...")
    response = await llm.analyze(
        prompt=prompt,
        model="standard",
        system_prompt="You are a product monetization strategist. Return valid JSON only.",
        response_format={"type": "json_object"},
    )

    from app.llm.json_utils import extract_json
    result = extract_json(response)
    print("\nGenerated content:")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 4. Update DB (monetization_strategy is now JSONB)
    strategy = result.get("monetization_strategy", {})
    await conn.execute("""
        UPDATE opportunities
        SET monetization_strategy = $1::jsonb
        WHERE id = $2
    """,
        json.dumps(strategy, ensure_ascii=False),
        opp_id,
    )
    print(f"\nUpdated opportunity {opp_id} in DB.")
    await conn.close()


asyncio.run(main())
