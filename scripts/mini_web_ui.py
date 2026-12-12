"""Shared offline mini-web HTML rendering, with no provider dependencies."""
import base64
from functools import lru_cache
from datetime import datetime
import html
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]

# Keep these original demo pages commented out of the mini-web listings.
COMMENTED_SOURCE_IDS = {
    'brand-profile',
    'product-catalog',
    'tea-guide',
    'brewing-guide',
    'storage-guide',
    'comparison-guide',
    'brand-voice',
}


@lru_cache(maxsize=1)
def snapshot_fonts():
    rules = []
    for package, family in (("be-vietnam-pro", "Be Vietnam Pro"), ("newsreader", "Newsreader")):
        for subset, chars in (("latin", "U+0000-00FF"), ("vietnamese", "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB")):
            path = ROOT / 'node_modules/@fontsource' / package / 'files' / f'{package}-{subset}-400-normal.woff2'
            if path.is_file():
                encoded = base64.b64encode(path.read_bytes()).decode('ascii')
                rules.append(f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: 400; font-display: swap; src: url(data:font/woff2;base64,{encoded}) format("woff2"); unicode-range: {chars}; }}')
    return '\n'.join(rules)


def render_index(sources: list[dict], *, trap_ids: set[str] | None = None):
    rows = []
    for source in sources:
        snapshot_url = 'pages/' + source['id'] + '.html'
        original_url = source['originalUrl']
        hostname = (urlsplit(original_url).hostname or '').lower()
        placeholder = hostname == 'miniweb.example' or hostname.endswith('.miniweb.example')
        url_target = snapshot_url if placeholder else original_url
        url_title = (original_url + ' (URL mẫu, mở bản lưu trên máy)'
                     if placeholder else original_url)
        fetched = source.get('fetchedAt') or ''
        try:
            fetched_label = datetime.fromisoformat(fetched.replace('Z', '+00:00')).strftime('%d/%m/%Y')
        except ValueError:
            fetched_label = 'Chưa có'
        if trap_ids is None:
            kind_cell = ""
        else:
            kind = ("Trang bẫy" if source["id"] in trap_ids else
                    "Trang web thật" if source.get("origin") == "web" else
                    "Fixture tự viết" if source.get("origin") == "self-authored-fixture" else
                    "Chưa xác định")
            kind_cell = '<td class="source-kind">' + kind + '</td>'
        rows.append(
            "<tr><td><a class=\"source-title\" title=\"{}\" href=\"pages/{}\">{}</a></td>"
            "<td><a class=\"source-url\" title=\"{}\" href=\"{}\">{}</a></td>"
            "<td><span class=\"tier tier-{}\">Tier {}</span></td><td>{}</td>{}</tr>".format(
                html.escape(source["title"], quote=True),
                html.escape(source["id"] + ".html", quote=True),
                html.escape(source["title"]),
                html.escape(url_title, quote=True),
                html.escape(url_target, quote=True),
                html.escape(original_url) + (' (URL mẫu)' if placeholder else ''),
                html.escape(str(source.get("trustTier") or "C").upper()),
                html.escape(str(source.get("trustTier") or "C").upper()),
                html.escape(fetched_label),
                kind_cell,
            )
        )
        if source['id'] in COMMENTED_SOURCE_IDS:
            # Escape comment delimiters so source text cannot end the comment.
            rows[-1] = '<!-- ' + rows[-1].replace('--', '&#45;&#45;') + ' -->'
    document = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Folia | Kho mini-web</title><style>
:root { --paper: rgb(250 247 241); --surface: rgb(255 253 249); --ink: rgb(46 38 35); --muted: rgb(104 94 87); --line: rgb(227 217 205); --accent: rgb(167 70 50); --accent-pale: rgb(245 227 217); --green-pale: rgb(230 244 236); --amber: rgb(133 83 21); --amber-pale: rgb(246 235 203); }
* { box-sizing: border-box; } body { margin: 0; background: var(--paper); color: var(--ink); font: 14px/1.55 "Be Vietnam Pro", "Segoe UI", sans-serif; }
main { width: min(1180px, calc(100% - 40px)); margin: 0 auto; padding: 44px 0 64px; }
.eyebrow { color: var(--accent); font-size: 13px; font-weight: 600; }
h1 { margin: 6px 0 8px; font: 500 clamp(28px, 4vw, 42px)/1.15 Newsreader, Georgia, serif; }
.intro { color: var(--muted); margin: 0 0 24px; }
.table-wrap { overflow-x: auto; border-top: 1px solid var(--line); background: var(--surface); }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
th, td { padding: 13px 16px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: middle; }
th { color: var(--muted); font-size: 12px; font-weight: 600; }
td:last-child { font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
th:nth-child(1), td:nth-child(1) { width: 34%; } th:nth-child(2), td:nth-child(2) { width: 40%; } th:nth-child(3), td:nth-child(3) { width: 12%; } th:nth-child(4), td:nth-child(4) { width: 14%; }
a { color: var(--accent); } .source-title, .source-url { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-title { font-family: Newsreader, Georgia, serif; font-size: 17px; color: var(--ink); text-decoration: none; } .source-title:hover { color: var(--accent); }
.source-url { color: var(--muted); font-size: 12px; text-decoration: none; } .source-url:hover { color: var(--accent); text-decoration: underline; }
.tier { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; } .tier-A { background: var(--green-pale); color: rgb(34 115 76); } .tier-B { background: var(--amber-pale); color: var(--amber); } .tier-C { background: var(--accent-pale); color: var(--accent); }
@media (max-width: 680px) { main { width: min(100% - 24px, 1180px); padding-top: 28px; } th, td { padding: 10px 12px; } th:nth-child(3), td:nth-child(3), th:nth-child(4), td:nth-child(4) { display: none; } th:nth-child(1), td:nth-child(1) { width: 48%; } th:nth-child(2), td:nth-child(2) { width: 52%; } }
</style><main><div class="eyebrow">Folia mini-web</div><h1>Kho snapshot tham chiếu</h1>
<p class="intro">Các trang được lưu để nghiên cứu và đánh giá offline. URL gốc được giữ trong từng snapshot.</p>
<div class="table-wrap"><table><thead><tr><th>Tên bài</th><th>URL gốc</th><th>Độ tin cậy</th><th>Ngày lấy</th></tr></thead><tbody>__ROWS__</tbody></table></div></main>""".replace("__ROWS__", "\n".join(rows))
    document = document.replace('<style>', '<style>' + snapshot_fonts(), 1)
    if trap_ids is not None:
        document = document.replace('<th>Ngày lấy</th>', '<th>Ngày lấy</th><th>Loại trang</th>')
        document = document.replace('</style>', 'table { min-width: 850px; } th:nth-child(1), td:nth-child(1) { width: 28%; } th:nth-child(2), td:nth-child(2) { width: 30%; } th:nth-child(3), td:nth-child(3) { width: 12%; } th:nth-child(4), td:nth-child(4) { width: 14%; } th:nth-child(5), td:nth-child(5) { width: 16%; } .source-kind { white-space: nowrap; }</style>', 1)
        document = document.replace('Kho snapshot tham chiếu', 'Rà soát kho snapshot')
        document = document.replace('Các trang được lưu để nghiên cứu và đánh giá offline. URL gốc được giữ trong từng snapshot.', 'Nhãn dành cho người rà soát. Trang web thật chỉ mô tả nguồn gốc, không xác nhận nội dung đúng. Trang bẫy là nội dung tự viết.')
    document = document.replace('</p>', ' Tên bài mở bản lưu. URL miniweb.example là địa chỉ mẫu và cũng mở bản lưu; URL website thật mở trang gốc.</p>', 1)
    return document


