# Discourse Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

The Discourse collector produces near-useless data:
- `excerpt` field is empty across all 4 instances (0/113 topics had excerpts)
- `content` degrades to just the title (~50 chars)
- `top_comments` is always `[]`
- Pinned posts (years old) pollute results
- No timeliness filtering — 300-day-old topics appear in results
- `source_id` can collide across instances

## Solution

### 1. Two-Phase Collection (like DevTo collector)

**Phase 1 — Listing**: `/latest.json` with filters
- Filter pinned topics
- `max_age_hours` filter (default 72h)
- Fix `source_id` to include instance domain

**Phase 2 — Detail Enrichment**: `/t/{slug}/{id}.json`
- Only for topics with `reply_count >= min_replies` (default 2)
- Fetch full OP body (`cooked` → strip HTML → truncate 3000 chars)
- Fetch top comments (sorted by score, max 10)
- Rate limited: `Semaphore(3)` + `asyncio.sleep(0.5)`

### 2. Instance Selection (Full Replacement)

**Dropped**: Swift Forum, Elixir Forum, Discourse Meta
**Kept**: Rust Forum
**Added**: Obsidian, Hugging Face, Fly.io, Home Assistant, NixOS, Julia, Zig

Selection criteria: daily activity ≥ 5 posts + high product opportunity signal.

| Tier | Instance | Daily Posts | Signal Value |
|------|----------|:-----------:|:------------:|
| T1 | Obsidian (forum.obsidian.md) | 12 | Knowledge tools |
| T1 | Hugging Face (discuss.huggingface.co) | 10 | AI/ML tools |
| T1 | Fly.io (community.fly.io) | 9 | Cloud/DevOps |
| T1 | Home Assistant (community.home-assistant.io) | 9 | IoT/Integrations |
| T2 | Rust Forum (users.rust-lang.org) | 10 | Language tooling |
| T2 | NixOS (discourse.nixos.org) | 9 | DevOps tooling |
| T2 | Julia (discourse.julialang.org) | 6 | Data science |
| T2 | Zig (ziggit.dev) | 11 | New language tools |

### 3. Data Flow

```
listing API (1 request per instance)
  → filter pinned + age
  → engagement filter (min_replies)
  → detail API (N requests, semaphore=3, 0.5s delay)
  → keyword filter
  → CollectedPost list
```
