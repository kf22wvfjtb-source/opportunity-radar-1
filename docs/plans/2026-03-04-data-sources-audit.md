# Data Sources Audit Report

Date: 2026-03-04

## Overview

Total collectors: 25 (10 registered, 15 unregistered)
Active data in DB: ~1,126 raw posts across 8 working sources

---

## Part 1: Registered Collectors (10)

### 1. Reddit

- **Status**: NOT WORKING - API keys not configured
- **Collected**: 0 posts
- **Sources configured**: 8 active subreddits (SaaS, startups, Entrepreneur, webdev, selfhosted, macapps, androidapps, ProductManagement)
- **Config**: hot_limit=50/30, new_limit=30/20
- **API**: PRAW (Reddit OAuth)
- **Language**: EN
- **Keyword filter**: en_filter (negative only)

**Issues**:
1. `reddit_client_id` and `reddit_client_secret` are empty — collector never registered in pipeline
2. PRAW is a synchronous library, will block the async event loop when actually running
3. 8 subreddit sources configured but producing zero data

**Recommendations**:
- Configure Reddit API credentials to activate
- Consider wrapping PRAW calls in `asyncio.to_thread()` to avoid blocking
- Alternatively, consider Lemmy as a free, no-auth Reddit replacement

---

### 2. Hacker News

- **Status**: Working
- **Collected**: 316 posts (2026-03-01 ~ 03-04)
- **Sources configured**: topstories (active, hot_limit=50), askstories (active, hot_limit=30), showstories (inactive)
- **API**: Firebase HN API (free, public)
- **Language**: EN
- **Keyword filter**: en_filter (negative only)

**Issues**:
1. **topstories is 80% noise** — 253 of 316 posts are from topstories, mostly tech news, politics, hardware reviews with zero relevance to opportunity discovery (e.g. "Israel launched attack", "MacBook Pro M5", "Supreme Court")
2. **askstories is the gold mine** — only 63 posts (20%) but contains real pain points ("I need AI to make Jira bearable", "1Password pricing increasing 33%")
3. **showstories is inactive** — Show HN posts are developer project showcases, valuable for competitor/trend analysis
4. **Keyword filter is useless for news** — negative filter only blocks job posts, all news/politics passes through, wasting LLM tokens in Stage 1
5. **No positive signal filtering** — `has_positive_signal()` exists in KeywordFilter but is not used for pre-screening

**Recommendations**:
- Reduce topstories hot_limit to 20-30, increase askstories to 50
- Activate showstories with hot_limit=30
- Consider adding time-based filtering (only posts from last 24h)
- Use positive keywords to score/prioritize posts before sending to LLM

---

### 3. V2EX

- **Status**: Working
- **Collected**: 39 posts
- **Sources configured**: hot (active, hot_limit=30), create (inactive), programmer (inactive)
- **API**: V2EX v1 (public) + v2 (token required)
- **Language**: ZH
- **Keyword filter**: zh_filter (negative only)

**Issues**:
1. **Only `hot` is active** — full-site hot topics are dominated by life/entertainment posts (marriage, games, investment), not tech opportunities
2. **`create` and `programmer` nodes are inactive** — these are the most relevant nodes for pain point discovery
3. **39 posts, mostly irrelevant**: "婚姻问题", "大家玩的时间最长的游戏", "彩礼谈完也没得了"
4. **score=0 for all posts** — V2EX doesn't expose upvote counts, can't filter by quality
5. **Chinese negative keyword filter only blocks job posts** — completely ineffective against life/entertainment content

**Recommendations**:
- Activate `create`, `programmer` nodes; also consider `qna`, `apple`, `share`, `devtools`
- Reduce or remove `hot` source — signal-to-noise ratio is too low
- Consider adding topic-specific positive keywords for Chinese content

---

### 4. RSS / RSSHub

- **Status**: Working
- **Collected**: 166 posts
- **Sources configured**: 少数派 Matrix (sspai/matrix, 27 posts), 掘金周榜 (juejin/trending/all/weekly, 33 posts), 36氪新闻 (36kr/news/latest, 106 posts)
- **API**: feedparser + RSSHub
- **Language**: ZH
- **Keyword filter**: zh_filter (negative only)

**Issues**:
1. **36氪 dominates at 64%** (106/166 posts) — content is broad tech news (restaurants, weight loss, gold prices, earphones) with almost zero relevance to developer opportunities
2. **Chinese negative keyword filter is useless for news** — no job-related keywords in news articles, everything passes through
3. **RSS has zero interaction data** — score=0, comments=0 for all posts, LLM lacks "how many people care about this" signal
4. **Low conversion rate**: 166 RSS posts → only 10 contributed to opportunities (1.2%), massive LLM token waste
5. **掘金 and 少数派 are better served by dedicated collectors** — JuejinCollector and SSPAICollector exist with richer data (views, likes, comments)

**Recommendations**:
- Replace 36氪 with more vertical RSS sources, or remove entirely
- Replace 掘金 RSS with JuejinCollector (has digg/view/comment counts)
- Replace 少数派 RSS with SSPAICollector (has like/comment/view counts)
- Add positive keyword pre-screening for RSS sources

---

### 5. Jike (即刻)

- **Status**: Working
- **Collected**: 133 posts
- **Sources configured**: 产品经理的日常 (topic ID, active), 创业者的日常 (topic ID, active)
- **API**: Jike private API (refresh_token auth)
- **Language**: ZH
- **Keyword filter**: zh_filter (negative only)

**Issues**:
1. **Content is mostly chicken soup and life posts** — "直播了一会儿", "割了头上的肉痣", "方法总比问题多" — virtually no concrete pain points or product demands
2. **Most posts have comments=0** — very low engagement, can't gauge resonance
3. **Jike is microblog-style** — short posts with insufficient context for LLM to identify opportunity signals
4. **Both topic circles are "vibe-oriented"** not "problem-oriented" — 产品经理的日常 and 创业者的日常 are about sharing moods, not "I have a problem that needs solving"

**Recommendations**:
- Switch to search mode: `search:难用`, `search:求推荐`, `search:有没有工具`, `search:效率工具`
- Or switch to more vertical topic circles (效率工具, 独立开发, etc.)
- Current topic-based collection should be deprioritized

---

### 6. GitHub Issues

- **Status**: Working
- **Collected**: 110 posts
- **Sources configured**: Enhancement Requests (search, hot_limit=50), Bug Reports Popular (search, hot_limit=30), Feature Requests (search, hot_limit=30)
- **API**: GitHub REST + Search API
- **Language**: EN
- **Keyword filter**: en_filter (negative only)
- **Signal quality**: HIGH — real user demands with quantified reactions

**Issues**:
1. **Biased toward historical accumulation** — 110 issues span 2015-2026, only 3 from 2026. Sorted by reactions, always fetches the same classic multi-year-old issues
2. **No time constraint on search** — every pipeline run fetches nearly identical results
3. **Only uses search mode** — no `repo_issues` monitoring of specific hot repositories
4. **community is always "global"** — repo attribution info exists in metadata_extra but community field doesn't use it
5. **High-quality scoring logic exists** (`_compute_score` with reactions, me_too, days_open, assignees) but is underutilized because search results are always the same old issues

**Recommendations**:
- Add `created:>YYYY-MM-DD` time constraint to search queries (e.g., last 30 days)
- Add repo_issues mode sources for popular repos in target domains
- Use metadata_extra repo info in community field for better clustering
- Consider separate "trending new issues" vs "long-standing unmet needs" source configs

---

### 7. Stack Overflow

- **Status**: Working
- **Collected**: 38 posts
- **Sources configured**: Python Unanswered (unanswered, tags=python, hot_limit=30), Active Bounties (bounty, hot_limit=30)
- **API**: Stack Exchange API v2.3
- **Language**: EN
- **Keyword filter**: en_filter (negative only)

**Issues**:
1. **Fetching 2008-era classic questions** — "What does yield do" (2008, score 13127), "if __name__ == __main__" (2009, score 8433). These are Python beginner knowledge, zero relevance to opportunity discovery
2. **`unanswered` strategy sorts by votes with no time limit** — always returns the same historical high-vote questions
3. **Only 2 sources configured** — `tool_search` strategy (searches "recommend a tool") is the most relevant for opportunity discovery but is NOT enabled
4. **`votes` strategy also not enabled** — could find recent high-engagement questions
5. **2026 data only 8 posts** (all from bounty) — the only source with any timeliness
6. **community is raw tag concatenation** — e.g., "python,file,file-exists" — not useful for aggregation

**Recommendations**:
- Enable `tool_search` strategy — most aligned with opportunity discovery
- Add time constraints to `unanswered` strategy
- Consider softwarerecs.stackexchange.com as a dedicated "tool recommendation" source
- Broaden beyond Python tags — add javascript, react, devops, etc.

---

### 8. Product Hunt

- **Status**: Working, BEST data source
- **Collected**: 109 posts (2026-02-04 ~ 03-04)
- **Sources configured**: Today (active, hot_limit=40, min_votes=5), Dev Tools (active, hot_limit=30, min_votes=10)
- **API**: Product Hunt GraphQL API v2 (token required)
- **Language**: EN
- **Keyword filter**: en_filter (negative only)
- **Signal quality**: HIGH

**Issues (minor)**:
1. `featured` mode not enabled — could capture editor-picked high-quality products
2. Only 2 topic slugs — could add `ai`, `saas`, `open-source` for broader coverage

**Recommendations**:
- Add `featured` source
- Consider adding more topic slugs: `ai`, `saas`, `open-source`, `fintech`
- Overall: this is working well, minimal changes needed

---

### 9. Dev.to

- **Status**: Working
- **Collected**: 122 posts (2026-03-01 ~ 03-04)
- **Sources configured**: discuss_daily (active, hot_limit=30), help_daily (active, hot_limit=30), tag:productivity (active, hot_limit=20)
- **API**: Forem REST API (no auth needed)
- **Language**: EN
- **Keyword filter**: en_filter (negative only)

**Issues**:
1. **AI promotional posts dominate** — 37% (45/122) are AI topic, mostly product promotion articles and vague discussions, not real user pain points
2. **Very low engagement** — most posts have reactions=0, comments=0, indicating content didn't resonate even on Dev.to
3. **`help_daily` should be most valuable** (user help requests = pain points) but gets drowned out by low-quality content
4. **`showdev` not enabled** — developer project showcases are valuable for competitor analysis
5. **No engagement threshold** — zero-reaction posts enter the pipeline and waste LLM tokens

**Recommendations**:
- Enable `showdev` source
- Add minimum engagement filter (e.g., min_reactions=2 or min_comments=1)
- Consider `rising` identifier for devtools tag to catch trending content

---

### 10. Lobsters

- **Status**: Working, TOP-TIER data source
- **Collected**: 93 posts (2026-01-19 ~ 03-04)
- **Sources configured**: hottest (active, pages=2, hot_limit=30), ask (active, hot_limit=20)
- **API**: Lobsters JSON API (public, no auth)
- **Language**: EN
- **Keyword filter**: en_filter (negative only)
- **Signal quality**: HIGH

**Issues (minor)**:
1. **ask tag hot_limit=20 is too low** — `ask` is the highest value tag (pain points, tool requests, recommendations) but only fetches 20 posts
2. Could benefit from additional tag sources (e.g., `show`, `devops`, `practices`)

**Recommendations**:
- Increase ask hot_limit to 40-50
- Consider adding `show` tag for competitor signals
- Consider increasing hottest pages to 3
- Overall: working well, minimal changes needed

---

## Part 2: Unregistered Collectors (15)

### 11. AlternativeTo

- **Implementation**: Playwright scraper, parses alternatives listing page
- **Identifier**: `software/{slug}` (e.g., `software/asana`)
- **Data**: alternative app names, descriptions, user comments with sentiment
- **Value**: competitor landscape analysis, user migration signals

**Issues**:
1. Playwright scraper — fragile, depends on HTML structure
2. `posted_at` hardcoded to `time.time()` — no real timestamps
3. Comments from page are shared across all alternatives — inaccurate attribution
4. Requires Playwright dependency

**Verdict**: Medium priority. Good concept but high maintenance cost. Consider only if scraping stability can be ensured.

---

### 12. Capterra

- **Implementation**: Playwright scraper, category → product links → review pages
- **Identifier**: `category/{slug}` (e.g., `category/project-management-software`)
- **Data**: review titles, pros/cons, ratings
- **Value**: user dissatisfaction with existing software = opportunity signals

**Issues**:
1. Playwright scraper — fragile
2. 3-5 second random delay per product, 5 products = 15-25 seconds
3. `posted_at` hardcoded — no real review timestamps
4. Capterra has strong anti-scraping measures

**Verdict**: Medium priority. Same category as G2/TrustRadius — pick one at most.

---

### 13. G2

- **Implementation**: Playwright scraper, product or category mode
- **Identifier**: `product/{slug}` or `category/{slug}`
- **Data**: review titles, "What do you dislike", ratings (1-5), score = `(5 - rating) * 20`
- **Value**: same as Capterra — user pain points from software reviews

**Issues**: Identical to Capterra — Playwright, hardcoded timestamps, anti-scraping risk.

**Verdict**: Low priority. Choose one from Capterra/G2/TrustRadius if any.

---

### 14. TrustRadius

- **Implementation**: Playwright scraper, product reviews
- **Identifier**: `product/{slug}`
- **Data**: review titles, pros/cons lists, ratings (1-10 scale), score = `(10 - rating) * 10`
- **Value**: same category as Capterra/G2

**Issues**: Identical to Capterra/G2 — Playwright, hardcoded timestamps, anti-scraping risk.

**Verdict**: Low priority. Don't need three review platform scrapers.

---

### 15. Discourse

- **Implementation**: Public JSON API (NOT a scraper!)
- **Identifier**: `latest`, `top`, or `category:{slug}`
- **Constructor takes `instance_url`**: can connect to ANY Discourse forum
- **Data**: title, excerpt, like_count, posts_count, views, real posted_at, tags, category
- **Value**: HIGH — many high-quality tech communities use Discourse (Rust Users, Swift Forums, Elixir Forum, Ruby on Rails, etc.)

**Issues (minor)**:
1. Does not fetch comment/reply content (only post count)
2. Constructor takes instance_url but pipeline_factory would need to support per-instance configuration

**Verdict**: HIGH PRIORITY. Best unregistered collector. Public API, no scraping, rich data, connects to the best technical communities. Strongly recommend registering.

---

### 16. EchoJS

- **Implementation**: Public JSON API
- **Identifier**: `latest` or `top`
- **Data**: title only (link posts), upvotes, comment count
- **Value**: LOW — JavaScript-only, much less active than HN/Lobsters

**Issues**:
1. content = title — too little information for LLM analysis
2. No comments fetched
3. Community far less active than HN/Lobsters/Dev.to
4. Heavily overlaps with existing sources

**Verdict**: NOT RECOMMENDED. Overlaps with HN/Lobsters and offers less.

---

### 17. Freelancer

- **Implementation**: Public REST API (NOT a scraper!)
- **Identifier**: `search:{keyword}` (e.g., `search:python automation`)
- **Data**: title, description, budget (min/max, normalized to USD), skills, bid_count, real timestamp
- **Value**: HIGH — unique dimension: "someone is already willing to pay to solve this problem"

**Issues (minor)**:
1. No comments/reviews data
2. Job postings may be noisy (need good keyword selection)

**Verdict**: HIGH PRIORITY. Public API, no auth needed, unique "paid demand" signal that no other source provides. Budget data directly validates willingness to pay.

---

### 18. Hashnode

- **Implementation**: Public GraphQL API
- **Identifier**: `featured` or `tag:{slug}` (14 preset tags)
- **Data**: title, brief, reactionCount, replyCount, publishedAt
- **Value**: LOW — heavily overlaps with Dev.to

**Issues**:
1. Blog platform — articles are "information output" not "demand expression"
2. Overlaps with Dev.to (same type of content, smaller community)
3. No comments fetched
4. `first` parameter capped at 20, no pagination

**Verdict**: NOT RECOMMENDED. Dev.to already covers this niche.

---

### 19. IndieHackers

- **Implementation**: Playwright scraper
- **Identifier**: `trending` or `newest`
- **Data**: link titles only — NO body, NO comments, NO scores (all 0), NO real timestamps
- **Value**: CONCEPT IS HIGH — IndieHackers is the most aligned community for our product (indie devs discussing startups/products)

**Issues**:
1. Playwright scraper with 8-second wait
2. Only extracts link titles — virtually no usable data
3. score=0, comments=0, posted_at=time.time() for everything
4. Regex parsing is extremely fragile
5. IndieHackers has no public API

**Verdict**: HIGH PRIORITY for the concept, but needs complete rewrite. Consider RSS feed approach or more robust scraping. The community is perfect for our use case.

---

### 20. Juejin (掘金)

- **Implementation**: Public POST API (recommend_cate_feed)
- **Identifier**: `cate:{category}` (backend, frontend, android, ios, ai, devtools)
- **Data**: title, brief, digg_count, view_count, comment_count, collect_count, tags, real ctime
- **Value**: MEDIUM — currently collected via RSS (33 posts, no interaction data). Dedicated collector is strictly better.

**Issues**:
1. Blog platform — same "information output" vs "demand expression" concern
2. Does not fetch comments
3. limit capped at 20 per request, no pagination for more

**Verdict**: MEDIUM PRIORITY. Should replace current RSS juejin source. Richer data dimensions.

---

### 21. Lemmy

- **Implementation**: Public REST API (NOT a scraper!)
- **Identifier**: `community:{name}` or `search:{query}`
- **Constructor takes `instance_url`**: can connect to ANY Lemmy instance (default lemmy.world)
- **Data**: title, body, score (upvotes - downvotes), comments count, real published time
- **Value**: HIGH — federated Reddit alternative with active tech communities, NO auth needed

**Issues (minor)**:
1. Does not fetch comment content
2. Community activity varies by instance

**Verdict**: HIGH PRIORITY. Free Reddit replacement requiring zero authentication. Active tech communities (technology, programming, selfhosted). Especially valuable given Reddit API keys are not configured.

---

### 22. Mastodon

- **Implementation**: Public REST API
- **Identifier**: `tag:{hashtag}` (e.g., `tag:buildinpublic`)
- **Constructor takes `instance_url`**: can connect to ANY instance (default mastodon.social)
- **Data**: content (HTML stripped), reblogs, favourites, replies_count, language, real created_at
- **Value**: LOW-MEDIUM — indie dev hashtags exist but microblog format limits information density

**Issues**:
1. Microblog-style short posts — fragmented information
2. Engagement typically very low (single-digit favs)
3. Signal-to-noise ratio uncertain

**Verdict**: LOW PRIORITY. Zero cost to integrate, but uncertain ROI. Can try with #buildinpublic, #indiedev, #opensource hashtags.

---

### 23. RemoteOK

- **Implementation**: Playwright scraper, parses JSON-LD JobPosting from HTML
- **Identifier**: `search:{keyword}`
- **Data**: title, description, company, salary (min/max), real datePosted
- **Value**: LOW — job postings (company hiring) vs Freelancer's project postings (paid demand)

**Issues**:
1. Playwright scraper
2. Job postings = "company is hiring for this role" which is less directly useful than "someone needs this built"
3. Freelancer covers the "paid demand" dimension better with a public API

**Verdict**: NOT RECOMMENDED. Freelancer is strictly better for the "paid demand" signal.

---

### 24. SSPAI (少数派)

- **Implementation**: Public REST API
- **Identifier**: `recommended` or `latest`
- **Data**: title, summary, like_count, comment_count, view_count, real released_time
- **Value**: MEDIUM — currently collected via RSS (27 posts, no interaction data). Dedicated collector is strictly better.

**Issues (minor)**:
1. Productivity/tools review content — more "review" than "demand"
2. Does not fetch comments

**Verdict**: MEDIUM PRIORITY. Should replace current RSS sspai source. Richer data dimensions.

---

### 25. Upwork

- **Implementation**: Playwright scraper, regex parsing of search results
- **Identifier**: `search:{keyword}`
- **Data**: title, description, budget, skills
- **Value**: LOW — same concept as Freelancer but with far worse implementation

**Issues**:
1. Playwright scraper on heavily JS-rendered pages
2. Code comments admit scraping may fail: "If scraping yields insufficient data, consider using RSS as fallback"
3. Multiple fallback regex patterns indicate unstable HTML structure
4. `posted_at` hardcoded to `time.time()`
5. Upwork has strong anti-scraping
6. Freelancer provides identical signal via public API

**Verdict**: NOT RECOMMENDED. Freelancer is strictly better.

---

## Part 3: Cross-Source Systemic Issues

### 1. Signal-to-Noise Ratio

The biggest systemic problem. Most sources collect everything and rely on LLM Stage 1 to filter — wasting tokens and reducing pipeline efficiency.

- **Root cause**: KeywordFilter only does negative filtering (blocks job posts). No positive signal pre-screening.
- **Impact**: Estimated 60-70% of collected posts are noise (news, life topics, chicken soup, classic old questions)
- **Fix**: Add source-level pre-filtering — engagement thresholds, time constraints, positive keyword scoring, topic/node targeting

### 2. Lack of Timeliness Control

GitHub and StackOverflow always fetch the same historical high-score content. No time-based constraints.

- **Impact**: Pipeline results are repetitive across runs; "new emerging opportunities" are missed
- **Fix**: Add `created:>date` filters to search queries; separate "trending new" vs "long-standing unmet needs" source configs

### 3. Keyword Filter Is Largely Ineffective

Current filter only blocks job/recruitment posts. This is a tiny fraction of noise. The real noise is news, entertainment, life topics, promotional content.

- **EN negative**: hiring, job posting, salary, interview, resume, looking for work, job hunt (7 keywords)
- **ZH negative**: 招聘, 求职, 面试, 简历, 薪资, 工资, 找工作, 内推, 校招, 社招 (10 keywords)
- **What's missing**: No filtering for news, politics, entertainment, life topics, promotional content

### 4. Uneven Comment Collection

Comments often contain the most valuable pain point signals, but collection is inconsistent:
- **Has comments**: HN (10), Lobsters (inline), Product Hunt (20 via GraphQL), Reddit (10 if working)
- **Has answers**: Stack Overflow (top 3)
- **No comments**: RSS, Jike, GitHub (optional, off by default), Dev.to (only if comments >= 10), all unregistered sources

### 5. Playwright Scraper Risk

6 unregistered collectors depend on Playwright: AlternativeTo, Capterra, G2, IndieHackers, RemoteOK, Upwork. These are:
- Fragile (HTML structure changes break them)
- Slow (multi-second waits for JS rendering)
- Anti-scraping vulnerable
- Hard to maintain

**Recommendation**: Prioritize API-based collectors. Only use scrapers for irreplaceable high-value sources.

---

## Part 4: Recommended Action Plan

### Quick Wins (config changes only, no code)
1. HN: reduce topstories hot_limit to 25, increase askstories to 50, activate showstories
2. V2EX: activate create/programmer nodes, consider deactivating hot
3. RSS: remove 36氪 source
4. Jike: switch to search mode identifiers
5. SO: enable tool_search strategy, add more tag sources
6. GitHub: add time constraints to search queries
7. Dev.to: add showdev source
8. Lobsters: increase ask hot_limit to 40-50

### Medium Effort (register existing collectors)
1. Register Discourse collector — connect to Rust/Swift/Elixir forums
2. Register Lemmy collector — free Reddit alternative
3. Register Freelancer collector — paid demand signals
4. Replace RSS juejin with Juejin dedicated collector
5. Replace RSS sspai with SSPAI dedicated collector

### Larger Effort (code changes)
1. Enhance KeywordFilter with source-type-aware filtering (news vs forum vs review)
2. Add engagement thresholds per source type
3. Add time-based constraints to GitHub/SO search
4. Rewrite IndieHackers collector (RSS-based or improved scraping)
5. Add comment fetching to sources that lack it
