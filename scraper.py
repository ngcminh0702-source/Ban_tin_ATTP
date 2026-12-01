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

SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": (
            '(intitle:"an toàn thực phẩm" OR intitle:"thực phẩm" OR'
            ' intitle:"phụ gia" OR intitle:"dinh dưỡng") ("Bộ Y tế" OR "Cục An'
            ' toàn thực phẩm" OR "thông tư" OR "QCVN")'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "query": (
            '(intitle:"an toàn thực phẩm" OR intitle:"thực phẩm" OR intitle:"ghi'
            ' nhãn" OR intitle:"xuất xứ") ("Bộ Công Thương" OR "thông tư" OR'
            ' "nghị định" OR "QCVN")'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": (
            '(intitle:"an toàn thực phẩm" OR intitle:"nông sản" OR intitle:"thủy'
            ' sản" OR intitle:"kiểm dịch" OR intitle:"dư lượng") ("Bộ Nông'
            ' nghiệp" OR "TCVN" OR "thông tư")'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "query": (
            '(site:thuvienphapluat.vn OR site:luatvietnam.vn OR'
            ' site:chinhphu.vn OR site:congbao.chinhphu.vn) (intitle:"an toàn'
            ' thực phẩm" OR intitle:"thực phẩm" OR intitle:"tự công bố" OR'
            ' intitle:"QCVN" OR intitle:"TCVN")'
        ),
    },
]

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
    "phụ gia",
    "hương liệu",
    "dinh dưỡng",
    "ghi nhãn",
    "nhãn hàng hóa",
    "bao bì",
    "kiểm nghiệm",
    "nông sản",
    "thủy sản",
    "hải sản",
    "chăn nuôi",
    "thú y",
    "trồng trọt",
    "bảo vệ thực vật",
    "dư lượng",
    "sữa",
    "đồ uống",
    "rượu",
    "bia",
    "nước giải khát",
    "bánh kẹo",
    "gia vị",
    "dầu ăn",
    "ngũ cốc",
    "chức năng",
    "bảo vệ sức khỏe",
    "ngộ độc",
    "truy xuất nguồn gốc",
    "haccp",
    "iso 22000",
]

JUNK_TITLES = [
    "cổng thông tin",
    "trang chủ",
    "cục an toàn thực phẩm - bộ y tế",
    "bộ y tế - cổng thông tin",
    "bộ công thương - cổng thông tin",
    "nguồn nước dưới đất",
    "phòng chống thiên tai",
]


def is_food_related(title):
    t = title.lower()
    if any(j in t for j in JUNK_TITLES):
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
            url, headers=headers, timeout=12, allow_redirects=True
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()

        paragraphs = []
        for p in soup.find_all(["p", "div"]):
            text = p.get_text(" ", strip=True)
            if 60 <= len(text) <= 500 and text not in paragraphs:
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
            if len(paragraphs) >= 6:
                break
        return paragraphs
    except Exception:
        return []


def summarize_with_gemini(title, paragraphs, source_name):
    raw_content = "\n".join(paragraphs)[:2800]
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
- Nếu bài viết này KHÔNG liên quan đến thực phẩm, đồ uống, nông/thủy sản, bao bì tiếp xúc thực phẩm, ghi nhãn hàng hóa, kiểm nghiệm, tiêu chuẩn/quy chuẩn kỹ thuật (QCVN/TCVN) hoặc quản lý ATTP (ví dụ: tin về tài nguyên nước, quỹ thiên tai, thuế thu nhập, giao thông, bất động sản...): CHỈ TRẢ VỀ ĐÚNG 1 TỪ: SKIP
- Nếu CÓ liên quan, hãy viết bản điểm báo cuốn hút (khoảng 75-95 từ) theo đúng cấu trúc:
  + Mở đầu bằng 1 câu dẫn tự nhiên nêu bật điểm nóng hoặc lý do doanh nghiệp thực phẩm cần lưu ý.
  + **Điểm cốt lõi:** Tóm gọn quy định mới, số hiệu văn bản hoặc diễn biến chính.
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
            time.sleep(2)
            continue

    return fallback_text, "fallback_sapo"


def analyze_doc_effectiveness(title, raw_text):
    """Dùng Gemini bóc tách chính xác ngày có hiệu lực và tóm tắt ngắn gọn văn bản."""
    prompt = f"""Trích xuất thông tin hiệu lực của văn bản pháp luật sau:
Tiêu đề: {title}
Nội dung trích xuất: {raw_text[:2500]}

YÊU CẦU TRẢ VỀ ĐÚNG ĐỊNH DẠNG JSON (không bọc markdown ```json):
{{
  "is_food": true hoặc false (chỉ true nếu liên quan thực phẩm, đồ uống, nông/thủy sản, bao bì, ghi nhãn, kiểm nghiệm, QCVN, TCVN, ATTP),
  "effect_date": "DD/MM/YYYY" (ngày văn bản bắt đầu có hiệu lực thi hành; nếu không tìm thấy hoặc đã hết hiệu lực thì ghi "UNKNOWN"),
  "note": "Tóm tắt 1 câu ngắn gọn (dưới 35 từ) về điểm thay đổi quan trọng nhất doanh nghiệp thực phẩm cần chuẩn bị trước ngày hiệu lực."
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


def fetch_upcoming_effective_docs(existing_upcoming):
    """Quét văn bản sắp có hiệu lực từ thuvienphapluat.vn và congbao.chinhphu.vn."""
    today = datetime.now(VN_TZ).date()
    candidates = []

    # 1. Quét Công báo Chính phủ (congbao.chinhphu.vn)
    try:
        cb_url = "[https://congbao.chinhphu.vn/tim-kiem-van-ban?q=th%E1%BB%B1c+ph%E1%BA%A9m](https://congbao.chinhphu.vn/tim-kiem-van-ban?q=th%E1%BB%B1c+ph%E1%BA%A9m)"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        resp = requests.get(cb_url, headers=headers, timeout=15)
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.find_all("a", href=True):
            t = a.get_text(" ", strip=True)
            href = a["href"]
            if len(t) > 25 and is_food_related(t) and ("van-ban" in href or "cong-bao" in href):
                full_link = href if href.startswith("http") else f"[https://congbao.chinhphu.vn](https://congbao.chinhphu.vn){href}"
                candidates.append({"title": t, "link": full_link, "source": "Công báo Chính phủ"})
    except Exception as e:
        print(f"Lỗi quét Công báo: {e}")

    # 2. Quét Thư viện Pháp luật qua Playwright (lọc trạng thái sắp có hiệu lực)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                locale="vi-VN",
            )
            page = context.new_page()
            # Tìm kiếm từ khóa "thực phẩm" trên Thư viện Pháp luật
            tvpl_url = "[https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=th%E1%BB%B1c%20ph%E1%BA%A9m&match=True&area=0](https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=th%E1%BB%B1c%20ph%E1%BA%A9m&match=True&area=0)"
            page.goto(tvpl_url, timeout=30000, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)

            soup = BeautifulSoup(page.content(), "html.parser")
            for item in soup.select(".content-0, .content-1")[:15]:
                title_tag = item.select_one(".nqTitle a")
                if not title_tag:
                    continue
                t = title_tag.get_text(" ", strip=True)
                href = title_tag.get("href", "")
                block_text = item.get_text(" ", strip=True)
                if is_food_related(t):
                    full_link = href if href.startswith("http") else f"[https://thuvienphapluat.vn](https://thuvienphapluat.vn){href}"
                    candidates.append({
                        "title": t,
                        "link": full_link,
                        "source": "Thư viện Pháp luật",
                        "snippet": block_text,
                    })
            browser.close()
    except Exception as e:
        print(f"Lỗi quét TVPL bằng Playwright: {e}")

    # Gom danh sách ứng viên + kiểm tra lại các văn bản đã lưu trước đó để cập nhật số ngày đếm ngược
    merged_map = {doc["title"]: doc for doc in existing_upcoming}

    for cand in candidates[:12]:
        title = cand["title"]
        if title in merged_map:
            continue
        snippet = cand.get("snippet", "")
        if not snippet:
            paras = extract_clean_paragraphs(cand["link"])
            snippet = " ".join(paras)

        # Thử bắt nhanh ngày hiệu lực bằng Regex trước khi gọi AI
        date_match = re.search(
            r"(?:có hiệu lực|hiệu lực thi hành|áp dụng)\s*(?:kể\s*)?(?:từ\s*ngày\s*)?(\d{1,2}/\d{1,2}/\d{4})",
            snippet.lower(),
        )
        info = analyze_doc_effectiveness(title, snippet)
        if not info.get("is_food"):
            continue

        eff_str = info.get("effect_date", "UNKNOWN")
        if eff_str == "UNKNOWN" and date_match:
            eff_str = date_match.group(1)

        if eff_str != "UNKNOWN":
            merged_map[title] = {
                "title": title,
                "link": cand["link"],
                "source": cand["source"],
                "effect_date": eff_str,
                "note": info.get("note", ""),
            }

    # Tính toán lại số ngày còn lại cho toàn bộ danh sách (giữ lại văn bản có hiệu lực trong vòng 0 -> 14 ngày tới)
    active_upcoming = []
    for doc in merged_map.values():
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
    return active_upcoming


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

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"[https://news.google.com/rss/search?q=](https://news.google.com/rss/search?q=){encoded_query}&hl=vi&gl=VN&ceid=VN:vi&scoring=n"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            added_for_src = 0
            for item in root.findall(".//item")[:25]:
                if added_for_src >= 6:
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
                time.sleep(3)

        except Exception as e:
            print(f"Lỗi nguồn {src['category']}: {e}")

    upcoming_docs = fetch_upcoming_effective_docs(old_upcoming)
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
