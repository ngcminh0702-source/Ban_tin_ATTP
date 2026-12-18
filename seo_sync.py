#!/usr/bin/env python3
"""
Automated SEO sync for Ban_tin_ATTP (runs locally or in GitHub Actions after scraper.py).

Generates & updates:
  1. tin/<slug>.html  -- Individual static SEO + Open Graph + NewsArticle JSON-LD pages
                         for every analyzed article in data.json (so sharing on FB/Zalo/Threads
                         displays the exact article title/summary, and Googlebot indexes each story).
  2. index.html       -- Updates <!-- SEO_ITEMLIST_START --> (ItemList JSON-LD) and
                         <!-- SEO_STATIC_FEED_START --> (<noscript> static links for crawlers).
  3. sitemap.xml      -- Homepage + checklist_attp.html + all tin/<slug>.html URLs with lastmod.
  4. llms.txt         -- Clean machine-readable overview for AI search engines & agents.
"""

from datetime import datetime, timedelta, timezone
import html
import json
import os
import re
import urllib.parse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SITE_ORIGIN = "https://ban-tin-attp.pages.dev"
DATA_PATH = os.path.join(SCRIPT_DIR, "data.json")
LEGAL_NOTES_PATH = os.path.join(SCRIPT_DIR, "legal_notes.json")
SITE_CONFIG_PATH = os.path.join(SCRIPT_DIR, "site_config.json")
INDEX_PATH = os.path.join(SCRIPT_DIR, "index.html")
SITEMAP_PATH = os.path.join(SCRIPT_DIR, "sitemap.xml")
LLMS_PATH = os.path.join(SCRIPT_DIR, "llms.txt")
TIN_DIR = os.path.join(SCRIPT_DIR, "tin")
VN_TZ = timezone(timedelta(hours=7))


def article_slug_id(title: str, fetched_date: str) -> str:
    """Bit-exact Python equivalent of index.html's JS FNV-1a 32-bit base36 slug."""
    raw = (str(title or "") + "|" + str(fetched_date or "")).encode("utf-16-le")
    h = 2166136261
    for i in range(0, len(raw), 2):
        code_unit = raw[i] | (raw[i + 1] << 8)
        h ^= code_unit
        h = (h * 16777619) & 0xFFFFFFFF
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    if h == 0:
        return "0"
    out = []
    n = h
    while n:
        n, rem = divmod(n, 36)
        out.append(alphabet[rem])
    return "".join(reversed(out))


def parse_vn_date_iso(date_str: str, fallback: str) -> str:
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(date_str or ""))
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return fallback


def clean_plain_text(md_text: str) -> str:
    txt = re.sub(r"\*\*(.*?)\*\*", r"\1", str(md_text or ""))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def truncate_meta(text: str, max_len: int = 155) -> str:
    txt = clean_plain_text(text)
    if len(txt) <= max_len:
        return txt
    cut = txt[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "…"


def format_summary_paragraphs(summary: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n{2,}", str(summary or "")) if b.strip()]
    parts = []
    for block in blocks:
        escaped = html.escape(block)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        if "Góc nhìn thực chiến:" in block:
            parts.append(f'<div class="angle-box"><p>{escaped}</p></div>')
        else:
            parts.append(f"<p>{escaped}</p>")
    return "\n        ".join(parts)


def detect_checklist(article: dict) -> tuple[str, str]:
    blob = " ".join([
        str(article.get("title", "")),
        str(article.get("summary", "")),
        " ".join(article.get("tags") or []),
    ]).lower()
    if re.search(r"ghi nhãn|nhãn hàng|nhãn thực phẩm|nhãn dinh dưỡng|truy xuất nguồn gốc|37/2026|30/2026|bao bì", blob):
        return ("/checklist_attp#nhan", "Tự rà soát Nhãn thực phẩm (Checklist #2)")
    if re.search(r"tự công bố|đăng ký công bố|công bố sản phẩm|tpbvsk|thực phẩm bảo vệ sức khỏe|phụ gia|15/2018|tccs", blob):
        return ("/checklist_attp#cong-bo", "Tự kiểm tra Hồ sơ Công bố (Checklist #1)")
    if article.get("doc_type") == "xu_phat_thu_hoi" or re.search(
        r"hậu kiểm|xử phạt|thu hồi|ngộ độc|quản lý thị trường|qltt|iso|haccp|1246|lưu mẫu", blob
    ):
        return ("/checklist_attp#hau-kiem", "Tự rà soát Đón đoàn Hậu kiểm (Checklist #3)")
    return ("/checklist_attp", "Mở 3 bộ Checklist ATTP miễn phí")


def load_json_safe(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def render_article_page(article: dict, slug: str, contact: dict, today_iso: str) -> str:
    title = str(article.get("title", "Bản tin ATTP")).strip()
    if len(title) > 51:
        page_title = title[:50].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    else:
        page_title = title
    full_title = f"{page_title} | ATTP"
    summary = str(article.get("summary", ""))
    meta_desc = truncate_meta(summary, 155)
    canonical = f"{SITE_ORIGIN}/tin/{slug}"
    iso_date = parse_vn_date_iso(article.get("pub_date") or article.get("fetched_date"), today_iso)
    category = str(article.get("category") or "Pháp luật ATTP")
    publisher = str(article.get("publisher") or "")
    source_link = str(article.get("link") or "")
    tags = article.get("tags") if isinstance(article.get("tags"), list) else []
    checklist_href, checklist_label = detect_checklist(article)

    zalo_num = contact.get("zaloNumber", "0837022003")
    phone_disp = contact.get("phoneDisplay", "083 7022003")
    author_name = contact.get("name", "Nguyễn Công Minh")
    zalo_msg = f'Chào {author_name.split()[-1]}, mình vừa đọc tin "{title}" và muốn hỏi thêm về quy định/hồ sơ liên quan.'
    zalo_url = f"https://zalo.me/{zalo_num}?text={urllib.parse.quote(zalo_msg)}"

    tags_html = "\n          ".join(
        f'<a class="tag" href="/?tag={urllib.parse.quote(str(t))}">#{html.escape(str(t))}</a>'
        for t in tags[:5]
    )

    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "NewsArticle",
                "headline": title[:110],
                "description": meta_desc,
                "datePublished": iso_date,
                "dateModified": iso_date,
                "inLanguage": "vi-VN",
                "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
                "image": [f"{SITE_ORIGIN}/og-cover.png"],
                "author": {
                    "@type": "Person",
                    "@id": f"{SITE_ORIGIN}/#author",
                    "name": author_name,
                    "url": f"{SITE_ORIGIN}/",
                },
                "publisher": {
                    "@type": "Organization",
                    "name": "Bản Tin Pháp Luật ATTP",
                    "url": f"{SITE_ORIGIN}/",
                },
                "articleSection": category,
                "keywords": ", ".join(str(t) for t in tags),
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Bản Tin Pháp Luật ATTP", "item": f"{SITE_ORIGIN}/"},
                    {"@type": "ListItem", "position": 2, "name": title[:80], "item": canonical},
                ],
            },
        ],
    }
    jsonld_str = json.dumps(jsonld, ensure_ascii=False, indent=2)

    source_btn = (
        f'<a class="btn btn-outline" href="{html.escape(source_link)}" target="_blank" rel="noopener">Đọc bài báo gốc ↗</a>'
        if source_link.startswith(("http://", "https://"))
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(full_title)}</title>
  <meta name="description" content="{html.escape(meta_desc)}">
  <link rel="canonical" href="{canonical}">
  <link rel="icon" type="image/svg+xml" href="/logo-attp.svg">
  <meta property="og:type" content="article">
  <meta property="og:locale" content="vi_VN">
  <meta property="og:url" content="{canonical}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(meta_desc)}">
  <meta property="og:image" content="{SITE_ORIGIN}/og-cover.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(title)}">
  <meta name="twitter:description" content="{html.escape(meta_desc)}">
  <meta name="twitter:image" content="{SITE_ORIGIN}/og-cover.png">
  <script type="application/ld+json">
{jsonld_str}
  </script>
  <style>
    :root {{ color-scheme: light; --bg: #f4f6fa; --card: #ffffff; --navy: #0b1f3a; --text: #0f172a; --body: #334155; --muted: #64748b; --accent: #0b63f6; --mint: #10986f; --border: rgba(15,23,42,.1); }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); line-height: 1.65; }}
    .topbar {{ background: var(--navy); color: #fff; padding: 14px 18px; }}
    .topbar-inner {{ max-width: 820px; margin: 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
    .brand {{ color: #fff; text-decoration: none; font-weight: 800; font-size: 16px; display: inline-flex; align-items: center; gap: 10px; }}
    .nav-link {{ color: #dbeafe; text-decoration: none; font-size: 13.5px; font-weight: 600; }}
    .nav-link:hover {{ color: #fff; text-decoration: underline; }}
    .wrap {{ max-width: 820px; margin: 24px auto 48px; padding: 0 16px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 26px 24px; box-shadow: 0 12px 30px -14px rgba(11,31,58,.14); }}
    .meta {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 14px; font-size: 12.5px; color: var(--muted); }}
    .cat {{ background: rgba(11,99,246,.1); color: var(--accent); font-weight: 700; padding: 3px 10px; border-radius: 999px; }}
    .tag {{ background: #eef2f7; color: #334155; text-decoration: none; padding: 3px 10px; border-radius: 999px; font-weight: 500; }}
    .tag:hover {{ background: rgba(11,99,246,.12); color: var(--accent); }}
    h1 {{ font-size: clamp(22px, 3vw, 29px); line-height: 1.32; margin: 0 0 18px; color: var(--navy); }}
    .content p {{ margin: 0 0 14px; color: var(--body); font-size: 15.5px; }}
    .angle-box {{ background: linear-gradient(90deg, #f0f6ff 0%, #f8fbff 100%); border-left: 4px solid var(--accent); padding: 14px 16px; border-radius: 10px; margin: 16px 0; }}
    .angle-box p {{ margin: 0; color: #1e293b; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; padding-top: 18px; border-top: 1px solid var(--border); }}
    .btn {{ display: inline-flex; align-items: center; gap: 6px; padding: 10px 16px; border-radius: 10px; font-size: 14px; font-weight: 700; text-decoration: none; }}
    .btn-primary {{ background: var(--accent); color: #fff; }}
    .btn-mint {{ background: var(--mint); color: #fff; }}
    .btn-outline {{ background: #fff; color: var(--text); border: 1px solid rgba(15,23,42,.18); }}
    .author-box {{ margin-top: 18px; padding: 16px 18px; border-radius: 14px; background: #fff; border: 1px solid var(--border); font-size: 13.5px; color: var(--body); }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/"><img src="/logo-attp.svg" alt="Logo Bản Tin ATTP" width="28" height="28">Bản Tin Pháp Luật ATTP</a>
      <div>
        <a class="nav-link" href="/?tin={slug}">Xem trong bảng tin</a> ·
        <a class="nav-link" href="/checklist_attp">3 Bộ Checklist</a>
      </div>
    </div>
  </header>
  <main class="wrap">
    <article class="card">
      <div class="meta">
        <span class="cat">{html.escape(category)}</span>
        <span>{html.escape(str(article.get("pub_date") or article.get("fetched_date") or iso_date))}</span>
        {f'<span>• {html.escape(publisher)}</span>' if publisher else ''}
      </div>
      <h1>{html.escape(title)}</h1>
      <div class="content">
        {format_summary_paragraphs(summary)}
      </div>
      <div class="meta" style="margin-top:16px;">
        {tags_html}
      </div>
      <div class="actions">
        <a class="btn btn-mint" href="{checklist_href}">{html.escape(checklist_label)} →</a>
        <a class="btn btn-primary" href="{html.escape(zalo_url)}" target="_blank" rel="noopener">Hỏi quy định qua Zalo ({html.escape(phone_disp)})</a>
        {source_btn}
        <a class="btn btn-outline" href="/">← Tất cả bản tin hôm nay</a>
      </div>
    </article>
    <aside class="author-box">
      <strong>{html.escape(author_name)}</strong> — Chuyên gia Pháp lý Hồ sơ Công bố &amp; Hệ thống ISO 22000 • ISO 9001 • ISO 14001 • ISO 45001 • HACCP.<br>
      Hỗ trợ Tự công bố / Đăng ký công bố, Rà soát nhãn thực phẩm (NĐ 37/2026/NĐ-CP &amp; TT 30/2026/TT-BYT) và Đón đoàn hậu kiểm ATTP. Zalo / SĐT: <strong>{html.escape(phone_disp)}</strong>.
    </aside>
  </main>
</body>
</html>
"""


def replace_marker(content: str, start_marker: str, end_marker: str, replacement: str) -> str:
    pattern = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        return content
    return pattern.sub(f"{start_marker}\n{replacement}\n    {end_marker}", content, count=1)


def main() -> None:
    today_iso = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    data = load_json_safe(DATA_PATH, {})
    site_cfg = load_json_safe(SITE_CONFIG_PATH, {})
    legal_notes = load_json_safe(LEGAL_NOTES_PATH, {})

    contacts = site_cfg.get("contacts") or []
    primary_contact = next((c for c in contacts if c.get("isPrimary")), contacts[0] if contacts else {})

    raw_articles = data.get("articles") or []
    articles = [
        a for a in raw_articles
        if isinstance(a, dict) and a.get("title") and a.get("summary") and "Góc nhìn thực chiến:" in str(a.get("summary"))
    ]

    os.makedirs(TIN_DIR, exist_ok=True)
    active_files = set()
    pillar_pages = [
        (f"{SITE_ORIGIN}/dich-vu/tu-cong-bo-san-pham", "Dịch vụ Hồ sơ Tự công bố & Đăng ký công bố sản phẩm (NĐ 15/2018)"),
        (f"{SITE_ORIGIN}/dich-vu/ra-soat-nhan-thuc-pham", "Dịch vụ Rà soát Nhãn thực phẩm & Dinh dưỡng (NĐ 37/2026 & TT 30/2026)"),
        (f"{SITE_ORIGIN}/dich-vu/tu-van-iso-22000-haccp", "Dịch vụ Tư vấn hồ sơ ISO 22000, ISO 9001, ISO 14001, ISO 45001 & HACCP"),
        (f"{SITE_ORIGIN}/dich-vu/ho-so-don-doan-hau-kiem", "Dịch vụ Rà soát hồ sơ đón đoàn Hậu kiểm ATTP & F&B (QĐ 1246/QĐ-BYT)"),
    ]
    sitemap_entries = [
        (f"{SITE_ORIGIN}/", today_iso, "daily", "1.0"),
        (f"{SITE_ORIGIN}/checklist_attp", today_iso, "weekly", "0.9"),
        *[(u, today_iso, "monthly", "0.95") for u, _ in pillar_pages],
    ]
    itemlist_elements = []
    static_feed_lines = []

    for idx, art in enumerate(articles):
        slug = article_slug_id(art.get("title", ""), art.get("fetched_date", ""))
        filename = f"{slug}.html"
        active_files.add(filename)
        out_path = os.path.join(TIN_DIR, filename)
        html_doc = render_article_page(art, slug, primary_contact, today_iso)
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(html_doc)

        iso_date = parse_vn_date_iso(art.get("pub_date") or art.get("fetched_date"), today_iso)
        art_url = f"{SITE_ORIGIN}/tin/{slug}"
        sitemap_entries.append((art_url, iso_date, "weekly", "0.7"))

        if idx < 25:
            itemlist_elements.append({
                "@type": "ListItem",
                "position": idx + 1,
                "name": str(art.get("title", ""))[:110],
                "url": art_url,
            })
            static_feed_lines.append(
                f'                  <li><a href="/tin/{slug}">{html.escape(str(art.get("title", "")))}</a> '
                f'<span>({html.escape(str(art.get("category", "")))} — {html.escape(str(art.get("fetched_date", iso_date)))})</span></li>'
            )

    # Remove stale generated article HTML files no longer in data.json
    for fname in os.listdir(TIN_DIR):
        if fname.endswith(".html") and fname not in active_files:
            try:
                os.remove(os.path.join(TIN_DIR, fname))
            except OSError:
                pass

    # Update index.html ItemList JSON-LD and <noscript> static digest
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            index_html = f.read()

        itemlist_json = json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "ItemList",
                "name": "Bản Tin Pháp Luật ATTP Mới Nhất",
                "itemListOrder": "https://schema.org/ItemListOrderDescending",
                "numberOfItems": len(itemlist_elements),
                "itemListElement": itemlist_elements,
            },
            ensure_ascii=False,
            indent=2,
        )
        itemlist_block = f'    <script type="application/ld+json">\n{itemlist_json}\n    </script>'
        static_feed_block = (
            '                <section style="padding:16px;background:#fff;border-radius:14px;">\n'
            '                  <h2>Bản tin pháp luật ATTP mới nhất</h2>\n'
            '                  <ul>\n'
            + "\n".join(static_feed_lines)
            + '\n                  </ul>\n'
            '                </section>'
        )

        index_html = replace_marker(index_html, "<!-- SEO_ITEMLIST_START -->", "<!-- SEO_ITEMLIST_END -->", itemlist_block)
        index_html = replace_marker(index_html, "<!-- SEO_STATIC_FEED_START -->", "<!-- SEO_STATIC_FEED_END -->", static_feed_block)
        with open(INDEX_PATH, "w", encoding="utf-8", newline="\n") as f:
            f.write(index_html)

    # Write sitemap.xml
    url_nodes = []
    for loc, lastmod, freq, prio in sitemap_entries:
        url_nodes.append(
            f"  <url>\n"
            f"    <loc>{loc}</loc>\n"
            f"    <lastmod>{lastmod}</lastmod>\n"
            f"    <changefreq>{freq}</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            f"  </url>"
        )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_nodes)
        + "\n</urlset>\n"
    )
    with open(SITEMAP_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(sitemap_xml)

    # Write llms.txt
    service_lines = [f"- [{label}]({url})" for url, label in pillar_pages]
    latest_lines = [
        f"- [{art.get('title', '')}]({SITE_ORIGIN}/tin/{article_slug_id(art.get('title', ''), art.get('fetched_date', ''))}) ({art.get('category', '')}, {art.get('fetched_date', today_iso)})"
        for art in articles[:20]
    ]
    custom_rules = legal_notes.get("custom_rules") or []
    legal_lines = [f"- {r}" for r in custom_rules[:10]] if isinstance(custom_rules, list) else []

    llms_txt = "\n".join([
        f"# {site_cfg.get('site_title', 'Bản Tin Pháp Luật ATTP')}",
        "",
        f"> {site_cfg.get('site_subtitle', 'Cập nhật pháp luật An toàn thực phẩm, QCVN, Nghị định, hậu kiểm & tư vấn Công bố, Ghi nhãn, ISO 22000, HACCP.')}",
        "",
        f"- Website: {SITE_ORIGIN}/",
        f"- Chuyên gia phụ trách: {primary_contact.get('name', 'Nguyễn Công Minh')} ({primary_contact.get('role', 'Pháp lý ATTP & ISO/HACCP')})",
        f"- Zalo / SĐT: {primary_contact.get('phoneDisplay', '083 7022003')}",
        f"- Cập nhật dữ liệu: {data.get('updated_at', today_iso)}",
        "",
        "## 3 Bộ Checklist ATTP Miễn Phí",
        f"- [Bộ 1: Hồ sơ Tự công bố & TCCS (NĐ 15/2018)]({SITE_ORIGIN}/checklist_attp#cong-bo)",
        f"- [Bộ 2: Rà soát Nhãn thực phẩm & Dinh dưỡng (NĐ 37/2026 & TT 30/2026)]({SITE_ORIGIN}/checklist_attp#nhan)",
        f"- [Bộ 3: Đón đoàn Hậu kiểm F&B & ISO/HACCP (QĐ 1246/QĐ-BYT)]({SITE_ORIGIN}/checklist_attp#hau-kiem)",
        "",
        "## Dịch vụ Tư vấn Pháp lý & Hệ thống",
        *service_lines,
        "",
        *(["## Quy tắc Pháp lý ATTP Hiện hành", *legal_lines, ""] if legal_lines else []),
        "## Bản tin Phân tích Mới nhất",
        *latest_lines,
        "",
    ])
    with open(LLMS_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(llms_txt)

    print(f"seo_sync OK: {len(articles)} tin/*.html, {len(sitemap_entries)} sitemap URLs, index.html & llms.txt updated.")


if __name__ == "__main__":
    main()
