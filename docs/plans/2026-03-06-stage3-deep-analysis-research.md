# Stage 3 Deep Analysis Optimization - Research Notes

## Opportunity Evaluation Frameworks Survey

Research conducted 2026-03-06 to find theoretical grounding for our opportunity scoring dimensions.

### Frameworks Reviewed

| Framework | Source | Core Dimensions |
|-----------|--------|----------------|
| **Timmons Model** | Classic entrepreneurship theory | Opportunity, Team, Resources |
| **Duke Entrepreneurship Framework** | Duke University Venture Center | Market Need, Solution Feasibility, Competitive Advantage, Team Capability, Risk/Reward |
| **POEM** (Product Opportunity Evaluation Matrix) | Mind the Product | Customer, Product, **Timing**, Competition, Finance |
| **Paul Graham / YC** | Y Combinator | Problem severity, Founder-market fit, "want it yourself", "can build it", "others haven't noticed" |
| **5D Vision Problem-Opportunity Scoring** | Product Management | Severity, Frequency, Population Size, Value, Opportunity |
| **Isurus Six Dimensions** | Market Research | Market State, Buying Criteria, Competitive Landscape, User Reactions, **Pricing Tolerance**, **Adoption Barriers** |

### Cross-Framework Dimension Frequency

Dimensions that appear across multiple frameworks, ordered by frequency:

1. **Pain/Problem Severity** - ALL frameworks. Severity x frequency is universally the #1 signal.
2. **Market Size** - ALL frameworks. Population x growth. TAM/SAM/SOM in VC context, simpler "enough people?" in indie context.
3. **Competitive Landscape** - ALL frameworks. Not just "how many competitors" but differentiation potential and gap analysis.
4. **Feasibility** - ALL frameworks. Technical complexity, resource requirements, can-it-be-built assessment.
5. **Founder/Team Fit** - YC, Timmons, Duke. Skill alignment, domain expertise, "right person for this problem".
6. **Timing** - POEM, PG (implicit). Why NOW? Market readiness, emerging trends, technology enablers.
7. **Monetization/Pricing Tolerance** - Isurus, Duke, POEM. Willingness to pay, pricing models, revenue viability.

### Key Insights

**Timing is underrated**: POEM framework lists timing as one of five core forces. PG's "few others realize are worth doing" is essentially a timing insight. Good opportunities can fail if too early or too late.

**Monetization != Market Size**: Isurus explicitly separates "pricing tolerance" from market size. A large market with no willingness to pay is not a good opportunity. 5D Vision separates "value to customer" from "opportunity for business".

**Painkiller vs Vitamin**: Multiple frameworks emphasize that B2B painkillers (save time/money) are far easier to monetize than vitamins (nice-to-have). This maps to pain severity classification.

**Adoption Barriers** (Isurus): An often-overlooked dimension. Even if pain is real and market is large, technical integration requirements, behavior change costs, or regulatory hurdles can kill adoption.

### Sources

- [Duke Entrepreneurship - Evaluating an Opportunity](https://sites.fuqua.duke.edu/dukeven/new-venture-guidelines/evaluating-an-opporunity/)
- [POEM Framework - Mind the Product](https://www.mindtheproduct.com/poem-framework/)
- [Problem-Opportunity Scoring Model - 5D Vision](https://www.5dvision.com/post/problem-opportunity-scoring-model/)
- [Six Dimensions to Assess Market Opportunity - Isurus](https://isurusmrc.com/size-market-opportunities/six-dimensions-for-assessing-a-market-opportunity)
- [Paul Graham - How to Get Startup Ideas](https://paulgraham.com/startupideas.html)
- [Timmons Model - Fiveable](https://fiveable.me/topics-in-entrepreneurship/unit-2/opportunity-assessment-frameworks/study-guide/evPqnxERB77y2nri)

---

## Our Revised 7-Dimension Scoring Framework

Based on the research above, we expand from 5 to 7 scoring dimensions:

| Dimension | What It Evaluates | Data Sources | Theoretical Basis |
|-----------|-------------------|-------------|-------------------|
| **Pain** | Severity x frequency | Step 1 pain_points + data_signals engagement | All frameworks |
| **Market** | Audience size x growth | data_signals platform_count/post_count + Step 2 market_context | All frameworks |
| **Competition** | Competitor count x differentiation gap | Step 2 verified competitors | All frameworks |
| **Feasibility** | Technical complexity x solo-dev viability | Step 2 open_source + LLM judgment | All frameworks |
| **Timing** (NEW) | Why now? Market readiness | data_signals recency + trend + Step 2 recent_developments | POEM, PG |
| **Monetization** (NEW) | Willingness to pay x pricing headroom | Step 1 pay_signals + Step 2 pricing_landscape | Isurus, Duke, POEM |
| **Founder Fit** | Skill/interest alignment | prematch (pre-computed) | YC, Timmons |

### Why These 7

- **Pain, Market, Competition, Feasibility**: Universal across all frameworks, non-negotiable.
- **Founder Fit**: Already implemented via Stage 2.7 prematch. Maps to YC's founder-market fit.
- **Timing**: Appeared in POEM as a core force. We have strong data signals for it (post recency, occurrence trend, Step 2 recent developments). Highly data-groundable.
- **Monetization**: Separated from Market per Isurus and 5D Vision research. A large market with no willingness to pay is a trap. We have pay_signals from Step 1 and pricing_landscape from Step 2.

### Considered but Not Added

- **Adoption Barriers** (Isurus): Not added as a scored dimension (hard to quantify from forum posts), but incorporated as a separate `barriers` text field in the output. See "Risks vs Barriers" decision below.
- **Team** (Timmons): Not applicable - our users are solo indie devs, not teams. Founder Fit covers the individual dimension.
- **Risk/Reward** (Duke): Too broad. Decomposed into our specific dimensions (competition risk, feasibility risk, timing risk).

---

## Effectuation Theory — Action Plan Design

### Research Summary

Sarasvathy's Effectuation Theory (Darden, UVA) studies how **expert entrepreneurs** make decisions differently from novices.

**Causation (novice)**: Set goals → predict outcomes → gather resources → execute plan
**Effectuation (expert)**: Assess means → determine affordable loss → act → adapt

### Five Principles of Effectuation

1. **Bird-in-Hand**: Start with who you are, what you know, whom you know. Don't wait for more resources.
2. **Affordable Loss**: Decide what you can afford to lose, not what you expect to gain. Enables cheap failure.
3. **Crazy Quilt**: Build partnerships rather than beating competitors. Co-create with early stakeholders.
4. **Lemonade**: Turn unexpected events into opportunities. Surprises are raw material, not setbacks.
5. **Pilot-in-the-Plane**: Focus on controllable aspects of the future rather than predicting the uncontrollable.

### Design Decision

Our users are indie developers — closer to expert entrepreneurs than VC-backed teams. They think in terms of "what can I do with what I have" not "how big is the TAM."

**Old design**: `next_steps` was a linear plan (Day 1, Week 1) — causation thinking.
**New design**: `action_plan` uses effectuation framework:
- `bird_in_hand`: References user's actual profile facts (skills, projects, networks)
- `affordable_loss`: Minimum investment to test, worst-case scenario
- `validation_experiment`: Concrete, specific experiment (not "validate demand" but "post on r/SaaS and measure responses")
- `first_move`: One action for today

This is differentiated by `relevance_type`:
- **core_match**: bird_in_hand is rich (many applicable skills), first_move is about building
- **adjacent**: bird_in_hand highlights transferable skills, first_move is about learning
- **discovery**: bird_in_hand is sparse, first_move is about research/observation

### Sources

- [Effectuation.org - Five Principles](https://effectuation.org/the-five-principles-of-effectuation-detail)
- [Darden - Effectuation Overview](https://www.darden.virginia.edu/effectuation)
- [EBSCO - Effectuation Theory](https://www.ebsco.com/research-starters/business-and-management/effectuation-theory)

---

## Information Overload & Progressive Disclosure

### Research Summary

Iyengar & Lepper (2000) "jam study": 24 options attracted more attention but 6 options produced 2x more purchases. Barry Schwartz's "Paradox of Choice" — more options lead to decision paralysis, lower satisfaction, and avoidance.

NN/g research confirms: users handle 4-7 options well; beyond that, decision quality drops. However, **domain experts handle more info** if presented with good categorization (Schwartz's own revision).

Key UX principle: **Progressive Disclosure** — show only what's needed at each decision stage.

### Design Decision

Our Step 3 output has 25+ fields. Dumping all at once creates cognitive overload. Users make decisions in stages:

1. **Scan** (2 seconds): "Is this worth clicking?" → needs: title, score, one_liner
2. **Quick evaluate** (1 minute): "Is this worth serious thought?" → needs: tldr, verdict, confidence
3. **Deep evaluate** (5+ minutes): "Should I act?" → needs: full analysis, action plan, scores

**Decision**: Structure output in 3 explicit tiers. Frontend can use these tiers for progressive disclosure. The `tldr` is redesigned from 4 fields to 5 fields (pain, competition, feasibility, timing, action) to cover the key decision dimensions at the evaluation stage.

### Sources

- [Laws of UX - Choice Overload](https://lawsofux.com/choice-overload/)
- [NN/g - Simplicity Wins](https://www.nngroup.com/articles/simplicity-vs-choice/)
- [Iyengar & Lepper (2000) - original jam study](https://faculty.washington.edu/jdb/345/345%20Articles/Iyengar%20%26%20Lepper%20(2000).pdf)

---

## Risks vs Barriers Separation

### Research Summary

Isurus Market Research's Six Dimensions framework explicitly separates **Barriers** from other evaluation dimensions. Barriers are known friction points that prevent adoption, distinct from uncertain risks.

| | Risks | Barriers |
|---|---|---|
| Nature | Uncertain, probabilistic | Known, deterministic |
| Example | "Market might be too small" | "Users must migrate from X, takes 2 weeks" |
| Action | Validate (experiment, research) | Solve (design into product) |

### Design Decision

Current `key_risks` mixes both concepts. Split into:
- `risks`: Top 2 uncertainties that need validation before committing
- `barriers`: Top 2 known adoption friction points that the product must address

This helps users take different actions: risks → design validation experiments, barriers → include in MVP requirements.

### Source

- [Isurus - Six Dimensions to Assess Market Opportunity](https://isurusmrc.com/size-market-opportunities/six-dimensions-for-assessing-a-market-opportunity)

---

## Confidence Level: Data-Derived vs LLM Self-Assessment

### Decision

LLM self-assessment of confidence is unreliable. Research on LLM calibration shows models tend to be overconfident and poorly calibrated (especially on tasks outside their training distribution).

Instead, compute confidence from the **data anchor range widths**. Narrow ranges (2-point spread) mean we have strong data for that dimension. Wide ranges (4+ point spread) mean we're guessing.

```python
def compute_confidence(anchors: dict) -> str:
    widths = [high - low for low, high in anchors.values()]
    avg_width = sum(widths) / len(widths)
    if avg_width <= 2.0: return "high"
    elif avg_width <= 3.0: return "medium"
    else: return "low"
```

This makes confidence an objective measure of "how much data backs this analysis" rather than "how confident does the AI feel."

---

## Web Search Strategy: Qwen web_search vs External API

### Decision

User identified that Qwen's Responses API natively supports `web_search` at 4 yuan/1000 calls. This eliminates the need for external search APIs (Tavily, SerpAPI, etc.).

**Advantages over external search API:**
- No additional dependency or API key
- LLM decides what to search (more intelligent than keyword-based search)
- LLM processes results in-context (no separate parsing step)
- Very low cost (0.004 yuan per search)
- Single LLM call handles both searching and synthesizing

**Architecture simplification:**
- Old plan: Search API → parse results → feed to LLM → synthesize
- New plan: Single Qwen LLM call with web_search tool enabled → structured output

### Search Strategy: Task-Driven, Not Count-Driven

Initial design specified arbitrary search counts (3-5 light, 8-12 heavy). Revised to task-driven: specify concrete research questions, let LLM decide how many searches.

Each search corresponds to a specific research question:
- Per mentioned_tool: verify name, URL, pricing, status (1 search each)
- Find additional competitors (1 search)
- Pricing/business model (1 search)
- Recent market developments (1 search)
- Open source options (1 search, deep tier only)
- Competitor reviews (1-2 searches, deep tier only)
- Industry trends (1 search, deep tier only)
- Paying user cases (1 search, deep tier only)

Search caps (8 basic, 15 deep) prevent runaway costs but don't artificially limit research.

---

## Scoring Weight Decisions

### Weight Rationale

| Dimension | Weight | Rationale |
|-----------|--------|-----------|
| Pain 25% | Highest — without real pain, nothing else matters. All frameworks agree. |
| Feasibility 15% | High for indie devs — limited resources make "can I build it?" critical. |
| Founder Fit 15% | High for solo projects — personal alignment directly affects execution speed. |
| Market 15% | Moderate — indie devs can succeed in niches, don't need massive TAM. |
| Competition 10% | Lower — competitors validate demand (YC philosophy). Differentiation matters more than absence. |
| Timing 10% | Additive — good timing amplifies other dimensions. Bad timing can be waited out. |
| Monetization 10% | Additive — important but can be figured out after validation. Early-stage focus is on pain/solution fit. |

### Formula

```
overall = pain*2.5 + market*1.5 + competition*1.0 + feasibility*1.5 + timing*1.0 + monetization*1.0 + fit*1.5
```

Range: 0-100 (each sub-score 0-10, weights sum to 10.0).
