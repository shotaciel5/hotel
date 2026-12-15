"""Collect continuous monthly JTA history and latest detailed provisional tables."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

import openpyxl

try:
    from .collect import ROOT, LANDING, STAY_FILES, download, number, save_json
except ImportError:
    from collect import ROOT, LANDING, STAY_FILES, download, number, save_json

PREF_NAMES = '北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 富山県 石川県 福井県 山梨県 長野県 岐阜県 静岡県 愛知県 三重県 滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県'.split()


def prefecture_rows_compatible(sheet):
    """Older files lack codes: join by exact official name, never by row position."""
    mapping = {name: f'{index:02d}' for index, name in enumerate(PREF_NAMES, 1)}
    found = {}
    for row_num, values in enumerate(sheet.iter_rows(values_only=True), 1):
        label = str(values[0] or '').strip()
        match = re.fullmatch(r'(\d{2})\s*(.+)', label)
        explicit_code, name = (match[1], match[2]) if match else (None, label)
        if name not in mapping:
            continue
        code = mapping[name]
        if explicit_code is not None and explicit_code != code:
            raise ValueError(f'Code/name mismatch in {sheet.title}: {label}')
        if code in found:
            raise ValueError(f'Duplicate prefecture in {sheet.title}: {code}')
        found[code] = (name, row_num, values)
    if len(found) != 47:
        raise ValueError(f'Expected 47 exact prefecture names in {sheet.title}, got {len(found)}')
    return found

ANNUAL_FILES = {
    2015: 'https://www.mlit.go.jp/kankocho/content/002026815.xlsx',
    2016: 'https://www.mlit.go.jp/kankocho/content/002026813.xlsx',
    2017: 'https://www.mlit.go.jp/kankocho/content/002026811.xlsx',
    2018: 'https://www.mlit.go.jp/kankocho/content/002026795.xlsx',
    2019: STAY_FILES[2019],
    2020: 'https://www.mlit.go.jp/kankocho/content/002026786.xlsx',
    2021: 'https://www.mlit.go.jp/kankocho/content/002026777.xlsx',
    2022: 'https://www.mlit.go.jp/kankocho/content/002026772.xlsx',
    2023: STAY_FILES[2023], 2024: STAY_FILES[2024], 2025: STAY_FILES[2025],
}
PROVISIONAL_FILES = {
    1: 'https://www.mlit.go.jp/kankocho/content/002026744.xlsx',
    2: 'https://www.mlit.go.jp/kankocho/content/002026742.xlsx',
    3: 'https://www.mlit.go.jp/kankocho/content/002026740.xlsx',
    4: 'https://www.mlit.go.jp/kankocho/content/002026733.xlsx',
    5: 'https://www.mlit.go.jp/kankocho/content/002026728.xlsx',
    6: 'https://www.mlit.go.jp/kankocho/content/002026747.xlsx',
    7: 'https://www.mlit.go.jp/kankocho/content/002028777.xlsx',
    8: 'https://www.mlit.go.jp/kankocho/content/002048007.xlsx',
    9: 'https://www.mlit.go.jp/kankocho/content/002048264.xlsx',
}
PDF_FILES = [
    ('D1-method-2026', 'method_2026.pdf', 'https://www.mlit.go.jp/kankocho/content/002026700.pdf',
     '2026年1月の層化基準見直し', [1], '従業者数から客室数への層化変更、都道府県別抽出率。数値系列の接続上の注意に使用。'),
    ('D1-release-202609', 'release_202609.pdf', 'https://www.mlit.go.jp/kankocho/content/002048261.pdf',
     '2026年9月第2次速報の報道発表', [1, 2, 3, 4, 5], '第2次速報の全国値・公表範囲・調査変更の注記を照合。数値の自動抽出は対応するExcelを使用。'),
]


def pdf_download(url, path, refresh):
    receipt_path = path.with_suffix('.receipt.json')
    if refresh or not path.exists():
        with urlopen(Request(url, headers={'User-Agent': 'ResortDemandResearch/0.2'}), timeout=60) as response:
            content = response.read()
        if not content.startswith(b'%PDF'):
            raise ValueError(f'Expected PDF: {url}')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        save_json(receipt_path, {'url': url, 'downloaded_at': datetime.now(timezone.utc).isoformat(),
                  'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)})
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    if receipt['url'] != url or hashlib.sha256(path.read_bytes()).hexdigest() != receipt['sha256']:
        raise ValueError(f'PDF receipt mismatch: {path}')
    return receipt


def source_catalog(refresh=False):
    catalog = []
    for year, url in ANNUAL_FILES.items():
        path = ROOT / 'data/raw' / f'stay_{year}.xlsx'
        catalog.append({**download(url, path, refresh), 'source_id': f'D1-{year}', 'year': year,
                        'title': f'宿泊旅行統計調査 {year}年 年間確定値', 'status': 'final',
                        'local_path': path.relative_to(ROOT).as_posix(), 'landing_url': LANDING,
                        'tables': ['第4表(月別)', '第7表(月別)', '第8表(月別)'],
                        'usage': '月次履歴・季節性・需要予測・供給固定シナリオ'})
        print(f'Cached/downloaded annual {year}', flush=True)
    for month, url in PROVISIONAL_FILES.items():
        path = ROOT / 'data/raw' / f'stay_2026_{month:02d}_provisional.xlsx'
        catalog.append({**download(url, path, refresh), 'source_id': f'D1-2026-{month:02d}-p2', 'year': 2026,
                        'month': month, 'title': f'宿泊旅行統計調査 2026年{month}月 第2次速報', 'status': 'provisional_2',
                        'local_path': path.relative_to(ROOT).as_posix(), 'landing_url': LANDING,
                        'tables': ['第4表', '第7表', '第8表'], 'usage': '最新月次観測値。2026年は新層化基準・速報'})
        print(f'Cached/downloaded provisional 2026-{month:02d}', flush=True)
    for source_id, filename, url, title, pages, usage in PDF_FILES:
        path = ROOT / 'data/raw' / filename
        catalog.append({**pdf_download(url, path, refresh), 'source_id': source_id, 'year': 2026,
                        'title': title, 'status': 'methodology', 'local_path': path.relative_to(ROOT).as_posix(),
                        'landing_url': LANDING, 'pages': pages, 'tables': [], 'usage': usage})
    return catalog


def find_sheet(workbook, table, month):
    target = f'第{table}表({month}月)'
    if target in workbook.sheetnames:
        return workbook[target]
    candidates = [name for name in workbook.sheetnames if name == f'第{table}表']
    if len(candidates) != 1:
        raise ValueError(f'Table {table}, month {month} not found: {workbook.sheetnames}')
    return workbook[candidates[0]]


def parse_period(workbook, source, month, missing):
    nights = find_sheet(workbook, 4, month)
    sold = find_sheet(workbook, 7, month)
    occupancy = find_sheet(workbook, 8, month)
    # Derive positions from audited header row rather than assuming old/new strata column counts.
    def norm(value):
        return str(value or '').replace('\n', '').replace(' ', '').replace('　', '')
    nights_headers = list(nights.iter_rows(min_row=5, max_row=5, values_only=True))[0]
    resorts = [i for i, value in enumerate(nights_headers) if norm(value) == 'リゾートホテル']
    if len(resorts) != 2:
        raise ValueError(f'Resort total/foreign columns not identified in {source["source_id"]}/{nights.title}')
    if '外国人' not in norm(nights.cell(4, resorts[1] - 1).value):
        # The total foreign column lies two cells before its resort type column (I vs K in old tables).
        raise ValueError(f'Foreign-group header changed in {source["source_id"]}/{nights.title}')
    resort_col, inbound_col = resorts[0], resorts[1] - 2
    foreign_resort_col = resorts[1]
    if '延べ' not in norm(nights.cell(4, 2).value) or '延べ' not in norm(nights.cell(1, 1).value):
        raise ValueError('Nights table title/unit changed')
    rows_n, rows_s, rows_o = prefecture_rows_compatible(nights), prefecture_rows_compatible(sold), prefecture_rows_compatible(occupancy)
    national = next(nights.iter_rows(min_row=7, max_row=7, values_only=True))
    label = norm(national[0])
    era = [f'平成{source["year"] - 1988}年'] if source['year'] < 2019 else (["平成31年", "令和元年", "令和1年"] if source['year'] == 2019 else [f'令和{source["year"] - 2018}年'])
    if not any(token in label for token in era) or not label.endswith(f'{month}月'):
        raise ValueError(f'Unexpected source period: {source["source_id"]}: {label}')
    for column in [1, resort_col, inbound_col, foreign_resort_col]:
        values = [entry[2][column] for entry in rows_n.values()]
        if all(isinstance(value, (int, float)) for value in values) and isinstance(national[column], (int, float)):
            if abs(sum(values) - national[column]) > 250:
                raise ValueError(f'Prefectures vs national mismatch: {source["source_id"]}/{month}/{column}')
    sold_headers = list(sold.iter_rows(min_row=5, max_row=5, values_only=True))[0]
    occ_headers = list(occupancy.iter_rows(min_row=5, max_row=5, values_only=True))[0]
    sold_resort = [i for i, value in enumerate(sold_headers) if norm(value) == 'リゾートホテル']
    occ_resort = [i for i, value in enumerate(occ_headers) if norm(value) == 'リゾートホテル']
    if len(sold_resort) != 1 or len(occ_resort) != 1 or '利用客室数' not in norm(sold.cell(1, 1).value) or '客室稼働率' not in norm(occupancy.cell(1, 1).value):
        raise ValueError('Sold-room/occupancy schema changed')
    for sheet, unit in [(nights, '人泊'), (sold, '室'), (occupancy, '％')]:
        header = ''.join(str(value or '') for value in next(sheet.iter_rows(min_row=2, max_row=2, values_only=True)))
        if unit not in header:
            raise ValueError(f'Statistical units changed: {source["source_id"]}/{sheet.title}')
    output = []
    for code in sorted(rows_n):
        name, row_num, cells = rows_n[code]
        if rows_s[code][0] != name or rows_o[code][0] != name:
            raise ValueError('Prefecture name mismatch')
        def val(values, index, sheet, row_number):
            return number(values[index], context=f'{source["local_path"]}/{sheet.title}!{openpyxl.utils.get_column_letter(index + 1)}{row_number}', missing=missing)
        total = val(cells, 1, nights, row_num)
        resort = val(cells, resort_col, nights, row_num)
        inbound = val(cells, inbound_col, nights, row_num)
        resort_inbound = val(cells, foreign_resort_col, nights, row_num)
        sold_total = val(rows_s[code][2], 1, sold, rows_s[code][1])
        sold_resort_value = val(rows_s[code][2], sold_resort[0], sold, rows_s[code][1])
        occ_total = val(rows_o[code][2], 1, occupancy, rows_o[code][1])
        occ_resort_value = val(rows_o[code][2], occ_resort[0], occupancy, rows_o[code][1])
        for whole, part in [(total, resort), (total, inbound), (resort, resort_inbound)]:
            if whole is not None and part is not None and part > whole:
                raise ValueError(f'Guest-night part > total: {source["source_id"]}/{code}')
        if any(value is not None and not 0 <= value <= 100 for value in [occ_total, occ_resort_value]):
            raise ValueError('Occupancy outside percentage range')
        output.append({'pref_code': code, 'pref_name': name, 'year': source['year'], 'month': month,
                       'period': f'{source["year"]}-{month:02d}', 'total_guest_nights': total,
                       'domestic_guest_nights': None if total is None or inbound is None else total - inbound,
                       'inbound_guest_nights': inbound, 'resort_guest_nights': resort,
                       'resort_domestic_guest_nights': None if resort is None or resort_inbound is None else resort - resort_inbound,
                       'resort_inbound_guest_nights': resort_inbound,
                       'total_sold_room_nights': sold_total, 'resort_sold_room_nights': sold_resort_value,
                       'total_occupancy': occ_total, 'resort_occupancy': occ_resort_value,
                       'status': source['status'], 'regime': 'rooms_2026' if source['year'] >= 2026 else 'employees_pre2026',
                       'source_id': source['source_id']})
    return output


def write_sources(catalog, quality=None):
    lines = ['# インバウンド深掘り：データ取得記録', '',
             '取得対象は公的統計の月次延べ宿泊者数・利用客室数・客室稼働率。原本・取得日時・SHA-256を保持する。', '',
             '| ID | 資料 | 原本 | 取得日時（UTC） | 利用状況 |', '|---|---|---|---|---|']
    for source in catalog:
        lines.append(f'| {source["source_id"]} | {source["title"]} | [原本]({source["url"]}) | {source["downloaded_at"]} | {source["usage"]} |')
    lines += ['', '## 原本の識別と抽出範囲', '']
    for source in catalog:
        lines += [f'### {source["source_id"]}', '', f'- 保存先：`{source["local_path"]}`',
                  f'- SHA-256：`{source["sha256"]}`', f'- bytes：{source["bytes"]:,}',
                  f'- 表・ページ：{", ".join(source["tables"]) if source["tables"] else "PDF p." + ", ".join(map(str, source.get("pages", [])))}', '']
    lines += ['## 母集団・単位・扱い', '',
              '- 第4表：全宿泊施設とリゾートホテルの全体・外国人延べ宿泊者数（人泊）。日本人は同表の全体−外国人。人数・入国者数ではない。',
              '- 第7表：利用客室数。月の利用客室泊数として使用。第8表：客室稼働率（%）。利用客室数÷稼働率から求める販売可能客室泊数は、丸められた率による逆算参考値。',
              '- 2015〜2025年は年間確定値の各月。2026年1〜9月は第2次速報で、後日改訂される可能性がある。',
              '- 2026年10月は第1次速報に全国集計しかなく、47県×施設区分を揃えるため採用しない。詳細な共通最終月は2026年9月。',
              '- 2026年1月から層化基準が従業者数から客室数に変更。2026年対2025年の伸びは実需の変化と調査変更の影響を分離できない。',
              '- 外国人は原則非居住者だが、施設が判断できない場合には外国籍で回答することがある。厳密な訪日客個票ではない。',
              '- 空欄・秘匿記号等はnull、原表記とセル位置は品質JSONに保存。実測0を欠測にしない。タイプ不詳を含むため施設区分合計と総数は一致しないことがある。', '',
              '- 古いExcelの県名行には都道府県コードがないため、正式な県名の完全一致でコードへ対応付ける。行順で結合しない。', '',
              '## PDFへの対応', '',
              '数値表は同じ公表に対応するExcelを取得できたため、OCRではなくExcelを抽出。PDFしかない層化見直しの説明はp.1、最新公表の注記・全国値は報道発表p.1〜5を閲覧して確認し、PDF原本も保存した。数値をPDF画像から推測して補完しない。', '',
              '## 更新', '', '`python -X utf8 scripts/collect_inbound.py` でキャッシュ利用、`--refresh` で登録済み原本を再取得。対象期間・URLはスクリプトに明記し、新しい月は公式掲載元と表構造を確認して追加する。', '']
    if quality:
        lines += ['## 今回の抽出結果', '', f'- 月次行数：{quality["monthly_rows"]:,}', f'- 最終共通月：{quality["latest_period"]}',
                  f'- 数値以外のセル：{len(quality["missing_cells"]):,}（0補完なし）', '']
    (ROOT / 'docs/inbound_data_sources.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--download-only', action='store_true')
    args = parser.parse_args()
    catalog = source_catalog(args.refresh)
    save_json(ROOT / 'data/processed/inbound_catalog.json', catalog)
    write_sources(catalog)
    if args.download_only:
        return
    monthly, missing = [], []
    for source in catalog:
        if source['status'] == 'methodology':
            continue
        workbook = openpyxl.load_workbook(ROOT / source['local_path'], read_only=True, data_only=True)
        try:
            for month in range(1, 13) if source['status'] == 'final' else [source['month']]:
                monthly.extend(parse_period(workbook, source, month, missing))
        finally:
            workbook.close()
        print(f'Parsed {source["source_id"]}', flush=True)
    monthly.sort(key=lambda row: (row['period'], row['pref_code']))
    if len({(row['period'], row['pref_code']) for row in monthly}) != len(monthly):
        raise ValueError('Duplicate monthly keys')
    quality = {'generated_at': datetime.now(timezone.utc).isoformat(), 'monthly_rows': len(monthly),
               'latest_period': monthly[-1]['period'], 'missing_cells': missing,
               'checks': ['47 prefectures per source period', 'type/group header checks', 'part <= total', 'occupancy 0..100', 'unique period/prefecture']}
    save_json(ROOT / 'data/processed/inbound_monthly.json', monthly)
    save_json(ROOT / 'data/processed/inbound_quality.json', quality)
    write_sources(catalog, quality)
    print(f'Inbound collection complete: {len(monthly):,} monthly rows, latest {quality["latest_period"]}', flush=True)


if __name__ == '__main__':
    main()
