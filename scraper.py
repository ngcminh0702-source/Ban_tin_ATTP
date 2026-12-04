from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from playwright.sync_api import sync_playwright
import requests

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

VN_TZ = timezone(timedelta(hours=7))

MODEL_PRIORITY = [
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]

# 6 luồng Google News RSS mở rộng theo ngành hàng & nghiệp vụ
SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": (
            '("an toàn thực phẩm" OR "vệ sinh an toàn thực phẩm" OR "ngộ độc thực phẩm" OR "hậu kiểm" OR "thu hồi thực phẩm") '
            '("quy định" OR "kiểm tra" OR "xử phạt" OR "cảnh báo" OR "vi phạm" OR "công bố")'
        ),
    },
    {
        "category": "Bộ Y tế",
        "query": (
            '("thực phẩm bảo vệ sức khỏe" OR "thực phẩm chức năng" OR "phụ gia thực phẩm" OR "nước uống đóng chai" OR "vi chất dinh dưỡng") '
            '("thực phẩm" OR "thu hồi" OR "cảnh báo" OR "quy định" OR "tiêu chuẩn")'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "query": (
            '("thực phẩm" OR "sữa chế biến" OR "sữa dạng lỏng" OR "đồ uống" OR "rượu bia" OR "bánh kẹo" OR "dầu thực vật") '
            '("ghi nhãn" OR "nhãn hàng hóa" OR "xuất xứ" OR "hàng giả" OR "QCVN" OR "thu hồi" OR "kiểm tra")'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": (
            '("nông sản" OR "thủy sản" OR "hải sản" OR "thịt" OR "trứng" OR "rau quả" OR "mật ong") '
            '("an toàn thực phẩm" OR "dư lượng" OR "kháng sinh" OR "thuốc bảo vệ thực vật" OR "kiểm dịch" OR "truy xuất nguồn gốc")'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "query": (
            '("tự công bố" OR "công bố sản phẩm" OR "tiêu chuẩn cơ sở" OR "QCVN" OR "TCVN" OR "kiểm nghiệm thực phẩm" OR "bao bì thực phẩm") '
            '("thực phẩm" OR "an toàn thực phẩm" OR "ban hành" OR "dự thảo" OR "hiệu lực")'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "query": (
            '(site:thuvienphapluat.vn OR site:luatvietnam.vn OR site:chinhphu.vn OR site:congbao.chinhphu.vn OR site:vanban.chinhphu.vn) '
            '("an toàn thực phẩm" OR "thực phẩm" OR "QCVN" OR "TCVN" OR "sữa dạng lỏng" OR "dầu thực vật")'
        ),
    },
]

# Từ khóa chuyên ngành (bao gồm cả tên nhóm sản phẩm trong QCVN/VBHN)
FOOD_KEYWORDS = [
    "thực phẩm",
    "attp",
    "an toàn vệ sinh",
    "công bố sản phẩm",
    "tự công bố",
    "tiêu chuẩn cơ sở",
    "tccs",
    "qcvn",
    "tcvn",
    "quy chuẩn kỹ thuật quốc gia",
    "văn bản hợp nhất",
    "vbhn",
    "phụ gia",
    "hương liệu",
    "chất bảo quản",
    "chất cấm",
    "hàn the",
    "formol",
    "methanol",
    "dinh dưỡng",
    "ghi nhãn",
    "nhãn hàng hóa",
    "bao bì",
    "kiểm nghiệm",
    "hậu kiểm",
    "nông sản",
    "thủy sản",
    "hải sản",
    "chăn nuôi",
    "thú y",
    "trồng trọt",
    "bảo vệ thực vật",
    "dư lượng",
    "kháng sinh",
    "sữa",
    "đồ uống",
    "rượu",
    "bia",
    "nước giải khát",
    "nước uống",
    "nước khoáng",
    "bánh",
    "snack",
    "kẹo",
    "gia vị",
    "nước mắm",
    "dầu ăn",
    "dầu thực vật",
    "ngũ cốc",
    "cà phê",
    "chè",
    "mật ong",
    "thịt",
    "trứng",
    "rau quả",
    "chức năng",
    "bảo vệ sức khỏe",
    "ngộ độc",
    "thức ăn đường phố",
    "bếp ăn tập thể",
    "truy xuất nguồn gốc",
    "haccp",
    "iso 22000",
    "đủ điều kiện",
]

BLACKLIST_KEYWORDS = [
    "cổng thông tin",
    "trang chủ",
    "cục an toàn thực phẩm - bộ y tế",
    "bộ y tế - cổng thông tin",
    "bộ công thương - cổng thông tin",
    "nguồn nước dưới đất",
    "phòng chống thiên tai",
    "bóng đá",
    "chứng khoán",
    "giá vàng",
    "bất động sản",
    "tai nạn giao thông",
    "dự báo thời tiết",
    "xổ số",
    "vietlott",
    "showbiz",
    "ca sĩ",
    "diễn viên",
]


def is_food_related(title):
    t = title.lower()
    if any(bad in t for bad in BLACKLIST_KEYWORDS):
        return False
    return any(kw in t for kw in FOOD_KEYWORDS)


def load_existing_data():
    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("articles", []), data.get("upcoming_docs", [])
        except Exception:
            return [], []
    return [], []


def is_recent_article(pub_date_str, max_days=7):
    try:
        dt = parsedate_to_datetime(pub_date_str)
        now = datetime.now(timezone.utc)
        age = now - dt
        return timedelta(days=-1) <= age <= timedelta(days=max_days)
    except Exception:
        return False


def extract_clean_paragraphs(url):
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )
        }
        resp = requests.get(
            url, headers=headers, timeout=14, allow_redirects=True
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()

        paragraphs = []
        for p in soup.find_all(["p", "div", "td"]):
            text = p.get_text(" ", strip=True)
            if 50 <= len(text) <= 600 and text not in paragraphs:
                if not any(
                    junk in text.lower()
                    for junk in [
                        "bản quyền",
                        "đăng nhập",
                        "tìm kiếm",
                        "trang chủ",
                        "cookie",
                        "hotline",
                    ]
                ):
                    paragraphs.append(text)
            if len(paragraphs) >= 8:
                break
        return paragraphs
    except Exception:
        return []


def summarize_with_gemini(title, paragraphs, source_name):
    raw_content = "\n".join(paragraphs)[:3000]
    fallback_text = (
        "\n".join([f"• {p}" for p in paragraphs[:2]])
        if paragraphs
        else (
            "• Văn bản pháp quy mới cập nhật. Bấm 'Đọc văn bản gốc' bên dưới"
            " để xem toàn văn."
        )
    )

    prompt = f"""Bạn là biên tập viên pháp chế chuyên ngành An toàn thực phẩm (ATTP) và công bố sản phẩm tại Việt Nam.
Hãy kiểm tra và tóm tắt thông tin sau:

Nguồn: {source_name}
Tiêu đề: {title}
Nội dung gốc: {raw_content if raw_content else "(Dựa vào tiêu đề)"}

QUY TẮC LỌC NGHIÊM NGẶT:
- Chỉ giữ lại các bài viết/văn bản liên quan trực tiếp đến: thực phẩm, đồ uống, sữa, thực phẩm bảo vệ sức khỏe, nông/thủy sản dùng làm thực phẩm, phụ gia/hương liệu, bao bì tiếp xúc thực phẩm, ghi nhãn hàng hóa thực phẩm, kiểm nghiệm, tự công bố/TCCS, tiêu chuẩn/quy chuẩn kỹ thuật (QCVN/TCVN), văn bản hợp nhất (VBHN) lĩnh vực thực phẩm hoặc thanh tra/xử phạt/thu hồi vi phạm ATTP.
- Nếu bài viết KHÔNG thuộc phạm vi trên (ví dụ: tài nguyên nước, thiên tai, thuế, giao thông, bất động sản, khám chữa bệnh, dược phẩm thuần túy, mỹ phẩm thuần túy...): CHỈ TRẢ VỀ ĐÚNG 1 TỪ: SKIP
- Nếu CÓ liên quan, hãy viết bản điểm báo cuốn hút (khoảng 75-95 từ) theo đúng cấu trúc:
  + Mở đầu bằng 1 câu dẫn tự nhiên nêu bật điểm nóng, số hiệu văn bản hoặc thời điểm áp dụng.
  + **Điểm cốt lõi:** Tóm gọn quy định mới, chỉ tiêu kỹ thuật hoặc nội dung chính.
  + **Góc nhìn thực chiến:** Tác động trực tiếp tới việc làm TCCS, tự công bố, kiểm nghiệm hoặc sản xuất kinh doanh thực phẩm.

Tuyệt đối không chào hỏi."""

    for model_name in MODEL_PRIORITY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=1024, temperature=0.3
                ),
            )
            result = (response.text or "").strip()
            if result.upper() == "SKIP" or result.upper().startswith("SKIP"):
                return "SKIP", model_name
            if len(result) > 40:
                return result, model_name
        except Exception:
            time.sleep(1.5)
            continue

    return fallback_text, "fallback_sapo"


def analyze_doc_effectiveness(title, raw_text):
    """Bóc tách ngày có hiệu lực của văn bản pháp luật."""
    prompt = f"""Trích xuất thông tin hiệu lực của văn bản pháp luật sau:
Tiêu đề: {title}
Nội dung trích xuất: {raw_text[:2500]}

YÊU CẦU TRẢ VỀ ĐÚNG ĐỊNH DẠNG JSON (không bọc markdown ```json):
{{
  "is_food": true hoặc false (chỉ true nếu liên quan thực phẩm, đồ uống, sữa, dầu thực vật, bánh kẹo, nông/thủy sản, bao bì, ghi nhãn, kiểm nghiệm, QCVN, TCVN, ATTP),
  "effect_date": "DD/MM/YYYY" (ngày văn bản bắt đầu có hiệu lực thi hành; nếu không tìm thấy hoặc là văn bản hợp nhất không có ngày hiệu lực riêng thì ghi "UNKNOWN"),
  "note": "Tóm tắt 1 câu ngắn gọn (dưới 35 từ) về điểm thay đổi quan trọng nhất doanh nghiệp thực phẩm cần chuẩn bị."
}}"""

    for model_name in MODEL_PRIORITY:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=512, temperature=0.1
                ),
            )
            cleaned = (res.text or "").strip().replace("```json", "").replace("```", "").strip()
            return json.loads(cleaned)
        except Exception:
            time.sleep(1.5)
            continue
    return {"is_food": False, "effect_date": "UNKNOWN", "note": ""}


def search_legal_docs_with_grounding(today, today_str):
    """Lớp bổ sung: Dùng Gemini + Google Search Grounding bắt các VBQPPL, VBHN, Thông tư, QCVN mới nhất."""
    search_prompt = f"""Hôm nay là ngày {today_str}. Hãy tìm kiếm trên Google các văn bản quy phạm pháp luật, văn bản hợp nhất (VBHN), Thông tư, Nghị định, QCVN, TCVN mới ban hành, mới đăng tải trên Cổng TTĐT Chính phủ / Công báo / Thư viện Pháp luật hoặc sắp có hiệu lực tại Việt Nam trong khoảng thời gian từ {(today - timedelta(days=7)).strftime('%d/%m/%Y')} đến {(today + timedelta(days=14)).strftime('%d/%m/%Y')} thuộc lĩnh vực:
- An toàn thực phẩm (ATTP), chế độ báo cáo ATTP, tự công bố sản phẩm, kiểm nghiệm, ghi nhãn thực phẩm, bao bì tiếp xúc thực phẩm.
- Quy chuẩn kỹ thuật quốc gia (QCVN), TCVN, văn bản hợp nhất đối với sữa dạng lỏng, dầu thực vật, bánh snack, đồ uống, phụ gia, nông sản, thủy sản, thực phẩm bảo vệ sức khỏe.

YÊU CẦU TRẢ VỀ ĐÚNG MẢNG JSON THUẦN (không bọc markdown ```json, không giải thích thêm):
[
  {{
    "title": "Số hiệu và tên đầy đủ của văn bản (VD: Văn bản hợp nhất 138/2026/VBHN-TT-BCT về QCVN đối với sản phẩm sữa dạng lỏng)",
    "source": "Tên cơ quan ban hành hoặc nguồn (VD: Bộ Công Thương / Cổng TTĐT Chính phủ)",
    "link": "Đường dẫn URL gốc tìm được từ kết quả tìm kiếm (nếu không có link cụ thể thì ghi https://vanban.chinhphu.vn)",
    "effect_date": "DD/MM/YYYY (ghi chính xác ngày bắt đầu có hiệu lực thi hành nếu có, nếu không rõ ghi UNKNOWN)",
    "summary": "Viết bản điểm báo 75-95 từ gồm: 1 câu dẫn nêu bật điểm nóng + **Điểm cốt lõi:** nội dung/chỉ tiêu chính + **Góc nhìn thực chiến:** tác động tới hồ sơ TCCS, tự công bố hoặc sản xuất thực phẩm.",
    "short_note": "Tóm tắt 1 câu dưới 30 từ lưu ý chuẩn bị trước ngày hiệu lực"
  }}
]"""

    for model_name in MODEL_PRIORITY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=search_prompt,
                config=types.GenerateContentConfig(
                    tools=[{"google_search": {}}],
                    temperature=0.2,
                ),
            )
            raw_text = (response.text or "").strip()
            raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text, flags=re.MULTILINE).strip()
            parsed = json.loads(raw_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                return parsed, model_name
        except Exception as e:
            print(f"Lỗi tìm VBQPPL với Grounding ({model_name}): {e}")
            time.sleep(2)
            continue
    return [], None


def fetch_legal_portals(existing_upcoming, seen_titles, today_str):
    """Quét kết hợp cả 2 lớp:
    - Lớp 1: Cào trực tiếp congbao.chinhphu.vn, vanban.chinhphu.vn, thuvienphapluat.vn (Playwright + Requests).
    - Lớp 2: Quét bù bằng Gemini Google Search Grounding để không sót VBQPPL/VBHN khi cổng chính phủ chặn IP.
    """
    today = datetime.now(VN_TZ).date()
    candidates = []
    seen_cand_titles = set()
    merged_upcoming = {doc["title"]: doc for doc in existing_upcoming}
    portal_articles = []
    used_models = set()

    # --- LỚP 1A: Quét Công báo Chính phủ (congbao.chinhphu.vn) ---
    cb_queries = [
        "th%E1%BB%B1c+ph%E1%BA%A9m",
        "an+to%C3%A0n+th%E1%BB%B1c+ph%E1%BA%A9m",
        "QCVN",
        "s%E1%BB%AFa",
        "d%E1%BA%A7u+th%E1%BB%B1c+v%E1%BA%ADt",
    ]
    for q in cb_queries:
        try:
            cb_url = f"https://congbao.chinhphu.vn/tim-kiem-van-ban?q={q}"
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            resp = requests.get(cb_url, headers=headers, timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                t = a.get_text(" ", strip=True)
                href = a["href"]
                if (
                    len(t) > 25
                    and t not in seen_cand_titles
                    and is_food_related(t)
                    and ("van-ban" in href or "cong-bao" in href)
                ):
                    seen_cand_titles.add(t)
                    full_link = href if href.startswith("http") else f"https://congbao.chinhphu.vn{href}"
                    candidates.append({"title": t, "link": full_link, "source": "Công báo Chính phủ"})
        except Exception as e:
            print(f"Lỗi quét Công báo ({q}): {e}")

    # --- LỚP 1B: Quét Cổng TTĐT Chính phủ & Thư viện Pháp luật qua Playwright ---
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                locale="vi-VN",
            )
            page = context.new_page()

            try:
                page.goto("https://vanban.chinhphu.vn/?pageid=27160", timeout=30000, wait_until="domcontentloaded")
                page.wait_for_timeout(2500)
                soup_vb = BeautifulSoup(page.content(), "html.parser")
                for a in soup_vb.find_all("a", href=True):
                    t = a.get_text(" ", strip=True)
                    href = a["href"]
                    if len(t) > 25 and t not in seen_cand_titles and is_food_related(t):
                        seen_cand_titles.add(t)
                        full_link = href if href.startswith("http") else f"https://vanban.chinhphu.vn{href}"
                        candidates.append({
                            "title": t,
                            "link": full_link,
                            "source": "Cổng TTĐT Chính phủ",
                        })
            except Exception as e:
                print(f"Lỗi quét vanban.chinhphu.vn: {e}")

            tvpl_urls = [
                "https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=th%E1%BB%B1c%20ph%E1%BA%A9m&match=True&area=0",
                "https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=QCVN&match=True&area=0",
            ]
            for tvpl_url in tvpl_urls:
                try:
                    page.goto(tvpl_url, timeout=30000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2500)
                    soup = BeautifulSoup(page.content(), "html.parser")
                    for item in soup.select(".content-0, .content-1")[:15]:
                        title_tag = item.select_one(".nqTitle a")
                        if not title_tag:
                            continue
                        t = title_tag.get_text(" ", strip=True)
                        href = title_tag.get("href", "")
                        block_text = item.get_text(" ", strip=True)
                        if t not in seen_cand_titles and is_food_related(t):
                            seen_cand_titles.add(t)
                            full_link = href if href.startswith("http") else f"https://thuvienphapluat.vn{href}"
                            candidates.append({
                                "title": t,
                                "link": full_link,
                                "source": "Thư viện Pháp luật",
                                "snippet": block_text,
                            })
                except Exception as e:
                    print(f"Lỗi quét TVPL: {e}")

            browser.close()
    except Exception as e:
        print(f"Lỗi khởi tạo Playwright: {e}")

    for cand in candidates[:18]:
        title = cand["title"]
        snippet = cand.get("snippet", "")
        if not snippet:
            paras = extract_clean_paragraphs(cand["link"])
            snippet = " ".join(paras)
        else:
            paras = [snippet]

        if title not in seen_titles:
            summary, model_used = summarize_with_gemini(title, paras, cand["source"])
            if summary != "SKIP":
                seen_titles.add(title)
                used_models.add(model_used)
                portal_articles.append({
                    "category": "Văn bản Pháp luật",
                    "title": title,
                    "summary": summary,
                    "link": cand["link"],
                    "pub_date": f"{cand['source']} • {today_str}",
                    "fetched_date": today_str,
                })
                time.sleep(1.5)

        if title not in merged_upcoming:
            date_match = re.search(
                r"(?:có hiệu lực|hiệu lực thi hành|áp dụng)\s*(?:kể\s*)?(?:từ\s*ngày\s*)?(\d{1,2}/\d{1,2}/\d{4})",
                snippet.lower(),
            )
            info = analyze_doc_effectiveness(title, snippet)
            if info.get("is_food"):
                eff_str = info.get("effect_date", "UNKNOWN")
                if eff_str == "UNKNOWN" and date_match:
                    eff_str = date_match.group(1)

                if eff_str != "UNKNOWN":
                    merged_upcoming[title] = {
                        "title": title,
                        "link": cand["link"],
                        "source": cand["source"],
                        "effect_date": eff_str,
                        "note": info.get("note", ""),
                    }

    # --- LỚP 2 (BỔ SUNG MỚI): Quét bằng Gemini Google Search Grounding ---
    grounding_docs, grounding_model = search_legal_docs_with_grounding(today, today_str)
    if grounding_model:
        used_models.add(grounding_model)

    for doc in grounding_docs:
        title = (doc.get("title") or "").strip()
        summary = (doc.get("summary") or "").strip()
        link = (doc.get("link") or "https://vanban.chinhphu.vn").strip()
        source = (doc.get("source") or "Cổng TTĐT Chính phủ").strip()
        eff_str = (doc.get("effect_date") or "UNKNOWN").strip()

        if len(title) < 15 or len(summary) < 40:
            continue

        if title not in seen_titles:
            seen_titles.add(title)
            portal_articles.append({
                "category": "Văn bản Pháp luật",
                "title": title,
                "summary": summary,
                "link": link,
                "pub_date": f"{source} • {today_str}",
                "fetched_date": today_str,
            })

        if eff_str != "UNKNOWN" and title not in merged_upcoming:
            merged_upcoming[title] = {
                "title": title,
                "link": link,
                "source": source,
                "effect_date": eff_str,
                "note": doc.get("short_note", ""),
            }

    # Tính toán đếm ngược 0 -> 14 ngày tới cho khung cảnh báo đỏ trên đầu trang
    active_upcoming = []
    for doc in merged_upcoming.values():
        try:
            eff_dt = datetime.strptime(doc["effect_date"], "%d/%m/%Y").date()
            days_left = (eff_dt - today).days
            if 0 <= days_left <= 14:
                doc["days_left"] = days_left
                doc["is_urgent_7d"] = days_left <= 7
                active_upcoming.append(doc)
        except Exception:
            continue

    active_upcoming.sort(key=lambda x: x["days_left"])
    return active_upcoming, portal_articles, used_models


def fetch_news():
    old_articles, old_upcoming = load_existing_data()
    valid_old = [
        a
        for a in old_articles
        if len(a.get("summary", "").strip()) >= 60
        and not a.get("summary", "").startswith("⚠️")
        and not a.get("summary", "").startswith("•")
        and "2016" not in a.get("pub_date", "")
        and "Mar 2026" not in a.get("pub_date", "")
        and is_food_related(a.get("title", ""))
    ]
    seen_titles = {a["title"] for a in valid_old}
    today_str = datetime.now(VN_TZ).strftime("%d/%m/%Y")
    new_articles = []
    used_models = set()

    # 1. Quét trước các Cổng văn bản pháp luật (Cào trực tiếp + Google Search Grounding)
    upcoming_docs, portal_articles, portal_models = fetch_legal_portals(
        old_upcoming, seen_titles, today_str
    )
    new_articles.extend(portal_articles)
    used_models.update(portal_models)

    # 2. Quét tiếp 6 luồng tin tức & văn bản qua Google News RSS
    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi&scoring=n"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            added_for_src = 0
            for item in root.findall(".//item")[:35]:
                if added_for_src >= 10:
                    break

                title = item.find("title").text or ""
                link = item.find("link").text or ""
                pub_date = item.find("pubDate").text or ""

                if not is_recent_article(pub_date, max_days=7):
                    continue

                clean_title = title.rsplit(" - ", 1)[0].strip()
                if (
                    len(clean_title) < 18
                    or clean_title.lower() == "untitled"
                    or clean_title in seen_titles
                    or not is_food_related(clean_title)
                ):
                    continue
                seen_titles.add(clean_title)

                paragraphs = extract_clean_paragraphs(link)
                summary, model_used = summarize_with_gemini(
                    clean_title, paragraphs, src["category"]
                )

                if summary == "SKIP":
                    continue

                used_models.add(model_used)
                new_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": summary,
                    "link": link,
                    "pub_date": pub_date[:16],
                    "fetched_date": today_str,
                })
                added_for_src += 1
                time.sleep(1.5)

        except Exception as e:
            print(f"Lỗi nguồn {src['category']}: {e}")

    combined = (new_articles + valid_old)[:400]
    return combined, len(new_articles), list(used_models), upcoming_docs


if __name__ == "__main__":
    articles, new_count, used_models, upcoming_docs = fetch_news()
    output = {
        "updated_at": datetime.now(VN_TZ).strftime("%H:%M ngày %d/%m/%Y"),
        "models_used": used_models,
        "new_today": new_count,
        "upcoming_docs": upcoming_docs,
        "articles": articles,
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
