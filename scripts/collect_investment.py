"""Collect official land benchmark points and tourism-area reference tables."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from zipfile import ZipFile

try:
    from .collect import ROOT, download, save_json
except ImportError:
    from collect import ROOT, download, save_json

LAND_PAGE = 'https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-L01-2026.html'
AREA_URL = 'https://www.mlit.go.jp/kankocho/content/002015008.xlsx'
AREA_PAGE = 'https://www.mlit.go.jp/kankocho/tokei_hakusyo/shukuhakutokei.html'


def write_sources(catalog):
    lines = ['# 出店投資比較：追加データの取得記録', '',
             '公示価格は個別の標準地の参考値で、3万㎡の取得候補地価格ではない。都道府県平均をホテル敷地代に置き換えない。', '',
             '|ID|資料|原本・掲載元|取得日時UTC|', '|---|---|---|---|']
    for source in catalog:
        lines.append(f'|{source["source_id"]}|{source["title"]}|[原本]({source["url"]}) / [掲載元]({source["landing_url"]})|{source["downloaded_at"]}|')
    for source in catalog:
        lines += ['', f'## {source["source_id"]}', '', f'- 保存先：`{source["local_path"]}`',
                  f'- SHA-256：`{source["sha256"]}`', f'- bytes：{source["bytes"]:,}',
                  f'- 用途：{source["usage"]}']
    lines += ['', '## 抽出定義と既存データの出典', '',
              '- 全国ZIP内のGeoJSONを使用。L01_001＝市町村コード、L01_007＝年、L01_008＝円/㎡、L01_025＝所在地、L01_027＝地積㎡、L01_028＝利用現況、L01_029＝利用詳細、L01_047＝周辺利用。地図座標は経度・緯度。',
              '- ホテル等の抽出：利用現況に「旅館」、または利用詳細に「ホテル」「旅館」を含む地点。観光周辺の参考抽出は現況・詳細・周辺に「温泉・リゾート・観光・旅館・ホテル・別荘」のいずれかを含む地点。後者には住宅や店舗も含む。',
              '- 広域表：参考表1-1(年計)と1月〜12月の130エリア、参考表1-2の市町村コード・名称。全施設延べ宿泊者数と外国人延べ宿泊者数を抽出。',
              '- 2019・2023〜2025年の県別リゾート月次稼働率・利用室泊数とインバウンド証拠は、[既存の原本・PDF取得記録](inbound_data_sources.md)および[初回データ取得記録](data_sources.md)を参照。アプリJSONのsourcesにも原本の取得日時・SHA-256を統合。',
              '', '## 比較の制約', '',
              '- 地価公示は2026年1月1日時点、需要の主比較は2023〜2025年確定値。将来の取得価格・稼働率の実測ではない。',
              '- 利用現況が旅館・ホテルの地点を抽出して所在地・利用状態・地積とともに示す。都市ホテルや小規模地も含むため、県別中央値から敷地取得価格を確定しない。',
              '- 価格は円/㎡、地積は㎡。点の公示価格であり、隣接地をまとめた3万㎡の売買価格、売出し、取得可能性を示さない。',
              '- 原典：国土交通省 国土数値情報 地価公示データ（2026年版、CC BY 4.0）。このアプリ・レポートは加工結果。',
              '- 広域市町村表は全施設の補助比較。リゾートホテル・価格帯4.5万円の実績と読み替えない。', '']
    (ROOT / 'docs/investment_data_sources.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--download-only', action='store_true')
    args = parser.parse_args()
    manifest = ROOT / 'data/processed/investment_catalog.json'
    if manifest.exists() and not args.refresh:
        catalog = json.loads(manifest.read_text(encoding='utf-8'))
        land_url = next(row['url'] for row in catalog if row['source_id'] == 'L01-2026')
    else:
        with urlopen(Request(LAND_PAGE, headers={'User-Agent': 'ResortDemandResearch/0.3'}), timeout=60) as response:
            html = response.read().decode('utf-8')
        links = re.findall(r'''["']([^"'<>\s]*[/]L01-26_GML\.zip)["']''', html)
        if not links:
            raise ValueError('Verified official landing page no longer lists national L01-26_GML.zip')
        land_url = urljoin(LAND_PAGE, links[0])
    catalog = []
    for source_id, title, url, filename, landing, usage in [
        ('L01-2026', '国土数値情報 地価公示2026 全国', land_url, 'land_price_2026.zip', LAND_PAGE, '利用現況・価格・地積・所在地による個別参考地点の照合。売買価格の推定に直結させない'),
        ('D1-area-2025', '宿泊旅行統計2025 広域市町村130区分', AREA_URL, 'stay_area_2025.xlsx', AREA_PAGE, '県内の需要偏在を確認する全施設参考表'),
    ]:
        path = ROOT / 'data/raw' / filename
        catalog.append({**download(url, path, args.refresh), 'source_id': source_id, 'title': title,
                        'landing_url': landing, 'local_path': path.relative_to(ROOT).as_posix(), 'usage': usage})
        print(f'Downloaded/cached {source_id}: {url}', flush=True)
    save_json(manifest, catalog)
    write_sources(catalog)
    if args.download_only:
        return
    with ZipFile(ROOT / 'data/raw/land_price_2026.zip') as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(('.geojson', '.json')) and not name.startswith('__MACOSX')]
        if len(names) != 1:
            raise ValueError(f'Expected one national GeoJSON, got {names}')
        print('GeoJSON member:', names[0], flush=True)
        with archive.open(names[0]) as handle:
            collection = json.load(handle)
    print('Feature count:', len(collection['features']), flush=True)
    print('Property sample:', json.dumps(collection['features'][0]['properties'], ensure_ascii=False)[:2100], flush=True)
    save_json(ROOT / 'data/processed/land_2026_property_sample.json', {
        'member': names[0], 'feature_count': len(collection['features']),
        'sample_properties': collection['features'][0]['properties'],
        'use_codes': sorted({str(feature['properties'].get('L01_028')) for feature in collection['features']}),
    })
    points = []
    for feature in collection['features']:
        p = feature['properties']
        points.append({'pref_code': str(p['L01_001'])[:2], 'municipality_code': str(p['L01_001']),
                       'point_id': f'{p["L01_001"]}-{p["L01_002"]}-{p["L01_003"]}',
                       'year': p['L01_007'], 'price_yen_m2': p['L01_008'], 'area_m2': p['L01_027'],
                       'municipality_name': p['L01_024'], 'address': p['L01_025'],
                       'use_code': p['L01_028'], 'use_detail': p['L01_029'], 'neighborhood': p['L01_047'],
                       'coordinates': feature['geometry']['coordinates'], 'source_id': 'L01-2026'})
    save_json(ROOT / 'data/processed/land_2026_points.json', points)
    print(f'Saved {len(points)} reference land points', flush=True)


if __name__ == '__main__':
    main()
