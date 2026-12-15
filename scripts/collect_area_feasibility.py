"""Collect disclosed achieved hotel rates and site-level land evidence, with durable receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
from urllib.error import URLError
from urllib.request import Request, urlopen

from pypdf import PdfReader
import pypdfium2 as pdfium

try:
    from .collect import ROOT, save_json
except ImportError:
    from collect import ROOT, save_json

SOURCES = [
    ('JHR-2025-data', 'JHR 2025年12月期 保有物件データ', 'https://www.jhrth.co.jp/file/term-fbece6506ec162937220ce3de0088f6b962ca0b9.xlsx', 'https://www.jhrth.co.jp/ja/ir/library.html', 'xlsx', '地域別の実現ADR・稼働率と開示範囲を確認。関東は成田等、沖縄は那覇を含み、房総・沖縄リゾートの価格比較へは不採用'),
    ('JHR-2025-report', 'JHR 2025年12月期 決算説明資料', 'https://www.jhrth.co.jp/file/term-12fa38e3251b4026cafca8eecc1a9333d9b6f4ea.pdf', 'https://www.jhrth.co.jp/ja/ir/library.html', 'pdf', 'ADRの定義・商品・ホテル別の運営実績を原表で照合'),
    ('JHR-2025-financial', 'JHR 2025年12月期 決算短信', 'https://www.jhrth.co.jp/file/term-765462eb8ca03d5352b9c24274dcf914f90e6b4a.pdf', 'https://www.jhrth.co.jp/ja/ir/library.html', 'pdf', '宿泊部門売上・サービス料・料飲別の定義と実績の区別'),
    ('INV-2025-data', 'インヴィンシブル2025年12月期 決算データ', 'https://www.invincible-inv.co.jp/ir/upd/Invincible_Dec2025_JPN_Data_final.xlsx', 'https://www.invincible-inv.co.jp/ir/library.html', 'xlsx', '国内リゾート物件の実現価格と稼働率。期間・対象が合うものだけ比較'),
    ('INV-2025H1-data', 'インヴィンシブル2025年6月期 決算データ', 'https://www.invincible-inv.co.jp/ir/upd/Invincible_Jun2025_JPN_Data.xlsx', 'https://www.invincible-inv.co.jp/ir/library.html', 'xlsx', 'フサキ等の1〜6月実績。下期だけを通年とせず、客室収入と室泊分母から年間を合算'),
    ('NHR-2025-hotel', '日本ホテル＆レジデンシャル投資法人2025年11月期 決算短信', 'https://nhr-reit.com/file/ir_library_term-2fe0a49e6a34e4996bcaf0531e9586c83b5f18e1.pdf', 'https://nhr-reit.com/ir/library.html', 'pdf', '君津の森の個別ADR・客室稼働率・規模・売却で途切れた期間を照合。小規模施設の実績を180室へ直結しない'),
    ('NHR-2025May-hotel', '日本ホテル＆レジデンシャル2025年5月期 決算短信', 'https://nhr-reit.com/file/news-59331f2215065ea1e63bdb08297af40323b80aa8.pdf', 'https://nhr-reit.com/', 'pdf', '君津の森の2024年6月〜2025年5月の完全な12か月。2025年暦年とは区別'),
    ('NHR-2024-filing', '日本ホテル＆レジデンシャル2024年11月期 有価証券報告書', 'https://nhr-reit.com/file/ir_library_term-dd26c2f64ca55d216876a2eb02ef4e6f30d9c1f0.pdf', 'https://nhr-reit.com/', 'pdf', '君津の森の41室・所在地と敷地を照合。建物込みの取得額を更地価格と扱わない'),
    ('OFC-2025-hotels', '沖縄振興開発金融公庫 2025年度県内主要ホテルの稼働状況', 'https://www.okinawakouko.go.jp/userfiles/files/autoupload/2026/04/1793247928.pdf', 'https://www.okinawakouko.go.jp/report/research/re002/', 'pdf', 'リゾートホテルの実現ADR・稼働率・月次季節性・標本範囲。暦年2025年とは期間が異なる'),
    ('CHIBA-2025-tourism', '千葉県2025年観光入込 速報資料', 'https://www.pref.chiba.lg.jp/kankou/press/2026/documents/r7sokuhou.pdf', 'https://www.pref.chiba.lg.jp/kankou/press/2026/r7.html', 'pdf', '県内エリアの宿泊需要と外国人需要の偏在。日帰り入込を宿泊需要に混ぜない'),
    ('LAND-EBA-index', 'エバクラコ 公開土地物件一覧', 'https://www.eba-kurako.com/category/property/land', 'https://www.eba-kurako.com/category/property/land', 'html', '価格・面積・地域が公開された土地の一次探索。売出値であり成約・取得可能性・ホテル建築可否は未確認'),
    ('LAND-SHIRAHAMA', '南房総市白浜町滝口29,861㎡ 売地掲載ページ', 'https://mapfan.com/realestate/buy-land/address/12234%3A034000/properties', 'https://mapfan.com/realestate/buy-land/address/12234%3A034000/properties', 'html', '3万㎡より小さい土地を丸めて適格扱いしない。原本を取得できなければ検索結果だけから数値を採用しない'),
    ('LAND-ISHIGAKI', '石垣市平久保38,042.03㎡ 売地掲載ページ', 'https://www.e-uchina.net/bukken/tochi/t-7987-6250610-0565/detail.html', 'https://www.e-uchina.net/bukken/tochi/t-7987-6250610-0565/detail.html', 'html', '大規模土地の売出総額と面積。全筆一括か分割可か、現況と時点を確認。ホテル建設許可の証明ではない'),
]


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ['script', 'style']:
            self.skip += 1
        if tag in ['br', 'p', 'div', 'tr', 'th', 'td', 'h1', 'h2', 'li']:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ['script', 'style']:
            self.skip = max(0, self.skip - 1)
        if tag in ['p', 'div', 'tr', 'td', 'th', 'li']:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def fetch_original(url: str, path: Path, kind: str, refresh=False):
    receipt_path = path.with_suffix('.receipt.json')
    if not refresh and path.exists() and receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt['url'] != url or receipt['sha256'] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError(f'Original differs from receipt: {path}')
        return receipt
    path.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={'User-Agent': 'ResortDemandResearch/0.4 (public source verification)'})
    transport = 'Python urllib / default certificate verification'
    try:
        with urlopen(request, timeout=45) as response:
            content = response.read()
            headers = response.headers
            final_url = response.url
    except URLError as exc:
        if os.name != 'nt' or not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        # Windows validates chains using its native certificate store; never disable TLS verification.
        temporary = path.with_suffix(path.suffix + '.download.tmp')
        literal = lambda s: "'" + str(s).replace("'", "''") + "'"
        try:
            subprocess.run(['powershell.exe', '-NoProfile', '-Command',
                            f'Invoke-WebRequest -Uri {literal(url)} -OutFile {literal(temporary)} -UseBasicParsing -ErrorAction Stop'],
                           capture_output=True, timeout=60, check=True)
            content, headers, final_url = temporary.read_bytes(), {}, url
            transport = 'Windows Invoke-WebRequest / native certificate verification'
        finally:
            temporary.unlink(missing_ok=True)
    if kind == 'pdf' and not content.startswith(b'%PDF'):
        raise ValueError('Expected PDF original')
    if kind == 'xlsx' and not content.startswith(b'PK'):
        raise ValueError('Expected Excel ZIP original')
    if kind == 'html' and not any(x in content[:4096].lower() for x in [b'<html', b'<!doctype']):
        raise ValueError('Expected HTML original')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    receipt = {'url': url, 'final_url': final_url, 'downloaded_at': datetime.now(timezone.utc).isoformat(),
               'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest(),
               'content_type': headers.get('Content-Type'), 'last_modified': headers.get('Last-Modified'), 'transport': transport}
    save_json(receipt_path, receipt)
    return receipt


def extract(source, path):
    output = ROOT / 'data/processed/area_sources'
    output.mkdir(parents=True, exist_ok=True)
    if source['format'] == 'pdf':
        reader = PdfReader(path)
        pages = []
        with pdfium.PdfDocument(path) as alternative:
            for i, page in enumerate(reader.pages):
                text = page.extract_text(extraction_mode='layout') or ''
                engine = 'pypdf layout'
                if len(re.sub(r'\s', '', text)) < 150:
                    pdf_page = alternative[i]
                    text_page = pdf_page.get_textpage()
                    try:
                        other = text_page.get_text_range()
                    finally:
                        text_page.close()
                        pdf_page.close()
                    if len(re.sub(r'\s', '', other)) > len(re.sub(r'\s', '', text)):
                        text, engine = other, 'PDFium fallback'
                pages.append({'page': i + 1, 'text': text, 'extraction_engine': engine})
        save_json(output / f'{source["source_id"]}.pages.json', pages)
        (output / f'{source["source_id"]}.txt').write_text('\n\n'.join(f'=== PDF PAGE {p["page"]} ===\n{p["text"]}' for p in pages), encoding='utf-8')
        source['pdf_page_count'] = len(pages)
    elif source['format'] == 'html':
        content = path.read_bytes()
        charset = re.search(rb'charset=["\s]*([\w-]+)', content[:8192], re.I)
        encoding = charset[1].decode('ascii') if charset else 'utf-8'
        parser = VisibleHTML()
        parser.feed(content.decode(encoding, errors='replace'))
        text = '\n'.join(line.strip() for line in unescape(''.join(parser.parts)).splitlines() if line.strip())
        (output / f'{source["source_id"]}.txt').write_text(text, encoding='utf-8')


def write_sources(catalog):
    lines = ['# 候補エリア・価格帯・用地の追加出典', '',
             '実現ADR、客室稼働率、売出価格、成約価格を区別する。原本を保存できなかった検索結果を数値データへ採用しない。', '',
             '|ID|資料・掲載元|取得状態|用途|', '|---|---|---|---|']
    for s in catalog:
        lines.append(f'|{s["source_id"]}|[{s["title"]}]({s["landing_url"]})|{s["status"]}|{s["usage"]}|')
    for s in catalog:
        lines += ['', f'## {s["source_id"]}', '', f'- 原本URL：{s["url"]}', f'- 確認日時UTC：{s["checked_at"]}']
        if s['status'] == '取得済み':
            lines += [f'- 保存先：`{s["local_path"]}`', f'- 取得日時UTC：{s["downloaded_at"]}',
                      f'- SHA-256：`{s["sha256"]}`', f'- bytes：{s["bytes"]:,}']
        else:
            lines += [f'- 未取得理由：{s["error"]}', '- 分析では未取得のまま扱う。検索スニペットの数値を補完しない。']
    lines += ['', '## 共通の比較規則', '',
              '- 補助表示の2025年広域130区分は、前段で取得済みのD1-area-2025を再利用。[原本・取得日時・SHA-256](investment_data_sources.md#d1-area-2025)。新規取得13原本とは区別し、アプリJSONのcontext_sourceに出典を保持する。',
              '- ADRは実際の宿泊部門売上÷販売客室数。予約サイトの提示額・最低価格とは別。税・サービス料・食事・集計期間を照合する。',
              '- 既存ホテルはブランド、規模、開業年、立地、価格決定が異なる。45,000円に固定した場合の稼働率を識別したものではない。',
              '- 一部ホテル・一部物件の開示標本なので、件数の多さや平均値を県の優劣へ変換しない。',
              '- 売出総額÷面積は広告単価。30,000㎡をその単価で購入できるという見積りではない。3万㎡未満・価格非公開・建物込みは条件を明示して区別。',
              '- 掲載継続・取引・まとまった有効敷地・開発許可は未確認。外部への問い合わせや交渉は行っていない。', '']
    (ROOT / 'docs/area_feasibility_sources.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--only', nargs='*')
    args = parser.parse_args()
    catalog_path = ROOT / 'data/processed/area_feasibility_catalog.json'
    prior = {s['source_id']: s for s in json.loads(catalog_path.read_text(encoding='utf-8'))} if catalog_path.exists() else {}
    for source_id, title, url, landing, kind, usage in SOURCES:
        if args.only and source_id not in args.only:
            continue
        path = ROOT / 'data/raw/area_feasibility' / f'{source_id}.{kind}'
        source = {'source_id': source_id, 'title': title, 'url': url, 'landing_url': landing, 'format': kind, 'usage': usage,
                  'checked_at': datetime.now(timezone.utc).isoformat()}
        try:
            source.update(fetch_original(url, path, kind, args.refresh))
            source['processed_at'] = source['checked_at']
            source['checked_at'] = source['downloaded_at']
            source.update(status='取得済み', local_path=path.relative_to(ROOT).as_posix())
            extract(source, path)
            print(f'{source_id}: saved {source["bytes"]:,} bytes', flush=True)
        except Exception as exc:
            source.update(status='未取得', error=f'{type(exc).__name__}: {exc}')
            print(f'{source_id}: {source["error"]}', flush=True)
        prior[source_id] = source
        save_json(catalog_path, list(prior.values()))
        write_sources(list(prior.values()))


if __name__ == '__main__':
    main()
