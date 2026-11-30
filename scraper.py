import os
import json
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import requests
from bs4 import BeautifulSoup

SOURCES = [
    {
        "category": "Bộ Y tế",
        "query": '(site:moh.gov.vn OR site:vfa.gov.vn) ("an toàn thực phẩm" OR "thông tư" OR "quy chuẩn" OR "công bố") when:14d'
    },
    {
        "category": "Bộ Công Thương",
        "query": 'site:moit.gov.vn ("an toàn thực phẩm" OR "thông tư" OR "nghị định" OR "QCVN") when:14d'
    },
    {
        "category": "Bộ NN & Môi trường",
        "query": 'site:mae.gov.vn ("an toàn thực phẩm" OR "nông sản" OR "thông tư" OR "kiểm dịch") when:14d'
    },
    {
        "category": "Văn bản Pháp luật",
        "query": 'site:thuvienphapluat.vn ("an toàn thực phẩm" OR "công bố sản phẩm" OR "QCVN" OR "TCVN") when:14d'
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

def get_direct_summary(url):
    """Truy cập bài gốc, lọc bỏ menu rác và lấy 3 đoạn nội dung tóm tắt mở đầu chính xác nhất"""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get(url, headers=headers, timeout=12, allow_redirects=True)
        soup = BeautifulSoup(resp.text, "html.parser")
        
        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()
            
        paragraphs = []
        for p in soup.find_all(["p", "div"]):
            text = p.get_text(" ", strip=True)
            # Chỉ lấy các đoạn văn có độ dài vừa phải (đặc trưng của đoạn Sapo / tóm tắt văn bản)
            if 60 <= len(text) <= 450 and text not in paragraphs:
                # Loại bỏ các dòng điều hướng rác thường gặp trên web chính phủ
                if not any(junk in text.lower() for junk in ["bản quyền", "đăng nhập", "tìm kiếm", "trang chủ", "cookie", "hotline"]):
                    paragraphs.append(text)
            if len(paragraphs) >= 3:
                break
                
        if paragraphs:
            return "\n".join([f"• {p}" for p in paragraphs])
    except Exception:
        pass
    return "• Văn bản/Tin tức mới cập nhật từ cổng thông tin chính thức. Bấm 'Đọc văn bản gốc' bên dưới để xem chi tiết toàn văn."

def fetch_news():
    old_articles = load_existing_articles()
    # Dọn sạch toàn bộ bài dính lỗi AI cũ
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

            for item in root.findall(".//item")[:5]:
                title = item.find("title").text or ""
                link = item.find("link").text or ""
                pub_date = item.find("pubDate").text or ""

                clean_title = title.rsplit(" - ", 1)[0].strip()
                if len(clean_title) < 15 or clean_title.lower() == "untitled" or clean_title in seen_titles:
                    continue
                seen_titles.add(clean_title)

                summary = get_direct_summary(link)

                new_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": summary,
                    "link": link,
                    "pub_date": pub_date[:16],
                    "fetched_date": today_str
                })
        except Exception as e:
            print(f"Lỗi nguồn {src['category']}: {e}")

    combined = (new_articles + valid_old)[:300]
    return combined, len(new_articles)

if __name__ == "__main__":
    articles, new_count = fetch_news()
    output = {
        "updated_at": datetime.now().strftime("%H:%M ngày %d/%m/%Y"),
        "new_today": new_count,
        "articles": articles
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
