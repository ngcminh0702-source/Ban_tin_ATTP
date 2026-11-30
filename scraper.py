from datetime import datetime
import json
import os
import urllib.parse
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from google import genai
import requests

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))


def get_working_model():
    """Lọc bỏ các model cũ (1.5, 2.0, 2.5) và tự động chọn model Gemini mới nhất"""
    valid_models = []
    try:
        for m in client.models.list():
            name = m.name.replace("models/", "")
            # Chỉ lấy dòng gemini-flash mới, loại bỏ triệt để các bản cũ đã khai tử
            if (
                "gemini" in name
                and "flash" in name
                and not any(
                    old in name
                    for old in ["1.0", "1.5", "2.0", "2.5", "embedding", "vision"]
                )
            ):
                valid_models.append(name)
        if valid_models:
            # Sắp xếp để ưu tiên bản mới nhất (vd: gemini-3.x-flash hoặc gemini-flash-latest)
            valid_models.sort(reverse=True)
            return valid_models[0]
    except Exception:
        pass
    return "gemini-flash-latest"


ACTIVE_MODEL = get_working_model()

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
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        paragraphs = [
            p.get_text(strip=True)
            for p in soup.find_all("p")
            if len(p.get_text(strip=True)) > 40
        ]
        return "\n".join(paragraphs)[:3500]
    except Exception:
        return ""


def summarize_with_ai(title, content, source_name):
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
            model=ACTIVE_MODEL, contents=prompt
        )
        return response.text.strip()
    except Exception as e:
        return f"⚠️ Lỗi gọi AI ({ACTIVE_MODEL}): {str(e)[:120]}"


def fetch_news():
    old_articles = load_existing_articles()
    valid_old = [
        a for a in old_articles if not a.get("summary", "").startswith("⚠️")
    ]
    seen_titles = {a["title"] for a in valid_old}
    today_str = datetime.now().strftime("%d/%m/%Y")
    new_articles = []

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            for item in root.findall(".//item")[:5]:
                title = item.find("title").text or ""
                link = item.find("link").text or ""
                pub_date = item.find("pubDate").text or ""

                clean_title = title.rsplit(" - ", 1)[0].strip()
                if (
                    len(clean_title) < 15
                    or clean_title.lower() == "untitled"
                    or clean_title in seen_titles
                ):
                    continue
                seen_titles.add(clean_title)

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

    combined = (new_articles + valid_old)[:300]
    return combined, len(new_articles)


if __name__ == "__main__":
    articles, new_count = fetch_news()
    output = {
        "updated_at": datetime.now().strftime("%H:%M ngày %d/%m/%Y"),
        "model_used": ACTIVE_MODEL,
        "new_today": new_count,
        "articles": articles,
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
