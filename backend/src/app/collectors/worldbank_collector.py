import logging
from datetime import datetime, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost

logger = logging.getLogger(__name__)


def _value(row: dict, *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, dict):
            value = value.get("value") or value.get("name") or next(iter(value.values()), "")
        if isinstance(value, list):
            value = "; ".join(str(item) for item in value if item)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _timestamp(value: str) -> float:
    if value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    return datetime.now(timezone.utc).timestamp()


class WorldBankProcurementCollector(BaseCollector):
    """Collect public procurement notices for World Bank-financed projects."""

    ENDPOINT = "https://search.worldbank.org/api/v2/procnotices"

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        rows_limit = min(max(int(source_config.get("hot_limit", 100)), 1), 100)
        params = {"format": "json", "rows": rows_limit, "os": 0}
        keyword = source_config.get("query")
        if keyword:
            params["qterm"] = str(keyword)
        try:
            async with httpx.AsyncClient(timeout=35.0) as client:
                response = await client.get(
                    self.ENDPOINT,
                    params=params,
                    headers={"Accept": "application/json", "User-Agent": "OpportunityRadar/1.0"},
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.exception("World Bank procurement API request failed: %s", exc)
            return []

        container = data.get("procnotices", data)
        if isinstance(container, dict):
            rows = container.get("procnotice") or container.get("documents") or container.get("items") or []
        elif isinstance(container, list):
            rows = container
        else:
            rows = []
        if not isinstance(rows, list):
            logger.error("World Bank procurement API returned an unexpected response shape")
            return []

        results = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            notice_id = _value(row, "id", "notice_id", "noticeId", "procurement_notice_id")
            title = _value(row, "bid_description", "notice_title", "title", "project_name")
            if not notice_id or not title:
                continue
            country = _value(row, "borrower_country", "country_name", "country")
            buyer = _value(row, "borrower", "implementing_agency", "project_name")
            deadline = _value(row, "deadline_date", "submission_deadline", "bid_closing_date")
            published = _value(row, "publication_date", "published_date", "date")
            notice_type = _value(row, "notice_type", "notice_type_description")
            url = _value(row, "notice_url", "url", "link")
            if not url:
                url = f"https://projects.worldbank.org/en/projects-operations/procurement"
            details = " | ".join(part for part in [
                f"Country: {country}" if country else "",
                f"Buyer / project: {buyer}" if buyer else "",
                f"Deadline: {deadline}" if deadline else "",
                f"Notice type: {notice_type}" if notice_type else "",
            ] if part)
            results.append(CollectedPost(
                source="worldbank",
                source_id=f"worldbank_{notice_id}",
                community="World Bank-financed procurement",
                title=title,
                content=details,
                top_comments=[],
                url=url,
                score=0,
                num_comments=0,
                author=buyer,
                posted_at=_timestamp(published),
                language="en",
                metadata_extra={
                    "country": country, "buyer": buyer, "deadline": deadline,
                    "notice_type": notice_type, "notice_id": notice_id,
                },
            ))
        logger.info("World Bank: collected %s procurement notices", len(results))
        return results
