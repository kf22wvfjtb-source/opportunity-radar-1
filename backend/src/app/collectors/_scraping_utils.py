"""Shared utilities for scraping-based collectors."""

import asyncio
import logging
import random
import re

from playwright.async_api import async_playwright, Browser
from playwright_stealth import Stealth

_stealth = Stealth()

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 OPR/116.0.0.0",
]

# Module-level shared browser state
_playwright_instance = None
_browser: Browser | None = None
_browser_lock = asyncio.Lock()


async def _ensure_browser() -> Browser:
    """Launch or return the shared Chromium browser instance."""
    global _playwright_instance, _browser
    async with _browser_lock:
        if _browser is None or not _browser.is_connected():
            _playwright_instance = await async_playwright().start()
            _browser = await _playwright_instance.chromium.launch(headless=True)
            logger.info("Playwright browser launched")
        return _browser


async def cleanup_browser() -> None:
    """Close the shared browser and Playwright instance. Call on app shutdown."""
    global _playwright_instance, _browser
    async with _browser_lock:
        if _browser is not None:
            await _browser.close()
            _browser = None
        if _playwright_instance is not None:
            await _playwright_instance.stop()
            _playwright_instance = None
            logger.info("Playwright browser closed")


def get_scraping_headers() -> dict:
    """Return realistic browser headers with a random User-Agent."""
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
    }


def detect_captcha_or_block(html: str) -> bool:
    """Detect common anti-bot markers in HTML response.

    Uses a two-tier approach:
    - Small pages (<50KB) with ANY marker → likely a challenge/block page
    - Large pages (>=50KB) → only blocked if <title> indicates a challenge page,
      since real content pages may incidentally contain words like "captcha"
    """
    if not html:
        return True

    html_lower = html.lower()

    # For large pages, only check the <title> tag — the body likely has real content
    if len(html) >= 50_000:
        title_match = re.search(r"<title[^>]*>(.*?)</title>", html_lower, re.DOTALL)
        if title_match:
            title = title_match.group(1).strip()
            block_titles = ["just a moment", "access denied", "blocked", "attention required"]
            return any(bt in title for bt in block_titles)
        return False

    # For small pages, check full HTML for markers
    markers = [
        "captcha",
        "recaptcha",
        "cf-browser-verification",
        "challenge-platform",
        "Access Denied",
        "blocked",
        "rate limit",
        "Please verify you are a human",
        "Enable JavaScript and cookies",
        "Just a moment...",
    ]
    return any(marker.lower() in html_lower for marker in markers)


def strip_html_tags(html: str) -> str:
    """Remove HTML tags and collapse whitespace."""
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


async def fetch_page(
    url: str,
    max_retries: int = 2,
    delay_range: tuple[float, float] = (2.0, 5.0),
    wait_until: str = "domcontentloaded",
    extra_wait: float = 3.0,
) -> str | None:
    """Fetch a page using Playwright with retry logic and anti-bot detection.

    Returns the HTML content or None on failure.
    """
    browser = await _ensure_browser()

    for attempt in range(max_retries + 1):
        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
        )
        page = await context.new_page()
        await _stealth.apply_stealth_async(page)
        try:
            if attempt > 0:
                delay = random.uniform(*delay_range)
                await asyncio.sleep(delay)

            await page.goto(url, wait_until=wait_until, timeout=30000)
            # Allow extra time for JS rendering after initial load
            if extra_wait > 0:
                await page.wait_for_timeout(int(extra_wait * 1000))
            html = await page.content()

            if detect_captcha_or_block(html):
                logger.warning(f"Anti-bot detection triggered for {url} (attempt {attempt + 1})")
                if attempt < max_retries:
                    continue
                return None

            return html

        except Exception as e:
            logger.warning(f"Failed to fetch {url} (attempt {attempt + 1}): {e}")
            if attempt < max_retries:
                continue
            return None
        finally:
            await context.close()

    return None
