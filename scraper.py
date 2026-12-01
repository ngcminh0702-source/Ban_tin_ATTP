from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import os
import time
import urllib.parse
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
import requests

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

VN_TZ = timezone(timedelta(hours=7))

MODEL_PRIORITY = [
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]

# Dùng toán tử intitle: để ép Google chỉ tìm bài có từ khóa ngay trên tiêu đề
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
            ' site:chinhphu.vn) (intitle:"an toàn thực phẩm" OR intitle:"thực'
            ' phẩm" OR intitle:"tự công bố" OR intitle:"QCVN" OR intitle:"TCVN")'
        ),
    },
]

# Lớp 1: Tiêu đề bắt buộc phải chứa ít nhất 1 từ khóa chuyên ngành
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


def load_existing_articles():
    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                return json.load(f).get("articles", [])
        except Exception:
            return []
    return []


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


def fetch_news():
    old_articles = load_existing_articles()
    # Lọc bỏ cả các bài lạc đề đã lỡ lưu từ trước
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
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi&scoring=n"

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

                # Lớp 2: Nếu AI đánh giá không liên quan thì bỏ qua luôn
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

    combined = (new_articles + valid_old)[:400]
    return combined, len(new_articles), list(used_models)


if __name__ == "__main__":
    articles, new_count, used_models = fetch_news()
    output = {
        "updated_at": datetime.now(VN_TZ).strftime("%H:%M ngày %d/%m/%Y"),
        "models_used": used_models,
        "new_today": new_count,
        "articles": articles,
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
