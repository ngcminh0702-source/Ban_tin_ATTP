from datetime import datetime
import json
import os
import urllib.parse
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from google import genai
import requests

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

# Thêm 'when:7d' để CHỈ lấy tin tức/văn bản trong 7 ngày gần nhất
SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": (
            '(site:moh.gov.vn OR site:vfa.gov.vn) ("an toàn thực phẩm" OR "thông'
            ' tư" OR "quy chuẩn" OR "công bố") when:7d'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "query": (
            'site:moit.gov.vn ("an toàn thực phẩm" OR "thông tư" OR "nghị định"'
            ' OR "QCVN") when:7d'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": (
            'site:mae.gov.vn ("an toàn thực phẩm" OR "nông sản" OR "thông tư"'
            ' OR "kiểm dịch") when:7d'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "query": (
            'site:thuvienphapluat.vn ("an toàn thực phẩm" OR "công bố sản'
            ' phẩm" OR "QCVN" OR "TCVN") when:7d'
        ),
    },
]


def load_existing_articles():
    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                return json.load(f).get("articles", [])
        except Exception:
            return []
    return []


def extract_article_content(url):
    """Truy cập vào link bài viết để lấy nội dung chi tiết cho AI đọc"""
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )
        }
        # Cho phép redirect từ link Google News sang trang gốc
        resp = requests.get(
            url, headers=headers, timeout=12, allow_redirects=True
        )
        soup = BeautifulSoup(resp.text, "html.parser")

        # Xóa các thẻ rác (menu, script, style)
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()

        paragraphs = [
            p.get_text(strip=True)
            for p in soup.find_all("p")
            if len(p.get_text(strip=True)) > 40
        ]
        full_text = "\n".join(paragraphs)
        return full_text[:3500]  # Lấy 3500 ký tự đầu tiên chứa nội dung chính
    except Exception:
        return ""


def summarize_with_ai(title, content, source_name):
    """Phân tích chuyên sâu dưới góc độ chuyên viên pháp chế ATTP"""
    context_text = (
        f"Nội dung trích xuất từ bài viết:\n{content}"
        if content
        else "(Không trích xuất được nội dung chi tiết, hãy phân tích dựa trên tiêu đề)"
    )

    prompt = f"""
    Bạn là chuyên viên pháp chế cao cấp về An toàn thực phẩm (ATTP) và Tự công bố sản phẩm tại Việt Nam.
    Hãy đọc thông tin sau từ nguồn [{source_name}]:
    - Tiêu đề: {title}
    - {context_text}

    Viết bản tóm tắt thực chiến (tối đa 80 từ) gồm 3 gạch đầu dòng ngắn gọn, đi thẳng vào số liệu/quy định:
    - **Văn bản / Sự kiện:** Nêu rõ số hiệu Thông tư/Nghị định/QCVN/TCVN hoặc tên sự vụ chính.
    - **Nội dung cốt lõi:** Quy định gì mới, thay đổi chỉ tiêu nào, hoặc cảnh báo vi phạm gì.
    - **Tác động hồ sơ:** Ảnh hưởng thế nào tới việc làm TCCS, tự công bố, kiểm nghiệm hoặc doanh nghiệp thực phẩm.

    Tuyệt đối không viết câu sáo rỗng, không chào hỏi.
    """
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash", contents=prompt
        )
        return response.text.strip()
    except Exception as e:
        return (
            f"⚠️ Lỗi gọi AI ({str(e)[:80]}). Bấm 'Đọc văn bản gốc' bên dưới để"
            " xem chi tiết."
        )


def fetch_news():
    old_articles = load_existing_articles()
    seen_titles = {a["title"] for a in old_articles}
    today_str = datetime.now().strftime("%d/%m/%Y")
    new_articles = []

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            for item in root.findall(".//item")[:5]:
                title = item.find("title").text
                link = item.find("link").text
                pub_date = item.find("pubDate").text

                clean_title = title.rsplit(" - ", 1)[0].strip()
                if clean_title in seen_titles:
                    continue
                seen_titles.add(clean_title)

                # Cào nội dung ruột bài báo trước khi tóm tắt
                article_body = extract_article_content(link)
                summary = summarize_with_ai(
                    clean_title, article_body, src["category"]
                )

                new_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": summary,
                    "link": link,
                    "pub_date": pub_date[:16],
                    "fetched_date": today_str,
                })
        except Exception as e:
            print(f"Lỗi nguồn {src['category']}: {e}")

    combined = (new_articles + old_articles)[:300]
    return combined, len(new_articles)


if __name__ == "__main__":
    articles, new_count = fetch_news()
    output = {
        "updated_at": datetime.now().strftime("%H:%M ngày %d/%m/%Y"),
        "new_today": new_count,
        "articles": articles,
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
