# Keyword Clustering, Content Funnel & Competitor On-Page Reference (from `claude-seo` v3.0.0)

## 1. Lead-Gen Funnel Architecture for `Ban_tin_ATTP`

Daily morning news (`data.json`) brings awareness from FB / TikTok / Threads, but **service & legal pillar pages** capture high-intent Google searchers who need to hire a consultant.

### 4 Core Topic Hubs (Mapped to `site_config.json`)
1. **Hub 1 — Tự công bố & Đăng ký công bố sản phẩm** (`checklist_attp.html#cong-bo`)
   - Commercial intent: *dịch vụ tự công bố sản phẩm, hồ sơ tự công bố thực phẩm, đăng ký công bố thực phẩm nhập khẩu, chi phí tự công bố*.
   - Informational/Legal intent: *Nghị định 15/2018 tự công bố, sản phẩm nào phải đăng ký công bố, kiểm nghiệm chỉ tiêu tự công bố*.
2. **Hub 2 — Ghi nhãn thực phẩm & Ghi nhãn dinh dưỡng** (`checklist_attp.html#nhan`)
   - Legacy-to-New Capture: *nghị định 43 ghi nhãn hàng hóa, thông tư 29 ghi nhãn dinh dưỡng* -> redirect reader's attention to **Nghị định 37/2026/NĐ-CP** & **Thông tư 30/2026/TT-BYT** + offer Label Review service.
   - Commercial intent: *dịch vụ rà soát nhãn thực phẩm, cách tính giá trị dinh dưỡng trên nhãn, lỗi ghi nhãn bị phạt bao nhiêu*.
3. **Hub 3 — Hệ thống ISO 22000 / HACCP / ISO 9001**
   - Commercial intent: *tư vấn chứng nhận ISO 22000, tư vấn HACCP cho xưởng thực phẩm, chi phí làm HACCP, so sánh ISO 22000 và HACCP*.
   - Qualification intent: *cơ sở có ISO 22000 có cần giấy phép ATTP không* (high-converting question!).
4. **Hub 4 — Đón đoàn hậu kiểm & Xử phạt ATTP** (`checklist_attp.html#hau-kiem`)
   - Urgent intent: *đoàn kiểm tra ATTP kiểm tra những gì, hồ sơ hậu kiểm cơ sở thực phẩm, kiểm thực 3 bước lưu mẫu 24h Quyết định 1246, mức phạt vi phạm ATTP Nghị định 115*.

---

## 2. Zero-Paid-Tool Keyword Research & Clustering Workflow

When paid tools (DataForSEO / Ahrefs / GSC) are not connected:
1. **Expand seed keywords** using `search_web` (capped at 8–12 queries per session):
   - Extract related searches, People Also Ask / common Vietnamese questions (*là gì, bao nhiêu tiền, mất bao lâu, phạt bao nhiêu, mẫu hồ sơ, khác nhau thế nào*).
   - Always cross-check every legal term against `legal_notes.json`.
2. **Group by SERP intent & overlap:**
   - Same search intent / overlapping top results -> merge into **1 pillar page** (avoid keyword cannibalization).
   - Adjacent sub-questions -> build as **spoke articles** linking up to the hub and to `checklist_attp.html#<anchor>`.
3. **Output table columns (Honesty Gate):**
   - `Keyword` | `Hub / Dịch vụ` | `Search Intent` (Informational / Commercial / Urgent) | `Độ cạnh tranh ước lượng` (Thấp / TB / Cao dựa trên SERP thực tế) | `Volume` (`null` khi không có tool đo) | `Trang đích đề xuất` | `CTA chốt khách (Zalo / Checklist)`.
   - Never fabricate numeric search volume or keyword difficulty scores.

---

## 3. Competitor On-Page & Content Gap Analysis (Free Method)

When the user supplies 1–5 competitor URLs (or asks to find top organic competitors for an ATTP service keyword):
1. Fetch & parse each competitor URL with:
   ```powershell
   python ".agents\skills\attp-seo\scripts\parse_html.py" --url <competitor_url> --json
   ```
   *(If blocked by 403/WAF/CAPTCHA, stop immediately, report blocked, and do not try to bypass.)*
2. Compare side-by-side across 6 practical dimensions:
   - **Title / H1 / Meta angle** (what hook or pain point do they lead with?)
   - **Heading outline & topical depth** (what sections/FAQs/tables do they cover?)
   - **Legal freshness** (are they still citing outdated `NĐ 43/2017` or `TT 29/2023`? -> huge differentiation opportunity for `Ban_tin_ATTP`!)
   - **Schema markup** (what JSON-LD types are they using?)
   - **Lead capture / CTA placement** (Zalo button, free checklist, pricing table, form?)
   - **Content Gap Matrix:** Topics competitors rank for that `Ban_tin_ATTP` lacks, prioritized by conversion potential (High -> Low) and effort.
3. Deliver actionable output:
   - Competitor comparison table
   - Top 5–10 Content Gaps ranked by lead-generation potential
   - Recommended outline + CTA placement for the #1 highest-value page to build next.
