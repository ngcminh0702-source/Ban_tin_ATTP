# Audit & Technical SEO Reference (from `claude-seo` v3.0.0)

## 1. Weighted Audit Scoring Model (0–100 Heuristic)

| Category | Weight | Focus for `Ban_tin_ATTP` |
|---|---:|---|
| Technical SEO | 22% | `robots.txt`, `sitemap.xml`, `canonical`, Cloudflare headers, JS-rendered `data.json` indexability |
| Content Quality (E-E-A-T) | 23% | YMYL legal accuracy (`legal_notes.json`), author authority, actionable legal commentary |
| On-Page SEO | 20% | Title, meta description, H1–H3 outline, internal links to `#cong-bo` / `#nhan` / `#hau-kiem`, OG tags for FB/Threads/Zalo |
| Schema / Structured Data | 10% | Valid JSON-LD (`Person`, `ProfessionalService`, `WebSite`, `CollectionPage`/`NewsArticle`, `BreadcrumbList`) |
| Performance (CWV) | 10% | Mobile LCP/INP/CLS (critical for FB/TikTok/Threads mobile traffic), font/CSS payload |
| AI Search Readiness (GEO) | 10% | Direct 40–60 word answers, crawler access (`OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`), entity clarity |
| Images | 5% | `og:image` PNG/JPG 1200x630 absolute HTTPS URL, alt text on content images (not decorative icons) |

*Honesty note:* Always state that these scores are heuristic diagnostics, not Google internal ranking signals.

## 2. Priority Levels

- **Critical:** Blocks indexing, breaks social link previews, or risks YMYL/spam penalty (fix immediately).
- **High:** Significant impact on rankings, CTR, or lead conversion (fix within 1 week).
- **Medium:** Optimization opportunity (fix within 1 month).
- **Low:** Nice to have / backlog.

## 3. Technical Checklist Tailored to `Ban_tin_ATTP` (Cloudflare Pages Static Site)

### Crawlability & Indexability
- `robots.txt` at `/robots.txt`:
  - `Allow: /`
  - `Disallow: /admin.html`, `Disallow: /carousel_studio.html`, `Disallow: /reel_studio.html`
  - `Sitemap: https://ban-tin-attp.pages.dev/sitemap.xml` (update if custom domain is added later)
- Internal tools (`admin.html`, `carousel_studio.html`, `reel_studio.html`) must also have `<meta name="robots" content="noindex, nofollow">`.
- `sitemap.xml`: only public indexable URLs with accurate `<lastmod>` dates (never stale dates).
- Self-referencing `<link rel="canonical" href="https://ban-tin-attp.pages.dev/...">` on every public page. If the old GitHub Pages URL is still active, either disable GitHub Pages or point canonical to Cloudflare Pages / custom domain to prevent duplicate indexing.
- **JS-Rendered Feed Warning (`data.json`):** Googlebot fetches up to 2MB uncompressed HTML. If all daily news items in `index.html` are injected purely via client-side JS from `data.json`, initial HTML has minimal news text. Recommend pre-rendering top news items / static topic pages during GitHub Actions (`update.yml`) so Googlebot and AI crawlers see fresh content immediately on raw HTML fetch.

### Social Sharing / Open Graph (Crucial for FB, Threads, Zalo)
- `og:image` MUST be an **absolute `https://...` URL** pointing to a **PNG or JPG (1200x630)** — NEVER a relative `.svg` (Facebook, Threads, and Zalo ignore SVG `og:image`).
- Include `og:url`, `og:title`, `og:description`, `og:type`, `og:locale` (`vi_VN`), and `twitter:card` (`summary_large_image`).

### Security & Cloudflare Headers
- Run `scripts/transport_check.py https://ban-tin-attp.pages.dev/`.
- Recommended `_headers` file on Cloudflare Pages:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: SAMEORIGIN`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- Flag any back-button hijacking (`history.pushState`/`replaceState` traps — Google spam policy violation since June 2026).

### AI Crawler Policy (`robots.txt`)
Distinguish **search citability crawlers** (keep allowed for visibility) from **model training crawlers** (optional block):
- **AI Search Citability:** `OAI-SearchBot` (ChatGPT Search), `ChatGPT-User`, `PerplexityBot`, `Claude-SearchBot`, `Googlebot` (powers Google Search & AI Overviews).
- **AI Training:** `GPTBot`, `ClaudeBot`, `Google-Extended`, `Bytespider`, `CCBot`.

## 4. Audit Output Structure
When delivering a full audit, output in clean Vietnamese:
1. **Kết luận nhanh & Điểm tổng quan** (bảng điểm theo 7 nhóm + phạm vi dữ liệu đã kiểm tra).
2. **Top 3–5 lỗi cần sửa ngay (Critical / High)** kèm đoạn code sửa sẵn copy-paste được.
3. **Kế hoạch hành động** chia rõ: Quick Wins (1–3 ngày) vs Đầu tư dài hạn (2–4 tuần), ghi rõ cách kiểm chứng sau khi sửa.
