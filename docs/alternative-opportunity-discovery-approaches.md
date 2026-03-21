# Alternative Opportunity Discovery Approaches

> Research Date: 2026-02-27
> Purpose: Evaluate creative, non-traditional data sources for product opportunity discovery beyond social media scraping

---

## Executive Summary

This document evaluates 10 alternative approaches to discovering product opportunities that go beyond traditional Reddit/Twitter/social media scraping. Each approach is assessed on **feasibility**, **cost**, **signal quality**, and **uniqueness** (whether it provides signals that Reddit/social media does not).

### Top Recommendations (Best ROI for Opportunity Radar)

| Approach | Why | Estimated Cost | Priority |
|----------|-----|---------------|----------|
| **CFPB Consumer Complaints** | Free API, structured data, direct pain points | Free | P0 - Immediate |
| **GitHub Issues as Opportunity Source** | Free API, 5,000 req/hr, reveals product gaps | Free | P0 - Immediate |
| **Stack Overflow / Stack Exchange** | Free API, surfaces poorly-solved problems | Free | P0 - Immediate |
| **Google Play Store Reviews** | Free library (google-play-scraper), negative reviews = pain points | Free | P0 - Immediate |
| **Google Trends (via SerpAPI or Pytrends)** | Rising queries = unmet demand signals | Free-$75/mo | P1 - Soon |
| **Podcast Transcript Search (PodcastIndex)** | Free API, 27M+ episodes, underexploited signal | Free | P1 - Soon |
| **Job Postings (via JobSpy)** | Free library, demand signals from hiring patterns | Free | P1 - Soon |
| **AI Search APIs (Tavily/Exa)** | Programmatic pain point research at scale | $0-50/mo | P2 - Experiment |
| **Discourse Forums** | Free API access to niche communities | Free | P2 - Experiment |
| **YouTube Comments** | Massive volume, but noisy and rate-limited | Free (API) | P3 - Later |

---

## 1. Google Trends + Related Tools

### How It Works
Google Trends reveals what people are searching for, and more importantly, what is *rising* in search volume. Rising queries like "alternative to X", "X not working", "better than X" directly signal unmet needs and product frustration.

### Key Tools & Pricing

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **Pytrends** | Python library | Free | Unofficial, breaks frequently when Google changes backend. Not production-grade. |
| **Google Trends API (Official)** | Alpha API | Free (limited) | Launched 2025, still in alpha with limited endpoints and quotas. |
| **SerpAPI** | Commercial API | Free (100/mo), $75/mo (5K), $150/mo (15K) | Structured JSON for trending searches, related queries, interest over time. Most reliable option. |
| **Glimpse** | Chrome extension + API | Free (10/mo), $99+/mo | Enhances Google Trends with real search volume. Used by Fortune 50. API at $99+/mo. |
| **Exploding Topics** | Trend database | $39-249/mo | 13,000+ vetted topics, API access on Business plan ($249/mo). 60 req/min. |
| **Treendly** | Trend discovery | Free, $99/yr Pro | API only on Enterprise plan (custom pricing). |

### Methodology for Opportunity Discovery
1. Monitor rising queries for patterns like "alternative to [product]", "[category] tool", "how to [task] without [product]"
2. Track long-term growth (not spikes) - sustained upward trends indicate real unmet demand
3. Cross-reference geographic spread to validate market size
4. Use related queries to discover adjacent opportunities

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | HIGH | Multiple proven tools. SerpAPI or Pytrends work today. |
| **Cost** | LOW-MED | Pytrends is free but fragile. SerpAPI at $75/mo is reliable. |
| **Signal Quality** | HIGH | Rising search queries directly indicate demand. "Alternative to X" queries are pure gold. |
| **Uniqueness** | HIGH | Captures demand signals invisible on social media - many people search before they post. |

### Recommended Approach
Start with **SerpAPI** ($75/mo for 5K searches) for reliable structured data. Use it to track:
- "[category] tool" rising queries
- "alternative to [product]" patterns
- "[task] software" trending topics

---

## 2. App Store Intelligence (Review Mining)

### How It Works
App store reviews, especially **negative reviews** (1-3 stars), are direct expressions of pain points. Users who leave negative reviews are describing exactly what a product fails to do -- which is an opportunity for a competitor product.

### Key Tools & Pricing

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **google-play-scraper** | Python library | Free | No external dependencies, auto-pagination. Best for prototyping. |
| **AppBot** | SaaS platform | $49-479/mo | Sentiment analysis, topic analysis. Used by Fortune 100. Slack/Zendesk integration. |
| **AppFollow** | SaaS platform | Custom pricing (4 tiers, free trial) | Review management, integration capabilities. |
| **data.ai** (formerly App Annie) | Enterprise SaaS | Custom pricing (contact sales) | Full app store analytics. Free tier available. API access. |
| **Apple App Store Connect API** | Official API | Free | Requires developer account. Limited to your own apps. |
| **Google Play Developer API** | Official API | Free | 200K req/day limit, 60 req/hr for reviews (~1 req every 2 min). |

### Methodology for Opportunity Discovery
1. Identify popular apps in a target category
2. Scrape 1-3 star reviews using google-play-scraper (free)
3. Use NLP/LLM to cluster complaints into pain point categories
4. Rank pain points by frequency and severity
5. Cross-reference with competitor apps to find common gaps

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | HIGH | google-play-scraper works out of the box, no API key needed. |
| **Cost** | FREE | Core scraping is free. AppBot/AppFollow for production analysis. |
| **Signal Quality** | VERY HIGH | Negative reviews are the most direct expression of pain points. Users describe specific failures. |
| **Uniqueness** | HIGH | App-specific pain points rarely surface on Reddit. Different demographic. |

### Recommended Approach
Use **google-play-scraper** (free) to pull reviews for top apps in target categories. Run through an LLM to extract and categorize pain points. This is one of the highest-signal, lowest-cost data sources available.

---

## 3. GitHub as Opportunity Source

### How It Works
GitHub Issues and Discussions on popular open-source projects reveal product gaps that developers experience daily. Feature requests, bug reports, and "help wanted" issues often describe problems that could be solved by a dedicated product.

### Key Tools & Pricing

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **GitHub REST API** | Official API | Free | 5,000 req/hr authenticated, 60/hr unauthenticated. |
| **GitHub GraphQL API** | Official API | Free | 5,000 points/hr. More efficient for complex queries. |
| **GitHub Trending API** | Third-party | Free | /trending and /explore are UI-only; community projects fill the gap. |
| **GitHub Search API** | Official API | Free | Separate rate limit from main API. Search issues by label, language, state. |

### Methodology for Opportunity Discovery
1. Search for issues labeled "feature-request", "enhancement", "help-wanted" across popular repos
2. Look for highly-upvoted (thumbs-up reacted) issues that remain open for months = strong unmet demand
3. Monitor Discussions in repos for "Is there a tool that..." or "How do you handle..." questions
4. Track trending repos in specific niches to identify emerging problem spaces
5. Analyze "awesome-X" lists for gaps (categories with few or no entries)

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | VERY HIGH | Official API, well-documented, generous free tier. |
| **Cost** | FREE | 5,000 req/hr is more than enough for systematic scanning. |
| **Signal Quality** | HIGH | Feature requests with many upvotes = validated demand. Highly technical/specific signals. |
| **Uniqueness** | VERY HIGH | Developer pain points that rarely surface on social media. Includes exact technical specs of what's needed. |

### Recommended Approach
Build a scanner that:
- Queries issues labeled "feature-request" or "enhancement" with >10 reactions across popular repos
- Monitors GitHub Discussions for patterns like "Is there a tool...", "Looking for...", "Wish there was..."
- Tracks which repos are growing fastest in specific categories

---

## 4. Stack Overflow / Stack Exchange

### How It Works
Frequently asked but poorly answered questions on Stack Overflow indicate areas where existing tools and documentation fall short. Tags with rapidly growing question counts but low answer rates signal emerging problem spaces.

### Key Tools & Pricing

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **Stack Exchange API v2.3** | Official API | Free | No API key needed (though recommended). JSON + JSONP. All Stack Exchange sites. |
| **StackAPI (Python)** | Python wrapper | Free | Clean Python interface to Stack Exchange API. |
| **Stack Overflow Trends** | Web tool | Free | Track tag trends over time at trends.stackoverflow.co |
| **StackLite** | Dataset | Free | Simplified dataset of SO questions and tags on GitHub. |
| **Stack Exchange Data Dumps** | Full dataset | Free | Complete data dumps available for offline analysis. |

### Important Context for 2026
Stack Overflow question volume has declined 78% between December 2024 and December 2025, driven by AI competition. This actually *increases* signal quality -- the questions that still get asked are genuinely hard problems that AI cannot solve, making them better opportunity indicators.

### Methodology for Opportunity Discovery
1. Track tags with rising question counts but declining answer rates = emerging unsolved problems
2. Search for questions with many views but no accepted answer = validated demand with no solution
3. Monitor "how to" questions that describe multi-step workarounds = opportunity for a simpler tool
4. Cross-reference with GitHub to find repos that get mentioned as incomplete solutions

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | VERY HIGH | Free API, no auth needed, well-documented. Full data dumps available. |
| **Cost** | FREE | Completely free with generous rate limits. |
| **Signal Quality** | HIGH | Questions represent real problems people are trying to solve right now. Declining volume means remaining questions are higher-quality. |
| **Uniqueness** | HIGH | Technical problems with specific context. Different from social media complaints (more actionable). |

### Recommended Approach
Use the Stack Exchange API to:
- Find high-view, no-accepted-answer questions in specific tags
- Track tags with fastest-growing question volume
- Identify questions where answers reference manual/multi-step workarounds (opportunity for automation)

---

## 5. Job Postings as Demand Signals

### How It Works
When companies hire for specific roles or tools, it signals market demand. A surge in job postings requiring "AI agent development" or "data pipeline engineer" indicates companies are investing in these areas -- meaning tools that serve these roles have growing markets.

### Key Tools & Pricing

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **JobSpy (python-jobspy)** | Python library | Free | Scrapes LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter concurrently. |
| **Apify Job Scrapers** | Cloud scrapers | Pay-per-use | LinkedIn + Indeed scrapers, Python SDK. |
| **Coresignal** | Enterprise dataset | Custom pricing | 399M+ job posting records. 65+ data points per job. |
| **Bright Data** | Proxy + scraping | $500+/mo | Enterprise-grade job board scraping. |

### Limitations
- **LinkedIn**: Most restrictive. Rate limits after ~10 pages with one IP.
- **Indeed**: Best scraper target. No rate limiting currently.
- **All boards**: Capped at ~1,000 jobs per search query.

### Methodology for Opportunity Discovery
1. Track which job titles are growing fastest (new roles = new tool needs)
2. Analyze "tools required" sections for emerging technology demand
3. Look for job descriptions that describe manual processes ("you will manually...") = automation opportunity
4. Monitor when startups hire their first "[role]" = signal of category maturation
5. Identify skill combinations that are hard to find = opportunity for training/tools

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | MEDIUM-HIGH | JobSpy works for Indeed/Glassdoor. LinkedIn is restricted. |
| **Cost** | FREE (basic) | JobSpy is free. Enterprise datasets are expensive. |
| **Signal Quality** | MEDIUM-HIGH | Hiring signals lag actual demand by 3-6 months. But they indicate companies are willing to spend money. |
| **Uniqueness** | VERY HIGH | Completely different signal from social media. Shows where money is being allocated. |

### Recommended Approach
Use **JobSpy** to:
- Track growth in specific job titles over time
- Extract "tools/technologies" mentioned in descriptions
- Flag descriptions mentioning manual/tedious processes (automation opportunities)

---

## 6. Existing "Idea Discovery" Products (Competitive Landscape)

### Why This Matters
Understanding the competitive landscape helps us identify what works, what gaps exist, and whether we should build upon or differentiate from these products.

### Product Landscape

| Product | Focus | Price | Status/Notes |
|---------|-------|-------|-------------|
| **GummySearch** | Reddit community research | $49-79/mo | **SHUTTING DOWN** - Failed to secure Reddit commercial API license. Will close when last annual plan expires (late 2026). |
| **SparkToro** | Audience research | $50-300/mo | Crawls millions of social profiles. API by request only. |
| **Exploding Topics** | Trend discovery | $39-249/mo | 13,000+ vetted topics. API on Business plan. Integrated with Semrush. |
| **Glimpse** | Google Trends enhancement | $99+/mo | Real search volume data. Chrome extension + API. Fortune 50 clients. |
| **Treendly** | Trend discovery | Free-$99/yr | Lightweight. API only on Enterprise plan. |
| **Syften** | Real-time keyword monitoring | $20-100/mo | Reddit, HN, Quora, GitHub, YouTube. Real-time (<1 min delay). AI filtering (new Feb 2026). |

### Key Takeaway: GummySearch's Shutdown Creates Opportunity
GummySearch's failure to secure a Reddit API commercial license is a critical market signal:
- **Reddit API pricing is a barrier** for dedicated Reddit research tools
- **Multi-source approaches** are more defensible than single-platform dependence
- **The GummySearch user base** (paid customers through late 2026) will need alternatives
- Our multi-platform approach (Reddit + alternatives) is strategically superior

### Differentiation Opportunities
1. **Multi-source aggregation**: No existing tool combines Reddit + GitHub + App Reviews + Trends + Complaints
2. **AI-powered synthesis**: Tools like Syften monitor, but don't synthesize across sources
3. **Opportunity scoring**: No tool currently scores and ranks opportunities by market potential
4. **Free/open data focus**: Building on free APIs (GitHub, Stack Overflow, CFPB, PodcastIndex) avoids GummySearch's fate

---

## 7. AI-Powered Search APIs

### How It Works
AI search APIs can be used to programmatically research pain points at scale. Instead of scraping individual sites, ask an AI search engine "What are the biggest pain points in [industry]?" and get synthesized answers with sources.

### Key Tools & Pricing

| Tool | Type | Price | Key Feature |
|------|------|-------|-------------|
| **Perplexity Sonar API** | AI search | $1/M input tokens, $1/M output tokens | Web-grounded answers. Search API at $5/1K requests. Citation tokens now free. |
| **Perplexity Sonar Pro** | Deep AI search | $3/M input, $15/M output | Deeper research. Best for complex queries. |
| **Perplexity Deep Research** | Agent research | $2/M input, $8/M output | Multi-step autonomous research. |
| **Tavily** | AI search for agents | 1,000 free/mo, then $0.008/credit | Built for RAG/agent workflows. /research endpoint for deep research. |
| **Exa AI** | Neural search | Free (1K credits), $49/mo (8K), $449/mo (100K) | Semantic search. Exa Instant: $5/1K req, sub-200ms. Websets for structured extraction. |

### Methodology for Opportunity Discovery
1. Use Perplexity API to query "What are the biggest frustrations with [product category]?"
2. Use Tavily's /research endpoint to deep-dive into specific pain point areas
3. Use Exa's semantic search to find niche blog posts/forums discussing specific problems
4. Chain queries: find a pain point -> search for existing solutions -> assess gaps

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | HIGH | All three APIs are production-ready with Python SDKs. |
| **Cost** | LOW-MED | Tavily free tier (1K/mo) sufficient for prototyping. Perplexity ~$5/1K queries. |
| **Signal Quality** | MEDIUM | AI synthesizes from multiple sources but may miss nuance. Good for breadth, not depth. |
| **Uniqueness** | MEDIUM | Finds information from across the web, but similar to what a human researcher would find. Value is in automation and scale. |

### Recommended Approach
Use **Tavily** (1,000 free credits/mo) for initial prototyping:
- Research pain points in specific verticals systematically
- Use the /research endpoint for deep dives
- Feed results into our LLM pipeline for opportunity extraction

For production, consider **Exa AI** ($49/mo) for its semantic search and structured extraction (Websets).

---

## 8. Niche Forums and Communities (Discourse)

### How It Works
Many niche professional communities run on Discourse (open-source forum software) with full REST API access. These forums contain highly specific pain points from domain experts that never surface on mainstream platforms.

### Key Facts
- **Discourse** powers thousands of forums across industries
- A public list of Discourse-powered sites exists on GitHub (discourse-subdomains)
- Every Discourse instance has a REST API at `/api`
- API key required for write access, but many read operations are public

### Notable Discourse Communities
- Developer tools (many SaaS products run Discourse for their community)
- Professional industries (medical, legal, finance communities)
- Open-source project forums
- Gaming and creative communities

### Methodology for Opportunity Discovery
1. Identify Discourse forums in target verticals from the public list
2. Use the Discourse API to search for posts containing pain point keywords
3. Monitor "Feature Request" and "Bug Report" categories
4. Track most-viewed/most-replied topics for validated frustrations

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | MEDIUM | API exists but requires per-forum setup. Some forums require authentication. |
| **Cost** | FREE | Discourse API is free. Self-hosted Discourse instances have no API costs. |
| **Signal Quality** | HIGH | Domain expert discussions. Very specific and actionable pain points. |
| **Uniqueness** | VERY HIGH | Niche community discussions that never reach mainstream platforms. |

### Recommended Approach
Start by curating a list of 20-30 Discourse forums in target industries. Build a scanner that queries their APIs for pain-point keywords and feature requests.

---

## 9. Consumer Complaint Databases

### How It Works
Government agencies maintain public databases of consumer complaints. These are goldmines of structured pain point data -- consumers describe specific product failures, companies, and desired outcomes.

### Key Databases

| Database | API | Records | Cost | Categories |
|----------|-----|---------|------|------------|
| **CFPB Consumer Complaint Database** | REST API (JSON, CSV, XLS, XLSX) | 5M+ complaints | **FREE** | Financial products: mortgages, credit cards, banking, student loans, debt collection |
| **FTC Consumer Sentinel Network** | Explore Data tool + 2 API endpoints | Millions | **FREE** | Fraud, identity theft, unwanted calls, consumer problems |
| **NHTSA Complaints** | API + data downloads | Millions | **FREE** | Vehicle safety complaints |
| **CPSC Complaints** | Public database | Thousands | **FREE** | Product safety (consumer goods) |
| **BBB** | No public API | N/A | N/A | Business complaints (would need scraping) |

### CFPB API Details
- **Endpoint**: `https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/`
- **Documentation**: `cfpb.github.io/api/ccdb/`
- **Updates**: Daily
- **Data fields**: Product, sub-product, issue, sub-issue, company, company response, state, date, consumer narrative
- **Filtering**: By product, date range, state, company, issue type
- **Formats**: JSON, CSV, XLS, XLSX

### Methodology for Opportunity Discovery
1. Query CFPB API for specific product categories
2. Analyze complaint narratives with NLP/LLM to extract recurring pain points
3. Track complaint volume trends by category (rising complaints = growing pain)
4. Identify categories where company responses are consistently "Closed with explanation" (= not actually fixed)
5. Cross-reference with fintech/finance product categories for opportunity sizing

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | VERY HIGH | Free, well-documented REST API. Daily updates. Multiple output formats. |
| **Cost** | FREE | Government public data. No rate limits documented. |
| **Signal Quality** | VERY HIGH | Structured complaints with specific products, issues, and company responses. Most direct pain point data available anywhere. |
| **Uniqueness** | VERY HIGH | Government complaint data is rarely used for product opportunity research. Completely different from social media signals. |

### Recommended Approach
This is arguably the **highest-value free data source** for fintech/finance opportunity discovery. Implement immediately:
- Daily ingestion of new complaints
- LLM-based categorization of complaint narratives
- Trend tracking by product/sub-product/issue
- "Company didn't fix it" flag for persistent pain points

---

## 10. Podcast and Video Transcripts

### How It Works
Podcasts and YouTube videos are rich sources of unfiltered discussion about problems and pain points. Industry experts, entrepreneurs, and consumers discuss frustrations in long-form formats that reveal nuance lost in short social media posts.

### Key Tools & Pricing

**Podcast APIs:**

| Tool | Type | Price | Coverage |
|------|------|-------|----------|
| **PodcastIndex** | Open directory + API | **FREE** | Open-source, mission-driven. Millions of podcasts. Free developer API key. |
| **Podscan** | Transcript search API | Paid (custom) | 27M+ transcripts. REST API, webhooks, firehose. Advanced search filters. |
| **Rephonic** | Podcast search engine | Paid | 3M+ podcasts. Episode transcripts via search. |
| **Podsqueeze** | Transcript API | Paid | Transcription + indexing. Content extraction. |
| **Taddy** | Podcast API | Free tier available | Auto-generated transcripts and chapters. |

**YouTube:**

| Tool | Type | Price | Notes |
|------|------|-------|-------|
| **YouTube Data API** | Official API | Free (quota-limited) | Daily quota system. Comments, captions, metadata. |
| **Scraping** | Third-party | Free-Paid | Anti-bot measures, rate limiting. Proxies recommended for scale. |

### Methodology for Opportunity Discovery
1. Use PodcastIndex (free) to find podcasts in target niches
2. Use Podscan to search across 27M+ transcripts for pain point keywords
3. Monitor YouTube comments on "how to" and tutorial videos for frustration expressions
4. Focus on B2B/SaaS podcasts where hosts and guests discuss tooling problems

### Assessment

| Dimension | Rating | Notes |
|-----------|--------|-------|
| **Feasibility** | MEDIUM-HIGH | PodcastIndex is easy. YouTube is rate-limited. Transcript search (Podscan) is paid. |
| **Cost** | FREE-MED | PodcastIndex free. Podscan paid. YouTube API free but limited. |
| **Signal Quality** | MEDIUM-HIGH | Long-form discussions reveal deep pain points. But requires NLP to extract signals from unstructured transcripts. |
| **Uniqueness** | HIGH | Podcast discussions capture expert opinions and industry insider perspectives not found on social media. |

### Recommended Approach
Start with **PodcastIndex** (free) to identify relevant podcasts, then:
- Use episode descriptions and titles to filter for problem-discussion episodes
- For deeper analysis, experiment with Podscan's transcript search
- YouTube comments are high-volume but noisy -- use as a secondary signal

---

## Implementation Priority Matrix

### Phase 1: Free, High-Signal Sources (Implement First)

| Source | API Cost | Signal Quality | Time to Implement |
|--------|----------|---------------|-------------------|
| CFPB Consumer Complaints | Free | Very High | 1-2 days |
| GitHub Issues (feature requests) | Free | High | 1-2 days |
| Stack Overflow (unanswered Qs) | Free | High | 1 day |
| Google Play Reviews (google-play-scraper) | Free | Very High | 1 day |

**Total cost: $0/month. Estimated implementation: 1 week.**

### Phase 2: Low-Cost, High-Value Sources (Week 2-3)

| Source | API Cost | Signal Quality | Time to Implement |
|--------|----------|---------------|-------------------|
| Google Trends (SerpAPI) | $75/mo | High | 2-3 days |
| PodcastIndex | Free | Medium-High | 2 days |
| Job Postings (JobSpy) | Free | Medium-High | 2 days |
| Syften (multi-platform monitoring) | $20-100/mo | Medium-High | 1 day (SaaS) |

**Total cost: $95-175/month. Estimated implementation: 1 week.**

### Phase 3: Experimental/Premium Sources (Month 2+)

| Source | API Cost | Signal Quality | Time to Implement |
|--------|----------|---------------|-------------------|
| Tavily AI Search | Free-$50/mo | Medium | 3-4 days |
| Exa AI Search | $49/mo | Medium | 3-4 days |
| Discourse Forum Scanner | Free | High | 1 week |
| Exploding Topics | $39-249/mo | Medium-High | 1 day (SaaS) |
| Podscan (transcript search) | Custom | Medium-High | 2-3 days |

**Total cost: $88-348/month. Estimated implementation: 2-3 weeks.**

---

## Competitive Moat Analysis

### Why Multi-Source Aggregation Wins

**GummySearch's failure is instructive.** A single-platform dependency (Reddit) becomes a business risk when that platform changes its API pricing or terms. Our approach of aggregating free/open data sources is more resilient:

1. **No single point of failure**: If one source restricts access, we have 9+ others.
2. **Signal diversification**: Different sources capture different demographics and pain point types.
3. **Cost efficiency**: Phase 1 is entirely free. Phase 2 is under $175/mo.
4. **Unique synthesis**: No existing tool combines all these sources. This IS the product differentiation.

### Signal Type by Source

| Signal Type | Best Sources |
|-------------|-------------|
| "I wish there was..." (direct demand) | Reddit, GitHub Issues, App Reviews |
| Poorly-solved problems | Stack Overflow, GitHub Discussions |
| Rising demand trends | Google Trends, Exploding Topics, Job Postings |
| Specific product failures | App Reviews, CFPB Complaints, FTC Data |
| Expert/insider pain points | Podcasts, Discourse Forums, YouTube |
| Market investment signals | Job Postings, GitHub Trending |
| Consumer frustration at scale | CFPB Complaints, App Reviews |

---

## Technical Architecture Considerations

### Unified Data Model
All sources should feed into a unified "opportunity signal" schema:

```
{
  "source": "github_issues" | "app_reviews" | "cfpb_complaints" | "stack_overflow" | ...,
  "source_url": "https://...",
  "raw_text": "The original text of the pain point expression",
  "extracted_pain_point": "LLM-extracted summary of the pain point",
  "category": "developer_tools" | "fintech" | "productivity" | ...,
  "sentiment_score": -0.8,  // -1 to 1
  "demand_indicators": {
    "upvotes": 47,
    "views": 12000,
    "similar_signals": 23  // other signals expressing same pain point
  },
  "opportunity_score": 0.85,  // composite score
  "timestamp": "2026-02-27T10:30:00Z"
}
```

### Ingestion Pipeline
1. **Collectors**: Per-source modules that fetch data via APIs
2. **Normalizer**: Converts source-specific formats to unified schema
3. **Pain Point Extractor**: LLM-based extraction of pain points from raw text
4. **Deduplicator**: Groups similar pain points across sources
5. **Scorer**: Calculates opportunity score based on frequency, sentiment, trend, and market size
6. **Alerter**: Notifies when new high-scoring opportunities emerge

---

## Sources

### Google Trends & Related Tools
- [SerpAPI Google Trends](https://serpapi.com/blog/scraping-google-trends-with-python-pytrends-alternative/)
- [Pytrends Alternatives (Glimpse)](https://meetglimpse.com/software-guides/pytrends-alternatives/)
- [Pytrends GitHub](https://github.com/GeneralMills/pytrends)
- [SerpAPI Pricing](https://serpapi.com/pricing)
- [Exploding Topics](https://meetglimpse.com/software-guides/exploding-topics-alternatives/)
- [Treendly Pricing](https://treendly.com/pricing)
- [Google Trends for Product Research (Glimpse)](https://meetglimpse.com/google-trends/product-research/)

### App Store Intelligence
- [google-play-scraper (PyPI)](https://pypi.org/project/google-play-scraper/)
- [AppBot (G2)](https://www.g2.com/products/appbot/reviews)
- [AppFollow Review](https://research.com/software/reviews/appfollow)
- [data.ai (Capterra)](https://www.capterra.com/p/149005/Advertising-Analytics/)

### GitHub & Stack Overflow
- [GitHub Issues REST API](https://docs.github.com/en/rest/issues/issues)
- [GitHub GraphQL Rate Limits](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api)
- [GitHub Issues Advanced Search API](https://github.blog/changelog/2025-03-06-github-issues-projects-api-support-for-issues-advanced-search-and-more/)
- [Stack Overflow Trends](https://trends.stackoverflow.co/)
- [StackAPI Python Library](https://pypi.org/project/StackAPI/)
- [Stack Exchange API](https://publicapis.io/stack-exchange-api)

### Job Postings
- [JobSpy GitHub](https://github.com/speedyapply/JobSpy)
- [python-jobspy (PyPI)](https://pypi.org/project/python-jobspy/)
- [Best Job APIs 2026 (Bright Data)](https://brightdata.com/blog/web-data/best-job-apis)

### Idea Discovery Products
- [GummySearch Final Chapter](https://gummysearch.com/final-chapter/)
- [GummySearch Pricing](https://gummysearch.com/pricing/)
- [SparkToro Pricing](https://sparktoro.com/pricing)
- [Exploding Topics (Semrush)](https://www.semrush.com/apps/exploding-topics/)
- [Syften](https://syften.com/)
- [Syften Features (ColdIQ)](https://coldiq.com/tools/syften)

### AI-Powered Search APIs
- [Perplexity API Pricing](https://docs.perplexity.ai/docs/getting-started/pricing)
- [Perplexity Pricing Breakdown](https://www.finout.io/blog/perplexity-pricing-in-2026)
- [Tavily Pricing](https://www.tavily.com/pricing)
- [Tavily Credits & Pricing Docs](https://docs.tavily.com/documentation/api-credits)
- [Exa AI Pricing](https://exa.ai/pricing)
- [Exa AI Instant (MarkTechPost)](https://www.marktechpost.com/2026/02/13/exa-ai-introduces-exa-instant-a-sub-200ms-neural-search-engine-designed-to-eliminate-bottlenecks-for-real-time-agentic-workflows/)

### Niche Forums
- [Discourse API Docs](https://docs.discourse.org/)
- [Public Discourse Sites List](https://meta.discourse.org/t/list-of-public-discourse-powered-sites/206719)

### Consumer Complaint Databases
- [CFPB Consumer Complaint Database API](https://cfpb.github.io/api/ccdb/)
- [CFPB Search API](https://cfpb.github.io/ccdb5-api/)
- [CFPB GitHub (ccdb5-api)](https://github.com/cfpb/ccdb5-api)
- [FTC Data & Visualizations](https://www.ftc.gov/news-events/data-visualizations)

### Podcast & Video Transcripts
- [PodcastIndex API Docs](https://podcastindex-org.github.io/docs-api/)
- [PodcastIndex.org](https://podcastindex.org/)
- [Podscan REST API](https://podscan.fm/rest-api)
- [Rephonic Podcast API](https://rephonic.com/developers)
- [Podsqueeze Transcript API](https://podsqueeze.com/podcast-transcript-api/)
