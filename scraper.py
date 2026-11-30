import os
import json
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from groq import Groq

client = Groq(api_key=os.environ.get("GEMINI_API_KEY"))

def get_active_groq_model():
    """Tự động lấy model text tốt nhất đang mở trên tài khoản Groq"""
    try:
        models = [m.id for m in client.models.list().data]
        # Ưu tiên các model đa ngôn ngữ / suy luận mạnh đang có trên Groq
        for kw in ["gpt-oss-120b", "qwen", "gpt-oss-20b"]:
            for m in models:
                if kw in m.lower() and "whisper" not in m.lower() and "orpheus" not in m.lower() and "safety" not in m.lower():
                    return m
        # Dự phòng: lấy model đầu tiên không phải audio/safety
        for m in models:
            if not any(x in m.lower() for x in ["whisper", "orpheus", "safety", "guard"]):
                return m
    except Exception:
        pass
    return "openai/gpt-oss-120b"

ACTIVE_MODEL = get_active_groq_model()

SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": '(site:moh.gov.vn OR site:vfa.gov.vn) ("an toàn thực phẩm" OR "thông tư" OR "quy chuẩn" OR "công bố") when:7d'
    },
    {
        "category": "Bộ Công Thương",
        "query": 'site:moit.gov.vn ("an toàn thực phẩm" OR "thông tư" OR "nghị định" OR "QCVN") when:7d'
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": 'site:mae.gov.vn ("an toàn thực phẩm" OR "nông sản" OR "thông tư" OR "kiểm dịch") when:7d'
    },
    {
        "category": "Văn bản Pháp luật",
        "query": 'site:thuvienphapluat.vn ("an toàn thực phẩm" OR "công bố sản phẩm" OR "QCVN" OR "TCVN") when:7d'
    }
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
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        paragraphs = [p.get_text(strip=True) for p in soup.find_all("p") if len(p.get_text(strip=True)) > 40]
        return "\n".join(paragraphs)[:2500]
    except Exception:
        return ""

def summarize_with_groq(title, content, source_name):
    context_text = f"Nội dung trích xuất từ bài viết:\n{content}" if content else "(Không trích xuất được nội dung chi tiết, hãy phân tích dựa trên tiêu đề)"
    
    prompt = f"""Bạn là chuyên viên pháp chế cao cấp về An toàn thực phẩm (ATTP) và Tự công bố sản phẩm tại Việt Nam.
Hãy đọc thông tin sau từ nguồn [{source_name}]:
- Tiêu đề: {title}
- {context_text}

Viết bản tóm tắt thực chiến bằng tiếng Việt chuẩn xác (tối đa 85 từ) gồm 3 gạch đầu dòng ngắn gọn, đi thẳng vào số liệu/quy định:
- **Văn bản / Sự kiện:** Nêu rõ số hiệu Thông tư/Nghị định/QCVN/TCVN hoặc tên sự vụ chính.
- **Nội dung cốt lõi:** Quy định gì mới, thay đổi chỉ tiêu nào, hoặc cảnh báo vi phạm gì.
- **Tác động hồ sơ:** Ảnh hưởng thế nào tới việc làm TCCS, tự công bố, kiểm nghiệm hoặc doanh nghiệp thực phẩm.

Tuyệt đối không viết lời chào, không giải thích thêm."""

    try:
        chat_completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=ACTIVE_MODEL,
            temperature=0.2,
            max_tokens=350
        )
        return chat_completion.choices[0].message.content.strip()
    except Exception as e:
        return f"⚠️ Lỗi gọi Groq ({ACTIVE_MODEL}): {str(e)[:120]}"

def fetch_news():
    old_articles = load_existing_articles()
    valid_old = [a for a in old_articles if not a.get("summary", "").startswith("⚠️")]
    seen_titles = {a["title"] for a in valid_old}
    today_str = datetime.now().strftime("%d/%m/%Y")
    new_articles = []

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi"

        try:
            resp = requests.get(rss_url, timeout=15)
            root = ET.fromstring(resp.content)

            for item in root.findall(".//item")[:4]:
                title = item.find("title").text or ""
                link = item.find("link").text or ""
                pub_date = item.find("pubDate").text or ""

                clean_title = title.rsplit(" - ", 1)[0].strip()
                if len(clean_title) < 15 or clean_title.lower() == "untitled" or clean_title in seen_titles:
                    continue
                seen_titles.add(clean_title)

                body = extract_article_content(link)
                summary = summarize_with_groq(clean_title, body, src["category"])

                new_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": summary,
                    "link": link,
                    "pub_date": pub_date[:16],
                    "fetched_date": today_str
                })
                time.sleep(2)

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
        "articles": articles
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
