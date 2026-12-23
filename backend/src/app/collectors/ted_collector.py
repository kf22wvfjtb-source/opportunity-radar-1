import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost

logger = logging.getLogger(__name__)


def _text(value):
    """Normalize TED's multilingual scalar, list, and language-map fields."""
    if isinstance(value, dict):
        preferred = value.get("eng") or value.get("en")
        if preferred is None:
            preferred = next(iter(value.values()), "")
        return _text(preferred)
    if isinstance(value, list):
        return "; ".join(text for item in value if (text := _text(item)))
    return str(value or "").strip()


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
                "deadline-receipt-tender-date-lot",
                "estimated-value-proc",
                "estimated-value-cur-proc",
                "buyer-country",
                "classification-cpv",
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

        # TED Search API v3 documents a {notices, totalNoticeCount,
        # iterationNextToken} response envelope. Fail closed on an unexpected
        # shape rather than silently treating an API contract change as no data.
        rows = data.get("notices")
        if not isinstance(rows, list):
            logger.error("TED API returned an unexpected response shape: %s", list(data)[:10])
            return []
        results = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            publication = _text(row.get("publication-number") or row.get("publicationNumber"))
            title = _text(row.get("notice-title") or row.get("title"))
            if not publication or not title:
                continue
            buyer = _text(row.get("buyer-name") or row.get("buyerName"))
            deadline = _text(
                row.get("deadline-receipt-tender-date-lot")
                or row.get("deadline-date")
                or row.get("deadlineDate")
            )
            place = _text(row.get("place-of-performance") or row.get("placeOfPerformance"))
            value = _text(row.get("estimated-value-proc"))
            currency = _text(row.get("estimated-value-cur-proc"))
            buyer_country = _text(row.get("buyer-country"))
            cpv = _text(row.get("classification-cpv"))
            notice_type = _text(row.get("notice-type") or row.get("form-type"))
            detail = " | ".join(part for part in [
                f"Buyer: {buyer}" if buyer else "",
                f"Deadline: {deadline}" if deadline else "",
                f"Location: {place}" if place else "",
                f"Notice type: {notice_type}" if notice_type else "",
                f"Estimated value: {value} {currency}".strip() if value or currency else "",
                f"Buyer country: {buyer_country}" if buyer_country else "",
                f"CPV: {cpv}" if cpv else "",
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
                metadata_extra={
                    "deadline": deadline, "buyer": buyer, "place": place,
                    "buyer_country": buyer_country, "notice_type": notice_type,
                    "publication_number": publication, "estimated_value": value,
                    "currency": currency, "cpv": cpv,
                },
            ))
        logger.info("TED: collected %s active procurement notices", len(results))
        return results
