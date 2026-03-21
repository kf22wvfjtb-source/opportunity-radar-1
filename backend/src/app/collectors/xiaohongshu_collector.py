"""Xiaohongshu (小红书) collector using Playwright-based keyword search.

Navigates to the Xiaohongshu web search page, waits for note cards to render,
and extracts structured data from the DOM. Gracefully degrades on any failure
— never raises exceptions that could block the pipeline.
"""

import asyncio
import logging
import random
import re
import time
from urllib.parse import quote

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

# Guard Playwright import — collector degrades gracefully if not installed
try:
    from playwright.async_api import async_playwright

    _HAS_PLAYWRIGHT = True
except ImportError:
    _HAS_PLAYWRIGHT = False
    logger.info("Playwright not installed — XiaohongshuCollector will be disabled")

# Rate limiting
_MAX_REQUESTS_PER_RUN = 50
_MIN_DELAY_S = 3.0
_MAX_DELAY_S = 5.0

# Note ID extraction pattern
_NOTE_ID_RE = re.compile(r"/explore/([a-f0-9]{24})")
_LIKE_COUNT_RE = re.compile(r"([\d.]+)\s*[万wk]?")


def _parse_like_count(text: str) -> int:
    """Parse a like count string like '1.2万', '358', '1.2k' into an integer."""
    if not text:
        return 0
    text = text.strip()
    m = _LIKE_COUNT_RE.match(text)
    if not m:
        return 0
    try:
        num = float(m.group(1))
        if "万" in text or "w" in text.lower():
            return int(num * 10000)
        if "k" in text.lower():
            return int(num * 1000)
        return int(num)
    except (ValueError, TypeError):
        return 0


class XiaohongshuCollector(BaseCollector):
    """Collector for Xiaohongshu (小红书) via Playwright-driven web search.

    Searches via the web interface and extracts note card data from the DOM.
    Requires a valid cookie for authenticated access.

    Constructor args:
        cookie: Raw cookie string from browser (optional — skips collection if empty).
        keyword_filter: Optional keyword filter for post-processing results.
    """

    def __init__(
        self,
        cookie: str = "",
        keyword_filter: KeywordFilter | None = None,
    ):
        self._cookie = cookie
        self._filter = keyword_filter
        self._request_count = 0
        self._seen_ids: set[str] = set()

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect notes from Xiaohongshu search.

        Args:
            source_config: Dict with keys:
                - identifier: "search:{keyword}" format
                - hot_limit: Max notes to fetch (default 20)

        Returns:
            List of CollectedPost, empty on any failure.
        """
        if not self._cookie:
            logger.debug("Xiaohongshu: no cookie configured, skipping collection")
            return []

        if not _HAS_PLAYWRIGHT:
            logger.warning("Xiaohongshu: Playwright not installed, skipping collection")
            return []

        if self._request_count >= _MAX_REQUESTS_PER_RUN:
            logger.info("Xiaohongshu: max requests per run reached, skipping")
            return []

        identifier = source_config.get("identifier", "")
        if not identifier.startswith("search:"):
            logger.warning(f"Xiaohongshu: unknown identifier format: {identifier}")
            return []

        keyword = identifier[len("search:"):]
        if not keyword:
            logger.warning("Xiaohongshu: empty search keyword")
            return []

        hot_limit = source_config.get("hot_limit", 20)

        try:
            notes = await self._search_keyword(keyword, hot_limit)
            self._request_count += 1

            # Apply keyword filter
            if self._filter:
                notes = [
                    n for n in notes
                    if self._filter.should_keep(f"{n.title} {n.content}")
                ]

            logger.info(
                f"Xiaohongshu/search:{keyword}: {len(notes)} notes collected"
            )
            return notes

        except Exception as e:
            logger.warning(f"Xiaohongshu search failed for '{keyword}': {e}")
            return []

    async def _search_keyword(
        self, keyword: str, limit: int
    ) -> list[CollectedPost]:
        """Execute a single keyword search and extract note cards."""
        url = (
            f"https://www.xiaohongshu.com/search_result"
            f"?keyword={quote(keyword)}&source=web_search_result_notes"
        )

        browser = None
        try:
            p = await async_playwright().__aenter__()
            try:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    ),
                    viewport={"width": 1280, "height": 800},
                    locale="zh-CN",
                )

                # Set cookies
                if self._cookie:
                    await self._set_cookies(context)

                page = await context.new_page()

                # Navigate to search page
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)

                # Wait for note cards to render
                try:
                    await page.wait_for_selector(
                        'section.note-item, div[class*="note-item"], a[class*="cover"]',
                        timeout=15000,
                    )
                except Exception:
                    logger.debug(
                        f"Xiaohongshu: note cards did not appear for '{keyword}', "
                        "page may require login or layout changed"
                    )
                    return []

                # Brief wait for additional cards to load
                await asyncio.sleep(2)

                # Extract note cards
                notes = await self._extract_notes(page, keyword, limit)

                # Rate limiting delay
                delay = random.uniform(_MIN_DELAY_S, _MAX_DELAY_S)
                await asyncio.sleep(delay)

                return notes

            finally:
                if browser:
                    await browser.close()
                await p.__aexit__(None, None, None)

        except Exception as e:
            logger.warning(f"Xiaohongshu Playwright session failed: {e}")
            return []

    async def _set_cookies(self, context) -> None:
        """Parse and set cookies on the browser context."""
        try:
            cookies = []
            for part in self._cookie.split(";"):
                part = part.strip()
                if "=" not in part:
                    continue
                name, _, value = part.partition("=")
                cookies.append({
                    "name": name.strip(),
                    "value": value.strip(),
                    "domain": ".xiaohongshu.com",
                    "path": "/",
                })
            if cookies:
                await context.add_cookies(cookies)
        except Exception as e:
            logger.debug(f"Xiaohongshu: cookie parsing failed: {e}")

    async def _extract_notes(
        self, page, keyword: str, limit: int
    ) -> list[CollectedPost]:
        """Extract note data from the search results page DOM."""
        results: list[CollectedPost] = []

        try:
            # Try multiple possible selectors for note cards
            cards = await page.query_selector_all('section.note-item')
            if not cards:
                cards = await page.query_selector_all('div[class*="note-item"]')
            if not cards:
                cards = await page.query_selector_all('a[class*="cover"]')
            if not cards:
                logger.debug(
                    f"Xiaohongshu: no note cards found for '{keyword}'"
                )
                return []

            for card in cards[:limit]:
                try:
                    note = await self._parse_note_card(card, keyword)
                    if note and note.source_id not in self._seen_ids:
                        self._seen_ids.add(note.source_id)
                        results.append(note)
                except Exception as e:
                    logger.debug(f"Xiaohongshu: failed to parse note card: {e}")
                    continue

        except Exception as e:
            logger.debug(f"Xiaohongshu: DOM extraction failed: {e}")

        return results

    async def _parse_note_card(
        self, card, keyword: str
    ) -> CollectedPost | None:
        """Parse a single note card element into a CollectedPost."""
        # Extract note ID from any link in the card
        note_id = None
        try:
            link = await card.query_selector("a[href*='/explore/']")
            if link:
                href = await link.get_attribute("href") or ""
                m = _NOTE_ID_RE.search(href)
                if m:
                    note_id = m.group(1)

            # Fallback: try the card itself if it's a link
            if not note_id:
                href = await card.get_attribute("href") or ""
                m = _NOTE_ID_RE.search(href)
                if m:
                    note_id = m.group(1)

            # Fallback: try data attributes
            if not note_id:
                note_id = await card.get_attribute("data-note-id") or ""

            if not note_id:
                # Try to extract from any link
                all_links = await card.query_selector_all("a")
                for a in all_links:
                    href = await a.get_attribute("href") or ""
                    m = _NOTE_ID_RE.search(href)
                    if m:
                        note_id = m.group(1)
                        break
        except Exception:
            pass

        if not note_id:
            return None

        # Extract title
        title = ""
        try:
            for sel in [
                'a.title span', 'span.title', 'div.title',
                'a[class*="title"]', 'p[class*="title"]',
                'div[class*="content"] a',
            ]:
                el = await card.query_selector(sel)
                if el:
                    title = (await el.inner_text() or "").strip()
                    if title:
                        break
        except Exception:
            pass

        # Extract content/description snippet
        content = ""
        try:
            for sel in [
                'span[class*="desc"]', 'div[class*="desc"]',
                'p[class*="content"]', 'div[class*="content"]',
            ]:
                el = await card.query_selector(sel)
                if el:
                    content = (await el.inner_text() or "").strip()
                    if content:
                        break
        except Exception:
            pass

        # Use title as content fallback
        if not content:
            content = title

        # Extract author
        author = ""
        try:
            for sel in [
                'span.author', 'a.author', 'span[class*="author"]',
                'div[class*="author"] span', 'a[class*="name"]',
                'span[class*="name"]',
            ]:
                el = await card.query_selector(sel)
                if el:
                    author = (await el.inner_text() or "").strip()
                    if author:
                        break
        except Exception:
            pass

        # Extract like count
        like_count = 0
        try:
            for sel in [
                'span.like-wrapper span.count',
                'span[class*="like"] span[class*="count"]',
                'span[class*="like"]',
                'div[class*="interact"] span',
            ]:
                el = await card.query_selector(sel)
                if el:
                    text = (await el.inner_text() or "").strip()
                    if text:
                        like_count = _parse_like_count(text)
                        break
        except Exception:
            pass

        return CollectedPost(
            source="xiaohongshu",
            source_id=f"xhs_{note_id}",
            community=f"search:{keyword}",
            language="zh",
            title=title or f"小红书笔记 {note_id[:8]}",
            content=content or title or "",
            top_comments=[],
            url=f"https://www.xiaohongshu.com/explore/{note_id}",
            score=like_count,
            num_comments=0,
            author=author,
            posted_at=time.time(),  # Search results don't show timestamps
            metadata_extra={
                "like_count": like_count,
                "search_keyword": keyword,
            },
        )
