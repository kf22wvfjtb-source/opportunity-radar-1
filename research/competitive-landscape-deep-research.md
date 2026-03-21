# Deep Research: Product Opportunity Discovery Tools, APIs & Services

**Research Date:** 2026-02-27
**Purpose:** Comprehensive catalog of existing tools/services for discovering product opportunities, user pain points, and startup ideas.

---

## TABLE OF CONTENTS

1. [Product Opportunity Discovery Platforms](#1-product-opportunity-discovery-platforms)
2. [Social Listening Tools (Affordable Tiers)](#2-social-listening-tools-affordable-tiers)
3. [Review & Complaint Aggregation](#3-review--complaint-aggregation)
4. [Trend Discovery Tools](#4-trend-discovery-tools)
5. [Forum / Community Data APIs](#5-forum--community-data-apis)
6. [Startup Idea Databases](#6-startup-idea-databases)
7. [Multi-Purpose Scraping Platforms](#7-multi-purpose-scraping-platforms)
8. [Summary Comparison Matrix](#8-summary-comparison-matrix)

---

## 1. PRODUCT OPPORTUNITY DISCOVERY PLATFORMS

### 1.1 GummySearch (SHUTTING DOWN)
- **URL:** https://gummysearch.com
- **What it provides:** Reddit audience research - discovers pain points, content ideas, and sales leads from Reddit communities. Organizes subreddits into "audiences" and surfaces trending themes.
- **API:** No public API
- **Pricing:** Was $59/mo (Pro), $199/mo (Mega). Free plan limited to 50 keyword searches.
- **Status:** SHUTTING DOWN. Stopped accepting new signups Nov 30, 2025. Will go offline within one year. Could not reach agreement with Reddit on API usage policies.
- **Rate limits:** N/A (shutting down)
- **Full content:** Yes - full Reddit post/comment text
- **Usefulness for opportunity discovery:** Was the gold standard for Reddit-based opportunity discovery. Its demise validates the market need but also highlights Reddit API dependency risk.

### 1.2 SparkToro
- **URL:** https://sparktoro.com
- **What it provides:** Audience research - discovers what any audience reads, watches, follows, and visits online. Shows demographics, top websites, social accounts, hashtags, podcasts, and YouTube channels an audience engages with.
- **API:** NO programmatic access allowed on standard plans. "We do not allow crawling or extraction by bots, programmatic queries, or other forms of automated software." Contact support@sparktoro.com for API discussion.
- **Pricing:**
  - Free: $0/mo - 5 reports/month, top 5 results
  - Personal: $50/mo - 50 reports/month, top 50 results
  - Business: $150/mo - 500 reports/month, top 150 results, full topic & demographic data
  - Agency: $300/mo - unlimited manual reports, top 300 results, CSV export (up to 5,000 keywords)
- **Rate limits:** No programmatic access allowed
- **Full content:** No - provides aggregated audience intelligence, not raw user content
- **Usefulness for opportunity discovery:** MODERATE. Great for understanding where an audience hangs out and what they consume, but does NOT surface specific pain points or complaints. More useful for marketing than product ideation.

### 1.3 PainOnSocial
- **URL:** https://painonsocial.com
- **What it provides:** AI-powered Reddit pain point discovery. Analyzes 30+ curated subreddits to find validated problems. Each pain point gets a severity score (0-100), real quotes, permalinks to source threads, and upvote counts.
- **API:** No API mentioned
- **Pricing:**
  - Starter: $19/mo (7-day free trial) - 5 scans/day, 2 subreddits/scan, 10 evidence pieces, 2 AI solutions
  - Professional: $49/mo - 15 scans/day, 5 subreddits/scan, 20-25 evidence pieces, 10 AI solutions, Pain Universe community DB
- **Rate limits:** Scan-based (5-15 per day)
- **Full content:** Yes - real quotes with permalinks
- **Usefulness for opportunity discovery:** HIGH. Purpose-built for exactly this use case. Curated subreddits, AI scoring, evidence-backed. But limited to Reddit and no API for automation.

---

## 2. SOCIAL LISTENING TOOLS (AFFORDABLE TIERS)

### 2.1 Awario
- **URL:** https://awario.com
- **What it provides:** Social media monitoring across web, news, blogs, forums, Twitter, Facebook, Instagram, YouTube, Reddit. Boolean search, sentiment analysis, competitor tracking.
- **API:** YES - REST/JSON. API access included on ALL paid plans (even Starter).
- **Pricing:**
  - Starter: $49/mo ($29/mo annual) - 3 topics, 30,000 mentions/mo, 1 user
  - Pro: $149/mo ($89/mo annual) - 15 topics, 300,000 mentions/mo, 10 users
  - Enterprise: $399/mo ($249/mo annual) - 100 topics, 1M mentions/mo, unlimited users
- **Rate limits:** Not publicly documented; contact support
- **Full content:** Returns mention snippets with context; full post content varies by source
- **Usefulness for opportunity discovery:** HIGH. One of the most affordable tools with API access. Can monitor complaints/requests across multiple platforms. Boolean search enables precise pain-point queries.

### 2.2 Brand24
- **URL:** https://brand24.com
- **What it provides:** Social listening across social media, news, blogs, forums, podcasts, reviews. AI-powered sentiment analysis, emotion detection, topic analysis.
- **API:** Available on higher-tier plans (Pro/Business)
- **Pricing:**
  - Individual: $199/mo ($149/mo annual) - 3 keywords, 2,000 mentions/mo
  - Team: $299/mo ($249/mo annual)
  - Pro: $399/mo ($299/mo annual) - 12 keywords, 40,000 mentions/mo, real-time updates
  - Business: $599/mo ($499/mo annual) - 25 keywords, 100,000 mentions/mo, emotion analysis
- **Rate limits:** Not publicly documented
- **Full content:** Yes - mention content with source links
- **Usefulness for opportunity discovery:** MODERATE. Powerful but expensive for indie developers. The $199/mo starting price and 2,000 mentions/mo limit are restrictive. Better for established companies.

### 2.3 ForumScout
- **URL:** https://forumscout.app
- **What it provides:** AI-powered social listening across Reddit, Twitter/X, LinkedIn, YouTube, Instagram, Bluesky, Hacker News, Facebook, forums, and news sites. Keyword tracking with AI filtering.
- **API:** YES - REST API (redirects to apidirect.io/endpoints/forums)
  - Endpoint: `GET /v1/forums/posts`
  - Returns: post title, URL, source domain, content preview snippet, ranking, pagination
- **Pricing:**
  - API: 50 free requests/month, then $0.008/request. No monthly minimum.
  - Platform plans: Growth £19/mo (5K mentions, 10 keywords), Business £49/mo (25K mentions, 20 keywords), Enterprise £129/mo (100K mentions)
- **Rate limits:** Concurrency limit of 3 simultaneous requests per endpoint per user
- **Full content:** Content preview snippets (not full posts)
- **Usefulness for opportunity discovery:** HIGH. Very affordable API ($0.008/request), low barrier to entry with 50 free requests. Multi-platform coverage. The snippet-only limitation means you may need to follow links for full context.

### 2.4 Xpoz
- **URL:** https://www.xpoz.ai
- **What it provides:** Multi-platform social media data access via Model Context Protocol (MCP). Covers Twitter, Instagram, TikTok, Reddit. Natural language querying through AI assistants.
- **API:** YES - MCP-based (works with Claude, ChatGPT). Access to 1.5B+ social media posts.
- **Pricing:**
  - Free: 100,000 results/month
  - Pro: $20/mo - 1M results across 4 platforms
  - Max: $200/mo - 10M results
- **Rate limits:** Handles throttling internally; no rate limit errors
- **Full content:** Yes - full post content
- **Usefulness for opportunity discovery:** VERY HIGH. Best value for volume ($0.02 per 1,000 results). Free tier of 100K results/month is generous. MCP integration is novel. Multi-platform. Historical access on all tiers including free.

### 2.5 Syften
- **URL:** https://syften.com
- **What it provides:** Live keyword monitoring for Reddit (comprehensive), Twitter, YouTube, Quora. Near real-time alerts (under 1 minute delay).
- **API:** YES - webhooks and API for custom integrations (Pro plan)
- **Pricing:**
  - Entry: $19.95/mo - 3 filters
  - Standard: $39.95/mo - 20 filters, Slack, Twitter, YouTube
  - Pro: $99.95/mo - 100 filters, Slack, Twitter, YouTube, Quora, AI post-processing, webhooks
- **Rate limits:** Not publicly documented
- **Full content:** Yes - full content delivery
- **Usefulness for opportunity discovery:** MODERATE-HIGH. Good for real-time monitoring of specific pain-point keywords. The Pro plan with webhooks enables automated pipelines. Reddit coverage is comprehensive.

### 2.6 Notifier.so
- **URL:** https://notifier.so
- **What it provides:** Real-time social listening and brand monitoring. Tracks mentions across Reddit, Google Search, Twitter/X, Hacker News, YouTube, Instagram, Blogs/News. AI-powered verification.
- **API:** Not explicitly documented; uses alerts/notifications
- **Pricing:**
  - Basic: $49/mo - 3 searchers, 5,000 results
  - Pro: $199/mo - 20 searchers, AI verification
  - Enterprise: $499/mo - 100 searchers, advanced features
  - Additional searchers: $20 each
- **Rate limits:** Based on "searchers" allocation
- **Full content:** Delivers matching content; detail level varies
- **Usefulness for opportunity discovery:** MODERATE. More geared toward brand monitoring and sales leads than pain-point discovery. Expensive for an indie developer.

### 2.7 Brandwatch (Enterprise)
- **URL:** https://www.brandwatch.com
- **What it provides:** Enterprise-grade social listening across all major platforms. Consumer Research API for real-time streams. Analysis API for on-demand queries against massive data archive.
- **API:** YES - Consumer Research API + Analysis API. Enterprise subscription required.
- **Pricing:** Quote-based. Estimates: ~$7,000/yr basic, $15K-$20K/yr mid-tier, $40K+/yr enterprise. API add-on ~$4,880/yr.
- **Rate limits:** Cost-per-query model for Analysis API
- **Full content:** Yes - enriched mentions with full context
- **Usefulness for opportunity discovery:** HIGH capability but PROHIBITIVE cost for indie developers. Enterprise-only.

---

## 3. REVIEW & COMPLAINT AGGREGATION

### 3.1 SerpApi (App Store & Google Play Reviews)
- **URL:** https://serpapi.com
- **What it provides:** 50+ search engine APIs including Apple App Store Reviews (`/search?engine=apple_reviews`) and Google Play Product Reviews. Returns title, text, rating, date, reviewer info.
- **API:** YES - REST API, JSON responses
- **Pricing:**
  - Free: 250 searches/month, 50/hr throughput
  - Starter: $25/mo - 1,000 searches, 200/hr
  - Developer: $75/mo - 5,000 searches, 1,000/hr (most popular)
  - Production: $150/mo - 15,000 searches, 3,000/hr
  - Big Data: $275/mo - 30,000 searches, 6,000/hr
- **Rate limits:** Per-plan throughput limits (see above)
- **Full content:** Yes - full review text, title, rating, date, response
- **Usefulness for opportunity discovery:** VERY HIGH. The 250 free searches/month is enough to prototype. Can scrape Google Trends, app reviews, Google Play, and many more in a single API. One of the best multi-purpose research APIs.

### 3.2 Appbot
- **URL:** https://appbot.co
- **What it provides:** App store review monitoring and analytics. Covers iOS App Store, Google Play, Windows Store. Sentiment analysis, keyword tracking, comparative reports.
- **API:** YES - REST API (add-on to Large and Premium plans)
- **Pricing:**
  - Starts at $39/mo for basic plan
  - Premium: $479/mo (includes API eligibility)
  - API is a flat monthly add-on fee (contact for pricing)
  - 14-day free trial, no credit card
- **Rate limits:** Not publicly documented
- **Full content:** Yes - full review text with metadata
- **Usefulness for opportunity discovery:** MODERATE. Good analytics UI but the API requires expensive Premium plan. Better suited for existing app publishers than opportunity scouts.

### 3.3 Appfigures
- **URL:** https://appfigures.com
- **What it provides:** App intelligence platform with reviews API. Covers multiple app stores. Provides reviews, ratings, rankings, ASO data.
- **API:** YES - REST API (`/reviews` endpoint)
- **Pricing:**
  - Free tier available (with Public Data API add-on requirement)
  - Plans from $9.99/mo to $299/mo
  - Reviews route available on select plans; may require commercial license
- **Rate limits:** Not publicly documented; contact for details
- **Full content:** Yes - full review text with filters and breakdowns
- **Usefulness for opportunity discovery:** MODERATE. Affordable entry point. The free tier with Public Data API add-on is interesting for prototyping. Reviews from multiple platforms.

### 3.4 42matters (now Similarweb App Intelligence)
- **URL:** https://42matters.com
- **What it provides:** App market data APIs for Google Play, Apple App Store, Amazon Appstore, Tencent. Metadata, estimated downloads, SDKs, IAB categories, ratings history.
- **API:** YES - REST API
- **Pricing:** Custom/quote-based. Plans from Basic to Enterprise.
- **Rate limits:** Not publicly documented
- **Full content:** App metadata, ratings; review text access unclear
- **Usefulness for opportunity discovery:** LOW-MODERATE. More focused on app market intelligence (downloads, SDK usage) than user pain points. Useful for competitive analysis.

### 3.5 Trustpilot API
- **URL:** https://developers.trustpilot.com
- **What it provides:** Official API for Trustpilot reviews. Consumer review data for businesses.
- **API:** YES - REST API with official documentation
- **Pricing:** API access is a paid add-on that roughly doubles plan cost. Plans start at a few hundred $/mo. No trial for API access.
- **Rate limits:** Not publicly documented
- **Full content:** Yes - full review text and metadata
- **Usefulness for opportunity discovery:** LOW. Focused on consumer businesses (retail, travel, services), not B2B SaaS. Expensive. Better for reputation management than opportunity discovery.

### 3.6 G2 / Capterra (via Apify scrapers)
- **URL (scraper):** https://apify.com/focused_vanguard/multi-platform-reviews-scraper
- **What it provides:** Third-party scrapers that extract reviews from G2, Capterra, Trustpilot, and more. No official APIs from G2/Capterra for external review access.
- **API:** Via Apify's scraper platform (REST API)
- **Pricing:** Apify platform pricing (see Section 7). Trustpilot scraper: ~$0.50 per 1,000 reviews.
- **Rate limits:** Apify platform limits
- **Full content:** Yes - full review text, ratings, pros/cons
- **Usefulness for opportunity discovery:** HIGH. G2 and Capterra reviews contain detailed complaints and feature requests. Pro/con format is ideal for pain-point extraction. No official API = scraping risk.

---

## 4. TREND DISCOVERY TOOLS

### 4.1 Google Trends API (Official Alpha)
- **URL:** https://developers.google.com/search/apis/trends
- **What it provides:** Programmatic access to Google Trends data - interest over time, top trends, related queries. Rolling 5-year data. Day/week/month/year granularity.
- **API:** YES - REST API (alpha)
- **Pricing:** Free (alpha). No disclosed pricing yet.
- **Status:** ALPHA - launched July 2025. Very limited number of testers. Apply via form.
- **Rate limits:** Limited quotas (alpha)
- **Full content:** Trend indices and query data (not user-generated content)
- **Usefulness for opportunity discovery:** HIGH for trend validation. Shows what people are searching for. Alpha access is limited, but worth applying.

### 4.2 Exploding Topics
- **URL:** https://explodingtopics.com
- **What it provides:** AI-powered trend discovery. Database of 1.1M+ emerging markets, products, and investment opportunities across 31+ categories. Identifies trends up to 6 months before mainstream.
- **API:** Limited API access on lower tiers; better on higher tiers
- **Pricing:**
  - Entrepreneur: $39/mo - 100 tracked trends
  - Investor: $99/mo - 500 tracked trends, startup tracking, forecasting
  - Business: $249/mo - 2,000 tracked trends, full access
  - 7-day free trial on all plans
- **Rate limits:** Not publicly documented
- **Full content:** Trend data with growth metrics, not raw user content
- **Usefulness for opportunity discovery:** HIGH. Purpose-built for trend discovery. Identifies rising topics before they're mainstream. The Investor plan includes startup tracking. But limited API hampers automation.

### 4.3 Glimpse
- **URL:** https://meetglimpse.com
- **What it provides:** Enhanced Google Trends data with absolute search volumes (not just relative indices). Two API endpoints: Interest Over Time and Search Volume Over Time.
- **API:** YES - REST API
- **Pricing:**
  - Pro: $29/mo ($278/yr)
  - Enterprise: $99/mo ($990/yr)
- **Rate limits:** Not publicly specified; "zero malformed responses over 10M API calls"
- **Full content:** Trend/volume data (not user-generated content)
- **Usefulness for opportunity discovery:** MODERATE-HIGH. Better than raw Google Trends because it provides actual search volumes. Good for validating whether a pain point has growing search interest. Affordable API.

### 4.4 SerpApi (Google Trends endpoint)
- **URL:** https://serpapi.com/google-trends-api
- **What it provides:** Structured JSON data for Google Trends - trending searches, related queries, interest over time, geographic interest.
- **API:** YES - REST API (one of 50+ engines)
- **Pricing:** Same as SerpApi overall (see Section 3.1). Free: 250 searches/mo. Developer: $75/mo for 5,000.
- **Rate limits:** Per-plan throughput
- **Full content:** Trend data
- **Usefulness for opportunity discovery:** HIGH. Reliable Google Trends access without scraping risks. Included in same subscription as app review scraping.

---

## 5. FORUM / COMMUNITY DATA APIs

### 5.1 Reddit Official API
- **URL:** https://www.reddit.com/dev/api/
- **What it provides:** Full access to Reddit posts, comments, subreddits, user data.
- **API:** YES - REST API (OAuth2)
- **Pricing:**
  - Free tier: Available for non-commercial/personal use
  - Commercial use: $0.24 per 1,000 API calls. Requires pre-approval.
- **Rate limits:**
  - Authenticated (OAuth): 100 requests/minute (some sources say 60/min)
  - Unauthenticated: 10 requests/minute
  - Averaged over 10-minute windows
- **Full content:** Yes - full post text, comments, metadata
- **Usefulness for opportunity discovery:** VERY HIGH data quality, but COMPLEX to use. Commercial approval process is slow (weeks) and may be denied. GummySearch's shutdown shows Reddit is cracking down on commercial use of its API.

### 5.2 Hacker News API (Firebase)
- **URL:** https://github.com/HackerNews/API
- **What it provides:** Full access to Hacker News content - stories, comments, polls, users. Endpoints for top, new, best, ask, show, and job stories.
- **API:** YES - REST API (Firebase-based)
  - Base: `https://hacker-news.firebaseio.com/v0/`
  - `/v0/topstories.json` - up to 500 top stories
  - `/v0/newstories.json` - up to 500 new stories
  - `/v0/beststories.json` - best stories
  - `/v0/askstories.json` - up to 200 Ask HN stories
  - `/v0/showstories.json` - up to 200 Show HN stories
  - `/v0/item/{id}.json` - individual item (story, comment)
- **Pricing:** COMPLETELY FREE
- **Rate limits:** NO RATE LIMIT (currently)
- **Full content:** Yes - full text, scores, comment trees
- **Usefulness for opportunity discovery:** VERY HIGH. Free, no auth required, no rate limits. Ask HN and Show HN are goldmines for pain points and product validation. Comments contain detailed technical discussions about problems and solutions.

### 5.3 Product Hunt API
- **URL:** https://api.producthunt.com/v2/docs
- **What it provides:** GraphQL API for Product Hunt data - products, collections, posts, comments, votes.
- **API:** YES - GraphQL
- **Pricing:** FREE for non-commercial use. Commercial use requires contacting hello@producthunt.com.
- **Rate limits:**
  - GraphQL: 6,250 complexity points per 15 minutes
  - REST endpoints: 450 requests per 15 minutes
  - Headers: X-Rate-Limit-Limit, X-Rate-Limit-Remaining, X-Rate-Limit-Reset
- **Full content:** Yes - product descriptions, comments, maker info
- **Usefulness for opportunity discovery:** HIGH. See what products are being launched, what problems they solve, and community reactions. Comments reveal unmet needs and feature requests. Free for research.

### 5.4 Stack Overflow / Stack Exchange API
- **URL:** https://api.stackexchange.com/
- **What it provides:** Questions, answers, tags, users across all Stack Exchange sites. Tag trending data.
- **API:** YES - REST API (v2.3)
- **Pricing:** FREE
- **Rate limits:** 300 requests/day (unauthenticated), 10,000 requests/day (with API key, free)
- **Full content:** Yes - full question/answer text, votes, tags
- **Usefulness for opportunity discovery:** MODERATE-HIGH. Questions reveal developer pain points. Tag trends show technology shifts. Annual Developer Survey data is publicly available. Best for dev-tool opportunity discovery specifically.

### 5.5 Indie Hackers
- **URL:** https://www.indiehackers.com
- **What it provides:** Community of indie founders discussing their businesses, revenue, challenges.
- **API:** NO official API
- **Scraping options:** Apify has an IndieHackers scraper. Browse AI can extract posts/profiles.
- **Pricing:** N/A (scraping-based)
- **Full content:** Via scraping - full posts and discussions
- **Usefulness for opportunity discovery:** MODERATE. Rich qualitative data about indie businesses, revenue milestones, and challenges. No API makes it difficult to automate.

---

## 6. STARTUP IDEA DATABASES

### 6.1 BigIdeasDB
- **URL:** https://bigideasdb.com
- **What it provides:** 10,000+ validated real-world problems from Reddit, app stores, G2, ProductHunt, Upwork. AI-powered research with BuildGuide and BuildHub. Reddit Researcher MCP Server for real-time market intelligence.
- **API:** YES (integrated platform + MCP Server)
- **Pricing:**
  - Basic Lifetime: $125 one-time - BuildGuide, 20 daily queries, MCP Server
  - Pro Lifetime: $290 one-time - Full platform, unlimited queries, AI pipelines, real-time pain detection
  - Pro Monthly: $45/mo - full access
  - Enterprise: Custom
- **Rate limits:** 20 queries/day (Basic), unlimited (Pro)
- **Full content:** Yes - pain points with mention counts, source context, market sizing
- **Usefulness for opportunity discovery:** VERY HIGH. Purpose-built for this exact use case. Multi-source data aggregation (Reddit, app stores, G2, ProductHunt, Upwork). The lifetime pricing is attractive. Includes an MCP Server for AI assistant integration.

### 6.2 StartupIdeasDB
- **URL:** https://startupideasdb.com
- **What it provides:** 12,000+ validated startup ideas with AI opportunity scores, market research, revenue estimates. Sources: Reddit, Product Hunt, Hacker News, Upwork, Fiverr, Quora, App Store, Play Store, Amazon, Twitter, G2. Daily updates.
- **API:** No API mentioned
- **Pricing (Tech vertical):**
  - Beginner: ~$5 one-time (INR 399) - 7,000+ ideas, AI scores, filtering
  - Pro: ~$12 one-time (INR 999) - revenue potential, launch plans, deep dives
- **Rate limits:** N/A (database product)
- **Full content:** Yes - problem descriptions, AI scores, difficulty ratings, solution blueprints
- **Usefulness for opportunity discovery:** MODERATE-HIGH. Very affordable. Good starting point for brainstorming. But static database without API limits automation potential.

### 6.3 IdeaProof
- **URL:** https://ideaproof.io
- **What it provides:** AI business idea validation. Comprehensive market analysis, competitor insights, investor-ready reports in 120 seconds.
- **API:** Not mentioned
- **Pricing:** Free tier available
- **Usefulness for opportunity discovery:** LOW. Validates ideas you already have rather than discovering new ones.

---

## 7. MULTI-PURPOSE SCRAPING PLATFORMS

### 7.1 Apify
- **URL:** https://apify.com
- **What it provides:** 19,000+ pre-built web scraping "Actors" including dedicated scrapers for Reddit, G2, Capterra, Trustpilot, Product Hunt, Indie Hackers, Google Play, App Store, and more. Cloud-hosted, scheduled, with dataset storage.
- **API:** YES - REST API for all actors
- **Pricing:**
  - Free: $5 credits/month (no credit card required)
  - Starter: $29/mo
  - Scale: up to $999/mo
  - Specific actor pricing examples:
    - Trustpilot Reviews: ~$0.50 per 1,000 reviews
    - Google Play Reviews: ~$0.10 per 1,000 reviews
    - App Store Reviews: ~$0.10 per 1,000 reviews
- **Rate limits:** Based on credits/compute units
- **Full content:** Yes - full review/post text from all sources
- **Usefulness for opportunity discovery:** VERY HIGH. The Swiss Army knife approach. One platform can scrape G2 reviews, Trustpilot, Reddit, app stores, Indie Hackers, and more. Free tier allows prototyping. Pay-per-use scales well. Risk: scraping ToS compliance varies by target.

---

## 8. SUMMARY COMPARISON MATRIX

### Best for Indie Developers / Bootstrappers (Budget < $50/mo)

| Service | Monthly Cost | API? | Platforms | Best For |
|---------|-------------|------|-----------|----------|
| **Hacker News API** | FREE | Yes (REST) | HN only | Tech pain points, no rate limits |
| **Product Hunt API** | FREE | Yes (GraphQL) | PH only | Product launches, feature gaps |
| **Stack Exchange API** | FREE | Yes (REST) | SO + all SE sites | Developer tool opportunities |
| **Xpoz** | FREE-$20 | Yes (MCP) | Twitter, IG, TikTok, Reddit | Multi-platform social data |
| **ForumScout API** | ~$0-$8 | Yes (REST) | Forums broadly | Forum discussions at $0.008/req |
| **Apify** | FREE-$29 | Yes (REST) | Anything scrapable | Swiss army knife scraper |
| **PainOnSocial** | $19-$49 | No | Reddit | Pain point discovery (purpose-built) |
| **Syften** | $19.95 | Yes (webhooks) | Reddit, Twitter, YT | Real-time keyword monitoring |
| **SerpApi** | FREE-$25 | Yes (REST) | App stores, Google Trends, 50+ | Reviews + trends in one API |
| **Awario** | $29-$49 | Yes (REST) | Web, social, forums, news | Affordable social listening with API |
| **Glimpse** | $29 | Yes (REST) | Google Trends enhanced | Trend validation with real volumes |

### Best Overall Value for Opportunity Discovery

| Rank | Service | Why |
|------|---------|-----|
| 1 | **Xpoz** ($0-$20/mo) | 100K free results/mo, multi-platform, MCP integration, full content |
| 2 | **Hacker News API** (FREE) | Unlimited free access, rich pain-point discussions, no auth needed |
| 3 | **SerpApi** ($0-$75/mo) | 250 free searches, covers app reviews + Google Trends + more |
| 4 | **Apify** ($0-$29/mo) | $5 free credits, scrape ANY review site (G2, Capterra, Trustpilot) |
| 5 | **Awario** ($29-$49/mo) | Cheapest social listening with API access on all plans |
| 6 | **BigIdeasDB** ($125 lifetime) | Pre-aggregated pain points from 5+ sources, one-time payment |
| 7 | **ForumScout** ($0.008/req) | Pay-per-use forum search, 50 free requests/month |
| 8 | **Product Hunt API** (FREE) | New product launches, community feedback, GraphQL |

### Key Gaps in the Market

1. **No unified pain-point API**: No single service aggregates complaints/requests from Reddit + app stores + G2 + forums + HN with a scoring system AND provides an API. BigIdeasDB comes closest but is database-first, not API-first.

2. **Reddit access is fracturing**: GummySearch's shutdown, Reddit's commercial API crackdown ($0.24/1K calls + approval process) means Reddit-based tools face existential risk. Alternative access via Xpoz, Apify scrapers, or Data365.

3. **Review site APIs are unofficial**: G2 and Capterra have no public APIs. Only accessible via scrapers (Apify, SerpApi) with ToS risk.

4. **Trend + pain-point intersection is missing**: No tool correlates rising search trends (Google Trends / Exploding Topics) with specific user complaints (Reddit / reviews). This is a clear gap.

5. **AI-powered categorization is nascent**: PainOnSocial and BigIdeasDB add AI scoring, but most tools return raw data without opportunity-level intelligence.

---

## APPENDIX: API QUICK REFERENCE

### Completely Free APIs (No Payment Required)
```
Hacker News:     https://hacker-news.firebaseio.com/v0/
Product Hunt:    https://api.producthunt.com/v2/api/graphql (non-commercial)
Stack Exchange:  https://api.stackexchange.com/2.3/
Reddit:          https://oauth.reddit.com/ (non-commercial, 100 req/min)
```

### Freemium APIs (Free Tier Available)
```
SerpApi:         250 searches/month free  |  https://serpapi.com
Apify:           $5 credits/month free    |  https://apify.com
Xpoz:            100K results/month free  |  https://xpoz.ai
ForumScout:      50 requests/month free   |  https://apidirect.io/endpoints/forums
Glimpse:         (check for free tier)    |  https://meetglimpse.com
```

### Affordable Paid APIs (< $50/month)
```
Awario Starter:  $29-49/mo (API included) |  https://awario.com
Syften Entry:    $19.95/mo (webhooks Pro) |  https://syften.com
ForumScout:      £19/mo (platform)        |  https://forumscout.app
Xpoz Pro:        $20/mo                   |  https://xpoz.ai
SerpApi Starter: $25/mo                   |  https://serpapi.com
```
