# Landing Page SEO Design

## Background

OpportunityRadar is a SPA (React 19 + Vite 7) with zero SEO infrastructure. The landing page content is entirely client-side rendered — search engine crawlers (especially Baidu, which does not execute JavaScript) see an empty `<div id="root"></div>`. The product targets Chinese users (servers in China, Chinese LLMs), so Baidu is the primary search engine.

## Target Audience

- Independent developers looking for product/business ideas
- Product managers exploring opportunities via AI coding tools
- Programmers seeking side projects
- Early-stage founders validating ideas

## Core Positioning Keywords

**AI + 创业/副业机会 + 发现与分析**

### Keyword Clusters

| Layer | Keywords | Intent |
|-------|----------|--------|
| High intent | 创业机会发现、AI 创业分析、副业项目推荐、产品机会发现 | Direct product match |
| Need-driven | 程序员副业、产品经理 创业、SaaS 创业方向、怎么找创业方向 | Problem-aware |
| Informational | 创业点子、市场需求分析、用户痛点发现 | Content SEO (future) |

## Approach: Build-time Prerendering

Use `vite-prerender-plugin` (maintained by the Preact team, v0.5.11+ supports Vite 7) to render the `/` route into full HTML at build time. This gives crawlers complete page content without changing the existing React codebase or introducing SSR complexity.

### Prerendering environment concerns

The `/` route has auth-conditional rendering (`isAuthenticated ? <AuthenticatedHome /> : <Landing />`) and the `Landing` component is lazy-loaded. The prerender environment must handle:

- **Auth state**: The prerenderer runs without a backend, so API calls will fail. `AuthProvider` must resolve `isAuthenticated` to `false` on failure (current behavior: `isLoading` starts true, then resolves — need to verify the unauthenticated fallback path works cleanly).
- **Lazy loading**: `Landing` is `lazy()` imported. The prerender plugin must wait for async chunks to load. Configure `renderAfterElementExists` targeting the hero `<h1>` element to ensure full render.
- **i18n default language**: Ensure i18n initializes with `zh` as the default language during prerendering. The i18n config should already have a default — verify and set to `zh` if needed.

### What changes

**1. Prerendering setup**

- Add `vite-prerender-plugin` to Vite build pipeline
- Prerender `/` route only, with Chinese (`zh`) as the default language
- Configure `renderAfterElementExists` to wait for the hero `<h1>` to appear before capturing HTML
- Build output: `index.html` contains full Chinese landing page HTML

**2. Meta tags & Open Graph (using React 19 native metadata)**

React 19 natively supports `<title>`, `<meta>`, and `<link>` tags in components — they automatically hoist to `<head>`. No extra library needed.

Add to the Landing page component directly:

- `<title>`: "OpportunityRadar — AI 驱动的创业机会发现平台"
- `<meta name="description">`: ~150 chars incorporating core keywords (创业机会、副业项目、AI分析、痛点发现、产品经理、独立开发者)
- `<link rel="canonical">`: `https://app.opportunityradar.com/`
- Open Graph tags: `og:title`, `og:description`, `og:image`, `og:url`, `og:type`, `og:locale`
- Twitter card tags: `twitter:card`, `twitter:title`, `twitter:description`, `twitter:image`

Keep `index.html` with `lang="en"` as default. The prerendered output for `/` will contain the full Chinese content so Baidu sees `zh-CN` text regardless of the `lang` attribute. A per-component `lang` override is not needed since the prerendered HTML body contains Chinese content directly.

**3. SEO infrastructure files**

`public/robots.txt`:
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

`public/sitemap.xml`:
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

**4. JSON-LD structured data**

Add to Landing page as a `<script type="application/ld+json">` block:
```json
{
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  "name": "OpportunityRadar",
  "applicationCategory": "BusinessApplication",
  "description": "AI 驱动的创业机会发现平台，每天从 15+ 开发者社区采集痛点，智能分析市场机会",
  "operatingSystem": "Web",
  "offers": {
    "@type": "Offer",
    "price": "0"
  }
}
```

**5. Semantic HTML improvements**

- Verify `<h1>` is unique per page (already correct in hero-section)
- Verify feature section titles use `<h2>` (already correct in feature-section.tsx)
- Change sub-feature labels to `<h3>` where appropriate
- Add `aria-label` to key `<section>` elements
- Add meaningful `alt` text to any `<img>` elements

**6. Chinese copy optimization (`zh.ts`)**

Rewrite key landing page i18n entries to naturally incorporate target keywords:

- `landing.hero.title`: Incorporate "创业机会" and "AI" naturally
- `landing.hero.subtitle`: Include "痛点发现"、"市场分析" concepts
- `landing.hero.badge`: Reference target audience breadth (developers, PMs, founders)

English translations (`en.ts`) remain unchanged.

**7. Nginx config updates**

```nginx
# Serve robots.txt and sitemap.xml directly
location = /robots.txt {
    access_log off;
}

location = /sitemap.xml {
    access_log off;
    add_header Content-Type "application/xml; charset=utf-8";
}
```

No cache headers on `index.html` (crawlers need fresh content). Static assets under `/assets/` keep existing 1-year cache.

### What does NOT change

- Landing page visual appearance, animations, interactions
- React routing structure (landing stays at `/`)
- English translations
- Authenticated app pages (no prerendering needed)
- No SSR — prerendering is build-time only

### Files to modify

| File | Change |
|------|--------|
| `package.json` | Add `vite-prerender-plugin` |
| `vite.config.ts` | Configure prerender plugin for `/` |
| `frontend/index.html` | Update `<title>` fallback |
| `frontend/src/pages/Landing.tsx` | Add meta/OG/JSON-LD via React 19 native metadata |
| `frontend/src/components/landing/feature-section.tsx` | Verify/fix h2/h3 semantics |
| `frontend/src/i18n/zh.ts` | Optimize Chinese copy for keywords |
| `frontend/public/robots.txt` | New file |
| `frontend/public/sitemap.xml` | New file |
| `frontend/nginx.conf` | Add robots.txt/sitemap.xml routes |

### Future expansion (not in this scope)

- Public opportunity pages for content SEO (continuous indexable content)
- Baidu Search Console submission and verification
- OG image auto-generation for social sharing
- Multi-language sitemap with hreflang
