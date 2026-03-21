# Pipeline Full Evaluation Report

**Date:** 2026-03-07
**User:** demo@test.com (1fc383a5, 10 categorized facts, narrative profile)
**Status:** Terminated at ~60% completion (Stage 3 Step 2 Market Research)
**Total runtime before kill:** ~97 min
**Total LLM calls:** 624
**Total tokens:** 3,142,118
**Total cost (partial):** ¥1.60

---

## Stage 0: Data Collection

**Time:** ~2 min | **Cost:** ¥0 | **Status: OK**

| Metric | Value |
|--------|-------|
| Sources configured | 183 |
| Sources processed | 157 |
| Posts collected | 2,412 (dedup -> 2,351) |
| Platforms with data | 14/15 |
| Collection errors | 24 |
| Zero-yield sources | 12 |

### Platform Breakdown
```
github        768 posts (32%)
reddit        380 posts (16%)
v2ex          209 posts (9%)
devto         192 posts (8%)
producthunt   174 posts (7%)
rss           136 posts (6%)
discourse     120 posts (5%)
juejin         83 posts (3%)
lemmy          83 posts (3%)
stackoverflow  73 posts (3%)
hn             71 posts (3%)
sspai          57 posts (2%)
freelancer     40 posts (2%)
jike           26 posts (1%)
lobsters        0 posts (0%)
```

### Issues

1. **Rate limiting (429) on 3 platforms:**
   - Lobsters: 100% failure (both sources), 429 on all requests
   - StackOverflow: 6+ errors, mostly 429 after first few requests
   - Jike: 429 on comment fetching

2. **V2EX 403 Forbidden** on API v2 (programmer, macos nodes), but some other nodes still work (collected 209 posts total)

3. **GitHub over-representation:** 768/2412 = 32% of all posts. Many GitHub search-based sources return 0 posts (query strings like `"manually doing" OR "manual process"` don't match). GitHub issues are often bug reports, not opportunity signals.

4. **12 zero-yield sources** — mostly GitHub search queries and Lobsters

### Quality Assessment
- Collection speed and coverage are good
- 2 minutes for 2300+ posts across 14 platforms is acceptable
- Need to audit zero-yield GitHub search sources and consider disabling them
- Lobsters needs either rate limit handling or disabling

---

## Stage 1: Rough Filter

**Time:** ~2 min | **Cost:** ¥0.23 | **LLM calls:** 161 | **Status: OK**

| Metric | Value |
|--------|-------|
| Input | 2,351 posts |
| Output | 310 posts |
| Pass rate | 13.2% |
| Batch size | ~15 posts/call |
| Concurrency | 8 batches |
| Model | qwen3.5-flash |
| Avg tokens/call | 3,531 prompt + 563 completion |

### Issues

1. **Pass rate (13.2%) needs validation** — Is it too strict or too lenient? No ground-truth comparison available. Need to sample rejected posts to check for false negatives.

2. **No pass rate by platform** — Would be useful to know if some platforms have much higher/lower pass rates, indicating keyword filter vs LLM filter misalignment.

3. **All posts treated equally** — A Reddit post with 500 upvotes and 200 comments gets the same treatment as a single GitHub issue with 0 reactions. Signal strength should factor into filtering.

### Quality Assessment
- Speed and cost are excellent: ¥0.23 for 2,351 posts in 2 minutes
- Batch processing (15 posts/batch, 8 concurrent) is well-designed
- Using flash model is the right choice for this stage
- **This stage has no blocking issues**

---

## Stage 2: Clustering

**Time:** ~3 min | **Cost:** ¥0.02 | **LLM calls:** 2 | **Status: CRITICAL ISSUES**

| Metric | Value |
|--------|-------|
| Input | 310 posts |
| Embedding | text-embedding-v4 (1024-dim) |
| HAC clusters | 277 (21 multi-post, 256 single-post) |
| After LLM review | 254 (removed 23) |
| LLM calls | 2 (naming + review) |

### Sub-steps
- **2a Embedding:** 310 posts embedded in ~3s (batch API) — fast
- **2b HAC:** Produced 277 clusters, **92.4% single-post** — too fragmented
- **2c Naming:** LLM named 21 multi-post clusters (4,173+5,797 tokens)
- **2d Review:** LLM reviewed all 277, removed only 23 (14,747+16,927 tokens) — too permissive

### Critical Issues

1. **92.4% single-post clusters (256/277)** — The HAC distance threshold is too strict. Most posts are not being grouped together even when they discuss similar topics. This means the clustering step is essentially not clustering — it's just passing individual posts through.

2. **LLM review removes only 8.3%** — The review step (2d) should be more aggressive at merging similar single-post clusters or removing low-signal ones. Currently it only removed 23 out of 277.

3. **254 clusters flow into ALL downstream stages** — This is the root cause of the entire pipeline being too slow. Every subsequent stage processes all 254 clusters with individual LLM calls.

4. **No minimum signal threshold** — A single post with 0 upvotes and 0 comments becomes a cluster and gets full deep analysis. There should be a minimum evidence threshold (e.g., multi-post cluster OR high-engagement single post).

### Recommended Fixes

- **Loosen HAC distance threshold** to produce more multi-post clusters (currently too strict)
- **Add cluster quality filter** after 2d: require either multi-post cluster OR single post with high engagement (e.g., score > 10, comments > 5)
- **Cap cluster count** for downstream processing: top-N by (post_count * avg_engagement) — suggest N=30
- **Merge similar single-post clusters** using a second pass with lower similarity threshold

---

## Stage 2.5: Historical Opportunity Matching

**Time:** ~13 min | **Cost:** ¥0.08 | **LLM calls:** 6 | **Status: SLOW, DESIGN FLAW**

| Metric | Value |
|--------|-------|
| Input | 254 clusters x 144 historical opps |
| Batches | 6 (50 clusters/batch) |
| Tokens | 49K prompt + 116K completion |
| Avg completion/batch | ~20K tokens |

### Issues

1. **Original code (pre-fix) sent all 254 clusters + 144 historical opps in one prompt (27,885 chars) — caused repeated 120s timeouts and ~18 min of failed retries before graceful fallback.** Fixed during evaluation by batching into groups of 50.

2. **Even after batching: 13 minutes** — Each batch takes ~2 min because the LLM must output a full JSON with entries for every cluster (mostly null). Output tokens are ~2.4x input tokens.

3. **Wasteful output format** — Requiring `{"1": null, "2": null, "3": "uuid", ...}` for every cluster means 80%+ of output tokens are just `null` entries. Should only ask LLM to output matched pairs.

4. **LLM-based matching is wrong approach for this** — Embedding cosine similarity between cluster titles and historical opportunity titles would be 100x faster, zero cost, and probably more accurate.

### Recommended Fixes

- **Replace LLM matching with embedding similarity:** Compute embeddings for cluster titles and historical opp titles, use cosine similarity threshold (e.g., >0.85) to find matches. Zero LLM cost, <1 second.
- **If keeping LLM:** Only output matched pairs (not null entries), reduces output by ~80%.
- **Pre-filter:** Only attempt matching for multi-post clusters or high-signal clusters.

---

## Stage 2.7: Profile Pre-Matching

**Time:** ~15 min | **Cost:** ¥0.06 | **LLM calls:** 12 | **Status: SLOW**

| Metric | Value |
|--------|-------|
| Input | 254 clusters x 10 user facts |
| Batches | 12 |
| Tokens | 21K prompt + 88K completion |
| Avg completion/batch | ~7.3K tokens |

### Issues

1. **15 minutes to match 254 clusters against 10 facts** — Each batch processes ~20 clusters, takes ~1 min. Sequential batches.

2. **Output tokens >> input tokens (4.2x)** — The LLM generates detailed match reasoning for every cluster, most of which is "not relevant". Should only elaborate on actual matches.

3. **Scales linearly with cluster count** — If clusters were capped at 30, this would take ~2 min.

### Recommended Fixes

- **Reduce to 30 clusters** upstream — this alone cuts time from 15 min to ~2 min
- **Two-pass approach:** First pass: binary relevant/not-relevant for all clusters (one LLM call). Second pass: detailed scoring only for relevant ones.
- **Consider embedding-based pre-filter:** Match fact keywords against cluster content using keyword/embedding overlap before sending to LLM.

---

## Stage 3 Step 1: Evidence Extraction

**Time:** ~23 min | **Cost:** ¥1.00 | **LLM calls:** 253 | **Status: BIGGEST COST, QUALITY CONCERN**

| Metric | Value |
|--------|-------|
| Clusters processed | 254 |
| LLM calls | 253 |
| Model | qwen3.5-flash |
| Tokens | 262K prompt + 1,534K completion |
| Avg per call | 1,034 prompt + 6,062 completion |
| Concurrency | 10 (semaphore) |
| Actual throughput | ~5.5s/call avg |

### Critical Issues

1. **62.4% of total pipeline cost** — ¥1.00 out of ¥1.60, just for evidence extraction.

2. **Completion/prompt ratio = 5.9x** — For "extraction" task, output should be smaller than input. A ratio >5x suggests the LLM is generating/hallucinating content rather than extracting from source. The average input is only 1,034 tokens (one small post) but output is 6,062 tokens.

3. **Single-post evidence extraction is meaningless** — 92% of clusters have only 1 post. "Extracting evidence" from a single short post just reformats the content into a structured JSON, adding no value. The LLM is essentially paraphrasing one post and calling it "evidence".

4. **No output length constraint** — The extraction prompt doesn't limit output size, so the LLM generates elaborate JSON with user_voices, demand_signals, pain_indicators, mentioned_tools, etc. for even trivial single-post clusters.

5. **23 minutes despite concurrency=10** — Qwen API may have rate limiting that effectively serializes calls.

### Recommended Fixes

- **Skip evidence extraction for single-post clusters** — Just use the post content directly. Only run extraction for multi-post clusters (2+ posts) where aggregation adds value.
- **Add max_tokens constraint** — Limit output to 2,000 tokens per extraction instead of default 4,096.
- **Cap at 30 clusters** upstream — reduces from 253 to ~30 LLM calls, ¥1.00 -> ¥0.12
- **Validate extraction quality** — Sample outputs and check if extracted "user voices" actually come from the source posts, not hallucinated.

---

## Stage 3 Step 2: Market Research (NOT COMPLETED)

**Time:** 40+ min (killed) | **Cost:** ¥0.21 (partial) | **LLM calls:** 188 (partial) | **Status: KILLED**

| Metric | Value |
|--------|-------|
| Quick score calls | ~130 (one per cluster) |
| Research calls made | ~58/254 |
| Remaining | ~196 research calls |
| Estimated total time | ~80 min |

### Critical Issues

1. **Quick scoring: 130 additional LLM calls** — Before research even starts, `quick_score()` runs for every cluster to determine research priority. That's 130 more LLM calls just for scoring.

2. **ALL 254 clusters get researched** — Only 5 are marked `is_deep=True` for deep research, but the remaining 249 still get basic research (one LLM call each).

3. **~15s per research call** — Each basic research call takes ~15s with very small prompts (100-800 tokens input), suggesting high API latency or rate limiting.

4. **Web search (enable_search) for deep tier** — The 5 deep-research clusters use Qwen's web search feature, which is good but adds latency.

5. **Estimated total: ~80 min just for this step** — Completely unacceptable for a user-facing product.

### Recommended Fixes

- **Only research top 20-30 clusters** — Skip research for low-priority clusters entirely
- **Remove quick_score() as separate step** — Integrate scoring into evidence extraction or pre-matching, don't add another 254 LLM calls
- **Batch basic research** — Instead of one call per cluster, batch 5-10 clusters into a single research prompt
- **Set hard time budget** — If research hasn't finished in 5 minutes, stop and use what we have

---

## Stage 3 Step 3: Deep Synthesis (NOT REACHED)

**Estimated:** ~30 min | ~¥1.00 | ~254 LLM calls

### Projected Issues (based on code review)

1. Same problem: 254 clusters would each get a separate synthesis call
2. Each synthesis call generates full opportunity card (title, description, scoring, action plan, etc.)
3. Estimated ~30 min and ~¥1.00

---

## Stage 4: Report Generation (NOT REACHED)

**Estimated:** ~2 min | ~¥0.01 | 1 LLM call

### Projected Assessment
- This stage is fine — single LLM call to generate narrative report from top opportunities
- No scaling issue since it only runs once per user per day

---

## Cross-Cutting Issues

### 1. Token Output Explosion
Multiple stages have completion >> prompt ratio:

| Stage | Prompt | Completion | Ratio |
|-------|--------|------------|-------|
| Hist Matching | 49K | 116K | 2.4x |
| Pre-matching | 21K | 88K | 4.2x |
| Evidence | 262K | 1,534K | **5.9x** |
| Research | 24K | 336K | **14x** |

For extraction/matching tasks, output should be <= input. High ratios indicate LLMs generating content rather than extracting/analyzing. Fix: add explicit `max_tokens` constraints and instruct "be concise, only output matched/relevant items".

### 2. No Cluster Truncation Gate
The pipeline has no gate between clustering (Stage 2) and deep analysis (Stage 3). Every cluster, regardless of quality or signal strength, gets full treatment. This is the single biggest issue.

### 3. Double Retry Amplification
The OpenAI SDK has built-in retries (2 retries, ~120s timeout each), and our provider adds another 3 retries on top. When a call times out, worst case is 3 * 3 * 120s = 18 minutes of retrying before failure. Need to either disable SDK retries or reduce our retry count.

### 4. Sequential Bottlenecks
Several stages that claim concurrency are effectively sequential:
- Historical matching: sequential batches (each waits for previous)
- Pre-matching: sequential batches
- Evidence extraction: semaphore=10 but API rate limits throttle to ~2-3 concurrent
- Research: semaphore=5 but similar rate limiting

### 5. Missing "Good Enough" Fast Path
For most users, the top 5-10 opportunities matter. The pipeline should have a fast path: quickly identify top candidates, do deep analysis on those, generate report. Currently it treats every cluster equally.

---

## Cost Projection

### Current (broken)
| Metric | Per Run | Monthly (1 user) | Monthly (100 users) |
|--------|---------|-------------------|---------------------|
| Time | ~130 min | ~65 hours | ~217 hours |
| Cost | ~¥3.00 | ~¥90 | ~¥9,000 |
| LLM calls | ~1,000 | ~30,000 | ~3,000,000 |

### Target (after fixes)
| Metric | Per Run | Monthly (1 user) | Monthly (100 users) |
|--------|---------|-------------------|---------------------|
| Time | < 10 min | ~5 hours | ~17 hours |
| Cost | < ¥0.30 | ~¥9 | ~¥900 |
| LLM calls | < 80 | ~2,400 | ~240,000 |

---

## Fix Priority

### P0 (Must fix before commercialization)
1. **Add cluster truncation gate** — After Stage 2, rank clusters by (post_count * avg_score + engagement_score) and only pass top 30 to Stage 3
2. **Add minimum signal threshold** — Single-post clusters must have minimum engagement (score > 10 OR comments > 5) to proceed
3. **Skip evidence extraction for single-post clusters** — Use post content directly
4. **Only research top-N clusters** — Don't research all clusters, only the ones passing the gate

### P1 (Should fix)
5. **Replace historical matching with embedding similarity** — Eliminate 6 LLM calls (~13 min)
6. **Remove quick_score() as separate step** — Fold into pre-matching or use data signals
7. **Add max_tokens constraints** to all prompts — Especially evidence (cap at 2000) and research (cap at 1500)
8. **Fix double retry amplification** — Disable OpenAI SDK retries or reduce provider retries

### P2 (Nice to have)
9. **Improve HAC threshold** — Tune to produce more multi-post clusters
10. **Batch basic research** — Multiple clusters per research LLM call
11. **Add time budget** — Hard cutoff per stage (e.g., 3 min max for research)
12. **Platform-weighted filtering** — High-engagement posts get priority in Stage 1
