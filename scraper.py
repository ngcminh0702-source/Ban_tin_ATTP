import os
import json
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from google import genai

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

def get_best_model():
    """Tự động chọn model ổn định có hạn mức miễn phí cao nhất"""
    try:
        models = [m.name.replace("models/", "") for m in client.models.list()]
        # Ưu tiên các bản flash ổn định (không lấy preview dễ bị bóp quota)
        for preferred in ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.0-flash", "gemini-flash-latest"]:
            if preferred in models:
                return preferred
        for m in models:
            if "flash" in m and "preview" not in m and "embedding" not in m:
                return m
    except Exception:
        pass
    return "gemini-flash-latest"

ACTIVE_MODEL = get_best_model()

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
        return "\n".join(paragraphs)[:2000]
    except Exception:
        return ""

def summarize_batch(items_batch, source_name):
    """Tóm tắt gộp nhiều bài trong 1 lần gọi API để tránh lỗi 429"""
    if not items_batch:
        return {}

    articles_text = ""
    for idx, item in enumerate(items_batch):
        articles_text += f"\n--- BÀI {idx} ---\nTiêu đề: {item['title']}\nNội dung: {item['content'][:1500]}\n"

    prompt = f"""
    Bạn là chuyên viên pháp chế An toàn thực phẩm (ATTP) tại Việt Nam.
    Dưới đây là danh sách các tin/văn bản mới từ [{source_name}]:
    {articles_text}

    Hãy trả về định dạng JSON thuần túy (không bọc markdown ```json) là một object map số thứ tự bài (dạng chuỗi "0", "1"...) với phần tóm tắt thực chiến (tối đa 70 từ/bài) gồm 3 gạch đầu dòng ngắn:
    - **Văn bản / Sự kiện:** Số hiệu văn bản hoặc sự vụ chính.
    - **Nội dung cốt lõi:** Quy định mới, thay đổi chỉ tiêu hoặc cảnh báo vi phạm.
    - **Tác động hồ sơ:** Ảnh hưởng tới TCCS, tự công bố, kiểm nghiệm.
    """
    try:
        response = client.models.generate_content(model=ACTIVE_MODEL, contents=prompt)
        raw_text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
        return json.loads(raw_text)
    except Exception as e:
        return {"error": f"⚠️ Lỗi gọi AI ({ACTIVE_MODEL}): {str(e)[:120]}"}

def fetch_news():
    old_articles = load_existing_articles()
    valid_old = [a for a in old_articles if not a.get("summary", "").startswith("⚠️")]
    seen_titles = {a["title"] for a in valid_old}
    today_str = datetime.now().strftime("%d/%m/%Y")
    new_articles = []

    for src in SOURCES:
        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"[https://news.google.com/rss/search?q=](https://news.google.com/rss/search?q=){encoded_query}&hl=vi&gl=VN&ceid=VN:vi"
        batch = []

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
                batch.append({
                    "title": clean_title,
                    "content": body,
                    "link": link,
                    "pub_date": pub_date[:16]
                })

            if batch:
                summaries_map = summarize_batch(batch, src["category"])
                error_msg = summaries_map.get("error")

                for idx, item in enumerate(batch):
                    summary_text = error_msg if error_msg else summaries_map.get(str(idx), "- Bấm vào link gốc bên dưới để xem chi tiết văn bản.")
                    new_articles.append({
                        "category": src["category"],
                        "title": item["title"],
                        "summary": summary_text,
                        "link": item["link"],
                        "pub_date": item["pub_date"],
                        "fetched_date": today_str
                    })
                # Nghỉ 6 giây giữa mỗi Bộ để không bao giờ vượt giới hạn tốc độ miễn phí
                time.sleep(6)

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
