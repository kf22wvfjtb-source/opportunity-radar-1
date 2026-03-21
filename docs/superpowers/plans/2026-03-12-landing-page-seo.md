# Landing Page SEO Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the landing page fully indexable by Baidu and other search engines via build-time prerendering, meta tags, structured data, and semantic HTML.

**Architecture:** Add `vite-prerender-plugin` to Vite build pipeline to prerender the `/` route into full HTML at build time. Use React 19 native metadata hoisting for `<title>`, `<meta>`, and `<link>` tags — no extra library needed. Add static SEO files (robots.txt, sitemap.xml) and optimize Chinese copy for target keywords.

**Tech Stack:** vite-prerender-plugin, React 19 native `<title>`/`<meta>`, JSON-LD structured data

**Spec:** `docs/superpowers/specs/2026-03-12-landing-page-seo-design.md`

---

## File Structure

| File | Action | Responsibility |
|------|--------|----------------|
| `frontend/public/robots.txt` | Create | Crawler access rules |
| `frontend/public/sitemap.xml` | Create | Page index for search engines |
| `frontend/nginx.conf` | Modify | Add robots.txt/sitemap.xml routes |
| `frontend/src/i18n/zh.ts` | Modify | SEO-optimized Chinese copy for landing page |
| `frontend/src/pages/Landing.tsx` | Modify | React 19 meta tags, OG tags, JSON-LD |
| `frontend/src/components/landing/hero-section.tsx` | Modify | Add `aria-label` to section |
| `frontend/src/components/landing/problem-section.tsx` | Modify | Add `aria-label` to section |
| `frontend/src/components/landing/era-section.tsx` | Modify | Add `aria-label`, verify `alt` on images |
| `frontend/src/components/landing/cta-section.tsx` | Modify | Add `aria-label` to section |
| `frontend/src/components/landing/stats-bar.tsx` | Modify | Add `aria-label` to section |
| `frontend/src/components/landing/feature-section.tsx` | Modify | Add `aria-label` to section, use `<h3>` for sub-features |
| `frontend/src/i18n/index.ts` | Modify | Support prerender environment default language |
| `frontend/index.html` | Modify | Update fallback `<title>` |
| `frontend/package.json` | Modify | Add `vite-prerender-plugin` |
| `frontend/vite.config.ts` | Modify | Configure prerender plugin |

---

## Chunk 1: SEO Infrastructure & Content

### Task 1: Static SEO files (robots.txt, sitemap.xml)

**Files:**
- Create: `frontend/public/robots.txt`
- Create: `frontend/public/sitemap.xml`

- [ ] **Step 1: Create robots.txt**

```
User-agent: *
Allow: /
Disallow: /settings
Disallow: /admin
Disallow: /my-opportunities
Disallow: /explore
Disallow: /login
Disallow: /register
Disallow: /me
Disallow: /tracking
Disallow: /history

Sitemap: https://app.opportunityradar.com/sitemap.xml
```

- [ ] **Step 2: Create sitemap.xml**

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://app.opportunityradar.com/</loc>
    <lastmod>2026-03-12</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>
```

- [ ] **Step 3: Verify files exist in public/**

Run: `ls -la frontend/public/robots.txt frontend/public/sitemap.xml`
Expected: Both files listed.

- [ ] **Step 4: Commit**

```bash
git add frontend/public/robots.txt frontend/public/sitemap.xml
git commit -m "feat(seo): add robots.txt and sitemap.xml"
```

---

### Task 2: Nginx config update

**Files:**
- Modify: `frontend/nginx.conf:15-17` (add before SPA catch-all)

- [ ] **Step 1: Add robots.txt and sitemap.xml location blocks**

Add these two blocks BEFORE the `location / { ... }` block in `frontend/nginx.conf`:

```nginx
# SEO: serve robots.txt and sitemap.xml directly
location = /robots.txt {
    access_log off;
}

location = /sitemap.xml {
    access_log off;
    add_header Content-Type "application/xml; charset=utf-8";
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/nginx.conf
git commit -m "feat(seo): add nginx routes for robots.txt and sitemap.xml"
```

---

### Task 3: Chinese copy optimization

**Files:**
- Modify: `frontend/src/i18n/zh.ts:420-426` (landing.hero section)

- [ ] **Step 1: Update hero section Chinese copy**

Change these keys in `zh.ts` under `landing.hero`:

```typescript
hero: {
  badge: "为开发者、产品经理和创业者打造",
  title: "AI 帮你发现\n下一个创业机会",
  subtitle:
    "每天从 Reddit、HN、V2EX 等 15+ 社区采集真实用户痛点，AI 深度分析市场机会，为你生成个性化机会报告。",
  cta: "免费开始使用",
  secondaryCta: "了解工作原理",
  // ... sample keys remain unchanged
```

Key changes and rationale:
- `badge`: "为独立开发者和创业者打造" → broadened to include 产品经理
- `title`: "找到你的下一个机会" → includes "AI" and "创业机会" keywords
- `subtitle`: vague description → specific value prop with "痛点"、"市场机会"、"社区" keywords
- `cta`: "获取你的机会" → clearer action "免费开始使用"

- [ ] **Step 2: Verify dev server renders updated copy**

Run: `cd frontend && npm run dev`
Open: `http://localhost:5173` (switch to Chinese)
Expected: Hero shows new title/subtitle/badge text. Visual layout unchanged.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/i18n/zh.ts
git commit -m "feat(seo): optimize Chinese landing page copy for target keywords"
```

---

### Task 4: Meta tags, OG tags, and JSON-LD in Landing.tsx

**Files:**
- Modify: `frontend/src/pages/Landing.tsx`
- Modify: `frontend/index.html`

- [ ] **Step 1: Update index.html fallback title**

Change `<title>OpportunityRadar</title>` to:

```html
<title>OpportunityRadar — AI 创业机会发现平台</title>
```

This is the fallback title for non-prerendered pages. The Landing component will override it with more specific metadata via React 19 hoisting.

- [ ] **Step 2: Add meta tags and JSON-LD to Landing.tsx**

Add React 19 native `<title>`, `<meta>`, and `<link>` tags at the top of the `Landing` component's return JSX (before `<LandingNav />`). Also add a JSON-LD `<script>` tag. React 19 automatically hoists `<title>`, `<meta>`, and `<link>` to `<head>`.

```tsx
import { useTranslation } from "react-i18next";
// ... existing imports ...

export default function Landing() {
  const { i18n } = useTranslation();
  const isZh = i18n.language === "zh" || i18n.language?.startsWith("zh");

  const title = isZh
    ? "OpportunityRadar — AI 驱动的创业机会发现平台"
    : "OpportunityRadar — AI-Powered Opportunity Discovery";
  const description = isZh
    ? "每天从 Reddit、Hacker News、V2EX 等 15+ 开发者社区采集真实用户痛点，AI 深度分析市场机会，为开发者、产品经理和创业者生成个性化机会报告。免费使用。"
    : "AI scans 15+ developer communities daily to find real pain points, analyze market opportunities, and deliver personalized opportunity reports for developers, PMs, and founders.";
  const url = "https://app.opportunityradar.com/";

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* SEO metadata — React 19 auto-hoists <title>, <meta>, <link> to <head> */}
      <title>{title}</title>
      <meta name="description" content={description} />
      <link rel="canonical" href={url} />

      {/* Open Graph */}
      <meta property="og:type" content="website" />
      <meta property="og:url" content={url} />
      <meta property="og:title" content={title} />
      <meta property="og:description" content={description} />
      <meta property="og:locale" content={isZh ? "zh_CN" : "en_US"} />

      {/* Twitter Card */}
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:title" content={title} />
      <meta name="twitter:description" content={description} />

      {/* JSON-LD structured data — renders in body, which is valid for structured data */}
      <script type="application/ld+json">
        {JSON.stringify({
          "@context": "https://schema.org",
          "@type": "SoftwareApplication",
          name: "OpportunityRadar",
          applicationCategory: "BusinessApplication",
          description: isZh
            ? "AI 驱动的创业机会发现平台，每天从 15+ 开发者社区采集痛点，智能分析市场机会"
            : "AI-powered opportunity discovery platform scanning 15+ developer communities for market opportunities",
          operatingSystem: "Web",
          offers: { "@type": "Offer", price: "0" },
        })}
      </script>

      <LandingNav />
      {/* ... rest of existing JSX unchanged ... */}
```

Note: `og:image` and `twitter:image` are omitted for now since there's no OG image asset. This can be added later (listed in spec as future work).

- [ ] **Step 3: Verify in dev server**

Run: `cd frontend && npm run dev`
Open browser devtools → Elements → `<head>` section.
Expected: `<title>`, `<meta name="description">`, OG tags, and JSON-LD script are all present in `<head>`.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/Landing.tsx frontend/index.html
git commit -m "feat(seo): add meta tags, OG tags, and JSON-LD to landing page"
```

---

### Task 5: Semantic HTML improvements

**Files:**
- Modify: `frontend/src/components/landing/hero-section.tsx`
- Modify: `frontend/src/components/landing/problem-section.tsx`
- Modify: `frontend/src/components/landing/era-section.tsx`
- Modify: `frontend/src/components/landing/stats-bar.tsx`
- Modify: `frontend/src/components/landing/feature-section.tsx`
- Modify: `frontend/src/components/landing/cta-section.tsx`

- [ ] **Step 1: Add aria-labels to all landing sections**

Each section component's `<section>` tag gets an `aria-label`. Specific changes:

**hero-section.tsx** — outer `<section>`:
```tsx
<section className="relative overflow-hidden" aria-label="Product introduction">
```

**problem-section.tsx** — `<section ref={ref}>`:
```tsx
<section ref={ref} className="py-32 sm:py-40 px-6" aria-label="Problem and solution comparison">
```

**era-section.tsx** — `<section ref={ref}>`:
```tsx
<section ref={ref} className="py-32 sm:py-40" aria-label="AI era success stories">
```

Also verify `<img>` tags in era-section.tsx have `alt` attributes — they already do (`alt={c.name}` on line 129), so no change needed.

**stats-bar.tsx** — `<section ref={ref}>`:
```tsx
<section ref={ref} className="py-16 border-y border-border/30" aria-label="Platform statistics">
```

**feature-section.tsx** — `<section id={id}>`:
```tsx
<section id={id} ref={ref} className="py-40 px-6" aria-label={t(titleKey)}>
```

This uses the translated feature title as the aria-label, so it's descriptive in both languages.

**cta-section.tsx** — `<section ref={ref}>`:
```tsx
<section ref={ref} className="py-48 px-6 text-center" aria-label="Call to action">
```

- [ ] **Step 2: Change sub-feature labels to `<h3>` in feature-section.tsx**

In `frontend/src/components/landing/feature-section.tsx`, the sub-features are currently rendered as `<span>` tags (lines 54-58). Change them to `<h3>` with the same visual styling:

```tsx
{subFeatures.map((sf, i) => (
  <h3
    key={i}
    className="px-3 py-1.5 rounded-lg text-xs font-medium bg-muted text-muted-foreground border border-border/50"
  >
    {t(sf.labelKey)}
  </h3>
))}
```

Note: `<h3>` is a block element by default, but the parent `<div>` already has `flex flex-wrap gap-3`, so the layout stays the same. Add `display: inline` if needed, but flex children behave the same regardless of `display`.

- [ ] **Step 3: Verify dev server — visual appearance unchanged**

Run: `cd frontend && npm run dev`
Expected: Page looks exactly the same. `aria-label` is invisible to users. Sub-feature labels look identical (flex layout handles the h3 block display). Footer is intentionally skipped — it already uses the semantic `<footer>` element.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/landing/hero-section.tsx \
       frontend/src/components/landing/problem-section.tsx \
       frontend/src/components/landing/era-section.tsx \
       frontend/src/components/landing/stats-bar.tsx \
       frontend/src/components/landing/feature-section.tsx \
       frontend/src/components/landing/cta-section.tsx
git commit -m "feat(seo): add aria-labels and semantic h3 tags to landing page"
```

---

## Chunk 2: Prerendering

### Task 6: Install and configure vite-prerender-plugin

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/vite.config.ts`
- Modify: `frontend/src/i18n/index.ts`

- [ ] **Step 1: Install vite-prerender-plugin**

Run: `cd frontend && npm install -D vite-prerender-plugin`

- [ ] **Step 2: Update i18n config to support prerender default language**

The prerender runs in headless Chrome where `navigator.language` defaults to `en-US`. We need to ensure Chinese is used during prerendering. Modify `frontend/src/i18n/index.ts`:

Change the `getInitialLanguage()` function:

```typescript
function getInitialLanguage(): string {
  // During prerendering, default to Chinese (primary market)
  if (typeof window !== "undefined" && window.__PRERENDER_INJECTED) {
    return (window.__PRERENDER_INJECTED as { lang?: string }).lang || "zh";
  }
  try {
    const stored = localStorage.getItem("user");
    if (stored) {
      const user = JSON.parse(stored);
      if (user.language) return user.language;
    }
  } catch {
    // ignore
  }
  // Default to browser language; treat any zh variant as "zh"
  const browserLang = navigator.language || "";
  return browserLang.startsWith("zh") ? "zh" : "en";
}
```

Also add a TypeScript declaration for the injected global. Add at the top of the file, after imports:

```typescript
declare global {
  interface Window {
    __PRERENDER_INJECTED?: Record<string, unknown>;
  }
}
```

- [ ] **Step 3: Configure vite-prerender-plugin in vite.config.ts**

```typescript
import path from "path"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import { vitePrerenderPlugin } from "vite-prerender-plugin"

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    vitePrerenderPlugin({
      renderRoutes: ["/"],
      inject: {
        __PRERENDER_INJECTED: { lang: "zh" },
      },
      renderAfterElementExists: "h1",
    }),
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
})
```

Key config:
- `renderRoutes: ["/"]` — only prerender the landing page
- `inject` — sets `window.__PRERENDER_INJECTED` so i18n defaults to `zh`
- `renderAfterElementExists: "h1"` — waits for the hero `<h1>` to appear before capturing HTML (handles lazy loading + auth resolution)

**Important: API verification required.** The config above uses option names from `prerender-spa-plugin` conventions (`renderRoutes`, `inject`, `renderAfterElementExists`). The actual `vite-prerender-plugin` API may differ — check its README/docs at implementation time. If the package API is incompatible or the package doesn't install cleanly on Vite 7, fall back to `@prerenderer/rollup-plugin` or `vite-plugin-prerender`. The core requirements are: prerender `/` route, inject a global variable for i18n, wait for content to render before capturing HTML.

- [ ] **Step 4: Test build**

Run: `cd frontend && npm run build`
Expected: Build succeeds. Check `dist/index.html`:

Run: `head -50 frontend/dist/index.html`
Expected: The HTML contains:
- Chinese text from the landing page (e.g., "AI 帮你发现" from the hero)
- `<meta name="description"` tag
- `<script type="application/ld+json"` tag
- Full page content, not just `<div id="root"></div>`

If the build fails or output doesn't contain Chinese content, check:
1. Is `vite-prerender-plugin` API different? Check its README.
2. Does auth resolution hang? Check that `AuthProvider` falls through to unauthenticated state.
3. Is i18n defaulting to English? Check `window.__PRERENDER_INJECTED` injection.

- [ ] **Step 5: Commit**

```bash
git add frontend/package.json frontend/package-lock.json \
       frontend/vite.config.ts frontend/src/i18n/index.ts
git commit -m "feat(seo): add vite-prerender-plugin for landing page prerendering"
```

---

### Task 7: Final verification

- [ ] **Step 1: Full build and content check**

Run: `cd frontend && npm run build`

Verify the prerendered `dist/index.html` contains:

```bash
# Check for Chinese hero title
grep "AI 帮你发现" frontend/dist/index.html

# Check for meta description
grep 'name="description"' frontend/dist/index.html

# Check for OG tags
grep 'property="og:title"' frontend/dist/index.html

# Check for JSON-LD
grep 'application/ld+json' frontend/dist/index.html

# Check for canonical
grep 'rel="canonical"' frontend/dist/index.html

# Check robots.txt and sitemap.xml in dist
cat frontend/dist/robots.txt
cat frontend/dist/sitemap.xml
```

Expected: All grep commands return matches. robots.txt and sitemap.xml are present in dist/.

- [ ] **Step 2: Preview and visual check**

Run: `cd frontend && npm run preview`
Open: `http://localhost:4173`
Expected: Page looks identical to dev server. All animations, interactions, language switching work normally.

- [ ] **Step 3: View page source check**

In the preview, right-click → "View Page Source" (not DevTools Elements).
Expected: Full Chinese HTML content visible in the raw source — this is what Baidu sees.

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A
git commit -m "fix(seo): address prerender verification findings"
```
