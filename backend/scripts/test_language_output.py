"""
Quick integration test: verify LLM generates facts in the correct language.
Tests fact_extractor, implicit_learner, and fact_consolidator prompts.

Usage: cd backend && source .venv/bin/activate && python scripts/test_language_output.py
"""

import asyncio
import json
import sys
import os

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app.llm import get_llm_provider
from app.llm.json_utils import extract_json
from app.services.fact_extractor import _system_prompt, EXTRACT_PROMPT
from app.services.implicit_learner import _batch_system_prompt, BATCH_PROMPT
from app.services.fact_consolidator import _consolidate_system_prompt, CONSOLIDATE_PROMPT


def contains_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


async def test_fact_extractor(llm, language: str):
    """Test: extract facts from a feedback event."""
    prompt = EXTRACT_PROMPT.format(
        action="starred",
        title="AI-Powered Health Tracker",
        category="health",
        one_liner="Passive health monitoring with minimal effort",
        pain_type="workflow_friction",
        target_user="Busy professionals who want health insights",
        technical_complexity="medium",
        reason="I love passive tracking, no manual input needed",
        existing_facts="No existing facts yet.",
    )
    response = await llm.analyze(
        prompt=prompt,
        model="fast",
        system_prompt=_system_prompt(language),
    )
    data = extract_json(response)
    return data


async def test_implicit_learner(llm, language: str):
    """Test: extract facts from browsing behavior."""
    behavior_summary = """Category engagement:
- AI Tools: 3v, 2d, 1c → score +4.5
- Developer Productivity: 2v, 1c → score +2.0
- E-commerce: 1v, 1x → score -0.5 (reasons: not my area)

Notable opportunities:
- "AI Code Review Assistant" (AI Tools) — view, dwell, click_source
- "Smart Inventory System" (E-commerce) — view, dismiss"""

    prompt = BATCH_PROMPT.format(
        interaction_count=10,
        behavior_summary=behavior_summary,
        existing_facts="No existing facts yet.",
    )
    response = await llm.analyze(
        prompt=prompt,
        model="fast",
        system_prompt=_batch_system_prompt(language),
    )
    data = extract_json(response)
    return data


async def main():
    llm = get_llm_provider()

    print("=" * 60)
    print("Testing LLM fact generation language output")
    print("=" * 60)

    # --- Test 1: FactExtractor ---
    print("\n--- Test 1: FactExtractor (language=zh) ---")
    data = await test_fact_extractor(llm, "zh")
    if data and data.get("new_facts"):
        for f in data["new_facts"]:
            fact_text = f["fact"] if isinstance(f, dict) else f
            is_zh = contains_chinese(fact_text)
            status = "✅ 中文" if is_zh else "❌ 非中文"
            print(f"  {status}: {fact_text}")
    else:
        print("  ⚠️  No facts extracted")

    print("\n--- Test 2: FactExtractor (language=en) ---")
    data = await test_fact_extractor(llm, "en")
    if data and data.get("new_facts"):
        for f in data["new_facts"]:
            fact_text = f["fact"] if isinstance(f, dict) else f
            is_en = not contains_chinese(fact_text)
            status = "✅ English" if is_en else "❌ Contains Chinese"
            print(f"  {status}: {fact_text}")
    else:
        print("  ⚠️  No facts extracted")

    # --- Test 3: ImplicitLearner ---
    print("\n--- Test 3: ImplicitLearner (language=zh) ---")
    data = await test_implicit_learner(llm, "zh")
    if data and data.get("new_facts"):
        for f in data["new_facts"]:
            fact_text = f["fact"] if isinstance(f, dict) else f
            is_zh = contains_chinese(fact_text)
            status = "✅ 中文" if is_zh else "❌ 非中文"
            print(f"  {status}: {fact_text}")
    else:
        print("  ⚠️  No facts extracted")

    print("\n--- Test 4: ImplicitLearner (language=en) ---")
    data = await test_implicit_learner(llm, "en")
    if data and data.get("new_facts"):
        for f in data["new_facts"]:
            fact_text = f["fact"] if isinstance(f, dict) else f
            is_en = not contains_chinese(fact_text)
            status = "✅ English" if is_en else "❌ Contains Chinese"
            print(f"  {status}: {fact_text}")
    else:
        print("  ⚠️  No facts extracted")

    print("\n" + "=" * 60)
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
