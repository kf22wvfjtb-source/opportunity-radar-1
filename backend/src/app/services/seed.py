import logging
from sqlalchemy import select, delete
from app.models.database import async_session
from app.models.source import Source

logger = logging.getLogger(__name__)

# ── Reddit ────────────────────────────────────────────────────────────────────

_REDDIT_T1_CONFIG = {"hot_limit": 50, "new_limit": 30, "min_score": 2, "max_age_hours": 48, "comment_limit": 5}
_REDDIT_T2_CONFIG = {"hot_limit": 30, "new_limit": 20, "min_score": 3, "max_age_hours": 48, "comment_limit": 5}

TIER1_SUBREDDITS = [
    {"platform": "reddit", "name": "r/SaaS", "identifier": "SaaS", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/selfhosted", "identifier": "selfhosted", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/macapps", "identifier": "macapps", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/androidapps", "identifier": "androidapps", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/startups", "identifier": "startups", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/Entrepreneur", "identifier": "Entrepreneur", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/smallbusiness", "identifier": "smallbusiness", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/nocode", "identifier": "nocode", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/webdev", "identifier": "webdev", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/devops", "identifier": "devops", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/sideproject", "identifier": "sideproject", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/indiehackers", "identifier": "indiehackers", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    # ── Life / Consumer verticals ──
    {"platform": "reddit", "name": "r/parenting", "identifier": "parenting", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/personalfinance", "identifier": "personalfinance", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/homeimprovement", "identifier": "homeimprovement", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/pets", "identifier": "pets", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    # ── Industry / Business verticals ──
    {"platform": "reddit", "name": "r/ecommerce", "identifier": "ecommerce", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/RealEstate", "identifier": "RealEstate", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/healthIT", "identifier": "healthIT", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/legaltech", "identifier": "legaltech", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/sidehustle", "identifier": "sidehustle", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    # ── Service business operations ──
    {"platform": "reddit", "name": "r/sweatystartup", "identifier": "sweatystartup", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/Landlord", "identifier": "Landlord", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    {"platform": "reddit", "name": "r/WeddingPhotography", "identifier": "WeddingPhotography", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    # ── E-commerce platform operations ──
    {"platform": "reddit", "name": "r/shopify", "identifier": "shopify", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
    # ── SaaS tool frustrations ──
    {"platform": "reddit", "name": "r/ClickUp", "identifier": "ClickUp", "tier": 1, "config": {**_REDDIT_T1_CONFIG}},
]

TIER2_SUBREDDITS = [
    {"platform": "reddit", "name": "r/ProductManagement", "identifier": "ProductManagement", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/artificial", "identifier": "artificial", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/automation", "identifier": "automation", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/opensource", "identifier": "opensource", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/software", "identifier": "software", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/AppIdeas", "identifier": "AppIdeas", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/microsaas", "identifier": "microsaas", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── Life / Consumer verticals ──
    {"platform": "reddit", "name": "r/SkincareAddiction", "identifier": "SkincareAddiction", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/eldercare", "identifier": "eldercare", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/digitalnomad", "identifier": "digitalnomad", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/GetStudying", "identifier": "GetStudying", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/languagelearning", "identifier": "languagelearning", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── Consumer awareness & alternatives ──
    {"platform": "reddit", "name": "r/Frugal", "identifier": "Frugal", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/BuyItForLife", "identifier": "BuyItForLife", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── E-commerce & reselling ──
    {"platform": "reddit", "name": "r/dropship", "identifier": "dropship", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/EtsySellers", "identifier": "EtsySellers", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── SaaS tool frustrations ──
    {"platform": "reddit", "name": "r/hubspot", "identifier": "hubspot", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/QuickBooks", "identifier": "QuickBooks", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── Service business & professional operations ──
    {"platform": "reddit", "name": "r/nonprofit", "identifier": "nonprofit", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/Bookkeeping", "identifier": "Bookkeeping", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/TaxPros", "identifier": "TaxPros", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── Creator economy ──
    {"platform": "reddit", "name": "r/Blogging", "identifier": "Blogging", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    # ── Life & finance verticals ──
    {"platform": "reddit", "name": "r/AgingParents", "identifier": "AgingParents", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/FIRE", "identifier": "FIRE", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
    {"platform": "reddit", "name": "r/ADHD", "identifier": "ADHD", "tier": 2, "config": {**_REDDIT_T2_CONFIG}},
]

# ── Hacker News ───────────────────────────────────────────────────────────────

HN_SOURCES = [
    # Firebase (primary) — with quality filters
    {"platform": "hn", "name": "HN Ask Stories", "identifier": "askstories", "tier": 1,
     "config": {"hot_limit": 80, "min_score": 3, "max_age_hours": 48}},
    {"platform": "hn", "name": "HN Show Stories", "identifier": "showstories", "tier": 1,
     "config": {"hot_limit": 30, "min_score": 5, "max_age_hours": 48}},
    {"platform": "hn", "name": "HN Top Stories", "identifier": "topstories", "tier": 2,
     "config": {"hot_limit": 30, "min_score": 50, "max_age_hours": 24}},
    # Algolia (supplementary keyword search) — keywords validated against real data
    {"platform": "hn", "name": "HN Pain Points (Algolia)", "identifier": "search:pain_points", "tier": 1,
     "config": {"hot_limit": 50, "algolia_min_points": 5, "algolia_max_age_hours": 24, "comment_limit": 5,
                "search_queries": ["pain point", "tired of", "hate using", "why is there no",
                                   "impossible to", "better way to"]}},
    {"platform": "hn", "name": "HN Tool Requests (Algolia)", "identifier": "search:tool_requests", "tier": 1,
     "config": {"hot_limit": 30, "algolia_min_points": 3, "algolia_max_age_hours": 24, "comment_limit": 5,
                "search_queries": ["looking for a tool", "alternative to", "need a tool",
                                   "best tool for", "open source alternative", "anyone built"]}},
    {"platform": "hn", "name": "HN Pay Signals (Algolia)", "identifier": "search:willingness_to_pay", "tier": 2,
     "config": {"hot_limit": 20, "algolia_min_points": 3, "algolia_max_age_hours": 48, "comment_limit": 5,
                "search_queries": ["would pay for", "willing to pay", "business idea"]}},
]

# ── V2EX ──────────────────────────────────────────────────────────────────────

V2EX_SOURCES = [
    {"platform": "v2ex", "name": "V2EX 创意", "identifier": "create", "tier": 1, "config": {"hot_limit": 100}},
    {"platform": "v2ex", "name": "V2EX 程序员", "identifier": "programmer", "tier": 1, "config": {"hot_limit": 100}},
    {"platform": "v2ex", "name": "V2EX 问与答", "identifier": "qna", "tier": 1, "config": {"hot_limit": 100}},
    {"platform": "v2ex", "name": "V2EX 分享发现", "identifier": "share", "tier": 2, "config": {"hot_limit": 50}},
    {"platform": "v2ex", "name": "V2EX macOS", "identifier": "macos", "tier": 2, "config": {"hot_limit": 50}},
    {"platform": "v2ex", "name": "V2EX 云计算", "identifier": "cloud", "tier": 2, "config": {"hot_limit": 50}},
    {"platform": "v2ex", "name": "V2EX 创造者", "identifier": "starter", "tier": 2, "config": {"hot_limit": 50}},
    {"platform": "v2ex", "name": "V2EX 商业模式", "identifier": "business", "tier": 2, "config": {"hot_limit": 50}},
    {"platform": "v2ex", "name": "V2EX 创业组队", "identifier": "meet", "tier": 2, "config": {"hot_limit": 50}},
]

# ── Jike ──────────────────────────────────────────────────────────────────────

JIKE_SOURCES = [
    # ── Topic circles (time-sorted, high volume) ── Stage 1 pass rates from 2026-03-08 test
    # hot_limit calibrated to ~7 days of content per circle
    {"platform": "jike", "name": "即刻 辣鸡拔草吐槽大会", "identifier": "59fc1b0b86ebf4001104608d", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},   # Stage1 60%! Product complaints & pain points
    {"platform": "jike", "name": "即刻 产品安利社", "identifier": "564c2ce508987312006e2326", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},             # Stage1 45%. Product recs, implies unmet needs
    {"platform": "jike", "name": "即刻 副业探索小分队", "identifier": "65544021a2935ec6b005bcd2", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},           # Stage1 45%. Tool needs, efficiency pain points
    {"platform": "jike", "name": "即刻 笔记交流站", "identifier": "660165c504703c909c6d8b2e", "tier": 1, "config": {"hot_limit": 15, "language": "zh"}},               # Stage1 45%. PKM tool pain points. ~18/7d
    {"platform": "jike", "name": "即刻 大产品小细节", "identifier": "57079a1526b0ab12002c29da", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},             # Stage1 40%. Product design flaws discussion
    {"platform": "jike", "name": "即刻 产品经理的日常", "identifier": "563a2995306dab1300a32227", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},           # Stage1 40%. PM perspective on product gaps
    {"platform": "jike", "name": "即刻 AI探索站", "identifier": "63579abb6724cc583b9bba9a", "tier": 2, "config": {"hot_limit": 15, "language": "zh"}},               # Stage1 30%. AI tool needs
    {"platform": "jike", "name": "即刻 JitHub程序员", "identifier": "55e02198dcef9f0e00d7b3c3", "tier": 2, "config": {"hot_limit": 15, "language": "zh"}},            # Stage1 20%. Dev pain points
    # ── Search (only high-activity keywords that produce recent results) ──
    {"platform": "jike", "name": "即刻 有没有工具", "identifier": "search:有没有工具", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},                       # 6/20 within 7d, Stage1 60%
    {"platform": "jike", "name": "即刻 AI工具", "identifier": "search:AI工具", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},                             # 5/20 within 7d, Stage1 75%
    {"platform": "jike", "name": "即刻 不方便", "identifier": "search:不方便", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},                               # 2/20 within 7d, Stage1 100%
]

# ── RSS ───────────────────────────────────────────────────────────────────────

_RSS_AGE_DAILY = 72       # daily sources: keep 3 days
_RSS_AGE_WEEKLY = 336     # weekly sources: keep 14 days
_RSS_AGE_BLOG = 1440      # blogs/thought leaders: keep 60 days (low frequency)

RSS_SOURCES = [
    # hot_limit is calibrated per source based on actual feed frequency data (2026-03-08).
    # Formula: hot_limit ≈ (posts_per_day × max_age_days) capped at feed size.
    # Stage 1 pass rates noted where tested.

    # ── Chinese (direct feeds) ────────────────────────────────────────────────
    {"platform": "rss", "name": "阮一峰博客", "identifier": "https://www.ruanyifeng.com/blog/atom.xml", "tier": 1, "config": {"hot_limit": 3, "language": "zh", "max_age_hours": _RSS_AGE_WEEKLY}},       # ~1/wk, feed has 3 items
    {"platform": "rss", "name": "小众软件", "identifier": "https://feeds.appinn.com/appinns/", "tier": 1, "config": {"hot_limit": 10, "language": "zh", "max_age_hours": _RSS_AGE_WEEKLY}},            # ~2/day, 14d≈28 but feed has 10

    # ── English T1 — high opportunity signal ──────────────────────────────────
    {"platform": "rss", "name": "TLDR Tech", "identifier": "https://tldr.tech/rss", "tier": 1, "config": {"hot_limit": 10, "language": "en", "max_age_hours": _RSS_AGE_DAILY, "content_mode": "title_only"}},  # ~5/wk, 3d≈2
    {"platform": "rss", "name": "Changelog News", "identifier": "https://changelog.com/news/feed", "tier": 1, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},          # ~1/wk, feed has 182 (archive)
    {"platform": "rss", "name": "SaaStr", "identifier": "https://saastr.com/feed/", "tier": 1, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},                         # ~0.2/wk
    {"platform": "rss", "name": "TechCrunch Startups", "identifier": "https://techcrunch.com/category/startups/feed/", "tier": 1, "config": {"hot_limit": 15, "language": "en", "max_age_hours": _RSS_AGE_DAILY}},  # ~4/day, 3d≈12
    {"platform": "rss", "name": "Pragmatic Engineer", "identifier": "https://blog.pragmaticengineer.com/rss/", "tier": 1, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_BLOG}},  # ~0.5/wk
    {"platform": "rss", "name": "Hacker Noon SaaS", "identifier": "https://hackernoon.com/tagged/saas/feed", "tier": 1, "config": {"hot_limit": 10, "language": "en", "max_age_hours": _RSS_AGE_DAILY}},  # ~2/wk, 3d≈1
    {"platform": "rss", "name": "YC Blog", "identifier": "https://www.ycombinator.com/blog/rss", "tier": 1, "config": {"hot_limit": 3, "language": "en", "max_age_hours": _RSS_AGE_BLOG}},               # ~0.3/wk

    # ── RSSHub: 36Kr + ifanr — verified working ────────────────────────────
    {"platform": "rss", "name": "36Kr 生活消费", "identifier": "36kr/information/happy_life", "tier": 1, "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},    # ~high volume, Stage1 16%
    {"platform": "rss", "name": "36Kr 旅游汽车", "identifier": "36kr/information/travel", "tier": 2, "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},       # Stage1 31%
    {"platform": "rss", "name": "36Kr 城市房产", "identifier": "36kr/information/estate", "tier": 2, "config": {"hot_limit": 15, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},       # Stage1 25%
    {"platform": "rss", "name": "爱范儿", "identifier": "ifanr/index", "tier": 1, "config": {"hot_limit": 15, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},                          # ~5/day, 3d≈15. Stage1 20%

    # ── RSSHub: Chinese communities — verified working ────────────────────
    {"platform": "rss", "name": "酷安 今日热门", "identifier": "coolapk/hot", "tier": 1, "config": {"hot_limit": 18, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},                    # ~5/day, feed has 18. Stage1 12.5%
    {"platform": "rss", "name": "虎扑 步行街", "identifier": "hupu/bbs/bxj/1", "tier": 2, "config": {"hot_limit": 15, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},                   # 1286/day! Stage1 3.4%, keep small

    # ── Chinese — direct feeds (life scenarios) ────────────────────────────
    {"platform": "rss", "name": "小众软件论坛", "identifier": "https://meta.appinn.net/latest.rss", "tier": 1, "config": {"hot_limit": 30, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},     # 10/day, 3d=30. Stage1 52%
    {"platform": "rss", "name": "小众软件论坛 求助", "identifier": "https://meta.appinn.net/c/7.rss", "tier": 1, "config": {"hot_limit": 10, "language": "zh", "max_age_hours": _RSS_AGE_WEEKLY}},  # 1.6/day, 14d≈22 but pure signal. Stage1 100%
    {"platform": "rss", "name": "linux.do 热门", "identifier": "https://linux.do/top/weekly.rss", "tier": 1, "config": {"hot_limit": 30, "language": "zh", "max_age_hours": _RSS_AGE_WEEKLY}},       # 4/day weekly top=30. Stage1 22%
    {"platform": "rss", "name": "NodeSeek", "identifier": "https://www.nodeseek.com/rss.xml", "tier": 2, "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},             # high freq, no timestamps. Stage1 65%
    {"platform": "rss", "name": "恩山无线论坛", "identifier": "https://www.right.com.cn/forum/forum.php?mod=rss&fid=72&auth=0", "tier": 1, "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},  # 7/day. Stage1 80%!
    {"platform": "rss", "name": "V2EX 生活", "identifier": "https://www.v2ex.com/feed/life.xml", "tier": 1, "config": {"hot_limit": 30, "language": "zh", "max_age_hours": _RSS_AGE_DAILY}},          # 9/day, 3d≈27. Stage1 9.5%
    {"platform": "rss", "name": "V2EX 宠物", "identifier": "https://www.v2ex.com/feed/pet.xml", "tier": 2, "config": {"hot_limit": 5, "language": "zh", "max_age_hours": _RSS_AGE_BLOG}},             # 0.9/wk! was 30, most entries >1yr old

    # ── English — consumer advocacy & complaints (highest Stage 1 pass rate) ─
    {"platform": "rss", "name": "Elliott Advocacy", "identifier": "https://www.elliott.org/feed/", "tier": 1, "config": {"hot_limit": 15, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},         # 1.1/day, 14d≈15. Stage1 87.5%!
    {"platform": "rss", "name": "iFixit News", "identifier": "https://www.ifixit.com/News/rss", "tier": 1, "config": {"hot_limit": 10, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},            # 4.7/wk. Stage1 44.4%
    {"platform": "rss", "name": "Clark Howard", "identifier": "https://clark.com/feed/", "tier": 1, "config": {"hot_limit": 10, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},                   # 2.1/day, but Stage1 10%
    {"platform": "rss", "name": "Pain News Network", "identifier": "https://www.painnewsnetwork.org/stories?format=rss", "tier": 2, "config": {"hot_limit": 10, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},  # 5.5/wk. Stage1 18%

    # ── English — health/life condition communities (proven by Stage 1) ──────
    {"platform": "rss", "name": "ADDitude ADHD", "identifier": "https://www.additudemag.com/feed/", "tier": 1, "config": {"hot_limit": 12, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},         # 6.2/wk, 14d≈12. Stage1 58.3%
    {"platform": "rss", "name": "DailyCaring Elder", "identifier": "https://dailycaring.com/feed/", "tier": 2, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_BLOG}},            # 0.7/wk. Stage1 50%
    {"platform": "rss", "name": "Scary Mommy", "identifier": "https://www.scarymommy.com/feed", "tier": 2, "config": {"hot_limit": 15, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},              # 4.3/day, Stage1 10%

    # ── English — Stack Exchange (non-programming, Q&A pain points) ────────
    {"platform": "rss", "name": "SE Software Recs", "identifier": "https://softwarerecs.stackexchange.com/feeds", "tier": 1, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},      # 0.0/wk! feed is 12yr archive. Stage1 100%
    {"platform": "rss", "name": "SE Personal Finance", "identifier": "https://money.stackexchange.com/feeds", "tier": 2, "config": {"hot_limit": 5, "language": "en", "max_age_hours": _RSS_AGE_WEEKLY}},          # 0.1/wk, feed is 11yr archive. Stage1 25%

]

# ── Official public procurement ───────────────────────────────────────────────

WORLDBANK_SOURCES = [
    {"platform": "worldbank", "name": "World Bank — Global procurement notices", "identifier": "global",
     "tier": 1, "config": {"hot_limit": 100}},
]

SAM_GOV_SOURCES = [
    {"platform": "sam_gov", "name": "SAM.gov — U.S. Federal Opportunities", "identifier": "active",
     "tier": 1, "config": {"hot_limit": 100}},
]

TED_SOURCES = [
    {"platform": "ted", "name": "TED — Active EU public tenders", "identifier": "active",
     "tier": 1, "config": {"hot_limit": 100, "query": "*"}},
]

# ── GitHub ────────────────────────────────────────────────────────────────────

_GH_DEMAND = {"type": "search", "hot_limit": 60, "min_reactions": 0, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "demand_gap"}
_GH_ALT = {"type": "search", "hot_limit": 50, "min_reactions": 2, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "alternative"}
_GH_WORK = {"type": "search", "hot_limit": 40, "min_reactions": 2, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "workaround"}
_GH_ABANDONED = {"type": "search", "hot_limit": 40, "min_reactions": 3, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "abandoned"}
_GH_FEAT = {"type": "search", "hot_limit": 80, "min_reactions": 5, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "feature_gap"}
_GH_UNRESOLVED = {"type": "search", "hot_limit": 60, "min_reactions": 10, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "unresolved_pain"}
_GH_TREND_ISSUE = {"type": "search", "hot_limit": 60, "min_reactions": 3, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "trending"}
_GH_DISC = {"type": "discussion", "hot_limit": 40, "min_reactions": 2, "min_repo_stars": 100, "signal_type": "discussion"}
_GH_REPO = {"type": "repo_issues", "hot_limit": 30, "state": "open", "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "repo_monitor"}
_GH_TREND_REPO = {"type": "trending", "hot_limit": 30, "signal_type": "trending_repo"}

GITHUB_SOURCES = [
    # NOTE: GitHub Search API allows max 5 OR operators per query (= 6 phrases).
    # Keep each query at ≤5 phrases to stay safe.

    # ── Demand Gap (15 → 3, max 5 phrases each) ──────────────────────────────
    {"platform": "github", "name": "GH Demand: Build & Wish", "identifier": '"someone should build" OR "wish there was" OR "there should be" OR "would love a" OR "it would be nice" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND, "hot_limit": 80}},
    {"platform": "github", "name": "GH Demand: Looking For Tools", "identifier": '"looking for a tool" OR "is there a tool" OR "any tool for" OR "can\'t find a good" OR "missing feature" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND, "hot_limit": 80}},
    {"platform": "github", "name": "GH Demand: Need & Pay", "identifier": '"would pay for" OR "willing to pay" OR "badly need" OR "why is there no" OR "been searching for" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND, "hot_limit": 80}},

    # ── Alternative Demand (6 → 2) ────────────────────────────────────────────
    {"platform": "github", "name": "GH Alt: Replace & Migrate", "identifier": '"alternative to" OR "replacement for" OR "migrate from" OR "switching from" is:issue is:open', "tier": 1, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Frustration", "identifier": '"too expensive" OR "too slow" OR "too complex" OR "frustrated with" OR "deal breaker" is:issue is:open', "tier": 1, "config": {**_GH_ALT}},

    # ── Workaround + Abandoned + Integration (6 → 2) ─────────────────────────
    {"platform": "github", "name": "GH Workaround & Deprecated", "identifier": '"hack around" OR "monkey patch" OR "temporary fix" OR "is deprecated" OR "no longer maintained" is:issue is:open', "tier": 2, "config": {**_GH_WORK}},
    {"platform": "github", "name": "GH Dead & No Integration", "identifier": '"looking for replacement" OR "forced to switch" OR "manual process" OR "no integration" is:issue is:open', "tier": 2, "config": {**_GH_ABANDONED}},

    # ── Feature Gap (8 → 4, dropped T2 labels: proposal/suggestion/idea/rfc) ─
    {"platform": "github", "name": "GH Feature: feature-request", "identifier": "label:feature-request is:issue is:open reactions:>5", "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: feature request", "identifier": 'label:"feature request" is:issue is:open reactions:>5', "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: enhancement", "identifier": "label:enhancement is:issue is:open reactions:>10", "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: help wanted", "identifier": 'label:"help wanted" is:issue is:open reactions:>3', "tier": 1, "config": {**_GH_FEAT}},

    # ── Unresolved Pain + Trending (5 → 2) ───────────────────────────────────
    {"platform": "github", "name": "GH Unresolved: High Reactions Unassigned", "identifier": "is:issue is:open reactions:>20 no:assignee", "tier": 1, "config": {**_GH_UNRESOLVED}},
    {"platform": "github", "name": "GH Trending: Recent Hot Issues", "identifier": "is:issue is:open reactions:>5", "tier": 1, "config": {**_GH_TREND_ISSUE, "max_age_days": 30}},

    # ── Discussions (10 → 3, max 5 phrases each) ─────────────────────────────
    {"platform": "github", "name": "GH Disc: Demand & Need", "identifier": '"wish there was" OR "someone should build" OR "is there a tool" OR "looking for" OR "no good solution" is:open', "tier": 1, "config": {**_GH_DISC, "hot_limit": 60}},
    {"platform": "github", "name": "GH Disc: Alt & Frustration", "identifier": '"alternative to" OR "replacement for" OR "too expensive" OR "frustrated" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Feature & Pain", "identifier": '"feature request" OR "dream feature" OR "pain point" OR "workaround" OR "struggling with" is:open', "tier": 1, "config": {**_GH_DISC}},

    # ── Repo Issues (12, unchanged — REST API, separate rate limit) ───────────
    {"platform": "github", "name": "GH Repo: next.js", "identifier": "vercel/next.js", "tier": 1, "config": {**_GH_REPO}},
    {"platform": "github", "name": "GH Repo: react", "identifier": "facebook/react", "tier": 1, "config": {**_GH_REPO, "labels": "Type: Enhancement"}},
    {"platform": "github", "name": "GH Repo: svelte", "identifier": "sveltejs/svelte", "tier": 2, "config": {**_GH_REPO, "labels": "feature request"}},
    {"platform": "github", "name": "GH Repo: fastapi", "identifier": "tiangolo/fastapi", "tier": 2, "config": {**_GH_REPO, "labels": "feature"}},
    {"platform": "github", "name": "GH Repo: golang/go", "identifier": "golang/go", "tier": 2, "config": {**_GH_REPO, "labels": "FeatureRequest"}},
    {"platform": "github", "name": "GH Repo: vscode", "identifier": "microsoft/vscode", "tier": 1, "config": {**_GH_REPO, "labels": "feature-request"}},
    {"platform": "github", "name": "GH Repo: neovim", "identifier": "neovim/neovim", "tier": 2, "config": {**_GH_REPO}},
    {"platform": "github", "name": "GH Repo: langchain", "identifier": "langchain-ai/langchain", "tier": 1, "config": {**_GH_REPO, "labels": "feature request"}},
    {"platform": "github", "name": "GH Repo: ollama", "identifier": "ollama/ollama", "tier": 1, "config": {**_GH_REPO, "labels": "feature request"}},
    {"platform": "github", "name": "GH Repo: supabase", "identifier": "supabase/supabase", "tier": 2, "config": {**_GH_REPO, "labels": "enhancement"}},
    {"platform": "github", "name": "GH Repo: docker compose", "identifier": "docker/compose", "tier": 2, "config": {**_GH_REPO, "labels": "kind/feature"}},
    {"platform": "github", "name": "GH Repo: kubernetes", "identifier": "kubernetes/kubernetes", "tier": 2, "config": {**_GH_REPO, "labels": "kind/feature"}},

    # ── Trending Repos (4 → 2) ────────────────────────────────────────────────
    {"platform": "github", "name": "GH Trending: New Repos", "identifier": "stars:>50", "tier": 1, "config": {**_GH_TREND_REPO, "max_age_days": 30}},
    {"platform": "github", "name": "GH Trending: Alt & Dev Tools", "identifier": 'topic:alternative OR "developer tool" OR "dev tool" OR "CLI tool" stars:>30', "tier": 2, "config": {**_GH_TREND_REPO, "max_age_days": 30}},
]

# ── Stack Overflow ────────────────────────────────────────────────────────────

SO_SOURCES = [
    {"platform": "stackoverflow", "name": "SO Bounty", "identifier": "bounty", "tier": 1, "config": {"hot_limit": 60}},
    {"platform": "stackoverflow", "name": "SO Unresolved", "identifier": "unresolved", "tier": 1, "config": {"hot_limit": 60, "days": 90}},
    {"platform": "stackoverflow", "name": "SO Tool Search", "identifier": "tool_search", "tier": 1, "config": {"hot_limit": 80, "days": 365}},
]

# ── Product Hunt ──────────────────────────────────────────────────────────────

_PH_TOPIC_CONFIG = {"hot_limit": 30, "min_votes": 5, "days_back": 7}

PH_SOURCES = [
    # Daily new launches (all categories)
    {"platform": "producthunt", "name": "PH Today", "identifier": "today", "tier": 1, "config": {"hot_limit": 40, "min_votes": 10}},
    # Topic-based (7-day window, lower vote threshold to catch fresh products)
    {"platform": "producthunt", "name": "PH AI", "identifier": "artificial-intelligence", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH DevTools", "identifier": "developer-tools", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Productivity", "identifier": "productivity", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Open Source", "identifier": "open-source", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH SaaS", "identifier": "saas", "tier": 2, "config": {**_PH_TOPIC_CONFIG}},
    # ── Life / Vertical topics ──
    {"platform": "producthunt", "name": "PH Health & Fitness", "identifier": "health-fitness", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Education", "identifier": "education", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Fintech", "identifier": "fintech", "tier": 1, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH E-Commerce", "identifier": "e-commerce", "tier": 2, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Marketing", "identifier": "marketing", "tier": 2, "config": {**_PH_TOPIC_CONFIG}},
    {"platform": "producthunt", "name": "PH Social Media", "identifier": "social-media-tools", "tier": 2, "config": {**_PH_TOPIC_CONFIG}},
]

# ── Dev.to ────────────────────────────────────────────────────────────────────

DEVTO_SOURCES = [
    # Retained — core discussion sources
    {"platform": "devto", "name": "Dev.to Discuss Daily", "identifier": "discuss_daily", "tier": 1, "config": {"hot_limit": 60, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Tag Help", "identifier": "tag:help", "tier": 1, "config": {"hot_limit": 60, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Show Dev", "identifier": "showdev", "tier": 1, "config": {"hot_limit": 60, "min_reactions": 1}},
    # High value — startup/indie/SaaS/opensource
    {"platform": "devto", "name": "Dev.to Startup", "identifier": "tag:startup", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Build In Public", "identifier": "tag:buildinpublic", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to SaaS", "identifier": "tag:saas", "tier": 1, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Open Source", "identifier": "tag:opensource", "tier": 1, "config": {"hot_limit": 50, "min_reactions": 1}},
    # Medium value — devtools/architecture/cli/performance
    {"platform": "devto", "name": "Dev.to DevTools", "identifier": "tag:devtools", "tier": 2, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Architecture", "identifier": "tag:architecture", "tier": 2, "config": {"hot_limit": 50, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to CLI", "identifier": "tag:cli", "tier": 2, "config": {"hot_limit": 30, "top": 3, "min_reactions": 1}},
    {"platform": "devto", "name": "Dev.to Performance", "identifier": "tag:performance", "tier": 2, "config": {"hot_limit": 40, "top": 3, "min_reactions": 1}},
]

# ── Lobsters ──────────────────────────────────────────────────────────────────

LOBSTERS_SOURCES = [
    {"platform": "lobsters", "name": "Lobsters Hottest", "identifier": "hottest", "tier": 1, "config": {"hot_limit": 50, "pages": 2, "min_score": 5, "min_comments_for_detail": 3}},
    {"platform": "lobsters", "name": "Lobsters Ask", "identifier": "ask", "tier": 1, "config": {"hot_limit": 40, "pages": 2, "max_age_hours": 336, "min_comments_for_detail": 2}},
]

# ── Discourse ────────────────────────────────────────────────────────────────

DISCOURSE_SOURCES = [
    # T1 — high product opportunity signal
    # identifier uses "mode@domain" format so each instance gets a unique DB row
    {"platform": "discourse", "name": "Obsidian Forum", "identifier": "latest@forum.obsidian.md", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://forum.obsidian.md"}},
    {"platform": "discourse", "name": "Hugging Face Forum", "identifier": "latest@discuss.huggingface.co", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://discuss.huggingface.co"}},
    {"platform": "discourse", "name": "Home Assistant Community", "identifier": "latest@community.home-assistant.io", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://community.home-assistant.io"}},
    # T2 — language/devops tooling communities
    {"platform": "discourse", "name": "Rust Forum", "identifier": "latest@users.rust-lang.org", "tier": 2, "config": {"hot_limit": 30, "instance_url": "https://users.rust-lang.org"}},
    {"platform": "discourse", "name": "NixOS Discourse", "identifier": "latest@discourse.nixos.org", "tier": 2, "config": {"hot_limit": 30, "instance_url": "https://discourse.nixos.org"}},
    {"platform": "discourse", "name": "Julia Discourse", "identifier": "latest@discourse.julialang.org", "tier": 2, "config": {"hot_limit": 25, "instance_url": "https://discourse.julialang.org"}},
    {"platform": "discourse", "name": "Zig Forum", "identifier": "latest@ziggit.dev", "tier": 2, "config": {"hot_limit": 25, "instance_url": "https://ziggit.dev"}},
]

# ── Juejin ────────────────────────────────────────────────────────────────────

JUEJIN_SOURCES = [
    # Search — pain points (primary signal, no min_views — pain-point posts have low views)
    {"platform": "juejin", "name": "掘金 搜索/痛点", "identifier": "search:pain_points", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
        "search_queries": ["踩坑", "求推荐", "替代品", "太贵了", "有没有工具", "不好用", "有没有更好的"],
        "search_sort": 2, "per_query_limit": 8,
    }},
    # Search — trends
    {"platform": "juejin", "name": "掘金 搜索/趋势", "identifier": "search:trends", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
        "search_queries": ["AI Agent", "MCP", "RAG", "Tauri", "Rust", "LLM"],
        "search_sort": 2, "per_query_limit": 8, "min_views": 100,
    }},
    # Hot ranking
    {"platform": "juejin", "name": "掘金 热榜/综合", "identifier": "hot:all", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh",
    }},
    {"platform": "juejin", "name": "掘金 热榜/AI", "identifier": "hot:ai", "tier": 2, "config": {
        "hot_limit": 20, "language": "zh",
    }},
]

# ── SSPAI ─────────────────────────────────────────────────────────────────────

SSPAI_SOURCES = [
    # Tag mode — tech verticals, 30-day window (SSPAI tags are sparse: ~1-2 new/week)
    {"platform": "sspai", "name": "少数派 效率工具", "identifier": "tag:效率工具", "tier": 1, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 720,
    }},
    {"platform": "sspai", "name": "少数派 AI", "identifier": "tag:AI", "tier": 1, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 720,
    }},
    {"platform": "sspai", "name": "少数派 知识管理", "identifier": "tag:知识管理", "tier": 1, "config": {
        "hot_limit": 20, "language": "zh", "max_age_hours": 720,
    }},
    # Matrix — community posts
    {"platform": "sspai", "name": "少数派 Matrix", "identifier": "matrix", "tier": 1, "config": {
        "hot_limit": 30, "language": "zh", "max_age_hours": 240,
    }},
    # Home — editorial supplement
    {"platform": "sspai", "name": "少数派 首页", "identifier": "home", "tier": 2, "config": {
        "hot_limit": 10, "language": "zh", "max_age_hours": 72,
    }},
]

# ── Xiaohongshu (小红书) ──────────────────────────────────────────────────────

XHS_SOURCES = [
    # T1 — high-signal pain point / recommendation searches
    {"platform": "xiaohongshu", "name": "小红书 宝藏App", "identifier": "search:宝藏App", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 App推荐", "identifier": "search:App推荐", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 好用到哭", "identifier": "search:好用到哭", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 吐槽App", "identifier": "search:吐槽App", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 太难用了", "identifier": "search:太难用了", "tier": 1, "config": {"hot_limit": 20, "language": "zh"}},
    # T2 — vertical searches
    {"platform": "xiaohongshu", "name": "小红书 育儿好物App", "identifier": "search:育儿好物App", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 减肥App测评", "identifier": "search:减肥App测评", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 记账App", "identifier": "search:记账App", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 学习App", "identifier": "search:学习App", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 旅行App", "identifier": "search:旅行App", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 收纳整理", "identifier": "search:收纳整理", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 健身打卡", "identifier": "search:健身打卡", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
    {"platform": "xiaohongshu", "name": "小红书 护肤记录", "identifier": "search:护肤记录", "tier": 2, "config": {"hot_limit": 10, "language": "zh"}},
]

# ── Freelancer ────────────────────────────────────────────────────────────────

FREELANCER_SOURCES = [
    {"platform": "freelancer", "name": "Freelancer AI/ML Demand", "identifier": "category:ai_ml", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Software Demand", "identifier": "category:software_dev", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Chrome Extension", "identifier": "search:chrome extension", "tier": 2, "config": {"hot_limit": 20}},
]

# ── Lemmy ────────────────────────────────────────────────────────────────────

LEMMY_SOURCES = [
    # T1 — high volume, high signal
    {"platform": "lemmy", "name": "Lemmy Technology", "identifier": "community:technology", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://lemmy.world", "max_age_hours": 48, "min_score": 10}},
    {"platform": "lemmy", "name": "Lemmy Selfhosted", "identifier": "community:selfhosted", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://lemmy.world", "max_age_hours": 48, "min_score": 5}},
    {"platform": "lemmy", "name": "Lemmy Programming", "identifier": "community:programming", "tier": 1, "config": {"hot_limit": 30, "instance_url": "https://programming.dev", "max_age_hours": 72, "min_score": 3}},
    {"platform": "lemmy", "name": "Lemmy Linux", "identifier": "community:linux", "tier": 1, "config": {"hot_limit": 25, "instance_url": "https://lemmy.ml", "max_age_hours": 48, "min_score": 5}},
    {"platform": "lemmy", "name": "Lemmy Open Source", "identifier": "community:opensource", "tier": 1, "config": {"hot_limit": 25, "instance_url": "https://lemmy.ml", "max_age_hours": 48, "min_score": 5}},
    # T2 — precise, lower volume
    {"platform": "lemmy", "name": "Lemmy Privacy", "identifier": "community:privacy", "tier": 2, "config": {"hot_limit": 20, "instance_url": "https://lemmy.ml", "max_age_hours": 72, "min_score": 5}},
    {"platform": "lemmy", "name": "Lemmy WebDev", "identifier": "community:webdev", "tier": 2, "config": {"hot_limit": 20, "instance_url": "https://programming.dev", "max_age_hours": 72, "min_score": 2}},
    {"platform": "lemmy", "name": "Lemmy Rust", "identifier": "community:rust", "tier": 2, "config": {"hot_limit": 20, "instance_url": "https://programming.dev", "max_age_hours": 72, "min_score": 2}},
    {"platform": "lemmy", "name": "Lemmy Python", "identifier": "community:python", "tier": 2, "config": {"hot_limit": 20, "instance_url": "https://programming.dev", "max_age_hours": 72, "min_score": 2}},
    {"platform": "lemmy", "name": "Lemmy Godot", "identifier": "community:godot", "tier": 2, "config": {"hot_limit": 20, "instance_url": "https://programming.dev", "max_age_hours": 72, "min_score": 2}},
]

# ── Twitter/X ─────────────────────────────────────────────────────────────────

_TWITTER_T1_CONFIG = {"max_pages": 3, "max_age_hours": 48, "reply_min_score": 10}
_TWITTER_T2_CONFIG = {"max_pages": 2, "max_age_hours": 48, "reply_min_score": 15}

TWITTER_SOURCES = [
    # Layer 1 — Pain phrases + product anchors (EN)
    {"platform": "twitter", "name": "Twitter Pain Points EN", "identifier": '("wish there was" OR "frustrated with" OR "looking for alternative" OR "anyone recommend") (tool OR software OR SaaS OR "open source" OR "self-hosted" OR CLI OR SDK OR API OR plugin) -filter:retweets -filter:replies lang:en min_faves:3', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "pain_points"}},
    {"platform": "twitter", "name": "Twitter Tool Recs EN", "identifier": '("best tool for" OR "what do you use for" OR "anyone know a good" OR "is there an app for") (dev OR developer OR coding OR workflow OR automation OR deploy) -filter:retweets -filter:replies lang:en min_faves:3', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "tool_recommendations"}},
    {"platform": "twitter", "name": "Twitter SaaS Complaints", "identifier": '("terrible UX" OR "so buggy" OR "hate using" OR "why is there no" OR "someone should build") (SaaS OR tool OR software OR dashboard OR workflow OR integration) -filter:retweets -filter:replies lang:en min_faves:3', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "saas_complaints"}},
    # Layer 2 — Competitor-name complaints (EN)
    {"platform": "twitter", "name": "Twitter Competitor Switch", "identifier": '("alternative to" OR "switching from" OR "moved away from" OR "replaced" OR "migrating from") (Jira OR Slack OR Notion OR Trello OR Asana OR Figma OR Airtable OR Zapier OR Heroku OR Vercel) -filter:retweets -filter:replies lang:en min_faves:2', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "competitor_switch"}},
    # Layer 3 — Community hashtag signals (EN)
    {"platform": "twitter", "name": "Twitter Build In Public", "identifier": '(#buildinpublic OR #indiehackers OR #solopreneur) (users OR customers OR revenue OR MRR OR churn OR "launched" OR "pain point") -filter:retweets -filter:replies lang:en min_faves:5', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "buildinpublic"}},
    # Layer 1 — Pain phrases + tech-specific anchors (ZH)
    {"platform": "twitter", "name": "Twitter Pain Points ZH", "identifier": '("太难用" OR "受不了" OR "求推荐" OR "有没有好用的" OR "有什么替代") (开发 OR 编程 OR 代码 OR 开源 OR 效率 OR 工具 OR 插件) -filter:retweets lang:zh min_faves:2', "tier": 1, "config": {**_TWITTER_T1_CONFIG, "community": "pain_points_zh", "language": "zh"}},
    # Layer 2 — Dev-specific frustrations using compound phrases (EN, T2)
    {"platform": "twitter", "name": "Twitter Dev Frustrations", "identifier": '("spent hours debugging" OR "spent hours configuring" OR "waste of time setting up" OR "frustrated with CI" OR "frustrated with deploy") -filter:retweets -filter:replies lang:en min_faves:2', "tier": 2, "config": {**_TWITTER_T2_CONFIG, "community": "dev_frustrations"}},
]

# ── All platform lists for easy iteration ─────────────────────────────────────

_PLATFORM_SOURCES = {
    "reddit": (TIER1_SUBREDDITS, TIER2_SUBREDDITS),
    "hn": (HN_SOURCES, None),
    "v2ex": (V2EX_SOURCES, None),
    "jike": (JIKE_SOURCES, None),
    "rss": (RSS_SOURCES, None),
    "github": (GITHUB_SOURCES, None),
    "stackoverflow": (SO_SOURCES, None),
    "producthunt": (PH_SOURCES, None),
    "devto": (DEVTO_SOURCES, None),
    "lobsters": (LOBSTERS_SOURCES, None),
    "discourse": (DISCOURSE_SOURCES, None),
    "freelancer": (FREELANCER_SOURCES, None),
    "lemmy": (LEMMY_SOURCES, None),
    "juejin": (JUEJIN_SOURCES, None),
    "sspai": (SSPAI_SOURCES, None),
    "xiaohongshu": (XHS_SOURCES, None),
    "twitter": (TWITTER_SOURCES, None),
    "ted": (TED_SOURCES, None),
    "worldbank": (WORLDBANK_SOURCES, None),
    "sam_gov": (SAM_GOV_SOURCES, None),
}


async def seed_sources(
    include_tier2: bool = False,
    update_existing: bool = False,
    include_hn: bool = True,
    include_v2ex: bool = True,
    include_rss: bool = True,
    include_jike: bool = True,
    include_github: bool = True,
    include_so: bool = True,
    include_ph: bool = True,
    include_devto: bool = True,
    include_lobsters: bool = True,
    include_discourse: bool = True,
    include_freelancer: bool = True,
    include_lemmy: bool = True,
    include_juejin: bool = True,
    include_sspai: bool = True,
    include_xiaohongshu: bool = True,
    include_twitter: bool = True,
    include_ted: bool = True,
    include_worldbank: bool = True,
    include_sam_gov: bool = True,
):
    """Seed the sources table with default sources.

    Args:
        include_tier2: Include tier-2 sources.
        update_existing: If True, update config/name/tier on existing entries.
    """
    platform_flags = {
        "reddit": True,  # always include reddit
        "hn": include_hn,
        "v2ex": include_v2ex,
        "rss": include_rss,
        "jike": include_jike,
        "github": include_github,
        "stackoverflow": include_so,
        "producthunt": include_ph,
        "devto": include_devto,
        "lobsters": include_lobsters,
        "discourse": include_discourse,
        "freelancer": include_freelancer,
        "lemmy": include_lemmy,
        "juejin": include_juejin,
        "sspai": include_sspai,
        "xiaohongshu": include_xiaohongshu,
        "twitter": include_twitter,
        "ted": include_ted,
        "worldbank": include_worldbank,
        "sam_gov": include_sam_gov,
    }

    # Build the combined source list
    sources: list[dict] = []
    for platform, enabled in platform_flags.items():
        if not enabled:
            continue
        all_list, tier2_list = _PLATFORM_SOURCES.get(platform, ([], None))
        if tier2_list:
            # Reddit-style: separate tier1/tier2 lists
            sources.extend(all_list)  # tier1
            if include_tier2:
                sources.extend(tier2_list)
        else:
            # Single list with mixed tiers
            if include_tier2:
                sources.extend(all_list)
            else:
                sources.extend([s for s in all_list if s["tier"] == 1])

    async with async_session() as session:
        created = 0
        skipped = 0
        updated = 0
        for source_data in sources:
            stmt = select(Source).where(
                Source.platform == source_data["platform"],
                Source.identifier == source_data["identifier"],
            ).limit(1)
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()
            if existing:
                if update_existing:
                    existing.config = source_data.get("config")
                    existing.name = source_data["name"]
                    existing.tier = source_data["tier"]
                    updated += 1
                else:
                    skipped += 1
                continue
            source = Source(**source_data)
            session.add(source)
            created += 1

        await session.commit()
        logger.info(
            f"Seeded {created} sources, updated {updated}, skipped {skipped} existing"
        )
        return {"created": created, "updated": updated, "skipped": skipped}


async def sync_sources_with_seed():
    """Sync database sources with seed.py definitions.

    - Inserts new sources
    - Updates config/tier/name for existing sources
    - Removes sources with identifiers no longer in seed data
    """
    # Build the full source list (all tiers)
    all_sources: list[dict] = []
    for platform, (main_list, tier2_list) in _PLATFORM_SOURCES.items():
        all_sources.extend(main_list)
        if tier2_list:
            all_sources.extend(tier2_list)

    # Build lookup by (platform, identifier)
    seed_keys = {(s["platform"], s["identifier"]): s for s in all_sources}

    async with async_session() as session:
        created = 0
        updated = 0
        deleted = 0

        # Upsert all seed sources
        for (platform, identifier), source_data in seed_keys.items():
            stmt = select(Source).where(
                Source.platform == platform,
                Source.identifier == identifier,
                Source.user_id.is_(None),
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()
            if existing:
                existing.config = source_data.get("config")
                existing.name = source_data["name"]
                existing.tier = source_data["tier"]
                updated += 1
            else:
                session.add(Source(**source_data))
                created += 1

        # Remove global DB sources whose (platform, identifier) is no longer in seed
        all_db = await session.execute(select(Source).where(Source.user_id.is_(None)))
        for row in all_db.scalars():
            key = (row.platform, row.identifier)
            if key not in seed_keys:
                await session.delete(row)
                deleted += 1

        await session.commit()
        logger.info(
            f"Sync complete: {created} created, {updated} updated, {deleted} removed"
        )
        return {"created": created, "updated": updated, "deleted": deleted}
