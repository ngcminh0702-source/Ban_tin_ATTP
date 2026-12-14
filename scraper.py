import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
import sys
import time
from typing import List, Literal, Optional
import urllib.parse
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
import requests

# Optional helpers (available on GitHub Actions or when installed locally)
try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None

try:
    import trafilatura
except ImportError:
    trafilatura = None

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "data.json")
LEGAL_NOTES_PATH = os.path.join(SCRIPT_DIR, "legal_notes.json")
VN_TZ = timezone(timedelta(hours=7))

# Đặt model phản hồi nhanh & ổn định lên đầu; mỗi lần gọi đều kèm HTTP timeout 25s để không bao giờ treo
MODEL_PRIORITY = [
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]
GEMINI_TIMEOUT_MS = 15000
# Ghi nhớ model bị lỗi 404/503/504 để không mất công chờ lặp lại ở từng bài
SKIP_MODELS = set()
AUTH_FAILED = False

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}

# Các luồng Google News RSS cân bằng theo 4 nhóm Bộ/ngành
SOURCES = [
    {
        "category": "Bộ Y tế",
        "max_items": 4,
        "query": (
            '("Cục An toàn thực phẩm" OR "Bộ Y tế" OR "ngộ độc thực phẩm" OR "hậu kiểm" OR "thu hồi") '
            '("an toàn thực phẩm" OR "thực phẩm" OR "thực phẩm bảo vệ sức khỏe" OR "phụ gia thực phẩm") '
            '-"tập huấn" -"công an xã"'
        ),
    },
    {
        "category": "Bộ Y tế",
        "max_items": 3,
        "query": (
            '("thực phẩm bảo vệ sức khỏe" OR "thực phẩm chức năng" OR "phụ gia thực phẩm" OR "nước uống đóng chai" OR "vi chất dinh dưỡng") '
            '("thu hồi" OR "cảnh báo" OR "xử phạt" OR "giả" OR "quy định" OR "QCVN")'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "max_items": 4,
        "query": (
            '("Bộ Công Thương" OR "Quản lý thị trường" OR "sữa chế biến" OR "sữa dạng lỏng" OR "đồ uống" OR "rượu bia" OR "bánh kẹo" OR "dầu thực vật") '
            '("an toàn thực phẩm" OR "ghi nhãn" OR "hàng giả" OR "không rõ nguồn gốc" OR "QCVN" OR "thu hồi" OR "xử phạt")'
        ),
    },
    {
        "category": "Bộ Công Thương",
        "max_items": 3,
        "query": (
            '("xuất xứ" OR "nhãn hàng hóa" OR "bao bì" OR "thương mại điện tử") '
            '("thực phẩm" OR "đồ uống" OR "sữa" OR "bánh kẹo" OR "rượu" OR "gia vị") '
            '("kiểm tra" OR "xử phạt" OR "thu hồi" OR "quy định")'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "max_items": 4,
        "query": (
            '("Bộ Nông nghiệp" OR "nông sản" OR "thủy sản" OR "hải sản" OR "trái cây" OR "thịt" OR "trứng" OR "mật ong") '
            '("an toàn thực phẩm" OR "dư lượng" OR "kháng sinh" OR "thuốc bảo vệ thực vật" OR "kiểm dịch" OR "xuất khẩu" OR "nhập khẩu")'
        ),
    },
    {
        "category": "Bộ NN & Môi trường",
        "max_items": 3,
        "query": (
            '("cảnh báo" OR "trả về" OR "vi phạm" OR "truy xuất nguồn gốc" OR "mã số vùng trồng") '
            '("sầu riêng" OR "rau quả" OR "tôm" OR "cá tra" OR "gạo" OR "hồ tiêu" OR "cà phê" OR "nông sản")'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "max_items": 4,
        "query": (
            '("tự công bố" OR "công bố sản phẩm" OR "tiêu chuẩn cơ sở" OR "QCVN" OR "TCVN" OR "VBHN" OR "Nghị định" OR "Thông tư") '
            '("an toàn thực phẩm" OR "thực phẩm" OR "sữa" OR "dầu thực vật" OR "phụ gia" OR "bao bì thực phẩm") '
            '("ban hành" OR "dự thảo" OR "hiệu lực" OR "sửa đổi")'
        ),
    },
    {
        "category": "Văn bản Pháp luật",
        "max_items": 3,
        "query": (
            '(site:thuvienphapluat.vn OR site:luatvietnam.vn OR site:chinhphu.vn OR site:congbao.chinhphu.vn OR site:vanban.chinhphu.vn) '
            '("an toàn thực phẩm" OR "thực phẩm" OR "QCVN" OR "TCVN" OR "sữa dạng lỏng" OR "dầu thực vật" OR "ghi nhãn")'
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
    "trái cây",
    "sầu riêng",
    "tôm",
    "cá tra",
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
    "bộ câu hỏi xác nhận kiến thức",
]

# Các cụm từ nhận diện tin cấp xã/phường ít giá trị pháp chế
LOCAL_TRIVIAL_PATTERN = re.compile(
    r"(?:^\s*(?:(?:công an|ubnd|trạm y tế|ban chỉ đạo)\s+)?|\b(?:công an|ubnd)\s+)(?:xã|phường|thị trấn)\s+(?:[^\-,:\s]+\s+){1,4}(?:tập huấn|tuyên truyền|kiểm tra|phối hợp|triển khai|giám sát|tăng cường|thực hiện nhiều giải pháp)",
    flags=re.IGNORECASE,
)

MAJOR_IMPACT_KEYWORDS = [
    "thu hồi",
    "xử phạt",
    "triệu đồng",
    "tỷ đồng",
    "ngộ độc",
    "qcvn",
    "tcvn",
    "nghị định",
    "thông tư",
    "vbhn",
    "văn bản hợp nhất",
    "khởi tố",
    "bắt giữ",
]

VI_STOPWORDS = {
    "và", "của", "các", "những", "cho", "về", "tại", "trong", "với", "được",
    "không", "một", "nhiều", "đến", "từ", "khi", "đã", "đang", "sẽ", "là",
    "theo", "đối", "năm", "ngày", "tháng", "việt", "nam", "vừa", "mới",
    "tăng", "cường", "đảm", "bảo", "an", "toàn", "thực", "phẩm", "attp",
    "cơ", "sở", "kinh", "doanh", "sản", "xuất", "kiểm", "tra", "phục", "vụ",
}

CONTENT_SELECTORS = [
    "article",
    "main",
    ".detail-content",
    ".article-content",
    ".content-detail",
    ".fck_detail",
    ".singular-content",
    ".post-content",
    ".entry-content",
    ".noidung",
    ".content-news",
    "#main-detail",
    "#content",
]

JUNK_PHRASES = [
    "bản quyền",
    "đăng nhập",
    "đăng ký",
    "tìm kiếm",
    "trang chủ",
    "cookie",
    "hotline",
    "xem thêm",
    "tin liên quan",
    "bài viết cùng chuyên mục",
    "đọc thêm",
    "theo dõi chúng tôi",
    "tải ứng dụng",
    "quảng cáo",
    "giấy phép xuất bản",
    "tổng biên tập",
]

# Các cụm văn mẫu hoặc câu lộ "AI chỉ đọc tiêu đề" cần chặn ở Góc nhìn thực chiến
BOILERPLATE_PATTERNS = [
    r"rà soát (ngay |lại |lập tức )?(tính pháp lý của )?(toàn bộ )?hồ sơ tự công bố.{0,30}tccs",
    r"do nội dung chỉ dừng ở mức tiêu đề",
    r"thông tư 15/2012/tt-byt",
    r"nghị định 38/2012/nđ-cp",
    r"nghị định 43/2017/nđ-cp",
    r"nghị định 111/2021/nđ-cp",
    r"thông tư 29/2023/tt-byt",
]

AI_META_PREFIX_RE = re.compile(
    r"^(?:do\s+(?:nội dung|thông tin|dữ liệu)[^,.]{0,80}(?:tiêu đề|tóm tắt|ngắn|chưa đầy đủ)[^,.]*[,.]\s*|"
    r"dựa\s+trên\s+tiêu\s+đề[^,.]*[,.]\s*|"
    r"mặc\s+dù\s+(?:bài viết|nội dung)\s+chỉ[^,.]*[,.]\s*)",
    flags=re.IGNORECASE,
)


def load_legal_reference_block() -> str:
    """Đọc ghi chú hiệu lực văn bản pháp luật từ legal_notes.json (cả custom_rules lẫn auto_discovered_rules)."""
    default_rules = [
        "Ghi nhãn hàng hóa, truy xuất nguồn gốc & chất lượng thực phẩm: Nghị định 37/2026/NĐ-CP (thay thế NĐ 43/2017 & NĐ 111/2021).",
        "Ghi nhãn dinh dưỡng thực phẩm bao gói sẵn: Thông tư 30/2026/TT-BYT (thay thế TT 29/2023/TT-BYT).",
        "Bếp ăn tập thể & dịch vụ ăn uống: Kiểm thực 3 bước và lưu mẫu 24 giờ theo Quyết định 1246/QĐ-BYT; điều kiện vệ sinh theo Nghị định 155/2018/NĐ-CP (KHÔNG dẫn Thông tư 15/2012/TT-BYT).",
        "Tự công bố, đăng ký bản công bố & kiểm tra nhập khẩu: Nghị định 15/2018/NĐ-CP (sửa đổi bởi Nghị định 155/2018/NĐ-CP; KHÔNG dẫn Nghị định 38/2012/NĐ-CP).",
        "Xử phạt vi phạm hành chính ATTP: Nghị định 115/2018/NĐ-CP sửa đổi, bổ sung bởi Nghị định 124/2021/NĐ-CP.",
        "Phụ gia thực phẩm: Thông tư 24/2019/TT-BYT sửa đổi, bổ sung bởi Thông tư 17/2023/TT-BYT.",
    ]
    custom_rules = default_rules
    auto_rules = []
    if os.path.exists(LEGAL_NOTES_PATH):
        try:
            with open(LEGAL_NOTES_PATH, "r", encoding="utf-8") as f:
                payload = json.load(f)
                custom = [
                    str(r).strip()
                    for r in payload.get("custom_rules", [])
                    if str(r).strip()
                ]
                auto = [
                    str(r).strip()
                    for r in payload.get("auto_discovered_rules", [])
                    if str(r).strip()
                ]
                if custom:
                    custom_rules = custom
                auto_rules = auto[:15]
        except Exception as e:
            print(f"  [LegalNotes] Không đọc được legal_notes.json: {e}")
    combined = custom_rules + auto_rules
    return "\n".join(f"  - {r}" for r in combined)


def update_legal_notes_auto(portal_articles, upcoming_docs, max_auto=25):
    """Tự động bổ sung VBQPPL/QCVN mới quét được vào auto_discovered_rules trong legal_notes.json."""
    payload = {
        "_huong_dan": "custom_rules: Luật nền cốt lõi & ghi chú tay từ Thư viện Pháp luật (bot KHÔNG ghi đè). auto_discovered_rules: Bot tự động bổ sung mỗi khi quét được VBQPPL/QCVN/Thông tư/Nghị định mới.",
        "custom_rules": [],
        "auto_discovered_rules": [],
    }
    if os.path.exists(LEGAL_NOTES_PATH):
        try:
            with open(LEGAL_NOTES_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    payload.update(loaded)
        except Exception as e:
            print(f"  [LegalNotes] Lỗi đọc khi cập nhật: {e}")

    existing_auto = [str(x).strip() for x in payload.get("auto_discovered_rules", []) if str(x).strip()]
    existing_custom = [str(x).strip() for x in payload.get("custom_rules", []) if str(x).strip()]
    existing_norm = [x.lower() for x in (existing_custom + existing_auto)]

    new_entries = []

    def add_candidate(title, detail=""):
        t = re.sub(r"\s+", " ", (title or "").strip())
        if len(t) < 15:
            return
        # Chỉ tự động lưu các văn bản có dấu hiệu VBQPPL/QCVN/TCVN/VBHN rõ ràng
        if not re.search(r"(nghị định|thông tư|quyết định|qcvn|tcvn|vbhn|văn bản hợp nhất|luật)", t, flags=re.IGNORECASE):
            return
        t_low = t.lower()
        if any(t_low[:45] in ex for ex in existing_norm):
            return
        entry = f"{t}: {detail.strip()}" if detail and detail.strip() else t
        if len(entry) > 260:
            entry = entry[:257].rstrip() + "..."
        existing_norm.append(entry.lower())
        new_entries.append(entry)

    for doc in (upcoming_docs or []):
        eff = (doc.get("effect_date") or "").strip()
        note = (doc.get("note") or "").strip()
        detail = f"Hiệu lực từ {eff}. {note}".strip() if eff and eff != "UNKNOWN" else note
        add_candidate(doc.get("title", ""), detail)

    for art in (portal_articles or []):
        lead = (art.get("summary") or "").split("\n\n")[0].strip()
        add_candidate(art.get("title", ""), lead)

    if not new_entries:
        return 0

    payload["auto_discovered_rules"] = (new_entries + existing_auto)[:max_auto]
    try:
        with open(LEGAL_NOTES_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"[LegalNotes] Đã tự động bổ sung {len(new_entries)} văn bản mới vào legal_notes.json.")
        return len(new_entries)
    except Exception as e:
        print(f"  [LegalNotes] Lỗi ghi legal_notes.json: {e}")
        return 0


def clean_practical_angle(text: str) -> str:
    """Loại bỏ câu rào đón lộ dấu vết AI tóm tắt tiêu đề và chuẩn hóa chữ hoa đầu câu."""
    cleaned = AI_META_PREFIX_RE.sub("", (text or "").strip()).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def format_vn_date(pub_date_str: str, fallback_str: str = "") -> str:
    """Đồng bộ mọi định dạng ngày ('Mon, 14 Dec 2026...', 'Cổng TTĐT • 14/12/2026') về DD/MM/YYYY."""
    raw = (pub_date_str or "").strip()
    if not raw:
        return fallback_str
    m_vn = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", raw)
    if m_vn:
        d, mo, y = int(m_vn.group(1)), int(m_vn.group(2)), m_vn.group(3)
        return f"{d:02d}/{mo:02d}/{y}"
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is not None:
            dt = dt.astimezone(VN_TZ)
        return dt.strftime("%d/%m/%Y")
    except Exception:
        pass
    # Fallback cho chuỗi bị cắt kiểu 'Sun, 13 Dec 2026'
    for fmt in ("%a, %d %b %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[:16].strip(), fmt).strftime("%d/%m/%Y")
        except Exception:
            continue
    return fallback_str or raw


# --- Pydantic schemas cho Structured Outputs ---
class ArticleSummary(BaseModel):
    keep: bool = Field(
        description="True nếu bài thực sự liên quan ATTP/thực phẩm/đồ uống/nông-thủy sản/bao bì/ghi nhãn/VBQPPL; False nếu ngoài phạm vi hoặc tin hành chính xã/phường không có giá trị nghiệp vụ."
    )
    doc_type: Literal[
        "vbqppl",
        "xu_phat_thu_hoi",
        "thanh_tra_cao_diem",
        "canh_bao_an_toan",
        "tin_chuyen_nganh",
    ] = Field(description="Phân loại chính xác dạng bài viết.")
    priority: Literal["cao", "trung_binh", "thap"] = Field(
        description="cao: VBQPPL/QCVN/sửa luật/thu hồi diện rộng/cảnh báo xuất nhập khẩu; trung_binh: xử phạt cụ thể/thanh tra cao điểm/xu hướng ngành; thap: tin sự kiện/địa phương nhỏ."
    )
    tags: List[str] = Field(
        description="1 đến 3 tag ngắn gọn (2-3 từ/tag), ví dụ: Sữa, Đồ uống, Bao bì, Ghi nhãn, TPBVSK, Phụ gia, Nhập khẩu, Nông sản, Thủy sản, QCVN, Ngộ độc."
    )
    lead: str = Field(
        description="1 câu dẫn mở đầu sắc gọn nêu đúng dữ kiện nổi bật nhất (số hiệu, cơ quan, con số, địa bàn hoặc thời điểm). Để rỗng nếu keep=false."
    )
    core_points: str = Field(
        description="Tóm tắt cô đọng các dữ kiện cốt lõi (quy định mới, chỉ tiêu kỹ thuật, mức phạt, sản phẩm/lô hàng bị ảnh hưởng, nguyên nhân hoặc mốc thời gian). Để rỗng nếu keep=false."
    )
    practical_angle: str = Field(
        description="Góc nhìn thực chiến của chuyên gia Pháp chế & ISO/HACCP: chỉ rõ ĐỐI TƯỢNG chịu tác động, LỖI/RỦI RO dễ bị phạt nhất và HỒ SƠ/ĐIỂM KIỂM SOÁT cụ thể cần kiểm tra ngay (dẫn đúng VBQPPL còn hiệu lực nếu phù hợp). TUYỆT ĐỐI KHÔNG mở đầu kiểu 'Do nội dung chỉ dừng ở mức tiêu đề...' và KHÔNG viết văn mẫu chung chung. Để rỗng nếu keep=false."
    )


class DocEffectiveness(BaseModel):
    is_food: bool
    effect_date: str = Field(description='DD/MM/YYYY hoặc "UNKNOWN"')
    note: str = Field(description="1 câu ngắn dưới 35 từ nêu thay đổi quan trọng nhất.")


def get_genai_client():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Thiếu biến môi trường GEMINI_API_KEY. Hãy đặt GEMINI_API_KEY trước khi chạy."
        )
    return genai.Client(api_key=api_key)


def is_food_related(title):
    t = (title or "").strip().lower()
    if len(t) < 16:
        return False
    # Chặn tiêu đề bị cắt cụt đầu câu kiểu "toàn thực phẩm phục vụ Tết..."
    if title.strip()[0].islower() and not t.startswith(("qcvn", "tcvn", "vbhn")):
        return False
    if any(bad in t for bad in BLACKLIST_KEYWORDS):
        return False
    if LOCAL_TRIVIAL_PATTERN.search(t) and not any(
        kw in t for kw in MAJOR_IMPACT_KEYWORDS
    ):
        return False
    return any(kw in t for kw in FOOD_KEYWORDS)


def normalize_url(url):
    if not url:
        return ""
    try:
        parsed = urllib.parse.urlparse(url.strip())
        # Với Google News URL, giữ path gốc để so sánh
        if "news.google.com" in parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        # Lọc các tham số tracking phổ biến
        clean_query = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parsed.query)
            if not k.lower().startswith(("utm_", "fbclid", "gclid", "oc"))
        ]
        netloc = parsed.netloc.lower().removeprefix("www.")
        path = parsed.path.rstrip("/")
        query_str = urllib.parse.urlencode(clean_query)
        return urllib.parse.urlunparse((parsed.scheme, netloc, path, "", query_str, ""))
    except Exception:
        return url.strip().rstrip("/")


def title_tokens(title):
    cleaned = re.sub(r"[^\w\s]", " ", (title or "").lower())
    tokens = {
        tok
        for tok in cleaned.split()
        if len(tok) >= 2 and tok not in VI_STOPWORDS
    }
    return tokens


def is_duplicate_title(candidate_title, existing_titles, threshold=0.62):
    cand_norm = re.sub(r"\s+", " ", candidate_title.strip().lower())
    cand_tokens = title_tokens(candidate_title)
    cand_nums = set(re.findall(r"\d+", cand_norm))

    for old in existing_titles:
        old_norm = re.sub(r"\s+", " ", old.strip().lower())
        if cand_norm == old_norm:
            return True
        if len(cand_norm) > 28 and len(old_norm) > 28:
            if cand_norm in old_norm or old_norm in cand_norm:
                return True

        old_tokens = title_tokens(old)
        if not cand_tokens or not old_tokens:
            continue
        inter = len(cand_tokens & old_tokens)
        union = len(cand_tokens | old_tokens)
        jaccard = inter / union if union else 0.0

        # Nếu trùng số tiền/số hiệu/số người cụ thể + có ít nhất 3 từ khóa trùng → coi là cùng sự kiện
        old_nums = set(re.findall(r"\d+", old_norm))
        significant_nums = {n for n in (cand_nums & old_nums) if len(n) >= 2 and n not in {"2025", "2026", "2027"}}
        if significant_nums and inter >= 4 and jaccard >= 0.42:
            return True
        if jaccard >= threshold:
            return True
    return False


def resolve_google_news_url(url):
    """Giải mã URL redirect của Google News RSS về link bài báo gốc thật."""
    if "news.google.com/rss/articles/" not in (url or ""):
        return url

    if gnewsdecoder is not None:
        try:
            decoded = gnewsdecoder(url, interval=0.3)
            if isinstance(decoded, dict) and (decoded.get("success") or decoded.get("status")):
                real_url = (decoded.get("decoded_url") or "").strip()
                if real_url.startswith("http") and "news.google.com" not in real_url:
                    return real_url
        except Exception as e:
            print(f"  [Decode] googlenewsdecoder lỗi: {e}")

    # Fallback nhẹ qua HTTP redirect (một số URL cũ vẫn chuyển hướng được)
    try:
        resp = requests.head(url, headers=REQUEST_HEADERS, timeout=8, allow_redirects=True)
        if resp.url and "news.google.com" not in resp.url:
            return resp.url
    except Exception:
        pass

    return url


def extract_clean_paragraphs(url):
    """Giải mã URL (nếu là Google News) rồi bóc tách nội dung bài báo sạch.
    Trả về (paragraphs, resolved_url, is_full_text).
    """
    resolved_url = resolve_google_news_url(url)
    if "news.google.com" in (resolved_url or ""):
        # Không cào trang wrapper JS của Google News vì chỉ toàn rác
        return [], resolved_url, False

    try:
        resp = requests.get(
            resolved_url, headers=REQUEST_HEADERS, timeout=8, allow_redirects=True
        )
        if resp.status_code >= 400:
            return [], resolved_url, False

        final_url = resp.url or resolved_url
        if "news.google.com" in final_url:
            return [], final_url, False

        html = resp.text

        # Lớp 1: ưu tiên trafilatura nếu đã cài (rất sạch trên báo VN)
        if trafilatura is not None:
            extracted = trafilatura.extract(
                html,
                include_comments=False,
                include_tables=True,
                no_fallback=False,
                favor_precision=True,
            )
            if extracted and len(extracted.strip()) >= 250:
                paras = [
                    line.strip()
                    for line in extracted.splitlines()
                    if len(line.strip()) >= 35
                    and not any(j in line.lower() for j in JUNK_PHRASES)
                ]
                if paras:
                    return paras[:14], final_url, True

        # Lớp 2: BeautifulSoup thông minh — chỉ lấy <p> / <li> trong vùng bài viết
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(
            ["script", "style", "nav", "header", "footer", "aside", "form", "iframe", "noscript"]
        ):
            tag.decompose()

        container = None
        for selector in CONTENT_SELECTORS:
            node = soup.select_one(selector)
            if node and len(node.get_text(" ", strip=True)) >= 200:
                container = node
                break
        if container is None:
            container = soup.body or soup

        paragraphs = []
        seen = set()
        for el in container.find_all(["p", "li"]):
            text = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
            if not (45 <= len(text) <= 900):
                continue
            low = text.lower()
            if any(j in low for j in JUNK_PHRASES):
                continue
            # Loại rác dạng đánh số menu "các (18) cơ (19) quan (20)"
            if len(re.findall(r"\(\d+\)", text)) >= 4:
                continue
            if text not in seen:
                seen.add(text)
                paragraphs.append(text)
            if len(paragraphs) >= 14:
                break

        has_full = sum(len(p) for p in paragraphs) >= 220
        return paragraphs, final_url, has_full
    except Exception as e:
        print(f"  [Extract] Lỗi cào {resolved_url[:70]}: {e}")
        return [], resolved_url, False


def load_existing_data():
    if os.path.exists(DATA_PATH):
        try:
            with open(DATA_PATH, "r", encoding="utf-8") as f:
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


def format_summary_text(data: ArticleSummary) -> str:
    angle = clean_practical_angle(data.practical_angle)
    return (
        f"{data.lead.strip()}\n\n"
        f"**Điểm cốt lõi:** {data.core_points.strip()}\n\n"
        f"**Góc nhìn thực chiến:** {angle}"
    )


def has_generic_boilerplate(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(pat, low) for pat in BOILERPLATE_PATTERNS)


def summarize_with_gemini(client, title, paragraphs, source_name, has_full_text=True):
    raw_content = "\n".join(paragraphs)[:5500]
    legal_ref_block = load_legal_reference_block()
    content_note = (
        raw_content
        if raw_content
        else "(Bài gốc chỉ trích xuất được tiêu đề/mô tả ngắn — chỉ tóm tắt sự kiện chắc chắn có trong tiêu đề, không tự bịa số tiền/số hiệu riêng lẻ)"
    )

    prompt = f"""Bạn là Chuyên gia Tư vấn Pháp chế ATTP & Đánh giá viên Hệ thống ISO 22000 / HACCP tại Việt Nam. Văn phong của bạn sắc sảo, gãy gọn, đi thẳng vào hồ sơ chứng cứ pháp lý và điểm kiểm soát tới hạn (CCP) ngoài thực tế doanh nghiệp/cơ sở ăn uống — đọc lên thấy ngay chất "người làm nghề thật", không viết giọng báo chí sáo rỗng.

Nhiệm vụ: Biên tập bản tin sau thành điểm báo chuyên sâu cho chủ doanh nghiệp thực phẩm, chủ cơ sở F&B và nhân sự QA/QC.

Nguồn/Nhóm: {source_name}
Tiêu đề: {title}
Trạng thái dữ liệu gốc: {"ĐÃ CÓ NỘI DUNG BÀI BÁO ĐẦY ĐỦ" if has_full_text else "CHỈ CÓ TIÊU ĐỀ / MÔ TẢ RSS NGẮN"}
Nội dung:
{content_note}

BẢNG NEO HIỆU LỰC PHÁP LÝ BẮT BUỘC TUÂN THỦ (cập nhật từ Thư viện Pháp luật):
{legal_ref_block}
- CẤM TUYỆT ĐỐI viện dẫn văn bản đã hết hiệu lực hoặc bị thay thế (như Thông tư 15/2012/TT-BYT, Nghị định 38/2012/NĐ-CP, Nghị định 43/2017/NĐ-CP, Nghị định 111/2021/NĐ-CP, Thông tư 29/2023/TT-BYT). Nếu không chắc chắn 100% số hiệu văn bản chuyên ngành hẹp, hãy nêu đúng tên hồ sơ/nghiệp vụ pháp lý thay vì đoán bừa số hiệu cũ.

QUY TẮC LỌC (trường `keep`):
- `keep = true`: Liên quan trực tiếp đến thực phẩm, đồ uống, sữa, TPBVSK, nông/thủy sản làm thực phẩm, phụ gia/hương liệu, bao bì tiếp xúc thực phẩm, ghi nhãn, kiểm nghiệm, tự công bố/TCCS, QCVN/TCVN, VBHN, ISO 22000/HACCP, cảnh báo/thu hồi/xử phạt vi phạm ATTP hoặc kiểm tra xuất nhập khẩu thực phẩm.
- `keep = false`: Tin ngoài phạm vi (thuế, tài nguyên nước, thiên tai, giao thông, bất động sản, khám chữa bệnh, dược phẩm thuần túy, mỹ phẩm thuần túy), HOẶC tin tuyên truyền/tập huấn hành chính cấp xã/phường không có vụ việc xử phạt/thu hồi hay quy định mới đáng lưu ý.

QUY TẮC VIẾT (khi `keep = true`):
1. `lead` (1 câu, 20-35 từ): Đi thẳng vào chủ thể, sự kiện, con số/số hiệu văn bản hoặc nhóm sản phẩm trọng tâm. Cấm mở đầu sáo rỗng kiểu "Đứng trước yêu cầu siết chặt..." hay "Trước tình hình diễn biến phức tạp...".
2. `core_points` (35-65 từ): Tóm tắt sắc nét dữ kiện cốt lõi (điểm thay đổi của quy định, hành vi vi phạm dẫn tới mức phạt/thu hồi, mối nguy vi sinh/hóa học hoặc nhóm cơ sở bị thanh tra).
3. `practical_angle` (45-75 từ) — PHẦN ĂN TIỀN NHẤT ĐỂ THỂ HIỆN TRÌNH ĐỘ CHUYÊN GIA:
   - Viết cụ thể theo từng `doc_type`, luôn trả lời rõ **(a) Lỗi thực tế dễ dính phạt nhất** và **(b) Bộ hồ sơ / chốt kiểm soát ISO-HACCP cần mở ra đối chiếu ngay**:
     • `vbqppl`: chỉ rõ điểm thay đổi so với thông lệ cũ, mốc hiệu lực và hồ sơ/ma trận nhãn/chỉ tiêu kiểm nghiệm nào doanh nghiệp phải cập nhật trước hạn.
     • `xu_phat_thu_hoi`: mổ xẻ đúng "tử huyệt" khiến cơ sở trong bài bị phạt/đình chỉ và cách khóa rủi ro tương tự (VD: hóa đơn/COA nguyên liệu đầu vào, lưu mẫu 24h & sổ kiểm thực 3 bước theo QĐ 1246/QĐ-BYT, kiểm soát nhiễm chéo/nhiệt độ bảo quản CCP, khớp thành phần nhãn với bản tự công bố...).
     • `thanh_tra_cao_diem`: chỉ đúng 3-4 giấy tờ/bằng chứng đoàn hậu kiểm sẽ kiểm tra đầu tiên đối với ngành hàng trong bài.
     • `canh_bao_an_toan`: nêu rõ mối nguy (vi sinh, độc tố, dư lượng BVTV/kháng sinh, kim loại nặng, phụ gia vượt ngưỡng) và cách kiểm soát đầu vào/COA/tần suất kiểm nghiệm lô.
     • `tin_chuyen_nganh`: nêu hàm ý thực chiến cho truy xuất nguồn gốc, mã số vùng trồng/cơ sở đóng gói hoặc tiêu chuẩn xuất khẩu.
   - CẤM TUYỆT ĐỐI các câu tự bóc mẽ kiểu "Do nội dung chỉ dừng ở mức tiêu đề...", "Bài viết chưa cung cấp chi tiết...", "Dựa trên tiêu đề...". Kể cả khi chỉ có tiêu đề, hãy phân tích thẳng bài học tuân thủ pháp lý & kiểm soát hệ thống gắn với đúng nghiệp vụ đó.
   - CẤM câu văn mẫu lặp lại vô hồn kiểu "doanh nghiệp cần khẩn trương rà soát toàn bộ hồ sơ tự công bố, TCCS, kiểm nghiệm định kỳ" cho mọi bài viết (trừ khi bài thực sự nói về công bố/kiểm nghiệm).
4. `tags`: Chọn 1-3 tag ngắn gọn đúng ngành hàng/nghiệp vụ trong bài."""

    global AUTH_FAILED
    if AUTH_FAILED:
        return "FALLBACK", "auth_failed"

    models_to_try = [m for m in MODEL_PRIORITY if m not in SKIP_MODELS] or list(MODEL_PRIORITY)
    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=2048,
                    temperature=0.35,
                    response_mime_type="application/json",
                    response_schema=ArticleSummary,
                    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
                ),
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                print(f"  [Gemini] {model_name} trả về rỗng.")
                continue

            parsed = ArticleSummary.model_validate_json(raw_text)
            if not parsed.keep:
                return None, model_name

            if (
                len(parsed.lead.strip()) < 15
                or len(parsed.core_points.strip()) < 20
                or len(parsed.practical_angle.strip()) < 25
            ):
                print(f"  [Gemini] {model_name} trả thiếu nội dung ở bài: {title[:50]}")
                continue

            if has_generic_boilerplate(parsed.practical_angle):
                print(f"  [Gemini] Cảnh báo văn mẫu ở: {title[:50]}")

            result = {
                "summary": format_summary_text(parsed),
                "doc_type": parsed.doc_type,
                "priority": parsed.priority,
                "tags": [t.strip() for t in parsed.tags if t.strip()][:3],
                "has_full_text": has_full_text,
            }
            return result, model_name
        except Exception as e:
            err_str = str(e)
            print(f"  [Gemini] Lỗi {model_name}: {err_str[:160]}")
            if any(code in err_str for code in ("401", "403", "API_KEY_INVALID", "PERMISSION_DENIED")):
                print("  [Gemini] Lỗi xác thực API Key — dừng gọi AI để khỏi chờ vô ích.")
                AUTH_FAILED = True
                return "FALLBACK", "auth_failed"
            if any(code in err_str for code in ("404", "503", "504", "DEADLINE_EXCEEDED", "UNAVAILABLE")):
                SKIP_MODELS.add(model_name)
                print(f"  [Gemini] Tạm bỏ qua {model_name} trong phiên này.")
            continue

    return "FALLBACK", "failed"


def extract_json_array(raw_text: str):
    cleaned = re.sub(r"```json\s*|\s*```", "", raw_text or "", flags=re.IGNORECASE).strip()
    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            return data
    except Exception:
        pass

    match = re.search(r"\[[\s\S]*\]", cleaned)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def analyze_doc_effectiveness(client, title, raw_text):
    """Bóc tách ngày có hiệu lực của văn bản pháp luật bằng Structured Outputs."""
    prompt = f"""Trích xuất thông tin hiệu lực của văn bản pháp luật sau:
Tiêu đề: {title}
Nội dung trích xuất: {(raw_text or '')[:3500]}

Quy tắc:
- `is_food`: true chỉ khi liên quan thực phẩm, đồ uống, sữa, dầu thực vật, bánh kẹo, nông/thủy sản, bao bì, ghi nhãn, kiểm nghiệm, QCVN, TCVN, ATTP.
- `effect_date`: "DD/MM/YYYY" (ngày bắt đầu có hiệu lực thi hành; nếu không tìm thấy hoặc là VBHN không có ngày hiệu lực riêng thì ghi "UNKNOWN").
- `note`: 1 câu ngắn gọn dưới 35 từ nêu điểm thay đổi thực tế nhất doanh nghiệp thực phẩm cần chuẩn bị."""

    if AUTH_FAILED:
        return {"is_food": False, "effect_date": "UNKNOWN", "note": ""}
    models_to_try = [m for m in MODEL_PRIORITY if m not in SKIP_MODELS] or list(MODEL_PRIORITY)
    for model_name in models_to_try:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=1024,
                    temperature=0.1,
                    response_mime_type="application/json",
                    response_schema=DocEffectiveness,
                    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
                ),
            )
            parsed = DocEffectiveness.model_validate_json((res.text or "").strip())
            return parsed.model_dump()
        except Exception as e:
            print(f"  [Effect] Lỗi {model_name}: {str(e)[:120]}")
            time.sleep(1.0)
            continue
    return {"is_food": False, "effect_date": "UNKNOWN", "note": ""}


def search_legal_docs_with_grounding(client, today, today_str):
    """Lớp bổ sung: Dùng Gemini + Google Search Grounding bắt VBQPPL, VBHN, Thông tư, QCVN mới."""
    start_str = (today - timedelta(days=7)).strftime("%d/%m/%Y")
    end_str = (today + timedelta(days=30)).strftime("%d/%m/%Y")
    search_prompt = f"""Hôm nay là ngày {today_str}. Hãy tìm kiếm trên Google các văn bản quy phạm pháp luật, văn bản hợp nhất (VBHN), Thông tư, Nghị định, QCVN, TCVN mới ban hành, mới đăng tải trên Cổng TTĐT Chính phủ / Công báo / Thư viện Pháp luật hoặc sắp có hiệu lực tại Việt Nam từ {start_str} đến {end_str} thuộc lĩnh vực:
- An toàn thực phẩm (ATTP), chế độ báo cáo ATTP, tự công bố sản phẩm, kiểm nghiệm, ghi nhãn thực phẩm, bao bì tiếp xúc thực phẩm.
- Quy chuẩn kỹ thuật quốc gia (QCVN), TCVN, văn bản hợp nhất đối với sữa, dầu thực vật, bánh kẹo, đồ uống, phụ gia, nông sản, thủy sản, thực phẩm bảo vệ sức khỏe.

CHỈ trả về mảng JSON thuần (không bọc markdown ```json, không giải thích ngoài JSON):
[
  {{
    "title": "Số hiệu và tên đầy đủ của văn bản",
    "source": "Tên cơ quan ban hành hoặc nguồn",
    "link": "URL gốc tìm được từ kết quả tìm kiếm",
    "effect_date": "DD/MM/YYYY hoặc UNKNOWN",
    "tags": ["Tag1", "Tag2"],
    "lead": "1 câu dẫn sắc gọn nêu số hiệu, cơ quan ban hành và mốc áp dụng",
    "core_points": "Nội dung thay đổi cốt lõi / chỉ tiêu kỹ thuật chính",
    "practical_angle": "Tác động thực tế cụ thể tới nhóm sản phẩm, hồ sơ hoặc nhãn hàng hóa bị ảnh hưởng (không viết văn mẫu chung chung)",
    "short_note": "Tóm tắt 1 câu dưới 30 từ cần chuẩn bị trước ngày hiệu lực"
  }}
]
Nếu không tìm thấy văn bản mới phù hợp, trả về []."""

    if AUTH_FAILED:
        return [], None
    models_to_try = [m for m in MODEL_PRIORITY if m not in SKIP_MODELS] or list(MODEL_PRIORITY)
    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=search_prompt,
                config=types.GenerateContentConfig(
                    tools=[{"google_search": {}}],
                    temperature=0.2,
                    max_output_tokens=4096,
                    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS + 15000),
                ),
            )
            parsed = extract_json_array(response.text or "")
            if isinstance(parsed, list):
                print(f"  [Grounding] {model_name}: tìm thấy {len(parsed)} văn bản.")
                return parsed, model_name
        except Exception as e:
            print(f"  [Grounding] Lỗi {model_name}: {str(e)[:160]}")
            time.sleep(1.5)
            continue
    return [], None


def compute_active_upcoming(merged_upcoming, today):
    """Giữ văn bản còn hiệu lực trong 0–30 ngày (banner cảnh báo đỏ ≤7 ngày, cam 8–14 ngày)."""
    active_upcoming = []
    for doc in merged_upcoming.values():
        try:
            eff_dt = datetime.strptime(doc["effect_date"], "%d/%m/%Y").date()
            days_left = (eff_dt - today).days
            if 0 <= days_left <= 30:
                doc["days_left"] = days_left
                doc["is_urgent_7d"] = days_left <= 7
                active_upcoming.append(doc)
        except Exception:
            continue
    active_upcoming.sort(key=lambda x: x["days_left"])
    return active_upcoming


def fetch_legal_portals(client, existing_upcoming, seen_titles, seen_urls, today_str):
    today = datetime.now(VN_TZ).date()
    candidates = []
    seen_cand_titles = set()
    merged_upcoming = {doc["title"]: doc for doc in existing_upcoming}
    portal_articles = []
    used_models = set()

    # --- LỚP 1A: Quét Công báo Chính phủ ---
    cb_queries = [
        "th%E1%BB%B1c+ph%E1%BA%A9m",
        "an+to%C3%A0n+th%E1%BB%B1c+ph%E1%BA%A9m",
        "QCVN",
        "s%E1%BB%AFa",
        "d%E1%BA%A7u+th%E1%BB%B1c+v%E1%BA%ADt",
    ]
    cb_count = 0
    for q in cb_queries:
        try:
            cb_url = f"https://congbao.chinhphu.vn/tim-kiem-van-ban?q={q}"
            resp = requests.get(cb_url, headers=REQUEST_HEADERS, timeout=15)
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
                    full_link = (
                        href if href.startswith("http") else f"https://congbao.chinhphu.vn{href}"
                    )
                    candidates.append({
                        "title": t,
                        "link": full_link,
                        "source": "Công báo Chính phủ",
                    })
                    cb_count += 1
        except Exception as e:
            print(f"  [Công báo] Lỗi ({q}): {e}")
    print(f"[Công báo] Tìm được {cb_count} ứng viên.")

    # --- LỚP 1B: Quét vanban.chinhphu.vn & thuvienphapluat.vn qua Playwright ---
    pw_vb_count = 0
    pw_tvpl_count = 0
    if sync_playwright is not None:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent=REQUEST_HEADERS["User-Agent"],
                    locale="vi-VN",
                )
                page = context.new_page()

                try:
                    page.goto(
                        "https://vanban.chinhphu.vn/?pageid=27160",
                        timeout=15000,
                        wait_until="domcontentloaded",
                    )
                    page.wait_for_timeout(1500)
                    soup_vb = BeautifulSoup(page.content(), "html.parser")
                    for a in soup_vb.find_all("a", href=True):
                        t = a.get_text(" ", strip=True)
                        href = a["href"]
                        if len(t) > 25 and t not in seen_cand_titles and is_food_related(t):
                            seen_cand_titles.add(t)
                            full_link = (
                                href if href.startswith("http") else f"https://vanban.chinhphu.vn{href}"
                            )
                            candidates.append({
                                "title": t,
                                "link": full_link,
                                "source": "Cổng TTĐT Chính phủ",
                            })
                            pw_vb_count += 1
                except Exception as e:
                    print(f"  [VBCP] Lỗi: {e}")

                tvpl_urls = [
                    "https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=th%E1%BB%B1c%20ph%E1%BA%A9m&match=True&area=0",
                    "https://thuvienphapluat.vn/page/tim-van-ban.aspx?keyword=QCVN&match=True&area=0",
                ]
                for tvpl_url in tvpl_urls:
                    try:
                        page.goto(tvpl_url, timeout=15000, wait_until="domcontentloaded")
                        page.wait_for_timeout(1500)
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
                                full_link = (
                                    href if href.startswith("http") else f"https://thuvienphapluat.vn{href}"
                                )
                                candidates.append({
                                    "title": t,
                                    "link": full_link,
                                    "source": "Thư viện Pháp luật",
                                    "snippet": block_text,
                                })
                                pw_tvpl_count += 1
                    except Exception as e:
                        print(f"  [TVPL] Lỗi: {e}")

                browser.close()
        except Exception as e:
            print(f"  [Playwright] Lỗi khởi tạo: {e}")
    else:
        print("[Playwright] Chưa cài đặt — bỏ qua lớp 1B.")
    print(f"[Playwright] VBCP: {pw_vb_count} | TVPL: {pw_tvpl_count} ứng viên.")

    for cand in candidates[:8]:
        title = cand["title"]
        norm_link = normalize_url(cand["link"])
        if norm_link in seen_urls or is_duplicate_title(title, seen_titles):
            continue

        snippet = cand.get("snippet", "")
        has_full = False
        if not snippet:
            paras, final_url, has_full = extract_clean_paragraphs(cand["link"])
            cand["link"] = final_url
            snippet = " ".join(paras)
        else:
            paras = [snippet]
            has_full = len(snippet) >= 180

        ai_res, model_used = summarize_with_gemini(
            client, title, paras, cand["source"], has_full_text=has_full
        )
        if ai_res and ai_res != "FALLBACK":
            seen_titles.add(title)
            seen_urls.add(normalize_url(cand["link"]))
            used_models.add(model_used)
            portal_articles.append({
                "category": "Văn bản Pháp luật",
                "title": title,
                "summary": ai_res["summary"],
                "doc_type": ai_res["doc_type"],
                "priority": ai_res["priority"],
                "tags": ai_res["tags"],
                "has_full_text": ai_res["has_full_text"],
                "link": cand["link"],
                "publisher": cand["source"],
                "pub_date": today_str,
                "fetched_date": today_str,
            })
            time.sleep(1.0)

        if title not in merged_upcoming:
            date_match = re.search(
                r"(?:có hiệu lực|hiệu lực thi hành|áp dụng)\s*(?:kể\s*)?(?:từ\s*ngày\s*)?(\d{1,2}/\d{1,2}/\d{4})",
                snippet.lower(),
            )
            info = analyze_doc_effectiveness(client, title, snippet)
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

    # --- LỚP 2: Quét bằng Gemini Google Search Grounding ---
    grounding_docs, grounding_model = search_legal_docs_with_grounding(
        client, today, today_str
    )
    if grounding_model:
        used_models.add(grounding_model)

    for doc in grounding_docs:
        title = (doc.get("title") or "").strip()
        link = (doc.get("link") or "https://vanban.chinhphu.vn").strip()
        source = (doc.get("source") or "Cổng TTĐT Chính phủ").strip()
        eff_str = (doc.get("effect_date") or "UNKNOWN").strip()

        lead = (doc.get("lead") or "").strip()
        core_points = (doc.get("core_points") or "").strip()
        practical_angle = (doc.get("practical_angle") or "").strip()
        legacy_summary = (doc.get("summary") or "").strip()

        if lead and core_points and practical_angle:
            summary = (
                f"{lead}\n\n"
                f"**Điểm cốt lõi:** {core_points}\n\n"
                f"**Góc nhìn thực chiến:** {practical_angle}"
            )
        else:
            summary = legacy_summary

        if len(title) < 15 or len(summary) < 60:
            continue

        norm_link = normalize_url(link)
        if not is_duplicate_title(title, seen_titles) and (
            norm_link not in seen_urls or "vanban.chinhphu.vn" in norm_link
        ):
            seen_titles.add(title)
            if "vanban.chinhphu.vn" not in norm_link:
                seen_urls.add(norm_link)
            portal_articles.append({
                "category": "Văn bản Pháp luật",
                "title": title,
                "summary": summary,
                "doc_type": "vbqppl",
                "priority": "cao",
                "tags": [t.strip() for t in (doc.get("tags") or ["VBQPPL"]) if t.strip()][:3],
                "has_full_text": True,
                "link": link,
                "publisher": source,
                "pub_date": today_str,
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

    active_upcoming = compute_active_upcoming(merged_upcoming, today)
    return active_upcoming, portal_articles, used_models


def is_clean_existing_article(article):
    title = (article.get("title") or "").strip()
    summary = (article.get("summary") or "").strip()
    if len(summary) < 80:
        return False
    if summary.startswith(("⚠️", "•")):
        return False
    if re.search(r"(^|\n)\s*SKIP\s*$", summary, flags=re.IGNORECASE):
        return False
    if summary.rstrip().endswith("**Góc nhìn thực chiến:**"):
        return False
    if "**Góc nhìn thực chiến:**" not in summary:
        return False
    if "2016" in article.get("pub_date", "") or "Mar 2026" in article.get("pub_date", ""):
        return False
    if len(re.findall(r"\(\d+\)", summary)) >= 4:
        return False
    return is_food_related(title)


def fetch_news(max_total_new=None, skip_portals=False):
    client = get_genai_client()
    old_articles, old_upcoming = load_existing_data()

    valid_old = []
    seen_titles = set()
    seen_urls = set()
    for a in old_articles:
        if not is_clean_existing_article(a):
            continue
        t = a.get("title", "").strip()
        u = normalize_url(a.get("link", ""))
        if is_duplicate_title(t, seen_titles):
            continue
        if u and u in seen_urls and "news.google.com" not in u:
            continue
        seen_titles.add(t)
        if u:
            seen_urls.add(u)
        # Chuẩn hóa định dạng ngày cũ ('Mon, 14 Dec 2026' -> '14/12/2026')
        if a.get("pub_date"):
            raw_pd = a["pub_date"]
            if "•" in raw_pd and not a.get("publisher"):
                parts = [p.strip() for p in raw_pd.split("•", 1)]
                a["publisher"] = parts[0]
                a["pub_date"] = format_vn_date(parts[1], a.get("fetched_date", ""))
            else:
                a["pub_date"] = format_vn_date(raw_pd, a.get("fetched_date", ""))
        valid_old.append(a)

    today_str = datetime.now(VN_TZ).strftime("%d/%m/%Y")
    today = datetime.now(VN_TZ).date()
    new_articles = []
    used_models = set()
    upcoming_docs = compute_active_upcoming(
        {d["title"]: d for d in old_upcoming if isinstance(d, dict) and d.get("title")},
        today,
    )

    # 1. Quét Cổng văn bản pháp luật (Công báo + Playwright + Grounding)
    if not skip_portals:
        upcoming_docs, portal_articles, portal_models = fetch_legal_portals(
            client, old_upcoming, seen_titles, seen_urls, today_str
        )
        new_articles.extend(portal_articles)
        used_models.update(portal_models)
        update_legal_notes_auto(portal_articles, upcoming_docs)
        print(f"[Portals] Thêm {len(portal_articles)} văn bản | Sắp hiệu lực: {len(upcoming_docs)}")

    # 2. Quét 8 luồng Google News RSS cân bằng theo Bộ/ngành
    for src in SOURCES:
        if max_total_new is not None and len(new_articles) >= max_total_new:
            break

        encoded_query = urllib.parse.quote(src["query"])
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=vi&gl=VN&ceid=VN:vi&scoring=n"

        try:
            resp = requests.get(rss_url, headers=REQUEST_HEADERS, timeout=15)
            root = ET.fromstring(resp.content)
            items = root.findall(".//item")[:35]

            added_for_src = 0
            per_src_cap = src.get("max_items", 6)

            for item in items:
                if added_for_src >= per_src_cap:
                    break
                if max_total_new is not None and len(new_articles) >= max_total_new:
                    break

                raw_title = (item.findtext("title") or "").strip()
                rss_link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                rss_desc_html = (item.findtext("description") or "").strip()
                source_el = item.find("source")
                publisher = (
                    source_el.text.strip()
                    if source_el is not None and source_el.text
                    else src["category"]
                )

                if not is_recent_article(pub_date, max_days=7):
                    continue

                clean_title = raw_title.rsplit(" - ", 1)[0].strip()
                if not is_food_related(clean_title):
                    continue
                if is_duplicate_title(clean_title, seen_titles):
                    continue

                paragraphs, resolved_url, has_full = extract_clean_paragraphs(rss_link)
                if not paragraphs and rss_desc_html:
                    desc_text = BeautifulSoup(rss_desc_html, "html.parser").get_text(" ", strip=True)
                    desc_text = re.sub(r"\s+", " ", desc_text).strip()
                    if len(desc_text) >= 40 and desc_text.lower() != clean_title.lower():
                        paragraphs = [desc_text]
                norm_url = normalize_url(resolved_url)
                if norm_url and norm_url in seen_urls and "news.google.com" not in norm_url:
                    continue

                print(
                    f"[RSS:{src['category']}] ({'FULL' if has_full else 'TITLE'}) {clean_title[:70]}"
                )
                ai_res, model_used = summarize_with_gemini(
                    client,
                    clean_title,
                    paragraphs,
                    f"{src['category']} ({publisher})",
                    has_full_text=has_full,
                )

                if ai_res is None:
                    print("  -> AI bỏ qua (ngoài phạm vi / ít giá trị).")
                    continue
                if ai_res == "FALLBACK":
                    print("  -> Bỏ qua vì tất cả model Gemini đều lỗi.")
                    continue

                seen_titles.add(clean_title)
                if norm_url:
                    seen_urls.add(norm_url)
                used_models.add(model_used)

                new_articles.append({
                    "category": src["category"],
                    "title": clean_title,
                    "summary": ai_res["summary"],
                    "doc_type": ai_res["doc_type"],
                    "priority": ai_res["priority"],
                    "tags": ai_res["tags"],
                    "has_full_text": ai_res["has_full_text"],
                    "publisher": publisher,
                    "link": resolved_url,
                    "pub_date": format_vn_date(pub_date, today_str),
                    "fetched_date": today_str,
                })
                time.sleep(0.2)
                added_for_src += 1

            print(f"[RSS] {src['category']}: thêm {added_for_src} bài.")
        except Exception as e:
            print(f"[RSS] Lỗi nguồn {src['category']}: {e}")

    combined = (new_articles + valid_old)[:400]
    return combined, len(new_articles), sorted(used_models), upcoming_docs, new_articles


def main():
    parser = argparse.ArgumentParser(description="Scraper Bản Tin Pháp Luật ATTP")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số bài mới để test nhanh")
    parser.add_argument("--skip-portals", action="store_true", help="Bỏ qua quét cổng VBQPPL/Playwright")
    parser.add_argument("--dry-run", action="store_true", help="Không ghi đè data.json, chỉ in kết quả")
    args = parser.parse_args()

    articles, new_count, used_models, upcoming_docs, new_articles = fetch_news(
        max_total_new=args.limit, skip_portals=args.skip_portals
    )

    print(f"\n=== HOÀN TẤT: +{new_count} bài mới | Tổng lưu: {len(articles)} | Models: {used_models} | Sắp hiệu lực: {len(upcoming_docs)} ===")

    if args.dry_run:
        for i, a in enumerate(new_articles, 1):
            print(f"\n--- [{i}] {a['category']} | {a.get('priority')} | {a.get('doc_type')} | full={a.get('has_full_text')} | tags={a.get('tags')} ---")
            print(f"Title: {a['title']}")
            print(f"Link:  {a['link']}")
            print(a["summary"])
        return

    output = {
        "updated_at": datetime.now(VN_TZ).strftime("%H:%M ngày %d/%m/%Y"),
        "models_used": used_models,
        "new_today": new_count,
        "upcoming_docs": upcoming_docs,
        "articles": articles,
    }
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
