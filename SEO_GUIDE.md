# Hướng Dẫn Sử Dụng Bộ Skill `attp-seo` (`Ban_tin_ATTP`)

Bộ skill `attp-seo` đã được rút gọn từ `AgriciDaniel/claude-seo` v3.0.0 và tinh chỉnh riêng cho **Bản Tin Pháp Luật & Hệ Thống ATTP** (`https://ban-tin-attp.pages.dev/`), gắn chặt với `legal_notes.json` và 4 dịch vụ lõi trong `site_config.json`.

Bạn có thể mở **bất kỳ cuộc chat Antigravity nào** (không cần mở sẵn thư mục dự án) và nhắn các mẫu câu bên dưới.

---

## 1. Audit toàn bộ web hiện tại (làm đầu tiên)
Dùng khi muốn chấm điểm SEO tổng thể, soi lỗi Technical, Open Graph (FB/Threads/Zalo), Schema, E-E-A-T và nhận danh sách việc cần sửa kèm code mẫu.

> **Câu lệnh mẫu:**
> `Dùng skill attp-seo audit toàn bộ web ban-tin-attp.pages.dev (kiểm tra index.html, checklist_attp.html, robots.txt, sitemap.xml và tốc độ/bảo mật) rồi liệt kê top lỗi Critical/High cần sửa trước.`

---

## 2. Gắn Schema JSON-LD & tối ưu E-E-A-T / AI Search (GEO)
Dùng khi muốn Google và AI (ChatGPT, Perplexity, Google AI Overview) nhận diện rõ chuyên gia **Nguyễn Công Minh** và 4 dịch vụ tư vấn Công bố • Nhãn • ISO/HACCP • Hậu kiểm.

> **Câu lệnh mẫu:**
> `Dùng skill attp-seo tạo bộ Schema JSON-LD chuẩn 2026 cho index.html và checklist_attp.html dựa trên site_config.json, kiểm tra luôn các tiêu chí E-E-A-T và GEO.`

---

## 3. Lên bộ từ khóa kiếm khách cho 4 dịch vụ lõi
Dùng 1–2 lần/tháng để gom cụm từ khóa có nhu cầu thật (kể cả mẹo bắt từ khóa luật cũ như *NĐ 43*, *TT 29* rồi dẫn sang *NĐ 37/2026* & *TT 30/2026* để chốt khách rà soát nhãn).

> **Câu lệnh mẫu:**
> `Dùng skill attp-seo lên cụm từ khóa kiếm khách và dàn ý bài trụ cột cho dịch vụ [Tự công bố / Rà soát nhãn thực phẩm / ISO 22000 & HACCP / Đón đoàn hậu kiểm], gắn phễu về checklist_attp.html và Zalo.`

---

## 4. Soi on-page web đối thủ & tìm Content Gap
Dùng khi bạn thấy 1–3 web tư vấn ATTP/ISO đang lên top Google và muốn xem họ làm gì tốt, đang thiếu gì hoặc còn dẫn luật cũ để mình vượt mặt.

> **Câu lệnh mẫu:**
> `Dùng skill attp-seo soi on-page 2 đối thủ này: [URL 1], [URL 2]. So sánh cấu trúc bài, Schema, độ cập nhật pháp lý so với legal_notes.json và cách họ đặt CTA thu khách.`

---

## 5. Check SEO nhanh trước khi push GitHub (tự động deploy Cloudflare)
Mỗi khi bạn sửa HTML hoặc thêm trang mới, chạy kiểm tra 49 tiêu chí on-page trong vài giây:

> **Câu lệnh mẫu:**
> `Dùng skill attp-seo chạy check nhanh on-page cho index.html và checklist_attp.html trước khi push lên Cloudflare.`

Hoặc tự chạy lệnh trong terminal tại thư mục dự án:
```powershell
python ".agents\skills\attp-seo\scripts\page_checks.py" --file index.html --base-url https://ban-tin-attp.pages.dev/
```

---

## Cấu trúc bộ skill đã cài
- Skill chính của dự án: `.agents/skills/attp-seo/SKILL.md`
- Tài liệu chuẩn hóa (2026):
  - `.agents/skills/attp-seo/references/audit-technical.md`
  - `.agents/skills/attp-seo/references/schema-eeat-geo.md`
  - `.agents/skills/attp-seo/references/keyword-competitor.md`
- Bộ script Python nhẹ (dùng sẵn `requests` + `beautifulsoup4` trong `requirements.txt`): `.agents/skills/attp-seo/scripts/`
- Cầu nối Global (giúp gọi từ mọi cửa sổ chat): `C:\Users\ACER\.gemini\config\skills\attp-seo\SKILL.md`
