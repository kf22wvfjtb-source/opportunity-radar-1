# Landing Page Redesign Design

Date: 2026-03-07
Status: Approved

## Overview

Redesign the landing page to reflect the product's evolved capabilities, with personalization as a core selling point. The narrative shifts from "AI scans forums for opportunities" (generic tool) to "Find the opportunity that's uniquely yours" (personalized co-pilot).

Core vision: **Help entrepreneurs find THEIR opportunities** — not a generic list, but opportunities matched to their skills, background, and goals.

## Page Structure

```
LandingNav
HeroSection          (updated copy)
StatsBar             (updated metrics)
ProblemSection       (moved before Era, updated numbers)
EraSection           (unchanged)
01 Collect           (updated copy & tags)
02 Analyze           (rewritten — depth & credibility)
03 Personalize       (NEW section)
04 Discover          (updated — playbook framing)
CTASection           (updated copy)
FooterSection        (unchanged)
```

Key structural changes:
1. Problem and Era sections swap order (pain first, then context)
2. New "03 Personalize" feature section added
3. Original "03 Discover" becomes "04 Discover"

## Bilingual Copy

### Hero Section

| Element | EN | ZH |
|---------|----|----|
| Badge | Built for indie hackers & founders | 为独立开发者和创业者打造 |
| Title | Find your next opportunity | 找到你的下一个机会 |
| Subtitle | It knows what you're good at. It knows what the market needs. Every morning, it connects the two. | 它知道你擅长什么。它知道市场需要什么。每天早上，它把两者连接起来。 |
| Primary CTA | Get your opportunities | 获取你的机会 |
| Secondary CTA | See how it works | 了解工作原理 |
| Mockup | Keep existing product preview carousel | 保持现有产品预览轮播 |

### Stats Bar

| EN | ZH |
|----|----|
| **15+** platforms | **15+** 个平台 |
| **7-dimension** analysis | **7 维**深度分析 |
| **Personalized** to you | 为**你**量身定制 |

### Problem Section

Order: Now appears BEFORE Era section (was after).

Quote and scrolling post wall: unchanged.

Before/after numbers updated:

| Before (EN) | After (EN) | Before Label (EN) | After Label (EN) |
|-------------|------------|--------------------|--------------------|
| 3 hrs/day | 5 min | scrolling forums | reading your report |
| 10,000+ | ~30 | posts to dig through | curated opportunities |
| 1 gut feel | 7 dimensions | to decide what to build | of data-backed scoring |

| Before (ZH) | After (ZH) | Before Label (ZH) | After Label (ZH) |
|-------------|------------|--------------------|--------------------|
| 3 小时/天 | 5 分钟 | 刷论坛找灵感 | 看你的报告 |
| 10,000+ | ~30 | 条帖子被扫描 | 个精选机会 |
| 1 个直觉 | 7 个维度 | 凭感觉决定做什么 | 数据驱动的评分体系 |

### Era Section

No changes to content. Only change is position (now after Problem instead of before).

### 01 Collect

| Element | EN | ZH |
|---------|----|----|
| Number | 01 -- Collect | 01 -- 采集 |
| Title | Aggregate from every source | 聚合所有数据源 |
| Desc | Reddit, Hacker News, GitHub, ProductHunt, TechCrunch, V2EX and more -- 15+ platforms and growing, so no signal slips through. | Reddit、Hacker News、GitHub、ProductHunt、TechCrunch、V2EX 等 -- 15+ 个平台且持续增加，不遗漏任何信号。 |
| Tag 1 | 15+ platforms & growing | 15+ 平台持续扩展 |
| Tag 2 | EN + ZH bilingual | 中英双语覆盖 |
| Tag 3 | Real-time monitoring | 实时监控 |
| Mockup | Update source list to reflect actual platforms (15+), keep toggle UI style | 更新数据源列表以反映实际平台 |

### 02 Analyze

| Element | EN | ZH |
|---------|----|----|
| Number | 02 -- Analyze | 02 -- 分析 |
| Title | Research-grade analysis, not guesswork | 调研级深度分析，不是拍脑袋 |
| Desc | Every opportunity goes through 7-dimension scoring with real user quotes extracted from posts and web-verified competitor research -- not LLM hallucinations. | 每个机会都经过 7 维评分，包含从帖子中提取的真实用户原话和联网验证的竞品调研 -- 不是 AI 幻觉。 |
| Tag 1 | 7-dimension scoring | 7 维评分体系 |
| Tag 2 | Real user voices | 真实用户声音 |
| Tag 3 | Verified competitors | 验证过的竞品 |
| Mockup | Opportunity card showing: score bars (3-4 dimensions), a quoted user voice with source link, competitor list with verification badge | 机会卡片展示评分条 + 用户原话引用 + 竞品列表 |

### 03 Personalize (NEW)

| Element | EN | ZH |
|---------|----|----|
| Number | 03 -- Personalize | 03 -- 个性化 |
| Title | Same opportunity, different playbook | 同一个机会，不同的打法 |
| Desc | The system learns your skills, interests, and goals. Every opportunity is re-analyzed through your lens -- not filtered out, but reframed with your unique path to build it. | 系统学习你的技能、兴趣和目标。每个机会都从你的视角重新分析 -- 不是过滤掉，而是找到属于你的切入方式。 |
| Tag 1 | Learns your profile | 学习你的画像 |
| Tag 2 | Skill-matched scoring | 技能匹配评分 |
| Tag 3 | Personalized action plan | 个性化行动方案 |
| Mockup | Comparison view of the same opportunity for two different users (see Mockup Design below) |

#### 03 Personalize Mockup Design

Show the same opportunity ("API Testing CLI Tool") analyzed for two different user profiles:

**User A: Full-stack Developer (Go + React)**
- Founder Fit: 9.2/10
- Insight: "Your Go + CLI experience is a perfect match"
- First step: "Build a prototype using your existing auth library"

**User B: Frontend Designer (Figma + CSS)**
- Founder Fit: 4.1/10
- Insight: "Requires CLI/backend skills outside your strengths"
- Alternative: "But you could build the companion Web Dashboard to enter this ecosystem"

This communicates three things:
1. The system understands each user differently
2. Opportunities aren't filtered -- they're reframed
3. Actionable advice is personalized to your specific skills

### 04 Discover

| Element | EN | ZH |
|---------|----|----|
| Number | 04 -- Discover | 04 -- 发现 |
| Title | Your daily playbook -- open, read, act | 你的每日行动手册 -- 打开、阅读、行动 |
| Desc | Every morning, a prioritized briefing lands in your inbox. Opportunities ranked by your fit, each with a concrete first step. 5 minutes from open to action. | 每天早上，一份按优先级排好的简报送到你面前。机会按你的匹配度排序，每个都附带具体的第一步。从打开到行动，只需 5 分钟。 |
| Tag 1 | 5-min briefing | 5 分钟简报 |
| Tag 2 | Personalized ranking | 个性化排序 |
| Tag 3 | Actionable next step | 可执行的下一步 |
| Mockup | Update existing daily report mockup to show: personalized ranking indicators, "matched to 3 of your skills" badge, and a "First step" line on each card | 更新报告 mockup，加入个性化排序标记和行动方案 |

### CTA Section

| Element | EN | ZH |
|---------|----|----|
| Title | Your next opportunity is waiting | 你的下一个机会正在等你 |
| Button | Get your opportunities | 获取你的机会 |

### Footer

No changes.

## Unchanged Sections

- **LandingNav**: No copy changes needed
- **EraSection**: Content unchanged, only position moves (after Problem instead of before)
- **FooterSection**: No changes

## i18n Keys to Add/Update

New keys needed:
- `landing.hero.*` -- badge, title, subtitle, CTA updates
- `landing.stats.*` -- new metric labels
- `landing.pain.stat2*`, `landing.pain.stat3*` -- updated numbers and labels
- `landing.sections.personalize.*` -- entirely new section
- `landing.sections.analyze.*` -- rewritten
- `landing.sections.collect.*` -- updated desc and tags
- `landing.sections.discover.*` -- updated title, desc, tags
- `landing.cta.*` -- updated title

## Implementation Notes

1. **Landing.tsx**: Add 03 Personalize FeatureSection, swap Problem/Era order
2. **feature-mockups.tsx**: Add `PersonalizeMockup` component, update `AnalyzeMockup` and `DiscoverMockup`
3. **en.ts / zh.ts**: Update all landing.* keys per bilingual copy above
4. **stats-bar.tsx**: Update to 3 new metrics (no longer numeric-only -- needs layout adjustment for text values like "Personalized to you")
5. **problem-section.tsx**: Update before/after stat data (third pair changes from percentage to "1 gut feel / 7 dimensions" -- may need layout adjustment)
6. **CollectMockup**: Update source list to show more platforms (15+)
