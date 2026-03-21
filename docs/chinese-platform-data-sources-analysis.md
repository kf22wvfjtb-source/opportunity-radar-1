# Chinese Tech/Developer/Entrepreneur Platform Data Sources Analysis

> Research Date: 2026-02-27
> Purpose: Evaluate Chinese community platforms as data sources for product opportunity discovery

---

## Executive Summary

This document evaluates 15+ Chinese tech/developer/entrepreneur platforms for programmatic data collection to discover product pain points and opportunities. Platforms are rated on **data quality**, **technical feasibility**, and **cost/risk**.

### Top Recommendations (Tier 1 - Start Here)

| Platform | Why | Method |
|----------|-----|--------|
| **V2EX** | Official API, rich developer pain points | API (free, 600 req/hr) |
| **GitHub Trending (Chinese)** | Official API, structured data | GitHub API (free tier) |
| **少数派 (sspai)** | Official RSS feed, curated quality content | RSS (`sspai.com/feed`) |
| **掘金 (Juejin)** | Large dev community, reverse-engineered API | Unofficial API |
| **RSSHub (meta-source)** | Aggregates 10+ Chinese platforms via RSS | Self-hosted RSS |

### Tier 2 - Moderate Effort

| Platform | Why | Method |
|----------|-----|--------|
| **即刻 (Jike)** | Maker/entrepreneur discussions | Unofficial SDK |
| **知乎 (Zhihu)** | Deep Q&A on pain points | RSSHub + cookies |
| **豆瓣小组 (Douban Groups)** | Interest-based complaints/discussions | Scraping + unofficial API |
| **SegmentFault** | Developer Q&A, structured | Scraping |
| **Telegram 中文群组** | Real-time discussions | Official Bot API / MTProto |

### Tier 3 - High Effort / Limited Value

| Platform | Why Deprioritize |
|----------|-----------------|
| **小红书 (Xiaohongshu)** | Heavy anti-scraping, API is merchant-only |
| **微信公众号 (WeChat)** | Walled garden, aggressive bot detection |
| **酷安 (Coolapk)** | Niche (Android only), no official API |
| **吾爱破解 (52pojie)** | Niche (reverse engineering), Discuz forum |
| **竹白 (Zhubai)** | **Shutting down March 2025** |

---

## Detailed Platform Analysis

---

### 1. V2EX (v2ex.com)

**What it is**: Premier Chinese developer/tech forum. Nodes cover programming, startup ideas, job complaints, tool recommendations, and daily tech frustrations.

**Content value for opportunity discovery**: ★★★★★
- Developers openly discuss pain points, tool frustrations, and "I wish X existed" posts
- Active nodes: `create` (创意), `programmer` (程序员), `apple`, `share` (分享发现), `qna` (问与答)
- Posts are often direct requests for solutions or complaints about existing tools

**API Availability**: Official API v2.0 Beta
- **URL**: https://v2ex.com/help/api
- **Auth**: Personal Access Token (Bearer token in Authorization header)
- **Base URL**: `https://www.v2ex.com/api/v2/`
- **Rate limit**: 600 requests/hour per IP (was 120/hr in v1)
- **Cost**: Free
- **Endpoints**: Topics (by node, latest, hot), replies, nodes, notifications, member info
- **Response format**: JSON

**Technical implementation**:
```
GET /api/v2/nodes/{node_name}/topics
Authorization: Bearer {personal_access_token}
```

**Rate limit headers**: `X-Rate-Limit-Limit`, `X-Rate-Limit-Reset`, `X-Rate-Limit-Remaining`

**RSSHub support**: Yes - `/v2ex/topics/latest` and per-node feeds

**Legal/ToS**: Low risk. Public forum with official API. Respect rate limits.

**Recommendation**: **IMPLEMENT FIRST**. Best ratio of data quality to implementation effort.

---

### 2. 即刻 (Jike / okjike.com)

**What it is**: Interest-based social app extremely popular with Chinese makers, indie hackers, and entrepreneurs. Think "Chinese Twitter for builders."

**Content value for opportunity discovery**: ★★★★★
- Topics like "独立开发者" (indie dev), "产品经理" (product manager), "效率工具" (productivity tools)
- Users actively share what they're building, what problems they face
- High concentration of startup/product discussions

**API Availability**: No official public API
- **Unofficial SDKs available**:
  - `jike-skill` (Python pip package) - QR login, feed, posts, comments, search
  - `jike-sdk-go` (Go SDK)
  - `Jike-Bus` (Node.js SDK)
  - `Jike Metro` (Python SDK, older)
- **Auth**: QR code scan required (no username/password login for API)
- **Rate limit**: Undocumented, but aggressive use triggers blocks
- **Cost**: Free (unofficial)

**Technical challenges**:
- QR code authentication flow requires manual scan initially
- Session tokens can be persisted after initial auth
- API endpoints are reverse-engineered and may change without notice

**RSSHub support**: Yes - user posts can be converted to RSS with user ID

**Legal/ToS**: Medium risk. Unofficial API usage violates ToS. No personal data collection.

**Recommendation**: **HIGH VALUE, implement second batch**. The maker/entrepreneur signal is extremely strong. Use `jike-skill` Python package for quickest integration.

---

### 3. 小红书 (Xiaohongshu / RED)

**What it is**: Lifestyle/review platform with 300M+ users. Content includes product reviews, complaints, tutorials, and recommendations.

**Content value for opportunity discovery**: ★★★★☆
- Rich user complaints about products (skincare, tech gadgets, apps, lifestyle products)
- "种草" (seeding/recommending) and "避雷" (warning against) posts are gold mines
- More consumer-focused than developer-focused

**API Availability**: Official API exists BUT is merchant/e-commerce only
- **Official Open Platform**: https://open.xiaohongshu.com
- **Purpose**: Product management, order management, logistics for merchants
- **NOT available for**: Content scraping, user post access, search
- **Requires**: Business registration, merchant account

**Scraping feasibility**: DIFFICULT
- Heavy anti-scraping measures:
  - Encrypted `x-mns` parameter (514 characters, 6 encryption processes)
  - Dynamic User-Agent validation
  - Request signature requirements
  - IP-based rate limiting and blocking
- Third-party scraping tools exist on GitHub (`Spider_XHS`) but require constant maintenance
- Multiple open-source scrapers available but frequently break

**RSSHub support**: Limited routes available

**Legal/ToS**: HIGH RISK. Xiaohongshu actively pursues legal action against scrapers. China's Personal Information Protection Law applies. Content is user-generated with privacy expectations.

**Recommendation**: **DEPRIORITIZE**. High effort, high legal risk. If needed, use RSSHub routes for limited public content only.

---

### 4. 知乎 (Zhihu)

**What it is**: China's largest Q&A platform (similar to Quora). Deep, long-form discussions on tech, products, career, and life.

**Content value for opportunity discovery**: ★★★★☆
- Questions like "有什么好用的XX软件" (what good XX software exists) directly reveal needs
- Answers often detail pain points with existing solutions
- Topics span tech, productivity, entrepreneurship, career
- High-quality, thoughtful content

**API Availability**: No official public API (closed their developer platform years ago)
- **Unofficial libraries**: `zhihu-api` (Python) - reverse-engineered
- **Auth**: Requires cookies (z_c0 cookie from logged-in session)
- **Endpoints**: User info, questions, answers, topics, search
- **Anti-scraping**: Moderate - requires valid cookies, rate limiting, occasional CAPTCHAs

**RSSHub support**: Yes, BUT since July 2024 most routes without login cannot retrieve full text. Must set `ZHIHU_COOKIES` environment variable with `z_c0` cookie.

**Legal/ToS**: Medium-high risk. Zhihu has filed lawsuits against scrapers. Their ToS prohibits automated data collection.

**Recommendation**: **USE VIA RSSHUB with cookies**. Don't build a custom scraper. Focus on specific topics/questions related to tools, productivity, and software pain points.

---

### 5. 少数派 (sspai.com)

**What it is**: Curated tech/productivity review platform. High-quality articles about apps, workflows, and digital tools.

**Content value for opportunity discovery**: ★★★★☆
- Professional reviews of productivity tools, apps, workflows
- "我的效率工具箱" (my productivity toolbox) type articles reveal tool gaps
- Users describe problems and how they solved them (= opportunity signals)
- Community section has discussions about tool wishes

**API Availability**: No official API
- **RSS Feed**: Official at `https://sspai.com/feed` (does NOT provide full text since ~2022)
- **RSSHub support**: Yes, with routes for articles by tag

**Scraping feasibility**: Moderate
- Standard web pages, no heavy anti-scraping
- Content is article-based (not UGC forum), easier to parse
- GitHub has unofficial client code for reference

**Legal/ToS**: Low-medium risk. Content is editorial/published articles. RSS feed is officially provided, suggesting openness to syndication.

**Recommendation**: **IMPLEMENT EARLY**. RSS feed makes this trivial. Supplement with RSSHub for tag-based filtering. Focus on articles tagged with productivity, tools, apps.

---

### 6. 36氪 (36kr.com)

**What it is**: China's leading startup/tech media (like TechCrunch). Covers startups, funding, product launches, and industry analysis.

**Content value for opportunity discovery**: ★★★☆☆
- Good for understanding market trends and what's being built
- Less useful for individual user pain points
- Startup coverage reveals gaps and opportunities in markets
- "最前线" (front line) section covers new product launches

**API Availability**: No official public API
- **Internal API endpoints discovered**:
  - `https://36kr.com/api/search-column/mainsite?per_page=20&page=1`
  - Supports pagination, up to 300 items per page
- **Anti-scraping**: AJAX-based dynamic loading, but API endpoints are accessible

**Scraping feasibility**: Moderate
- Well-documented by Chinese developer community (many Scrapy tutorials)
- API endpoints return JSON directly
- No heavy anti-bot measures reported

**RSSHub support**: Yes - multiple routes for different sections

**Legal/ToS**: Medium risk. News content has copyright. Use for analysis/signals only, don't republish.

**Recommendation**: **GOOD SUPPLEMENTARY SOURCE**. Use RSSHub for monitoring. Internal API for deeper data collection if needed.

---

### 7. 酷安 (coolapk.com)

**What it is**: Chinese Android app review/discussion community. Users discuss apps, Android customization, and mobile tech.

**Content value for opportunity discovery**: ★★★☆☆
- App reviews contain specific pain points and feature requests
- "应用集" (app collections) reveal tool gaps
- Discussions about alternative apps = opportunity signals
- Limited to Android/mobile ecosystem

**API Availability**: No official public API for content
- **Developer Center**: `developer.coolapk.com` exists but for app publishers only
- **Unofficial API collection**: GitHub `Coolapk-API-Collect` documents reverse-engineered endpoints
  - Base URL: `https://api.coolapk.com/v6/`
  - Unified HTTP headers required
  - Endpoints for feed, apps, comments, user data
- **Python scraper**: `CoolapkUserStats` available on GitHub

**RSSHub support**: Yes - routes for app updates, user feeds

**Legal/ToS**: Medium risk. Unofficial API usage. Community projects note "for learning only."

**Recommendation**: **LOW PRIORITY**. Niche (Android only). Use RSSHub if mobile app pain points are relevant to your product scope.

---

### 8. 吾爱破解 (52pojie.cn)

**What it is**: Software reverse engineering and security forum. Built on Discuz (classic PHP forum). Users discuss software tools, security, and share technical knowledge.

**Content value for opportunity discovery**: ★★★☆☆
- "精品软件" section reveals what tools people actually use
- "脱壳破解" discussions indirectly reveal software limitations
- Tool recommendations and alternatives
- Less about building products, more about using/breaking them

**API Availability**: No API
- Built on **Discuz** forum software
- Has CAPTCHA on login (CAPTCHA cracking projects exist on GitHub)
- Standard forum HTML structure

**Scraping feasibility**: Moderate
- Discuz forums have predictable URL structures
- Requires login for some sections
- CAPTCHA is a barrier for automated access
- RSS may be available for some forum sections (Discuz supports RSS natively)

**RSSHub support**: Limited - requests have been made but implementation status unclear

**Legal/ToS**: Medium risk. Forum explicitly states content is for "learning and research only."

**Recommendation**: **LOW PRIORITY**. Niche audience. If included, focus on "精品软件区" for tool discovery signals.

---

### 9. 掘金 (juejin.cn)

**What it is**: Major Chinese developer community (owned by ByteDance). Technical articles, tutorials, and discussions.

**Content value for opportunity discovery**: ★★★★☆
- Developers share tool recommendations, workflow improvements
- "沸点" (boiling point) feature = short-form developer discussions (pain points!)
- Technical articles often start with "the problem I was solving"
- Large community: millions of registered developers

**API Availability**: No official public API
- **Reverse-engineered endpoints**:
  - `https://api.juejin.cn/recommend_api/v1/article/recommend_all_feed`
  - Requires `X-Agent` header
  - Returns JSON with article metadata
- **GitHub collections**: `juejin-api` documents web endpoints
- **Spider projects**: Can collect 100K+ articles

**Scraping feasibility**: Moderate
- API endpoints are well-documented by community
- Headers required but straightforward
- No heavy anti-scraping (as of latest reports)

**RSSHub support**: Yes - routes for columns, topics, trending

**Legal/ToS**: Medium risk. ByteDance-owned platform. Their ToS prohibits unauthorized scraping.

**Recommendation**: **IMPLEMENT IN SECOND BATCH**. Good developer pain point data, especially from "沸点" (short posts). Use RSSHub routes first, then consider direct API access.

---

### 10. 竹白 (zhubai.love)

**What it is**: Chinese newsletter platform (similar to Substack). Used by indie creators, tech writers.

**Content value for opportunity discovery**: ★★★☆☆ (was higher)
- Newsletter writers often analyze market gaps and opportunities
- Tech/product focused newsletters had great signal

**API Availability**: N/A - **PLATFORM IS SHUTTING DOWN**
- **March 1, 2025**: Read-only mode, no new content
- **March 31, 2025**: Complete shutdown, all data deleted
- Web, API, and image CDN have been archived by Save The Web Project (Archiveteam)

**Recommendation**: **DO NOT IMPLEMENT**. Platform is dead. Archived data may be available from Archiveteam for historical analysis if needed.

---

### 11. SegmentFault (segmentfault.com)

**What it is**: Chinese developer Q&A community (similar to Stack Overflow). ~7M registered users. Backed by major tech companies.

**Content value for opportunity discovery**: ★★★☆☆
- Q&A format directly captures developer problems
- Questions reveal what tools/libraries are lacking
- Less "opinion" content, more "how to solve X" content
- Structured tags make topic filtering easy

**API Availability**: No documented public API
- Website uses standard web architecture
- No heavy anti-scraping measures reported

**Scraping feasibility**: Moderate
- Standard HTML pages with structured content
- Tags and categories make targeted scraping straightforward

**RSSHub support**: Likely available but not prominently documented

**Legal/ToS**: Low-medium risk. Q&A content is publicly accessible.

**Recommendation**: **SUPPLEMENTARY SOURCE**. Good for structured developer Q&A pain points. Implement after primary sources.

---

### 12. GitHub Trending (Chinese repos/discussions)

**What it is**: GitHub's trending page filtered by Chinese language/repos. GitHub Discussions in Chinese repos.

**Content value for opportunity discovery**: ★★★★☆
- Trending Chinese repos reveal what problems developers are solving
- Issues/Discussions contain feature requests and bug reports = pain points
- README descriptions often state "because X doesn't exist, I built Y"

**API Availability**: Official GitHub API (REST + GraphQL)
- **Trending**: No official API, but third-party APIs exist
  - `github-trending-api` supports `spoken_language_code` parameter for Chinese
  - OSS Insight provides trending repo data
- **Issues/Discussions**: Full GitHub API support
  - GraphQL API for Discussions
  - REST API for Issues, search
- **Auth**: GitHub Personal Access Token
- **Rate limit**: 5,000 req/hr (authenticated), 60 req/hr (unauthenticated)
- **Cost**: Free

**Implementation approach**:
1. Use `gh api` or GitHub REST API to search for trending Chinese repos
2. Monitor issues/discussions in popular Chinese tool repos
3. Search API: `q=language:zh pain+point+tool`

**Legal/ToS**: LOW risk. Official API with clear terms.

**Recommendation**: **IMPLEMENT EARLY**. Official API, structured data, clear pain point signals from Issues.

---

### 13. 微信公众号 (WeChat Official Accounts)

**What it is**: WeChat's publishing platform. Millions of accounts publish articles on every topic. Key source for Chinese tech/startup content.

**Content value for opportunity discovery**: ★★★★★ (content quality is excellent)
- Many high-quality tech/startup accounts
- In-depth analysis of markets and products
- BUT this is a **walled garden**

**API Availability**: Official API for account owners only
- WeChat Official Account Platform provides APIs for managing YOUR OWN account
- No API for reading OTHER accounts' content
- **Apify's WeChat scraper**: Deprecated as of August 2024

**Scraping feasibility**: EXTREMELY DIFFICULT
- WeChat actively detects and bans bots
- Content is inside the WeChat ecosystem (not standard web)
- Blocks data center proxies and public proxies
- Requires WeChat authentication
- Articles can be accessed via `mp.weixin.qq.com` URLs but are hard to discover programmatically

**Workarounds**:
- Sogou WeChat Search (`weixin.sogou.com`) - indexes public account articles
- WeChat Reading (微信读书) - some content accessible
- Manual curation + RSS via third-party tools

**RSSHub support**: Very limited. WeChat actively blocks RSS conversion attempts.

**Legal/ToS**: HIGH risk. Tencent aggressively enforces against scraping.

**Recommendation**: **DO NOT BUILD SCRAPER**. Instead, use Sogou WeChat Search manually or via RSSHub for specific high-value accounts. Consider curating a list of key accounts and using their published article links.

---

### 14. Telegram 中文群组

**What it is**: Telegram groups and channels used by Chinese tech/crypto/startup communities. Active discussions in real-time.

**Content value for opportunity discovery**: ★★★☆☆
- Real-time discussions about tools and products
- Crypto/Web3 heavy (may not be relevant)
- Some tech/indie dev groups have good signal
- Signal-to-noise ratio varies greatly by group

**API Availability**: Official APIs available
- **Bot API**: Create bots that can be added to groups, read messages
  - Well-documented, free
  - Bot must be manually added to each group
  - Cannot programmatically discover or join groups
- **MTProto API** (via Telethon/Pyrogram):
  - Full access to Telegram capabilities
  - Can join public groups, read history
  - `Telethon` (Python) is the gold standard
  - Requires Telegram API credentials (api_id, api_hash from my.telegram.org)

**Implementation approach**:
1. Curate list of relevant Chinese tech groups/channels
2. Use Telethon to join and monitor public channels
3. Focus on channels, not private groups (ethical + practical)

**Legal/ToS**: Low-medium risk. Public channels are fair game. Private groups require consent.

**Recommendation**: **IMPLEMENT IF RELEVANT**. Good for real-time signals. Use Telethon with a curated channel list.

---

### 15. 豆瓣小组 (Douban Groups)

**What it is**: Interest-based discussion groups on Douban. Covers every topic from tech to lifestyle.

**Content value for opportunity discovery**: ★★★☆☆
- Some tech/productivity groups have discussions about tool needs
- "数字生活" (digital life) groups discuss app preferences
- More lifestyle-oriented than developer-oriented
- Long-form discussion format

**API Availability**: Official API CLOSED
- Douban shut down their public API years ago
- **Unofficial API endpoints still work**:
  - `https://api.douban.com/v2/group/:group_id/members`
  - Pagination supported (100 items per request)
- **Scraping tools**: Multiple GitHub projects (`Douban-Crawler`, `douban_group_spy`)
  - Requires cookies (dbcl2 cookie from logged-in session)

**RSSHub support**: Yes - routes for groups, lists, movies, books

**Legal/ToS**: Medium risk. API was officially closed, suggesting Douban does not want programmatic access.

**Recommendation**: **LOW PRIORITY**. Use RSSHub for monitoring specific groups. Don't build custom scraper unless Douban groups are core to your use case.

---

### 16. 创业邦 (Cyzone) & Other Startup Media

**What it is**: Startup/VC media platform. Covers entrepreneurship, funding, product launches.

**Content value for opportunity discovery**: ★★★☆☆
- Market trend analysis and startup coverage
- Less user pain points, more industry-level opportunities
- Good for understanding what's being funded/built

**API Availability**: No public API
- Internal API endpoints exist but undocumented
- Data services available through their Ruishou Analytics platform (paid, enterprise)

**Recommendation**: **USE RSS/RSSHub for monitoring**. Not worth building a custom collector.

---

## Meta-Source: RSSHub (rsshub.app)

**What it is**: An open-source RSS feed generator that creates RSS feeds for websites that don't natively support them. Supports 1000+ websites including many Chinese platforms.

**Why it matters**: RSSHub is the **single most important tool** for this project. It provides a unified RSS interface to many Chinese platforms that lack APIs.

**Supported Chinese platforms relevant to this project**:

| Platform | RSSHub Route | Notes |
|----------|-------------|-------|
| V2EX | `/v2ex/topics/latest` | Full support |
| 即刻 (Jike) | `/jike/user/:id` | User posts |
| 知乎 (Zhihu) | `/zhihu/hot`, `/zhihu/topic/:id` | Needs ZHIHU_COOKIES for full text since July 2024 |
| 少数派 | `/sspai/matrix` | Articles, matrix section |
| 掘金 | `/juejin/trending/:category` | Trending, columns |
| 豆瓣 | `/douban/group/:id` | Groups, subjects |
| 36氪 | `/36kr/newsflashes` | News, latest |
| 酷安 | `/coolapk/tuwen` | Feed, apps |
| 小红书 | Limited | Some routes available |
| 微信公众号 | Very limited | WeChat blocks aggressively |

**Deployment**: Self-hosted (Docker) recommended for reliability
```bash
docker run -d --name rsshub -p 1200:1200 diygod/rsshub
```

**Recommendation**: **DEPLOY RSSHUB FIRST** as a unified data collection layer. Then build platform-specific collectors only where RSSHub coverage is insufficient.

---

## Legal & Compliance Summary (China-Specific)

### Key Laws

1. **个人信息保护法 (PIPL)** - Personal Information Protection Law
   - Collecting personal information requires consent
   - "Public data" does NOT mean "free to use" - original purpose must be respected
   - Violation can result in fines up to 5% of annual revenue

2. **数据安全法 (DSL)** - Data Security Law
   - Data processing activities must not endanger national security
   - Important data requires security assessment

3. **网络安全法 (CSL)** - Cybersecurity Law
   - Prohibits unauthorized access to computer systems
   - Scraping that bypasses security measures may violate this law

4. **反不正当竞争法** - Anti-Unfair Competition Law
   - Using scraped data for competitive purposes may violate this law

### Practical Guidelines

- **DO**: Use official APIs, RSS feeds, and publicly available data
- **DO**: Respect robots.txt and rate limits
- **DO**: Focus on aggregate trends, not individual user data
- **DON'T**: Collect personal information (names, emails, phone numbers)
- **DON'T**: Bypass CAPTCHAs or authentication systems
- **DON'T**: Republish or resell scraped content
- **DON'T**: Store data longer than necessary for analysis

---

## Implementation Priority & Roadmap

### Phase 1: Quick Wins (Week 1-2)
| Source | Method | Effort | Value |
|--------|--------|--------|-------|
| V2EX | Official API v2 | Low | High |
| 少数派 (sspai) | RSS feed | Very Low | Medium-High |
| GitHub Trending (Chinese) | GitHub API | Low | High |
| RSSHub (self-hosted) | Docker deployment | Low | Very High (meta) |

### Phase 2: High-Value Additions (Week 3-4)
| Source | Method | Effort | Value |
|--------|--------|--------|-------|
| 即刻 (Jike) | jike-skill Python SDK | Medium | Very High |
| 掘金 (Juejin) | RSSHub + reverse API | Medium | High |
| 知乎 (Zhihu) | RSSHub with cookies | Medium | High |
| 36氪 (36kr) | RSSHub | Low | Medium |

### Phase 3: Supplementary (Week 5+)
| Source | Method | Effort | Value |
|--------|--------|--------|-------|
| Telegram 中文群组 | Telethon | Medium | Medium |
| 豆瓣小组 (Douban) | RSSHub | Low | Low-Medium |
| SegmentFault | Scraping | Medium | Medium |
| 酷安 (Coolapk) | RSSHub | Low | Low |

### Do Not Implement
| Source | Reason |
|--------|--------|
| 小红书 (Xiaohongshu) | Heavy anti-scraping, API merchant-only, legal risk |
| 微信公众号 (WeChat) | Walled garden, aggressive bot detection, high legal risk |
| 竹白 (Zhubai) | Platform shut down in March 2025 |
| 吾爱破解 (52pojie) | Niche, CAPTCHA barriers, low opportunity signal |

---

## Cost Estimate

| Item | Cost |
|------|------|
| V2EX API | Free |
| GitHub API | Free (5,000 req/hr) |
| 少数派 RSS | Free |
| RSSHub self-hosted | Free (hosting costs only: ~$5-10/mo VPS) |
| 即刻 unofficial SDK | Free |
| Telegram API | Free |
| Zhihu cookies maintenance | Free but manual |
| **Total monthly cost** | **~$5-10 (hosting only)** |

---

## Architecture Note

The existing project already has a `base.py` collector pattern and a `reddit_collector.py` implementation. New collectors should follow the same pattern:

```
backend/src/app/collectors/
├── base.py              # Base collector class
├── keyword_filter.py    # Keyword filtering logic
├── reddit_collector.py  # Existing Reddit implementation
├── v2ex_collector.py    # NEW: V2EX API collector
├── rss_collector.py     # NEW: Generic RSS/RSSHub collector
├── github_collector.py  # NEW: GitHub trending/issues collector
├── jike_collector.py    # NEW: Jike unofficial API collector
└── juejin_collector.py  # NEW: Juejin collector
```

The RSS collector should be generic enough to handle sspai, 36kr, Juejin, Douban, and any other RSSHub-powered source through configuration rather than code.
