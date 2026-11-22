"""Standalone browser report for the UC-06 fixture evaluation."""
import json
from html import escape


def render(report, *, interactive=False):
    controls = '<form action="/" method="get"><button type="submit">Chạy lại kiểm thử</button></form>' if interactive else ""
    rows = []
    for case in report["cases"]:
        status = "Đạt" if case["passed"] else "Không đạt"
        validity = "JSON-LD hợp lệ" if case["valid"] else "JSON-LD bị từ chối"
        errors = "".join(f"<li>{escape(error)}</li>" for error in case["errors"])
        explanation = f"<ul>{errors}</ul>" if errors else "<p>Không có lỗi kiểm tra.</p>"
        document = escape(json.dumps(case["jsonld"], ensure_ascii=False, indent=2))
        rows.append(f"""
        <details>
          <summary><strong>{escape(case['check'])}</strong>
          <span class="{'pass' if case['passed'] else 'fail'}">{status}</span></summary>
          <p>{validity} · {case['repairs']} lần sửa</p>
          {explanation}
          <pre aria-label="JSON-LD đầu ra" tabindex="0">{document}</pre>
        </details>""")

    return f"""<!doctype html>
<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>UC-06 · Kiểm thử JSON-LD</title>
<style>
* {{ box-sizing:border-box }}
body {{ margin:0; background:#f5f0e7; color:#30231c; font:1rem/1.55 system-ui,sans-serif }}
main {{ max-width:950px; margin:auto; padding:clamp(1rem,5vw,4rem) }}
header {{ border-top:5px solid #963e2b; padding-top:1.3rem }}
h1 {{ font:700 clamp(2.4rem,7vw,4rem)/1.1 Georgia,serif; margin:.4rem 0 1rem }}
.eyebrow {{ color:#853727; letter-spacing:.12em; font-weight:700 }}
dl {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(135px,1fr)); gap:1px; background:#d6c9ba; border:1px solid #d6c9ba }}
dl div {{ background:#fffaf2; padding:.8rem 1rem }}
dd {{ margin:0; font:bold 2rem Georgia,serif }}
details {{ border-bottom:1px solid #d6c9ba; padding:.85rem .4rem }}
summary {{ cursor:pointer; padding:.3rem 0 }}
summary span {{ margin-left:.7rem }}
.pass {{ color:#26533a }} .fail {{ color:#922a25 }}
pre {{ max-height:27rem; overflow:auto; background:#2f2622; color:#fff5e8; padding:1rem; border-radius:.3rem }}
li {{ overflow-wrap:anywhere }}
button {{ background:#963e2b; color:white; border:0; padding:.65rem 1rem; border-radius:.3rem; font:inherit; cursor:pointer }}
</style>
<main>
<header><div class="eyebrow">FOLIA · UC-06</div>
<h1>Kiểm thử JSON-LD</h1>
<p>Dữ liệu mẫu chạy offline, {report['networkCalls']} lượt gọi mạng.</p></header>
{controls}<dl>
<div><dt>Tình huống đạt</dt><dd>{report['passed']}/{report['total']}</dd></div>
<div><dt>Đầu ra hợp lệ theo kỳ vọng</dt><dd>{report['validExpectedCases']}/{report['expectedValidCases']}</dd></div>
<div><dt>Trường sai nguồn được chấp nhận</dt><dd>{report['unsupportedFieldsInAcceptedOutputs']}</dd></div>
<div><dt>Số lần sửa tối đa</dt><dd>{report['maxRepairsObserved']}</dd></div>
</dl>
<h2>Kết quả từng tình huống</h2>
<p>Bấm để xem JSON-LD và lý do kiểm tra. Tình huống đạt nếu hệ thống xử lý đúng kỳ vọng, kể cả khi từ chối dữ liệu sai.</p>
{''.join(rows)}
</main></html>"""
