---
name: attp-daily-content
description: >-
  Use this skill whenever the user asks to create daily food safety (ATTP) social media content,
  morning news carousel slides (TikTok Photo Mode / Facebook Album), Facebook posts, or weekly
  short video scripts (Reels / TikTok / YouTube Shorts) from the Ban_tin_ATTP repository
  (e.g., "lên bài ATTP sáng nay", "soạn tin nóng hôm nay", "viết kịch bản 2 video ATTP tuần này").
---

# ATTP Daily Content & Weekly Video Workflow

This skill reads newly scraped food safety news from `Ban_tin_ATTP` (from yesterday afternoon through this morning) and turns them into sharp, legally accurate social media posts, carousel slides, and short video scripts for **Nguyễn Công Minh** (Food Regulatory & ISO/HACCP specialist).

## Workspace & Key Files

- Repository path: `C:\Users\ACER\.gemini\antigravity\scratch\Ban_tin_ATTP`
- News database: `data.json`
- Active legal reference guardrails: `legal_notes.json`
- Carousel PNG exporter: `carousel_studio.html`
- Vertical video studio: `reel_studio.html`
- Interactive checklists: `checklist_attp.html` (`#cong-bo`, `#nhan`, `#hau-kiem`)

## Step-by-Step Procedure

### 1. Sync & Read Latest News
1. Read `legal_notes.json` to load the current valid legal framework (including `custom_rules` and `auto_discovered_rules`).
2. Read `data.json` (if the user asks for the freshest morning scrape and local `data.json` is older than today, offer or run `git pull --rebase origin main` in the repo first).
3. Filter articles fetched between **yesterday and today** (matching `fetched_date` or `pub_date` within the last ~24–36 hours).
4. Rank and select the **5 to 8 strongest stories**:
   - Prioritize `priority == "cao"`, `doc_type` in `["vbqppl", "xu_phat_thu_hoi", "canh_bao_an_toan"]`, and concrete impact on F&B / food manufacturers / importers / QA-QC.
   - Skip duplicate events and weak local administrative announcements.

### 2. Enforce Legal Accuracy (Strict Guardrails)
Always cross-check against `legal_notes.json`:
- **Ghi nhãn & truy xuất nguồn gốc:** `Nghị định 37/2026/NĐ-CP` (NEVER cite replaced `NĐ 43/2017` or `NĐ 111/2021`).
- **Ghi nhãn dinh dưỡng:** `Thông tư 30/2026/TT-BYT` (NEVER cite replaced `TT 29/2023/TT-BYT`).
- **Tự công bố & đăng ký công bố:** `Nghị định 15/2018/NĐ-CP` & `Nghị định 155/2018/NĐ-CP` (NEVER cite `NĐ 38/2012/NĐ-CP`).
- **Kiểm thực 3 bước & lưu mẫu 24h:** `Quyết định 1246/QĐ-BYT` (NEVER cite repealed parts of `TT 15/2012/TT-BYT`).
- **Xử phạt hành chính ATTP:** `Nghị định 115/2018/NĐ-CP` sửa đổi bởi `Nghị định 124/2021/NĐ-CP`.
- **Phụ gia thực phẩm:** `Thông tư 24/2019/TT-BYT` & `Thông tư 17/2023/TT-BYT`.

### 3. Author Voice, Anti-AI-Emoji Rule & Services Signature
- Persona: Practical, clear, objective Food Regulatory & ISO/HACCP consultant (no clickbait fear-mongering, no AI boilerplate).
- **STRICT NO-EMOJI-SPAM RULE:** Do NOT use decorative AI emojis (`🚨`, `📌`, `👉`, `🔥`, `1️⃣`, `💬`, etc.) in Facebook, TikTok, or Threads copy. Write clean, natural Vietnamese like a real human specialist (use plain hyphens `-` or numbers `1.` instead of emoji bullets).
- Platform-specific rules:
  - **Facebook Album:** Put full value in the caption + photo album; remind user to drop the website/Checklist link in the **first comment** (avoid external link reach suppression).
  - **TikTok Photo Mode:** Ultra-short 2–3 line caption, invite Save, point to Bio link, NEVER put phone/Zalo directly in TikTok caption (leave contact on the final slide or Bio).
  - **Threads:** Short conversational 2–3 sentence take + 0 hashtag spam; put the website/Checklist link in a **self-reply** right underneath.
- Contact signature (use consistently):
  - **Nguyễn Công Minh**
  - **4 dịch vụ:**
    1. Hồ sơ Tự công bố / Đăng ký công bố sản phẩm trong nước và nhập khẩu
    2. Rà soát nhãn thực phẩm (NĐ 37/2026/NĐ-CP & TT 30/2026/TT-BYT)
    3. Tư vấn, đánh giá & hoàn thiện hồ sơ ISO 22000, ISO 9001, ISO 14001, ISO 45001, HACCP
    4. Rà soát hồ sơ đón đoàn hậu kiểm
  - **Zalo / SĐT:** `083 7022003`
  - **Web:** `https://ngcminh0702-source.github.io/Ban_tin_ATTP/`
  - **3 bộ Checklist miễn phí:** `#cong-bo`, `#nhan`, `#hau-kiem`

### 4. Deliverables to Output
Unless the user asks for only one format, produce:

1. **Bộ nội dung Ảnh Lướt (TikTok Photo Mode & Facebook Album — 6–8 slide):**
   - **Slide 1 (Bìa):** `CẬP NHẬT TIN NÓNG ATTP • NGÀY DD/MM/YYYY` + 2–3 dòng nhá hàng tin đáng chú ý nhất.
   - **Slide 2 → N:** Mỗi slide gồm `Tag`, `Tiêu đề ngắn (≤ 14 từ)`, `2 gạch đầu dòng sự kiện cốt lõi`, `1 câu Góc nhìn pháp chế thực chiến`.
   - **Slide cuối:** Thông tin liên hệ Nguyễn Công Minh + Zalo `083 7022003` + lời mời nhận 3 bộ Checklist ATTP miễn phí.
   - Remind the user they can open `carousel_studio.html` to auto-render & download all PNG slides in 1 click.

2. **Caption đăng Facebook & TikTok (copy-paste ready):**
   - Strong 1-line hook, bullet summary of the top stories, natural CTA pointing to the web & relevant Checklist link, 5–7 relevant hashtags.

3. **Kịch bản quay Video ngắn 45–60 giây (when requested or on weekly filming days — 2 videos/week):**
   - Pick the 1–2 highest-impact stories of the week.
   - Structure: `[00-05s Hook]` → `[05-35s Phân tích sự kiện + Căn cứ pháp lý]` → `[35-50s Lỗi cần tránh & Hành động cho chủ cơ sở]` → `[50-60s CTA nhận Checklist / Zalo 083 7022003]`.
   - Include brief shooting & CapCut editing notes (talking head or PiP over slides, bold keyword captions, subtle background music).
