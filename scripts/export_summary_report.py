"""Export the written PPDAC report to self-contained HTML and optionally a print PDF."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/data_science_cycle_report.md'


def inline(text):
    text = escape(text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)
    return text


def cycle_svg():
    stages = [('Problem', '課題設定'), ('Plan', '比較方法の設計'), ('Data', '収集・理解・整備'),
              ('Analysis', '分析・検証'), ('Conclusion', '結論・次の課題')]
    parts = ['<figure class="cycle"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 142" role="img" aria-label="PPDACの5段階を結論から課題設定へ戻して繰り返す図">',
             '<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#3d786a"/></marker></defs>']
    for index, (english, japanese) in enumerate(stages):
        x = index * 152 + 3
        parts += [f'<rect x="{x}" y="12" width="135" height="69" rx="7" fill="#e9f2ec" stroke="#a6c2b4"/>',
                  f'<text x="{x+67}" y="39" text-anchor="middle" font-size="14" font-weight="600" fill="#1b594b">{english}</text>',
                  f'<text x="{x+67}" y="63" text-anchor="middle" font-size="12" fill="#354b43">{japanese}</text>']
        if index < 4:
            parts.append(f'<path d="M{x+137} 47 H{x+149}" stroke="#3d786a" stroke-width="2" marker-end="url(#arrow)"/>')
    parts += ['<path d="M680 83 V105 H70 V84" fill="none" stroke="#3d786a" stroke-width="1.5" marker-end="url(#arrow)"/>',
              '<text x="380" y="131" text-anchor="middle" font-size="12" fill="#576f61">結論で残った課題を、次の課題設定へ戻す</text>', '</svg></figure>']
    return ''.join(parts)


def render_markdown(markdown):
    """Render only the headings, paragraphs, lists, tables and code blocks used by this report."""
    lines = markdown.splitlines()
    output, paragraph = [], []
    i = 0

    def flush():
        if paragraph:
            output.append('<p>' + ' '.join(inline(v.rstrip()) + ('<br>' if v.endswith('  ') else '') for v in paragraph) + '</p>')
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            flush()
            language, code = line[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].startswith('```'):
                code.append(lines[i])
                i += 1
            output.append(cycle_svg() if language == 'mermaid' else '<pre><code>' + escape('\n'.join(code)) + '</code></pre>')
        elif re.match(r'^#{1,6} ', line):
            flush()
            level = len(line) - len(line.lstrip('#'))
            output.append(f'<h{level}>' + inline(line[level+1:]) + f'</h{level}>')
        elif line.startswith('|'):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                cells = [v.strip() for v in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?', v.replace(' ', '')) for v in cells):
                    rows.append(cells)
                i += 1
            output.append('<table><thead><tr>' + ''.join('<th>' + inline(v) + '</th>' for v in rows[0]) + '</tr></thead><tbody>')
            for row in rows[1:]:
                output.append('<tr>' + ''.join('<td>' + inline(v) + '</td>' for v in row) + '</tr>')
            output.append('</tbody></table>')
            continue
        elif line.startswith('- '):
            flush()
            output.append('<ul>')
            while i < len(lines) and lines[i].startswith('- '):
                output.append('<li>' + inline(lines[i][2:]) + '</li>')
                i += 1
            output.append('</ul>')
            continue
        elif not line.strip():
            flush()
        else:
            paragraph.append(line)
        i += 1
    flush()
    return '\n'.join(output)


CSS = '''
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #eef2ed; color: #253b33; font-family: "Yu Gothic", "Meiryo", sans-serif; font-size: 14px; line-height: 1.95; }
main { max-width: 1040px; margin: 32px auto; padding: 44px 54px; background: white; border-top: 5px solid #236c58; }
h1 { color: #155643; font-size: 29px; line-height: 1.55; letter-spacing: -.025em; margin: 0 0 18px; }
h2 { color: #185c48; font-size: 21px; line-height: 1.6; margin: 36px 0 16px; padding: 5px 0 5px 12px; border-left: 4px solid #81aa94; }
h3 { color: #284f3e; font-size: 17px; line-height: 1.7; margin: 26px 0 10px; }
p { margin: 10px 0 14px; }
strong { font-weight: 650; }
a { color: #176c59; text-decoration: underline; text-underline-offset: 3px; overflow-wrap: anywhere; }
table { width: 100%; border-collapse: collapse; margin: 16px 0 22px; font-size: 12px; line-height: 1.75; }
th, td { padding: 9px 10px; border-bottom: 1px solid #dbe4dc; vertical-align: top; text-align: left; overflow-wrap: anywhere; }
th { background: #edf4ee; font-weight: 600; color: #294e3b; }
tr:nth-child(even) td { background: #fafbf9; }
ul { padding-left: 22px; }
li { margin-bottom: 8px; }
code { font-family: Consolas, "Yu Gothic", monospace; font-size: .93em; }
pre { background: #f3f7f3; border-left: 3px solid #92af9b; padding: 14px 16px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.85; }
.cycle { margin: 20px 0 24px; }
.cycle svg { width: 100%; height: auto; display: block; }
.print-hint { max-width:1040px; margin:22px auto -18px; font-size:12px; color:#657669; padding:0 12px; }
@page { size: A4; margin: 15mm 13mm 17mm; }
@media print {
  body { background:white; font-size:9.4pt; line-height:1.83; color:#22362b; }
  main { max-width:none; margin:0; padding:0; border-top:3px solid #236c58; }
  h1 { font-size:21pt; margin:12px 0 10px; }
  h2 { font-size:14pt; margin:21px 0 10px; }
  h3 { font-size:11pt; margin:17px 0 8px; }
  h1, h2, h3 { break-after:avoid; }
  p { margin:7px 0 10px; orphans:3; widows:3; }
  table { font-size:8pt; line-height:1.65; margin:10px 0 15px; break-inside:avoid; }
  th, td { padding:6px 7px; }
  thead { display:table-header-group; }
  tr { break-inside:avoid; }
  pre, .cycle { break-inside:avoid; }
  pre { font-size:8.5pt; padding:9px 11px; }
  a { text-decoration:none; }
  .print-hint { display:none; }
  li { margin-bottom:5px; }
  ul { break-inside:avoid; }
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', action='store_true')
    parser.add_argument('--chrome', default=r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    args = parser.parse_args()
    html_path = REPORT.with_suffix('.html')
    document = '<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>リゾートホテル新規出店分析｜PPDAC総括レポート</title><style>' + CSS + '</style></head><body><div class="print-hint">2026年12月16日までの分析を整理した固定レポート。印刷時はA4縦。</div><main>' + render_markdown(REPORT.read_text(encoding='utf-8')) + '</main></body></html>'
    html_path.write_text(document, encoding='utf-8')
    print(f'HTML: {html_path}', flush=True)
    if args.pdf:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=args.chrome, headless=True)
            page = browser.new_page()
            page.goto(html_path.as_uri(), wait_until='load')
            page.evaluate('document.fonts.ready')
            page.pdf(path=str(REPORT.with_suffix('.pdf')), format='A4', prefer_css_page_size=True,
                     print_background=True, display_header_footer=True, outline=True, tagged=True, header_template='<span></span>',
                     footer_template='<div style="font-size:8px;color:#66766c;width:100%;text-align:right;padding:0 13mm;font-family:sans-serif;">RESORT / PPDAC REPORT　｜　<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
            browser.close()
        print(f'PDF: {REPORT.with_suffix(".pdf")}', flush=True)


if __name__ == '__main__':
    main()
