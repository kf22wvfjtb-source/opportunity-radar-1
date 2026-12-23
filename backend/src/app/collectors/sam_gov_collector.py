import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost

logger = logging.getLogger(__name__)


class SAMGovCollector(BaseCollector):
    """Collect public U.S. federal contract opportunities using SAM.gov's API."""

    ENDPOINT = "https://api.sam.gov/opportunities/v2/search"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        if not self.api_key:
            logger.info("SAM.gov collector is inactive: SAM_GOV_API_KEY is not configured")
            return []

        now = datetime.now(timezone.utc).date()
        posted_from = (now - timedelta(days=30)).strftime("%m/%d/%Y")
        posted_to = now.strftime("%m/%d/%Y")
        limit = min(max(int(source_config.get("hot_limit", 100)), 1), 1000)
        params = {
            "api_key": self.api_key,
            "postedFrom": posted_from,
            "postedTo": posted_to,
            "limit": limit,
            "offset": 0,
        }
        keyword = source_config.get("query")
        if keyword:
            params["title"] = str(keyword)

        try:
            async with httpx.AsyncClient(timeout=40.0) as client:
                response = await client.get(
                    self.ENDPOINT, params=params,
                    headers={"Accept": "application/json", "User-Agent": "OpportunityRadar/1.0"},
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Do not log the request URL: SAM.gov API keys are query parameters.
            logger.error("SAM.gov opportunities request failed (%s)", type(exc).__name__)
            return []

        rows = data.get("opportunitiesData")
        if not isinstance(rows, list):
            logger.error("SAM.gov returned unexpected response shape: %s", list(data)[:10])
            return []

        results = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            notice_id = str(row.get("noticeId") or "").strip()
            title = str(row.get("title") or "").strip()
            if not notice_id or not title:
                continue
            department = str(row.get("department") or row.get("fullParentPathName") or "").strip()
            posted = str(row.get("postedDate") or "").strip()
            deadline = str(row.get("responseDeadLine") or row.get("archiveDate") or "").strip()
            solicitation = str(row.get("solicitationNumber") or "").strip()
            notice_type = str(row.get("type") or row.get("baseType") or "").strip()
            place = row.get("placeOfPerformance") or {}
            if isinstance(place, dict):
                place_text = ", ".join(
                    str(place.get(k)).strip() for k in ("city", "state", "country")
                    if place.get(k)
                )
            else:
                place_text = str(place).strip()
            description = str(row.get("description") or "").strip()
            details = " | ".join(part for part in [
                f"Agency: {department}" if department else "",
                f"Solicitation: {solicitation}" if solicitation else "",
                f"Deadline: {deadline}" if deadline else "",
                f"Notice type: {notice_type}" if notice_type else "",
                f"Place: {place_text}" if place_text else "",
                description[:1500] if description else "",
            ] if part)
            try:
                posted_ts = datetime.fromisoformat(posted.replace("Z", "+00:00")).timestamp()
            except ValueError:
                posted_ts = datetime.now(timezone.utc).timestamp()
            results.append(CollectedPost(
                source="sam_gov",
                source_id=f"samgov_{notice_id}",
                community="U.S. Federal Contract Opportunities",
                title=title,
                content=details,
                top_comments=[],
                url=f"https://sam.gov/opp/{notice_id}/view",
                score=0,
                num_comments=0,
                author=department,
                posted_at=posted_ts,
                language="en",
                metadata_extra={
                    "notice_id": notice_id, "agency": department,
                    "deadline": deadline, "posted_date": posted,
                    "solicitation_number": solicitation, "notice_type": notice_type,
                    "place_of_performance": place_text,
                    "naics_code": row.get("naicsCode"),
                    "set_aside": row.get("typeOfSetAsideDescription"),
                },
            ))
        logger.info("SAM.gov: collected %s public opportunities", len(results))
        return results
