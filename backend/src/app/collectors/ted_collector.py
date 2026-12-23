import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost

logger = logging.getLogger(__name__)


def _text(value):
    if isinstance(value, dict):
        # TED multilingual values are commonly keyed by language.
        return str(value.get("eng") or value.get("en") or next(iter(value.values()), ""))
    if isinstance(value, list):
        return _text(value[0]) if value else ""
    return str(value or "")


def _timestamp(value):
    if not value:
        return datetime.now(timezone.utc).timestamp()
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        try:
            return parsedate_to_datetime(str(value)).timestamp()
        except (TypeError, ValueError, OverflowError):
            return datetime.now(timezone.utc).timestamp()


class TEDCollector(BaseCollector):
    """Collect active EU procurement notices from the official TED Search API."""

    ENDPOINT = "https://api.ted.europa.eu/v3/notices/search"

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        limit = min(max(int(source_config.get("hot_limit", 100)), 1), 250)
        payload = {
            "query": source_config.get("query", "*"),
            "fields": [
                "publication-number",
                "notice-title",
                "buyer-name",
                "notice-type",
                "deadline-date",
                "publication-date",
                "place-of-performance",
            ],
            "limit": limit,
            "page": 1,
            "scope": "ACTIVE",
            "checkQuerySyntax": False,
            "paginationMode": "PAGE_NUMBER",
        }
        try:
            async with httpx.AsyncClient(timeout=35.0) as client:
                response = await client.post(
                    self.ENDPOINT,
                    json=payload,
                    headers={"Accept": "application/json", "User-Agent": "OpportunityRadar/1.0"},
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.exception("TED Search API request failed: %s", exc)
            return []

        rows = data.get("notices") or data.get("results") or data.get("result") or []
        if isinstance(rows, dict):
            rows = rows.get("results") or rows.get("notices") or []
        results = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            publication = _text(row.get("publication-number") or row.get("publicationNumber"))
            title = _text(row.get("notice-title") or row.get("title"))
            if not publication or not title:
                continue
            buyer = _text(row.get("buyer-name") or row.get("buyerName"))
            deadline = _text(row.get("deadline-date") or row.get("deadlineDate"))
            place = _text(row.get("place-of-performance") or row.get("placeOfPerformance"))
            notice_type = _text(row.get("notice-type") or row.get("form-type"))
            detail = " | ".join(part for part in [
                f"Buyer: {buyer}" if buyer else "",
                f"Deadline: {deadline}" if deadline else "",
                f"Location: {place}" if place else "",
                f"Notice type: {notice_type}" if notice_type else "",
            ] if part)
            results.append(CollectedPost(
                source="ted",
                source_id=f"ted_{publication}",
                community="EU Public Procurement",
                title=title,
                content=detail,
                top_comments=[],
                url=f"https://ted.europa.eu/en/notice/{publication}/html",
                score=0,
                num_comments=0,
                author=buyer,
                posted_at=_timestamp(row.get("publication-date") or row.get("publicationDate")),
                language="en",
                metadata_extra={"deadline": deadline, "buyer": buyer, "place": place,
                                "notice_type": notice_type, "publication_number": publication},
            ))
        logger.info("TED: collected %s active procurement notices", len(results))
        return results
