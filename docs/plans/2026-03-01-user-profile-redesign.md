# User Profile System Redesign

Date: 2026-03-01
Status: Approved, pending implementation

## Design Principle

**Core idea**: Confidence-driven progressive matching.

- Low confidence (new user / few feedbacks) → broad display, light ranking
- High confidence (active user / many feedbacks) → strong ranking, de-emphasize low-match items
- System auto-adjusts based on data volume; user does not need to intervene

## Storage Model: Fact List

Replace the current "merged natural language profile + structured weights" model with a **ChatGPT Memory-style fact list**.

### Fact Schema

```
{
  id:                  UUID
  user_id:             UUID
  fact:                String       // Natural language fact description
  source:              Enum         // stated | learned | onboarding
  created_at:          Timestamp
  last_reinforced_at:  Timestamp
  evidence_count:      Int          // Positive evidence count
  contradict_count:    Int          // Contradictory signal count
  evidence_refs:       JSONB        // [{feedback_id, action, opportunity_title}]
  is_active:           Boolean      // Set to false when user deletes
}
```

### Confidence Scoring for Prompt Injection

```
confidence = evidence_count × recency_weight - contradict_count × 2

recency_weight:
  Reinforced within 7 days  → 1.0
  Within 30 days            → 0.8
  Within 90 days            → 0.5
  Over 90 days              → 0.3
```

When injecting into Stage 3 prompt, sort by confidence descending, take top N facts.

## Fact Lifecycle

### Sources

| Source | Trigger | Fact source type |
|--------|---------|-----------------|
| Onboarding questionnaire | First login | `onboarding` |
| Settings stated_profile | User edits profile text | `stated` |
| Feedback behavior | interested/dismissed/building | `learned` |
| Search/filter actions | User searches or filters | `learned` |

### Real-time Append

On each feedback event (interested / dismissed / building):
1. LLM(fast) extracts 0-2 candidate facts from the opportunity summary + action + reason
2. Dedup against existing facts:
   - Semantic duplicate → reinforce existing fact (evidence_count++)
   - Semantic contradiction → keep both, increment contradict_count on the older one
   - Novel → append as new fact

### Periodic Consolidation

Trigger: every 10 new feedbacks OR before each pipeline run.

LLM(standard) receives the full fact list with metadata and:
- Merges semantically duplicate facts
- Resolves contradictions (recent > old, stated > learned)
- Updates wording for accuracy
- Retires low-confidence stale facts

### User Management

Settings page displays the fact list. User can delete inaccurate facts (is_active = false).

## Signal Collection

### Phase 1 (Use existing data, implement now)

- interested / dismissed / building feedback + reason text
- Search keywords and filter conditions (frontend logs, report to backend)
- Settings stated_profile changes

### Phase 2 (Requires frontend instrumentation, later iteration)

- Opportunity detail expand event (weak positive signal)
- Detail page dwell time (>30s = serious reading)
- Section visibility tracking (IntersectionObserver, reveals which dimensions user cares about)

## Matching Mechanism

### Improved Stage 3 Prompt Injection

```
## User Preference Profile

Known facts about this user (ordered by confidence):
1. [fact1] (5 evidence, recent)
2. [fact2] (3 evidence, recent)
3. ...

Score preference_match_score considering ALL facts above.
You MUST provide a "preference_match_reason" field explaining
which facts influenced your score and why.
```

Stage 3 output gains a new field: `preference_match_reason: string`.

### Future: Pre-ranking (not in v1)

After Stage 3 quick scoring, use facts to adjust cluster ranking before selecting Top 25 for deep analysis. Deferred until v1 fact list mechanism is validated.

### Future: Personalized Weights (not in v1)

Customize the overall_score formula weights per user based on which dimensions they consistently value. Deferred until sufficient data.

## Cold Start

### Onboarding Questionnaire (2-3 questions, on first login)

1. What's your current situation? (solo dev looking for side project / full-time founder / employed looking for side income / just curious)
2. What types of products interest you? (multi-select: devtools / productivity / AI apps / SaaS / browser extensions / open to anything)
3. Anything else you'd like us to know? (optional free text)

Answers are immediately converted to `source=onboarding` facts.

### First Report Guidance

On the first report page, prominently prompt the user to mark a few opportunities as interested/dismissed. Each action immediately triggers fact extraction.

## Frontend Changes

1. **Settings page**: Add "What we know about you" section showing fact list with delete buttons
2. **Opportunity detail panel**: Add "Match with you" section showing score + preference_match_reason
3. **Onboarding flow**: Lightweight questionnaire on first login
4. **First report page**: Feedback guidance prompt for new users

## Migration Strategy

- Existing `user_stated_profile` → Convert to source=stated facts
- Existing `learned_profile` → Convert if exists (currently never generated in production)
- `category_weights`, `keyword_affinities`, `anti_patterns` → Deprecate
- `merged_profile` → Deprecate, replaced by fact list

## Current System Bugs (to fix during implementation)

1. **Pipeline doesn't fallback to stated_profile**: `pipeline.py` reads `merged_profile` directly, doesn't fall back to `user_stated_profile` when merged is None
2. **Learning never triggers**: `PreferenceLearner.learn_and_update()` is implemented but never called anywhere in production
3. **Frontend API field mismatch**: Backend returns `total_feedback`, frontend expects `feedback_count`

These bugs become irrelevant after the redesign (the entire preference model is replaced), but should be noted for context.

## Design Decisions Log

| Decision | Choice | Reasoning |
|----------|--------|-----------|
| Storage format | Fact list over embedding | Small data volume, LLM-based matching engine, need explainability |
| Tech capability dimension | Not modeled | AI era makes language/framework skills less of a hard constraint |
| Update strategy | Real-time append + periodic consolidation | Low feedback frequency makes per-event LLM calls affordable; periodic merge handles duplicates/contradictions |
| Confidence model | evidence_count × recency - contradictions | Natural preference drift: old unreinforced facts fade; contradictions actively penalized |
| User transparency | Display + deletable (level 2) | Level 1 (read-only) frustrates users who see wrong facts; Level 3 (full edit) introduces format issues and overlaps with stated_profile |
| Matching mechanism | Improved prompt injection only (level 1) | Minimal change, high impact; pre-ranking deferred until validated |
| Cold start | Onboarding questionnaire + first report guidance | Combined approach covers both initial profile and rapid feedback collection |
| Match explanation | Show preference_match_reason in detail panel | Low cost (LLM already produces it), high trust-building value |
