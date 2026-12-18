# Schema, E-E-A-T & GEO Reference (from `claude-seo` v3.0.0 — 2026 Current)

## 1. Schema Markup Rules (JSON-LD Only)

Always use `<script type="application/ld+json">` in the initial static HTML (not injected lazily via JS). Every URL inside JSON-LD must be absolute (`https://ban-tin-attp.pages.dev/...`).

### Recommended Active Types for `Ban_tin_ATTP`
- **Homepage (`index.html`):** `@graph` containing:
  - `WebSite` (name, url, inLanguage: `vi-VN`)
  - `Person` / `ProfessionalService` (Nguyễn Công Minh, jobTitle, telephone `0837022003`, areaServed `VN`, knowsAbout: `An toàn thực phẩm`, `Tự công bố sản phẩm`, `Ghi nhãn thực phẩm`, `ISO 22000`, `HACCP`, `Hậu kiểm ATTP`, `hasOfferCatalog` listing the 4 verified services from `site_config.json`)
  - `CollectionPage` / `ItemList` (for the daily news digest)
- **Checklist & Guide pages (`checklist_attp.html` and future pillar pages):**
  - `WebPage` + `BreadcrumbList` + `Article` (with `author` referencing the `Person` `@id`, `datePublished`, `dateModified`)
- **Individual News / Legal Analysis pages (future):**
  - `NewsArticle` or `Article` (headline, datePublished, dateModified, author, publisher, mainEntityOfPage, image PNG/JPG)

### Retired / Restricted Types (2026 — Do NOT Recommend for Rich Results)
- **FAQPage:** Google retired FAQ rich results for ALL sites on May 7, 2026. Keep existing `FAQPage` as Info-only if helpful for structure, never promise SERP rich results. Use `QAPage` only for genuine user Q&A threads.
- **Deprecated (never generate):** `HowTo`, `SpecialAnnouncement`, `ClaimReview`, `CourseInfo`, `EstimatedSalary`, `LearningVideo`, `VehicleListing`, `PracticeProblem`.
- **Self-serving `AggregateRating` / `Review`:** Google prohibits star snippets for self-published reviews on `Organization`/`LocalBusiness`. NEVER fabricate ratings or review counts.

---

## 2. E-E-A-T for Vietnamese Food Law & Safety (YMYL)

ATTP (food safety & regulatory compliance) sits directly in **YMYL** (health + legal/financial penalties). Every public page must pass Google's **"Who / How / Why"** test:

1. **Who created it?**
   - Visible specialist byline: **Nguyễn Công Minh** — Chuyên gia Pháp lý Hồ sơ Công bố & Hệ thống ISO • HACCP.
   - Dedicated bio / credentials block (experience, scope of practice, Zalo/phone contact `083 7022003`, links to official FB/TikTok/Threads profiles via `sameAs`).
2. **How was it created?**
   - Explicitly cite official primary sources: số hiệu Nghị định, Thông tư, QCVN, Quyết định, và link nguồn báo chí/cơ quan nhà nước (Bộ Y tế, Cục ATTP, Bộ Công Thương, Bộ NN & Môi trường).
   - Add practical field commentary ("Góc nhìn thực chiến" — what QA/QC or F&B owners must actually check when inspectors arrive).
   - Never publish raw scraped/AI-rewritten summaries without verified legal guardrails from `legal_notes.json`.
3. **Why does it exist?**
   - Help food businesses & F&B owners avoid fines, recalls, and labeling errors — with transparent service CTAs rather than clickbait fear-mongering.

### Coverage Guidelines (Floors, Not Rigid Targets)
- Homepage: 500+ words of indexable static text (brand intro, services, top news summary).
- Service / Pillar guide page: 800–1,500+ words with clear H2/H3 structure, comparison tables (e.g., old vs new decree), and internal links to `checklist_attp.html#cong-bo|#nhan|#hau-kiem`.

---

## 3. GEO / AI Search Readiness (Google AI Overviews, ChatGPT, Perplexity)

Google's official 2026 guidance: **GEO is SEO fundamentals applied to AI surfaces.** Do not chase gimmicks or hidden AI instructions. Focus on what actually improves citability:

1. **Front-load self-contained answers (first 30% of page):**
   - Put a crisp **40–60 word direct answer** right under each question-based H2 (e.g., *"Nghị định 37/2026/NĐ-CP thay thế Nghị định 43/2017/NĐ-CP về ghi nhãn hàng hóa từ thời điểm nào?"*).
2. **Structured scannability:**
   - Question-style H2/H3 headings matching how Vietnamese F&B owners ask Google/ChatGPT.
   - Comparison tables (e.g., *Tự công bố vs Đăng ký công bố*, *NĐ 43/2017 cũ vs NĐ 37/2026 mới*, *Mức phạt theo NĐ 115/2018 & NĐ 124/2021*).
   - Short 2–4 sentence paragraphs + numbered checklists.
3. **Entity & Off-Site Brand Consistency:**
   - Use identical brand/author name (`Nguyễn Công Minh — Bản Tin Pháp Luật ATTP`), phone (`083 7022003`), and domain (`ban-tin-attp.pages.dev`) across Website, Facebook, TikTok, Threads, and Zalo.
4. **Optional `llms.txt`:**
   - Not a Google ranking signal, but useful as a clean machine-readable index of your site's core services, checklists, and active legal guardrails for AI agents and crawlers.
