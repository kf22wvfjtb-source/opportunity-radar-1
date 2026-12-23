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
            for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
                try:
                    return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc).timestamp()
                except ValueError:
                    continue
    return datetime.now(timezone.utc).timestamp()


class WorldBankProcurementCollector(BaseCollector):
    """Collect public World Bank-financed procurement notices worldwide."""

    ENDPOINT = "https://search.worldbank.org/api/v2/procnotices"

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        limit = min(max(int(source_config.get("hot_limit", 100)), 1), 100)
        params = {"format": "json", "rows": limit, "os": 0, "srt": "noticedate desc,id asc"}
        try:
            async with httpx.AsyncClient(timeout=35.0) as client:
                response = await client.get(
                    self.ENDPOINT, params=params,
                    headers={"Accept": "application/json", "User-Agent": "OpportunityRadar/1.0"},
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.exception("World Bank procurement API request failed: %s", exc)
            return []

        rows = data.get("procnotices")
        if not isinstance(rows, list):
            logger.error("World Bank API returned unexpected response shape: %s", list(data)[:10])
            return []

        results = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            notice_id = _value(row, "id")
            title = _value(row, "bid_description", "project_name")
            if not notice_id or not title:
                continue
            country = _value(row, "project_ctry_name", "contact_ctry_name")
            buyer = _value(row, "contact_organization", "project_name")
            contact = _value(row, "contact_name")
            email = _value(row, "contact_email")
            deadline = _value(row, "submission_date", "submission_deadline_date")
            published = _value(row, "noticedate")
            notice_type = _value(row, "notice_type")
            status = _value(row, "notice_status")
            if status.lower() in {"cancelled", "canceled", "draft", "closed", "withdrawn"}:
                continue
            if notice_type.lower() == "contract award":
                continue
            project = _value(row, "project_name")
            details = " | ".join(part for part in [
                f"Country: {country}" if country else "",
                f"Buyer / agency: {buyer}" if buyer else "",
                f"Project: {project}" if project else "",
                f"Deadline: {deadline}" if deadline else "",
                f"Notice type: {notice_type}" if notice_type else "",
                f"Contact: {contact}" if contact else "",
                f"Email: {email}" if email else "",
            ] if part)
            results.append(CollectedPost(
                source="worldbank",
                source_id=f"worldbank_{notice_id}",
                community="World Bank-financed procurement",
                title=title,
                content=details,
                top_comments=[],
                url=f"https://projects.worldbank.org/en/projects-operations/procurement-detail/{notice_id}",
                score=0,
                num_comments=0,
                author=buyer,
                posted_at=_timestamp(published),
                language="en",
                metadata_extra={
                    "country": country, "buyer": buyer, "deadline": deadline,
                    "notice_type": notice_type, "notice_id": notice_id,
                    "project": project, "contact_email": email, "contact_name": contact,
                    "status": status,
                    "procurement_method": _value(row, "procurement_method_name"),
                    "bid_reference": _value(row, "bid_reference_no"),
                },
            ))
        logger.info("World Bank: collected %s procurement notices", len(results))
        return results
