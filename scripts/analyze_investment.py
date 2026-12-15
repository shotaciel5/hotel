"""Decision-led comparison under the user's fixed 180-room project conditions."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import json
import math
import re
from statistics import fmean, median

import openpyxl

try:
    from .collect import ROOT, save_json
    from .analyze import write_csv
    from .collect_inbound import PREF_NAMES
except ImportError:
    from collect import ROOT, save_json
    from analyze import write_csv
    from collect_inbound import PREF_NAMES

PROJECT = {'rooms': 180, 'area_m2': 30000, 'construction_yen_per_room': 50000000,
           'adr_yen_per_roomnight': 45000, 'operating_cost_ratio': 0.65, 'days': 365,
           'corporate_capital_yen': 3000000000, 'employees': 2500, 'existing_properties': 40,
           'target_return_status': '未定。表示利回りは会社目標ではなく比較用の仮定。',
           'price_unit_confirmed': '1室1泊45,000円（ユーザー確認済み）'}
LAND_GRID = [10000, 30000, 50000, 100000, 200000]
RETURN_GRID = [4, 6, 8, 10]


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_occupancy(value):
    if not finite(value) or not 0 <= value <= 100:
        raise ValueError('Occupancy must be a percentage in 0..100')


def maximum_revenue():
    return PROJECT['rooms'] * PROJECT['days'] * PROJECT['adr_yen_per_roomnight']


def financials(occupancy_pct, land_yen_m2):
    validate_occupancy(occupancy_pct)
    if not finite(land_yen_m2) or land_yen_m2 < 0:
        raise ValueError('Land scenario price must be nonnegative')
    construction = PROJECT['rooms'] * PROJECT['construction_yen_per_room']
    land = PROJECT['area_m2'] * land_yen_m2
    revenue = maximum_revenue() * occupancy_pct / 100
    operating_cost = revenue * PROJECT['operating_cost_ratio']
    profit = revenue - operating_cost
    investment = construction + land
    return {'occupancy_pct': occupancy_pct, 'land_yen_m2': land_yen_m2,
            'construction_yen': construction, 'land_cost_yen': land, 'investment_yen': investment,
            'revenue_yen': revenue, 'operating_cost_yen': operating_cost, 'specified_cost_profit_yen': profit,
            'simple_yield_pct': profit / investment * 100,
            'simple_payback_years': investment / profit if profit > 0 else None}


def required_occupancy(land_yen_m2, return_pct):
    if not finite(return_pct) or return_pct <= 0:
        raise ValueError('Illustrative return must be positive')
    investment = financials(0, land_yen_m2)['investment_yen']
    return investment * return_pct / 100 / (maximum_revenue() * (1 - PROJECT['operating_cost_ratio'])) * 100


def land_ceiling(occupancy_pct, return_pct):
    if not finite(return_pct) or return_pct <= 0:
        raise ValueError('Illustrative return must be positive')
    profit = financials(occupancy_pct, 0)['specified_cost_profit_yen']
    construction = PROJECT['rooms'] * PROJECT['construction_yen_per_room']
    # Keep negative results: these mean even free land misses the chosen return.
    return (profit / (return_pct / 100) - construction) / PROJECT['area_m2']


def equal_yield_land(occupancy_a, land_a, occupancy_b):
    validate_occupancy(occupancy_b)
    a = financials(occupancy_a, land_a)
    if a['specified_cost_profit_yen'] <= 0:
        return None
    profit_b = financials(occupancy_b, 0)['specified_cost_profit_yen']
    return (profit_b / a['specified_cost_profit_yen'] * a['investment_yen'] - a['construction_yen']) / PROJECT['area_m2']


def weighted_occupancy(rows):
    if len(rows) != 12 or {row['month'] for row in rows} != set(range(1, 13)):
        return None
    if any(row.get('resort_occupancy') is None for row in rows):
        return None
    for row in rows:
        validate_occupancy(row['resort_occupancy'])
    counts = [calendar.monthrange(row['year'], row['month'])[1] for row in rows]
    return sum(day * row['resort_occupancy'] for day, row in zip(counts, rows)) / sum(counts)


def nondominated(rows, fields):
    usable = [row for row in rows if all(row.get(field) is not None for field in fields)]
    return [row['pref_code'] for row in usable if not any(
        all(other[field] >= row[field] for field in fields) and any(other[field] > row[field] for field in fields)
        for other in usable)]


def hospitality(point):
    return '旅館' in str(point['use_code']) or bool(re.search('ホテル|旅館', str(point['use_detail'])))


def tourism_context(point):
    text = ' '.join(str(point[key]) for key in ['use_code', 'use_detail', 'neighborhood'])
    return any(word in text for word in ['温泉', 'リゾート', '観光', '旅館', 'ホテル', '別荘'])


def parse_areas():
    workbook = openpyxl.load_workbook(ROOT / 'data/raw/stay_area_2025.xlsx', read_only=True, data_only=True)
    try:
        definitions = defaultdict(list)
        for row in workbook['参考表1-2'].iter_rows(min_row=5, values_only=True):
            if isinstance(row[0], (int, float)) and row[3] and row[4]:
                key = str(row[4])
                city = {'municipality_code': f'{int(row[2]):05d}', 'name': row[3]}
                definitions[key].append(city)
                # Parentheses sometimes describe an area and sometimes are its name.
                if '（' in key:
                    definitions[key.split('（')[0]].append(city)
        output = []
        for month in [0, *range(1, 13)]:
            period = '年計' if month == 0 else f'{month}月'
            sheet = workbook[f'参考表1-1({period})']
            seen = set()
            for row in sheet.iter_rows(values_only=True):
                match = re.fullmatch(r'\s*(\d{2,3})(.+)', str(row[0] or ''))
                if not match or not 1 <= int(match[1]) <= 130:
                    continue
                label = match[2].strip()
                prefecture = next((name for name in PREF_NAMES if label.startswith(name)), None)
                if prefecture is None:
                    raise ValueError(f'Unrecognized area/prefecture: {label}')
                area_id = f'{int(match[1]):03d}'
                if area_id in seen:
                    raise ValueError(f'Duplicate area: {period}/{area_id}')
                if not definitions.get(label):
                    raise ValueError(f'Area has no municipality definition: {label}')
                seen.add(area_id)
                def statistical_value(value):
                    if value is None or str(value).strip() in ['-', 'X', 'x', '…', '']:
                        return None
                    if not finite(value) or value < 0:
                        raise ValueError(f'Invalid area count: {value}')
                    return value
                output.append({'area_id': area_id, 'area_name': label, 'pref_code': f'{PREF_NAMES.index(prefecture)+1:02d}',
                               'year': 2025, 'month': month, 'total_guest_nights': statistical_value(row[1]),
                               'inbound_guest_nights': statistical_value(row[2]),
                               'municipalities': definitions.get(label, []), 'source_id': 'D1-area-2025',
                               'facility_scope': '全施設。リゾート限定・4.5万円帯ではない'})
            if len(seen) != 130:
                raise ValueError(f'Expected 130 areas in {period}, got {len(seen)}')
    finally:
        workbook.close()
    annual = [row for row in output if row['month'] == 0]
    for pref in {row['pref_code'] for row in annual}:
        total = sum(row['total_guest_nights'] for row in annual if row['pref_code'] == pref and row['total_guest_nights'] is not None)
        for row in annual:
            if row['pref_code'] == pref:
                row['share_of_pref_all_facility_pct'] = row['total_guest_nights'] / total * 100 if total and row['total_guest_nights'] is not None else None
    return output


def build_comparison(monthly, annual, land_points, areas, catalog):
    lookup = {(row['pref_code'], row['year']): row for row in annual}
    groups = defaultdict(list)
    for row in monthly:
        if row['year'] in [2019, 2023, 2024, 2025]:
            groups[(row['pref_code'], row['year'])].append(row)
    metrics, history, monthly_output = [], [], []
    for index, name in enumerate(PREF_NAMES, 1):
        code = f'{index:02d}'
        for year in [2019, 2023, 2024, 2025]:
            values = sorted(groups[(code, year)], key=lambda row: row['month'])
            reference = weighted_occupancy(values)
            rates = [row['resort_occupancy'] for row in values if row['resort_occupancy'] is not None]
            market = sum(row['resort_sold_room_nights'] for row in values) if all(row['resort_sold_room_nights'] is not None for row in values) else None
            item = {'pref_code': code, 'pref_name': name, 'year': year, 'reference_occupancy_pct': reference,
                    'official_annual_occupancy_pct': lookup[(code, year)]['annual_resort_occupancy'],
                    'low3_occupancy_pct': fmean(sorted(rates)[:3]) if len(rates) == 12 else None,
                    'high3_occupancy_pct': fmean(sorted(rates)[-3:]) if len(rates) == 12 else None,
                    'resort_sold_room_nights': market,
                    'required_market_share_at_70_pct': PROJECT['rooms'] * PROJECT['days'] * 0.7 / market * 100 if market else None}
            history.append(item)
            monthly_output.extend({'pref_code': code, 'year': year, 'month': row['month'], 'reference_occupancy_pct': row['resort_occupancy'],
                                   'resort_sold_room_nights': row['resort_sold_room_nights']} for row in values)
        recent = [row for row in history if row['pref_code'] == code and row['year'] in [2023, 2024, 2025]]
        current = next(row for row in recent if row['year'] == 2025)
        weighted_values = [row['reference_occupancy_pct'] for row in recent if row['reference_occupancy_pct'] is not None]
        points = [point for point in land_points if point['pref_code'] == code and tourism_context(point)]
        h_points = [point for point in points if hospitality(point)]
        item = {**current, 'reference_low_2023to2025_pct': min(weighted_values) if len(weighted_values) == 3 else None,
                'reference_high_2023to2025_pct': max(weighted_values) if len(weighted_values) == 3 else None,
                'reference_median_2023to2025_pct': median(weighted_values) if len(weighted_values) == 3 else None,
                'tourism_land_point_count': len(points), 'hospitality_land_point_count': len(h_points),
                'hospitality_large_land_point_count': sum(point['area_m2'] >= 10000 for point in h_points),
                'site_price_status': '3万㎡の取得候補地価格は未確定。県平均・地点中央値で代入しない。',
                'land_ceilings': {str(rate): land_ceiling(current['reference_occupancy_pct'], rate) if current['reference_occupancy_pct'] is not None else None for rate in RETURN_GRID},
                'land_price_scenarios': [financials(current['reference_occupancy_pct'], price) for price in LAND_GRID] if current['reference_occupancy_pct'] is not None else []}
        metrics.append(item)
    frontier = nondominated(metrics, ['reference_occupancy_pct', 'low3_occupancy_pct', 'resort_sold_room_nights'])
    for row in metrics:
        row['demand_frontier'] = row['pref_code'] in frontier
    selected_points = [point for point in land_points if tourism_context(point)]
    hospitality_points = [point for point in land_points if hospitality(point)]
    return {'meta': {'generated_at': datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
                     'baseline_year': 2025, 'reference_years': [2019, 2023, 2024, 2025], 'status': '一次選定。商品価格帯と候補地は未検証。',
                     'demand_frontier': frontier, 'analysis_version': '3.0.0'},
            'project': PROJECT, 'land_grid': LAND_GRID, 'return_grid': RETURN_GRID,
            'metrics': metrics, 'history': history, 'monthly': monthly_output,
            'areas': [row for row in areas if row['month'] == 0],
            'area_monthly': [{key: row[key] for key in ['area_id', 'month', 'total_guest_nights', 'inbound_guest_nights']} for row in areas if row['month']],
            'land_reference_points': selected_points,
            'land_audit': {'all_point_count': len(land_points), 'hospitality_count': len(hospitality_points),
                           'hospitality_pref_count': len({point['pref_code'] for point in hospitality_points}),
                           'hospitality_area_ge10000_count': sum(point['area_m2'] >= 10000 for point in hospitality_points),
                           'tourism_context_count': len(selected_points),
                           'tourism_area_ge10000_count': sum(point['area_m2'] >= 10000 for point in selected_points),
                           'conclusion': '3万㎡の候補地購入価格を代表する標本ではない。地点値は補助照合、主比較は許容地価・逆転条件。'},
            'sources': catalog, 'economic_cases': [financials(occ, price) for occ in [50, 60, 70, 80, 100] for price in LAND_GRID],
            'decision_rules': [
                {'question': '180室の需要規模', 'evidence': 'リゾート利用室泊数', 'comparison': '同一稼働目標の必要室泊÷現存市場。率だけ高く小さい市場を区別。', 'limit': '低い獲得比率でも取得可能性・価格帯適合は未証明。'},
                {'question': '通年の利用と下振れ', 'evidence': '2023〜2025年の月次率・2019年参考', 'comparison': '年参照率・低い3か月・3年の低位実績を別々に比較。', 'limit': '同じ年稼働率なら季節配分だけで年間利益は増えない。'},
                {'question': '稼働差と地価差の交換条件', 'evidence': '180室・45,000円・費用65%・建設90億円', 'comparison': '利益と投資額から許容地価・必要稼働率・2県の同利回り境界を逆算。', 'limit': '比較利回りは会社の正式目標ではない。'},
                {'question': '本商品の立地と価格の妥当性', 'evidence': '広域130区分・公示地価の用途と地積', 'comparison': '県の実績を候補エリアに流用せず、3ha・4.5万円帯の証拠を確認。', 'limit': '現状の県平均と公示地点ではこの条件を確定できない。'},
            ]}


def format_num(value, digits=1):
    return '未確定・算出不可' if value is None else f'{value:,.{digits}f}'


def write_report(data):
    lines = ['# 180室リゾート：県選定に向けた投資・需要比較', '',
             f'生成：{data["meta"]["generated_at"]}。条件は[課題設定](project_brief.md)のユーザー確認済み条件を使用。', '',
             '## 1. 目的から逆算した判断', '',
             '自然・食・文化を宿泊体験にする180室の新規リゾートについて、同じ建設費・単価・費用率の下で、需要規模・通年性・土地取得条件を比較する。時系列予測の成長率が最大の県を選ぶ課題ではない。', '',
             '売上＝29.565億円×稼働率、指定運営費控除後利益＝10.34775億円×稼働率。建設費90億円、土地代＝30,000㎡×円/㎡。利回りはこの利益÷（建設費＋土地代）、単純回収はその逆数。純利益・CF・IRRではない。', '',
             '**年間稼働率が同じなら、季節配分だけでは年間利益は変わらない。** 通年性は下振れリスクと企業の強みに関する別の判断軸。65%比例費用から固定費による営業損益分岐を算出しない。', '',
             '## 2. 比較方法と価格の適合性', '',
             '- 2025年月次の県別リゾート稼働率を、固定180室の各月にそのまま当てる参照ケース。年参照率は月の日数で加重。公式年間率は別欄で保持する。',
             '- 2023〜2025年の低い年と2019年を補足する。ホテル新設・45,000円の商品・会社の強みの実績を学習した予測ではない。',
             '- 全県に同じ仮定の地価を与えた比較で稼働率差を確認し、個別候補地が出た時点で県ごとに価格を入れる。県平均を自動代入しない。',
             '- 稼働水準・低3か月・市場室泊数の3軸で、別県に全て劣るものを需要面の第一優先から外す。この比較は任意ウェイトの総合点ではなく、地価を含む最終的な優劣でもない。', '',
             f'地価公示{data["land_audit"]["all_point_count"]:,}地点を取得したが、旅館・ホテル利用は{data["land_audit"]["hospitality_count"]}件（{data["land_audit"]["hospitality_pref_count"]}県）、1万㎡以上は{data["land_audit"]["hospitality_area_ge10000_count"]}件。3万㎡の取得価格を代表しないため、地価データで埋めた全国ROI順位は作らない。', '',
             '## 3. 収益境界', '',
             '|参照稼働率|売上 億円|指定費用控除後利益 億円|6%を満たす許容地価 円/㎡|', '|---:|---:|---:|---:|']
    for occ in [50, 60, 70, 80, 100]:
        f = financials(occ, 0)
        lines.append(f'|{occ}%|{f["revenue_yen"]/1e8:.3f}|{f["specified_cost_profit_yen"]/1e8:.3f}|{land_ceiling(occ,6):,.0f}|')
    lines += ['', '6%は比較例で、会社の投資目標は未定。負の許容地価は土地0円でもこの比較利回りに届かないことを示す。', '',
              f'稼働率1ポイントは利益{maximum_revenue() * (1-PROJECT["operating_cost_ratio"]) / 100 / 1e8:.5f}億円/年に相当。6%比較なら地価約{(land_ceiling(71,6)-land_ceiling(70,6)):,.0f}円/㎡の差と交換できる。', '',
              '## 4. 47県の比較', '',
              '稼働水準の高い順。県の月次率を当てた参照ケースであり、新設ホテルの稼働率の点予測や確定した投資順位ではない。市場獲得比率は70%稼働に必要な45,990室泊÷既存リゾート利用室泊数。', '',
              '|県|固定180室の年参照率|公式年間率|低3か月率|3年の低位年参照率|70%目標の市場獲得比率|6%許容地価 円/㎡|需要面で非劣位|', '|---|---:|---:|---:|---:|---:|---:|---|']
    for row in sorted(data['metrics'], key=lambda row: -(row['reference_occupancy_pct'] or 0)):
        lines.append(f'|{row["pref_name"]}|{format_num(row["reference_occupancy_pct"])}%|{format_num(row["official_annual_occupancy_pct"])}%|{format_num(row["low3_occupancy_pct"])}%|{format_num(row["reference_low_2023to2025_pct"])}%|{format_num(row["required_market_share_at_70_pct"],2)}%|{format_num(row["land_ceilings"]["6"],0)}|{"非劣位" if row["demand_frontier"] else "他県に需要指標で劣後"}|')
    front = [row for row in data['metrics'] if row['demand_frontier']]
    lines += ['', '## 5. 一次候補の意味と反証条件', '',
              f'需要面3軸で他県に全て劣らないのは、{"・".join(row["pref_name"] for row in front)}。まずこの県を比較の基準に置く。ただし地価と体験型商品の立地を未評価なので、最終候補県の決定とはしない。', '',
              '- 千葉：県の高いリゾート稼働率を房総の個別立地に流用できない。全施設の需要分布で北西・北東と内房・外房を分け、自然・食・文化を泊まる体験にする地域の実績を別に確認する。',
              '- 沖縄：市場規模と通年性を併せて確認する基準候補。北部・中部・南部・石垣宮古を分ける。県内の別エリアの需要や土地価格を混ぜない。',
              '- 山梨・大分等は、低い地価で稼働差を相殺するケースと体験商品への適合を確認する比較対象。会社の実力による稼働上乗せは自動付与せず、必要上乗せ幅として提示する。', '',
              '県内広域エリアの年次全施設人泊：', '', '|県|広域エリア|全施設人泊|県内全施設構成比|', '|---|---|---:|---:|']
    for row in data['areas']:
        if row['pref_code'] in ['12','47','19','44']:
            lines.append(f'|{PREF_NAMES[int(row["pref_code"])-1]}|{row["area_name"]}|{format_num(row["total_guest_nights"],0)}|{format_num(row["share_of_pref_all_facility_pct"])}%|')
    lines += ['', '上表は全施設であり、エリアのリゾート稼働率や45,000円帯の需要ではない。構成比は同じ参考表の県内エリア合計を分母とし、別表の県数値との丸め差を混ぜない。', '',
              '## 6. 選定前に確認する論点', '',
              '1. 同価格帯・180室の需要を獲得できるか。公開統計の全価格帯の稼働率だけでは識別できない。',
              '2. 目標利回り・単純回収年数の経営基準。未定のまま6%に合格したと結論しない。',
              '3. 候補エリア内の3万㎡のまとまった土地の取得条件。公示価格の点を3haの見積りにしない。',
              '4. 会社の通年運営能力が地域参照率よりどれだけ上乗せするか。内部実績がないので効果量を推定していない。', '',
              '## 再現・出典', '', '[課題設定と比較理由](project_brief.md) / [追加原本の出典](investment_data_sources.md)。', '',
              '`python -X utf8 scripts/collect_investment.py` → `python -X utf8 scripts/analyze_investment.py`。既存の宿泊統計は`data/processed/`の出典IDで追跡する。', '']
    fastest = max((r for r in data['metrics'] if r['inbound_evidence']['forecast_comparable_growth_pct'] is not None),
                  key=lambda r: r['inbound_evidence']['forecast_comparable_growth_pct'])
    lines += ['## 7. 先行するインバウンド仮説を、今回の目的に照らして検証', '',
              '|問い・根拠|合理的な比較|確認できたこと・判断|', '|---|---|---|',
              '|外国人は通年安定しているか：グラフ上の見かけ|同じ2025年・リゾート・日数調整後CVで国内と外国人を比較|外国人CVが小さいのは11/47県。一般的な安定性仮説は支持しない|',
              '|外国人は閑散期を補うか：運営の強みと接続|国内だけと合計の相対CVを比較、国内閑散3か月への外国人の配分を併記|合計CV縮小は42/47県。ただし同じ年間稼働なら今回の費用式の年間利益は不変|',
              '|成長する県ほど新設ホテルに有利か：将来需要仮説|県別成長見通しだけでなく、現稼働・必要室泊・投資利回りの必要稼働差を照合|外国人人泊から自社室泊への獲得比率は未推計。成長率から新設稼働へ直結できない|',
              '|高稼働県を選べばよいか：共通事業条件|同じ地価なら高稼働が高利益。異なる地価では同利回り境界を比較|需要非劣位2県を基準とするが、安い候補地を得る他県が上回る条件も残す|', '',
              f'成長率だけで選ぶ場合の反例確認：条件付き成長見通しが最大なのは{fastest["pref_name"]}（2027年1〜9月／2026年同期間 {format_num(fastest["inbound_evidence"]["forecast_comparable_growth_pct"])}%、過去検証WAPE {format_num(fastest["inbound_evidence"]["forecast_wape_pct"])}%）。一方、同県の年参照稼働率は{format_num(fastest["reference_occupancy_pct"])}%。仮定地価5万円/㎡・比較利回り6%に必要な稼働率は{required_occupancy(50000,6):.1f}%で、差は{required_occupancy(50000,6)-fastest["reference_occupancy_pct"]:.1f}ポイント。成長見通しが大きいだけではこの差を埋める証明にならない。', '',
              '需要非劣位2県と上記の成長率最大県を、同じケースで照合する（重複は除く）：', '',
              '|県|年参照率|外国人の条件付き増減見通し|WAPE|国内閑散3か月への外国人配分|合計CV減少率|地価5万円/㎡の単純利回り|', '|---|---:|---:|---:|---:|---:|---:|']
    example_codes = {r['pref_code'] for r in data['metrics'] if r['demand_frontier']} | {fastest['pref_code']}
    for row in data['metrics']:
        if row['pref_code'] in example_codes:
            e = row['inbound_evidence']
            lines.append(f'|{row["pref_name"]}|{format_num(row["reference_occupancy_pct"])}%|{format_num(e["forecast_comparable_growth_pct"])}%|{format_num(e["forecast_wape_pct"])}%|{format_num(e["foreign_share_in_domestic_low3_pct"])}%|{format_num(e["combined_cv_reduction_pct"])}%|{financials(row["reference_occupancy_pct"],50000)["simple_yield_pct"]:.2f}%|')
    lines += ['', '予測は条件付きの地域人泊で、調査変更後の観測は9か月。WAPEは過去の検証誤差であり将来の誤差上限ではない。[詳細な方法・全県結果](inbound_analysis.md) / [既存宿泊統計の原本記録](inbound_data_sources.md)。', '']
    (ROOT / 'docs/investment_analysis.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    def load(name):
        return json.loads((ROOT / 'data/processed' / name).read_text(encoding='utf-8'))
    land = load('land_2026_points.json')
    if len({point['point_id'] for point in land}) != len(land) or {point['pref_code'] for point in land} != {f'{code:02d}' for code in range(1,48)}:
        raise ValueError('Land point keys or prefecture coverage invalid')
    if any(point['year'] != 2026 or not finite(point['price_yen_m2']) or point['price_yen_m2'] <= 0 for point in land):
        raise ValueError('Land reference year or numeric price invalid')
    areas = parse_areas()
    data = build_comparison(load('inbound_monthly.json'), load('prefecture_year.json'), land, areas, load('investment_catalog.json'))
    inbound = json.loads((ROOT / 'public/data/inbound.json').read_text(encoding='utf-8'))
    for row in data['metrics']:
        evidence = next(item for item in inbound['metrics'] if item['pref_code'] == row['pref_code'] and item['scope'] == 'resort')
        row['inbound_evidence'] = {key: evidence[key] for key in [
            'inbound_2025', 'actual_growth_2025_pct', 'combined_cv_reduction_pct',
            'inbound_to_domestic_cv', 'foreign_share_in_domestic_low3_pct',
            'forecast_comparable_growth_pct', 'forecast_wape_pct']}
    data['sources'] += inbound['sources']
    save_json(ROOT / 'public/data/investment.json', data)
    write_csv(ROOT / 'public/data/investment_metrics.csv', [
        {**{key:value for key,value in row.items() if not isinstance(value,(list,dict))},
         **{f'land_ceiling_return_{rate}_yen_m2': value for rate,value in row['land_ceilings'].items()},
         **{f'inbound_{key}':value for key,value in row['inbound_evidence'].items()}}
        for row in data['metrics']])
    write_csv(ROOT / 'public/data/investment_financial_grid.csv', data['economic_cases'])
    write_csv(ROOT / 'public/data/investment_land_reference.csv', data['land_reference_points'])
    write_csv(ROOT / 'public/data/investment_areas.csv', [{k:v for k,v in row.items() if k != 'municipalities'} for row in data['areas']])
    write_report(data)
    for name in ['project_brief.md','investment_analysis.md','investment_data_sources.md']:
        (ROOT / 'public/data' / name).write_text((ROOT / 'docs' / name).read_text(encoding='utf-8'), encoding='utf-8')
    print(json.dumps({'project':PROJECT, 'frontier':[row['pref_name'] for row in data['metrics'] if row['demand_frontier']],
                      'land_audit':data['land_audit'], 'metrics':[{key:row[key] for key in ['pref_name','reference_occupancy_pct','low3_occupancy_pct','required_market_share_at_70_pct','land_ceilings']} for row in data['metrics'] if row['pref_code'] in ['12','47','19','44','20']]},ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
