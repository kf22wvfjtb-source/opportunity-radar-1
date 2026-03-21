# LLM Provider Routing: Qwen Primary + DeepSeek Fallback

**Date:** 2026-03-02
**Status:** Approved

## Goal

Switch from single DeepSeek provider to Qwen as primary with DeepSeek as automatic fallback. No stage/service code changes.

## Model Mapping

| Tier | Qwen (primary) | DeepSeek (fallback) |
|------|----------------|---------------------|
| fast | qwen3.5-flash | deepseek-chat |
| standard | qwen-plus | deepseek-chat |
| premium | qwen-max | deepseek-reasoner |

## Architecture

```
Stage.analyze(model="fast")
  → FallbackProvider
      ├→ try: Qwen OpenAICompatibleProvider (3 retries)
      └→ except: DeepSeek OpenAICompatibleProvider (3 retries)
```

## Files Changed

1. **NEW** `backend/src/app/llm/fallback_provider.py` — FallbackProvider class
2. **EDIT** `backend/src/app/llm/__init__.py` — Update PROVIDER_CONFIGS, refactor get_llm_provider
3. **EDIT** `backend/src/app/config.py` — Add fallback_llm_provider setting
4. **EDIT** `backend/.env.example` — Update defaults

## Not Changed

- All stage files (stage1-4)
- All service files (translator, fact_extractor, fact_consolidator, preference_learner)
- LLMProvider base class
- OpenAICompatibleProvider
- pipeline_factory.py (still calls get_llm_provider() once)
