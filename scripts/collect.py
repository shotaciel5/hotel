"""Collect and normalize JTA final annual accommodation tables. No API key needed."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
LANDING = 'https://www.mlit.go.jp/kankocho/tokei_hakusyo/shukuhakutokei.html'
STAY_FILES = {
    2019: 'https://www.mlit.go.jp/kankocho/content/002026792.xlsx',
    2023: 'https://www.mlit.go.jp/kankocho/content/002026766.xlsx',
    2024: 'https://www.mlit.go.jp/kankocho/content/002026764.xlsx',
    2025: 'https://www.mlit.go.jp/kankocho/content/002026762.xlsx',
}
TRAVEL_URL = 'https://www.mlit.go.jp/kankocho/content/002027511.xlsx'
PREF_CODES = {f'{i:02d}' for i in range(1, 48)}
MISSING_SYMBOLS = {'', '-', '―', '—', '…', '...', 'X', 'x', '＊', '*', '***', '秘匿'}


def save_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def download(url: str, path: Path, refresh: bool) -> dict:
    """Keep a durable original with its actual retrieval time and fingerprint."""
    path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path = path.with_suffix('.receipt.json')
    if refresh or not path.exists():
        for attempt in range(3):
            try:
                request = Request(url, headers={'User-Agent': 'ResortDemandResearch/0.1 (public statistics)'})
                with urlopen(request, timeout=60) as response:
                    content = response.read()
                    etag = response.headers.get('ETag')
                    last_modified = response.headers.get('Last-Modified')
                if not content.startswith(b'PK'):
                    raise ValueError(f'Expected XLSX ZIP content: {url}')
                temporary = path.with_suffix('.xlsx.tmp')
                temporary.write_bytes(content)
                temporary.replace(path)
                save_json(receipt_path, {
                    'url': url, 'downloaded_at': datetime.now(timezone.utc).isoformat(),
                    'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content),
                    'etag': etag, 'last_modified': last_modified,
                })
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt['sha256'] != digest or receipt['url'] != url:
            raise ValueError(f'Original file differs from receipt; use --refresh: {path}')
        return receipt
    # The initial structure audit also downloaded originals. Retain the file creation evidence.
    receipt = {
        'url': url, 'downloaded_at': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        'sha256': digest, 'bytes': path.stat().st_size,
        'retrieval_time_basis': 'original download file modification time (initial structure audit)',
    }
    save_json(receipt_path, receipt)
    return receipt


def number(value, *, context: str, missing: list) -> int | float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value) or value < 0:
            raise ValueError(f'Invalid nonnegative number at {context}: {value}')
        return value
    if value is None or str(value).strip() in MISSING_SYMBOLS:
        missing.append({'cell': context, 'symbol': value, 'treatment': 'null; never filled with zero'})
        return None
    raise ValueError(f'Unrecognized statistical cell at {context}: {value!r}')


def prefecture_rows(sheet) -> dict:
    found = {}
    for row_number, row in enumerate(sheet.iter_rows(values_only=True), 1):
        match = re.fullmatch(r'\s*(\d{2})(.+?[都道府県])\s*', str(row[0] or ''))
        if match and match[1] in PREF_CODES:
            if match[1] in found:
                raise ValueError(f'Duplicate prefecture in {sheet.title}: {match[1]}')
            found[match[1]] = (match[2], row_number, row)
    if set(found) != PREF_CODES:
        raise ValueError(f'Expected 47 prefectures in {sheet.title}; got {len(found)}')
    return found


def parse_stay(path: Path, year: int) -> tuple[list, list, list]:
    annual, monthly, missing = [], [], []
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for month in [0, *range(1, 13)]:
            period = '年計' if month == 0 else f'{month}月'
            nights_sheet = workbook[f'第4表({period})']
            occupancy_sheet = workbook[f'第8表({period})']
            # Assert audited header positions so a future layout change cannot silently corrupt data.
            checks = [(nights_sheet['B4'].value, '延べ'), (nights_sheet['D5'].value, 'リゾート'),
                      (nights_sheet['I4'].value, '外国人'), (nights_sheet['K5'].value, 'リゾート'),
                      (occupancy_sheet['R5'].value, 'リゾート')]
            if not all(fragment in str(value) for value, fragment in checks):
                raise ValueError(f'Unrecognized table layout in {path.name}/{period}')
            if '人泊' not in str(nights_sheet['O2'].value) or '％' not in str(occupancy_sheet['V2'].value):
                raise ValueError(f'Unexpected units in {path.name}/{period}')
            nights_rows = prefecture_rows(nights_sheet)
            occupancy_rows = prefecture_rows(occupancy_sheet)
            national_row = next(nights_sheet.iter_rows(min_row=7, max_row=7, values_only=True))
            if '年' not in str(national_row[0]):
                raise ValueError(f'National benchmark row moved in {path.name}/{period}')
            for column in (1, 3, 8, 10):
                values = [entry[2][column] for entry in nights_rows.values()]
                if all(isinstance(v, (int, float)) for v in values) and isinstance(national_row[column], (int, float)):
                    # 47 separately rounded counts plus the national count (rounding unit: 10).
                    if abs(sum(values) - national_row[column]) > 250:
                        raise ValueError(f'Prefecture sum differs from national total: {path.name}/{period}/{column}')
            for code in sorted(PREF_CODES):
                name, row_num, cells = nights_rows[code]
                occ_name, occ_row, occ_cells = occupancy_rows[code]
                if name != occ_name:
                    raise ValueError(f'Prefecture name mismatch: {code}')
                def val(index, column):
                    return number(cells[index], context=f'{path.name}/{nights_sheet.title}!{column}{row_num}', missing=missing)
                total, resort, inbound, resort_inbound = val(1, 'B'), val(3, 'D'), val(8, 'I'), val(10, 'K')
                occupancy = number(occ_cells[17], context=f'{path.name}/{occupancy_sheet.title}!R{occ_row}', missing=missing)
                if occupancy is not None and occupancy > 100:
                    raise ValueError(f'Occupancy >100: {code}/{year}/{month}')
                for whole, part in ((total, inbound), (total, resort), (resort, resort_inbound)):
                    if whole is not None and part is not None and part > whole:
                        raise ValueError(f'Part exceeds total: {code}/{year}/{month}')
                row = {
                    'pref_code': code, 'pref_name': name, 'year': year,
                    'total_guest_nights': total, 'resort_guest_nights': resort,
                    'domestic_guest_nights': total - inbound if total is not None and inbound is not None else None,
                    'inbound_guest_nights': inbound,
                    'resort_domestic_guest_nights': resort - resort_inbound if resort is not None and resort_inbound is not None else None,
                    'resort_inbound_guest_nights': resort_inbound,
                    'source_id': f'D1-{year}',
                }
                if month:
                    row.update(month=month, resort_occupancy=occupancy)
                    monthly.append(row)
                else:
                    row['annual_resort_occupancy'] = occupancy
                    annual.append(row)
    finally:
        workbook.close()
    return annual, monthly, missing


def write_source_markdown(catalog: list):
    lines = [
        '# データ取得記録', '',
        'このファイルは `python scripts/collect.py` が取得実績から生成する。計画段階の出典一覧とは区別する。', '',
        '## 取得済みファイル', '',
        '| ID | 統計・対象年 | 原本Excel | 取得日時（UTC） | 用途 |',
        '|---|---|---|---|---|',
    ]
    for source in catalog:
        lines.append(f"| {source['source_id']} | {source['title']} | [Excel]({source['url']}) / [掲載元]({source['landing_url']}) | {source['downloaded_at']} | {source['usage']} |")
    lines += ['', '## 原本・抽出位置・定義', '']
    for source in catalog:
        lines += [f"### {source['source_id']}", '', f"- 保存先：`{source['local_path']}`", f"- SHA-256：`{source['sha256']}`", f"- ファイルサイズ：{source['bytes']:,} bytes", f"- 表：{'、'.join(source['tables'])}", f"- 観測対象：{source['definition']}", f"- 単位：{source['unit']}", f"- 制約：{' / '.join(source['limitations'])}", '']
    lines += [
        'D1の各年・月の「第4表」B列＝全施設延べ宿泊者数、D列＝リゾートホテル延べ宿泊者数、I列＝全施設外国人延べ宿泊者数、K列＝リゾートホテル外国人延べ宿泊者数。',
        '「第8表」R列＝リゾートホテル客室稼働率。県名を含む01〜47のコード行だけを抽出し、全国・運輸局行は県ランキングに含めない。', '',
        '日本人宿泊者数は同じ表・期間・施設範囲の延べ宿泊者数から外国人延べ宿泊者数を差し引く。旅館はリゾートホテル区分に含めない。', '',
        '## 欠測と更新', '',
        '- 原本の数値0は0として保持する。空欄・`-`・秘匿等の記号はnullとし、原表記とセル位置を `data/processed/quality_report.json` に保持する。記号を需要ゼロと解釈しない。',
        '- 年間稼働率は「第8表(年計)」の公式値を使用し、月次率を平均して年間値にしない。',
        '- 確定値でも修正されうる。通常は保存済み原本を再利用し、`python scripts/collect.py --refresh` で公式ファイルを再取得する。取得時刻・ハッシュを更新し、出力を再生成する。',
        '- この第一段階のデータセットでは2026年の速報を含めない。追加の[インバウンド分析](inbound_data_sources.md)では速報を別途取得し、基準変更を明示して扱う。',
        '- 年次成長は供給・分類・標本誤差・物価・外的ショック等の影響を含む観測値。ホテル新設効果や構造的な成長の因果推定ではない。', '',
        '## 次段階で必要なデータ', '',
        '| 仮説 | 追加収集と照合条件 | 状態 |',
        '|---|---|---|',
        '| H2 | 自治体D3等の同一母集団の宿泊旅行者数・日帰り旅行者数（人回） | 未取得 |',
        '| H3 | D4人口メッシュ・D5目的別OD・D6交通ネットワーク。時間圏計算と旅客目的の確認 | 未取得 |',
        '| H4・H7 | D6/D10資源GIS、地域属性アンケート。観測年と地域単位の統一 | 未取得 |',
        '| H5 | 宿泊旅行者に限定した費目別支出と対応する泊数。D2参考表の単価をADRに転用しない | 適合表を追加探索 |',
        '| H8 | 同一条件・共通アンカー付きTrends。別取得の0〜100を横比較しない | 未取得 |',
        '| H10 | D12将来人口×D5発地OD×旅行頻度。今回は過去実績の比較のみ | 未取得 |', '',
        '公開元の利用条件・引用表示は再配布時に再確認する。今回のローカルアプリは観光庁「宿泊旅行統計調査」を出典表示し、加工結果であることを明示する。', '',
    ]
    (ROOT / 'docs' / 'data_sources.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Download current official versions instead of cache')
    args = parser.parse_args()
    annual, monthly, missing, catalog = [], [], [], []
    for year, url in STAY_FILES.items():
        path = ROOT / 'data' / 'raw' / f'stay_{year}.xlsx'
        receipt = download(url, path, args.refresh)
        year_rows, month_rows, year_missing = parse_stay(path, year)
        annual.extend(year_rows)
        monthly.extend(month_rows)
        missing.extend(year_missing)
        catalog.append({
            **receipt, 'source_id': f'D1-{year}', 'title': f'宿泊旅行統計調査 {year}年 年間確定値',
            'year': year, 'landing_url': LANDING, 'local_path': path.relative_to(ROOT).as_posix(),
            'tables': ['第4表(年計)', '第4表(1月〜12月)', '第8表(年計)', '第8表(1月〜12月)'],
            'usage': '分析・可視化に使用', 'definition': '都道府県×年/月×全施設/リゾートホテル、全体/外国人の延べ宿泊者数およびリゾート客室稼働率',
            'unit': '延べ宿泊者数：人泊、客室稼働率：%',
            'limitations': ['施設タイプ不詳を含む全施設総数とタイプ別合計は一致しない場合がある', '供給・施設構成の影響を含む', '地域実績は新設ホテル実績ではない', '外国人区分は原統計の定義に従い、訪日客だけを厳密に識別した個票ではない'],
        })
        print(f'{year}: {len(year_rows)} annual / {len(month_rows)} monthly / {len(year_missing)} nonnumeric cells', flush=True)
    travel_path = ROOT / 'data' / 'raw' / 'travel_2025.xlsx'
    travel_receipt = download(TRAVEL_URL, travel_path, args.refresh)
    catalog.append({
        **travel_receipt, 'source_id': 'D2-2025-reference', 'title': '旅行・観光消費動向調査 2025年 都道府県別参考集計',
        'year': 2025, 'landing_url': 'https://www.mlit.go.jp/kankocho/tokei_hakusyo/shohidoko.html',
        'local_path': travel_path.relative_to(ROOT).as_posix(), 'tables': ['表2-1', '表2-2', '表2-3'],
        'usage': '取得・表章確認済み。今回の指標計算には不使用',
        'definition': '日本人・観光レクリエーション目的の都道府県別訪問者数・費目別消費。宿泊客と日帰り客を含む',
        'unit': '訪問者数：万人、消費単価：万円/人、消費額：億円',
        'limitations': ['表2-1注1・2は宿泊客・日帰り客を含むと明記', '宿泊旅行限定の単価・泊数ではない', 'H2転換率・H5宿泊旅行費やADRの分母に使わない'],
    })
    for filename, value in [('prefecture_year.json', annual), ('prefecture_month.json', monthly), ('data_catalog.json', catalog)]:
        save_json(ROOT / 'data' / 'processed' / filename, value)
    save_json(ROOT / 'data' / 'processed' / 'quality_report.json', {
        'generated_at': datetime.now(timezone.utc).isoformat(), 'annual_rows': len(annual),
        'monthly_rows': len(monthly), 'missing_cells': missing,
        'quality_checks': ['47 prefectures per sheet', 'audited column headers and units', 'nonnegative values', 'occupancy 0..100', 'part <= total', 'prefecture sum vs official national count (rounding tolerance 250 person-nights)', 'original SHA-256 receipts'],
    })
    write_source_markdown(catalog)


if __name__ == '__main__':
    main()
