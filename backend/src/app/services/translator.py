import json
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import LLMProvider
from app.repos.translation_repo import TranslationRepo

logger = logging.getLogger(__name__)

# Fields to translate for each entity type
OPPORTUNITY_FIELDS = [
    "title", "one_liner", "pain_description", "target_user",
    "market_size_hint", "willingness_to_pay", "moat_possibility",
    "suggested_approach", "mvp_scope", "key_risks",
    "monetization_model", "pricing_reference", "revenue_potential", "verdict",
]

# Text fields within each competitor object that need translation
# (name and url are kept as-is)
COMPETITOR_TRANSLATE_FIELDS = ["what_they_do", "pricing", "user_complaints", "gap"]

REPORT_FIELDS = ["briefing"]

LANGUAGE_NAMES = {
    "zh": "Chinese (Simplified)",
    "en": "English",
}


class TranslationService:
    def __init__(self, llm: LLMProvider, session: AsyncSession):
        self.llm = llm
        self.repo = TranslationRepo(session)

    async def _call_llm_translate(
        self, fields: dict, lang_name: str, system_prompt: str
    ) -> dict:
        """Call LLM to translate a dict of fields. Returns parsed JSON dict."""
        prompt = (
            f"Translate the following JSON fields into {lang_name}. "
            f"Keep technical terms accurate. Return ONLY a valid JSON object "
            f"with the same keys and translated values. No markdown, no explanation.\n\n"
            f"{json.dumps(fields, ensure_ascii=False)}"
        )
        response = await self.llm.analyze(
            prompt=prompt, model="fast", system_prompt=system_prompt,
        )
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        return json.loads(text)

    async def get_or_translate(
        self,
        entity_type: str,
        entity_id: uuid.UUID,
        target_lang: str,
        source_fields: dict,
    ) -> dict | None:
        """Get cached translation or translate and cache.

        Returns translated fields dict, or None if target language is English
        (source language).
        """
        if target_lang == "en":
            return None  # No translation needed

        # Check cache
        cached = await self.repo.get(entity_type, entity_id, target_lang)
        if cached:
            return cached.fields

        # Determine which fields to translate
        field_names = (
            OPPORTUNITY_FIELDS if entity_type == "opportunity" else REPORT_FIELDS
        )

        # Build source dict with only non-empty fields
        to_translate = {}
        for field in field_names:
            value = source_fields.get(field)
            if value and isinstance(value, str) and value.strip():
                to_translate[field] = value

        # Include competitor text fields for opportunities
        if entity_type == "opportunity":
            competitors = source_fields.get("competitors")
            if competitors and isinstance(competitors, list):
                comp_texts = []
                for comp in competitors:
                    if not isinstance(comp, dict):
                        continue
                    texts = {}
                    for f in COMPETITOR_TRANSLATE_FIELDS:
                        v = comp.get(f)
                        if v and isinstance(v, str) and v.strip():
                            texts[f] = v
                    if texts:
                        comp_texts.append(texts)
                if comp_texts:
                    to_translate["_competitor_texts"] = comp_texts

        if not to_translate:
            return None

        # Separate competitor texts for a dedicated LLM call to avoid
        # the small model dropping nested arrays from large JSON payloads.
        comp_texts = to_translate.pop("_competitor_texts", None)

        lang_name = LANGUAGE_NAMES.get(target_lang, target_lang)
        system_prompt = (
            "You are a professional translator. Translate the given JSON fields "
            "accurately and naturally. Return only valid JSON."
        )

        translated = {}

        # 1. Translate main fields
        if to_translate:
            try:
                translated = await self._call_llm_translate(
                    to_translate, lang_name, system_prompt
                )
            except Exception as e:
                logger.error(f"Translation failed for {entity_type}/{entity_id}: {e}")
                return None

        # 2. Translate competitor texts separately
        if comp_texts:
            try:
                comp_translated = await self._call_llm_translate(
                    {"_competitor_texts": comp_texts}, lang_name, system_prompt
                )
                if "_competitor_texts" in comp_translated:
                    translated["_competitor_texts"] = comp_translated["_competitor_texts"]
            except Exception as e:
                logger.warning(
                    f"Competitor translation failed for {entity_type}/{entity_id}: {e}"
                )

        # Cache the translation (upsert — skips if already cached)
        await self.repo.create(
            entity_type=entity_type,
            entity_id=entity_id,
            language=target_lang,
            fields=translated,
        )

        return translated

    async def translate_opportunity(
        self, opportunity_dict: dict, target_lang: str
    ) -> dict:
        """Translate an opportunity dict, merging translations into a copy."""
        opp_id = opportunity_dict.get("id")
        if not opp_id:
            return opportunity_dict

        translated_fields = await self.get_or_translate(
            entity_type="opportunity",
            entity_id=uuid.UUID(opp_id) if isinstance(opp_id, str) else opp_id,
            target_lang=target_lang,
            source_fields=opportunity_dict,
        )

        if not translated_fields:
            return opportunity_dict

        # Merge translations into a copy
        result = dict(opportunity_dict)

        # Reconstruct competitors with translated text fields
        comp_translations = translated_fields.pop("_competitor_texts", None)
        if comp_translations and isinstance(comp_translations, list):
            original_comps = opportunity_dict.get("competitors", [])
            merged_comps = []
            for i, orig in enumerate(original_comps):
                comp = dict(orig) if isinstance(orig, dict) else orig
                if i < len(comp_translations) and isinstance(comp_translations[i], dict):
                    comp.update(comp_translations[i])
                merged_comps.append(comp)
            result["competitors"] = merged_comps

        result.update(translated_fields)
        result["_translated"] = True
        result["_language"] = target_lang
        return result

    async def translate_report(
        self, report_dict: dict, target_lang: str
    ) -> dict:
        """Translate a report dict, merging translations into a copy."""
        report_id = report_dict.get("id")
        if not report_id:
            return report_dict

        translated_fields = await self.get_or_translate(
            entity_type="report",
            entity_id=uuid.UUID(report_id) if isinstance(report_id, str) else report_id,
            target_lang=target_lang,
            source_fields=report_dict,
        )

        if not translated_fields:
            return report_dict

        result = dict(report_dict)
        result.update(translated_fields)
        result["_translated"] = True
        result["_language"] = target_lang
        return result
