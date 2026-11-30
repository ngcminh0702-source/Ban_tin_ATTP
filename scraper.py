from datetime import datetime
import json
import os
import urllib.parse
import xml.etree.ElementTree as ET
from google import genai
import requests

# Khởi tạo Gemini API
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

# Danh sách các nguồn chuyên ngành ATTP cần quét
SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": (
            'site:moh.gov.vn OR site:vfa.gov.vn "an toàn thực phẩm" OR "thông'
            ' tư" OR "quy chuẩn"'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "query": (
            'site:moit.gov.vn "an toàn thực phẩm" OR "thông tư" OR "nghị định"'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": (
            'site:mae.gov.vn "an toàn thực phẩm" OR "nông sản" OR "thông tư"'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "query": (
            'site:thuvienphapluat.vn "an toàn thực phẩm" OR "công bố sản phẩm"'
            ' OR "QCVN" OR "TCVN"'
        ),
    },
]


def summarize_with_ai(title, source_name):
    """Dùng Gemini tóm tắt góc độ pháp lý ATTP để đọc nhanh"""
    prompt = f"""
    Bạn là chuyên gia pháp chế về An toàn thực phẩm tại Việt Nam. 
    Dựa vào tiêu đề văn bản/tin tức sau từ nguồn [{source_name}]: "{title}"
    Hãy viết tóm tắt ngắn gọn đúng 2 gạch đầu dòng (tối đa 45 từ) theo cấu trúc:
    - Nội dung cốt lõi / Số hiệu văn bản (nếu có).
    - Tác động thực tế tới hồ sơ công bố, kiểm nghiệm hoặc doanh nghiệp thực phẩm.
    Không chào hỏi, đi thẳng vào nội dung.
    """
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash", contents=prompt
        )
        return response.text.strip()
    except Exception:
        return (
            "- Cập nhật quy định/tin tức mới liên quan đến lĩnh vực quản lý"
            " ATTP.\n- Bấm vào link gốc bên dưới để xem chi tiết toàn văn."
        )


def fetch_news():
    all_articles = []
    seen_titles = set()

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            # Lấy 4 tin mới nhất cho mỗi nguồn
            for item in root.findall(".//item")[:4]:
                title = item.find("title").text
                link = item.find("link").text
                pub_date = item.find("pubDate").text

                # Làm sạch tiêu đề (bỏ tên báo ở cuối sau dấu gạch ngang)
                clean_title = title.rsplit(" - ", 1)[0].strip()
                if clean_title in seen_titles:
                    continue
                seen_titles.add(clean_title)

                summary = summarize_with_ai(clean_title, src["category"])

                all_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": summary,
                    "link": link,
                    "pub_date": pub_date[:16],
                })
        except Exception as e:
            print(f"Lỗi khi lấy dữ liệu {src['category']}: {e}")

    return all_articles


if __name__ == "__main__":
    articles = fetch_news()
    output = {
        "updated_at": datetime.now().strftime("%H:%M ngày %d/%m/%Y"),
        "read_time": f"{max(2, len(articles) // 3)} phút đọc",
        "articles": articles,
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
