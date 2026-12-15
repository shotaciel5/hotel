"""Test the fixed-price resort project against achieved area rates and actual land listings."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta, date
import hashlib
from html import unescape
import json
import math
from pathlib import Path
import re

import openpyxl
from openpyxl.utils import get_column_letter

try:
    from .collect import ROOT, save_json
    from .analyze import write_csv
    from .analyze_investment import PROJECT, required_occupancy, financials
    from .analyze_inbound import seasonality_metrics
except ImportError:
    from collect import ROOT, save_json
    from analyze import write_csv
    from analyze_investment import PROJECT, required_occupancy, financials
    from analyze_inbound import seasonality_metrics

PROCESSED = ROOT / 'data/processed/area_sources'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def equivalent_occupancy(revpar):
    """An algebraic revenue-equivalent rate, NOT a demand curve or a forecast."""
    if not math.isfinite(revpar) or revpar < 0:
        raise ValueError('RevPAR must be nonnegative')
    return revpar / PROJECT['adr_yen_per_roomnight'] * 100


def whole_land_requirement(asking_yen, return_pct):
    if asking_yen is None:
        return None
    if not math.isfinite(asking_yen) or asking_yen < 0:
        raise ValueError('Asking price must be nonnegative')
    # Use the full asking total. Do not silently buy only 30,000 m2 of a larger parcel.
    occ = required_occupancy(asking_yen / PROJECT['area_m2'], return_pct)
    return {'return_pct': return_pct, 'whole_land_cost_yen': asking_yen,
            'investment_yen': PROJECT['rooms'] * PROJECT['construction_yen_per_room'] + asking_yen,
            'required_occupancy_pct': occ,
            'required_revpar_yen': occ / 100 * PROJECT['adr_yen_per_roomnight']}


def aggregate_periods(periods):
    if len(periods) != 2 or sum(p['days'] for p in periods) != 365:
        raise ValueError('Annual comparison requires two non-overlapping full 2025 half-years')
    if {p['period'] for p in periods} != {'2025-01/06', '2025-07/12'}:
        raise ValueError('Periods must be the complementary halves of calendar 2025')
    if any(p['days'] != {'2025-01/06':181, '2025-07/12':184}[p['period']] for p in periods):
        raise ValueError('Half-year day counts do not match calendar 2025')
    if len({p.get('id') for p in periods}) != 1:
        raise ValueError('Cannot aggregate different hotels')
    revenue = sum(p['room_revenue_yen'] for p in periods)
    sold = sum(p['room_revenue_yen'] / p['adr_yen'] for p in periods)
    available = sum(p['room_revenue_yen'] / p['revpar_yen'] for p in periods)
    return {'room_revenue_yen': revenue, 'implied_sold_roomnights': sold,
            'implied_available_roomnights': available, 'adr_yen': revenue / sold,
            'revpar_yen': revenue / available, 'occupancy_pct': sold / available * 100}


def inv_properties(source, half):
    workbook = openpyxl.load_workbook(ROOT / source['local_path'], read_only=True, data_only=True)
    try:
        sheet = workbook['物件収支']
        rows = list(sheet.values)
        expected = '2025年1月-6月実績' if half == 1 else '2025年7月-12月実績'
        if expected not in str(rows[22][0]).replace(' ', ''):
            raise ValueError('INV reference period changed')
        if '客室収入' not in str(rows[24][2]) or 'ADR' not in str(rows[28][1]) or 'RevPAR' not in str(rows[29][1]):
            raise ValueError('INV row schema changed')
        portfolio = list(next(s for s in workbook if s.title.startswith('ポートフォリオ一覧')).values)
        result = []
        for code, label in [('D84', 'フサキビーチリゾートホテル＆ヴィラズ'), ('D65', 'アートホテル石垣島')]:
            column = next(i for i, value in enumerate(rows[1]) if value == code)
            info = next(r for r in portfolio if r[0] == code)
            revenue = rows[24][column] * 1000
            adr, revpar, occ = (rows[r][column] for r in [28, 29, 30])
            if not all(isinstance(v, (int, float)) and v > 0 for v in [revenue, adr, revpar, occ]) or not 0 < occ <= 1:
                raise ValueError(f'INV missing or invalid performance: {code}')
            if abs(adr * occ - revpar) > 0.02:
                raise ValueError('INV price, occupancy and RevPAR do not reconcile')
            result.append({'id': code, 'name': label, 'pref_code': '47', 'location': info[2],
                           'rooms': info[8], 'period': '2025-01/06' if half == 1 else '2025-07/12',
                           'days': rows[4][column], 'room_revenue_yen': revenue,
                           'adr_yen': adr, 'revpar_yen': revpar, 'occupancy_pct': occ * 100,
                           'source_id': source['source_id'], 'source_locator': f'物件収支!{get_column_letter(column+1)}25,{get_column_letter(column+1)}29:31（客室収入は千円）',
                           'rate_definition': '客室収入÷販売客室数。税・食事の完全な調整は未実施。GOP率で指定の費用65%を上書きしない。'})
        return result
    finally:
        workbook.close()


def nhr_table(source_id, page, table_index, expected_adr):
    text = load(PROCESSED / f'{source_id}.pages.json')[page-1]['text']
    if '君津の森' not in text.replace(' ', ''):
        raise ValueError('NHR target property missing from expected page')
    rates = re.findall(r'客室稼働率\s+([^\r\n]+)', text)
    adrs = re.findall(r'ADR\(円\)\s+([^\r\n]+)', text)
    revpars = re.findall(r'RevPAR\(円\)\s+([^\r\n]+)', text)
    def values(line):
        tokens = line.split()
        if len(tokens) != 13:
            raise ValueError('Expected 12 months and one cumulative NHR value')
        return [None if v == '-' else float(v.replace(',', '').replace('%', '')) for v in tokens]
    occ, adr, revpar = [values(v[table_index]) for v in [rates, adrs, revpars]]
    if adr[0] != expected_adr or len(rates) != len(adrs) or len(adrs) != len(revpars):
        raise ValueError('NHR table order or first reference month changed; re-review PDF')
    return {'occupancy': occ, 'adr': adr, 'revpar': revpar}


def strip_html(value):
    return re.sub(r'\s+', ' ', unescape(re.sub('<[^>]+>', ' ', value))).strip()


def eba_rows(path):
    output = {}
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', path.read_text(encoding='utf-8'), re.S | re.I):
        cells = [strip_html(v) for v in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', tr, re.S | re.I)]
        if cells and cells[0].isdigit():
            output[cells[0]] = cells
    return output


def parse_yen(text):
    number = text.replace(',', '').replace(' ', '')
    match = re.fullmatch(r'(?:(\d+(?:\.\d+)?)億)?(?:(\d+(?:\.\d+)?)万)?円', number)
    if not match or not any(match.groups()):
        raise ValueError(f'Unknown monetary amount: {text}')
    return (float(match[1] or 0) * 1e8 + float(match[2] or 0) * 1e4)


def land_evidence(review, sources, today):
    source = sources[review['source_id']]
    text = (PROCESSED / f'{review["source_id"]}.txt').read_text(encoding='utf-8')
    sold = False
    if review['extraction'] == 'detail':
        main = text.split('関連物件情報')[0]
        area = float(re.search(r'土地面積\s*([\d,.]+)m²', main)[1].replace(',', ''))
        price = parse_yen(re.search(r'価格\s*([^\r\n]+円)', main)[1])
        update = re.search(r'更新日[:：]?\s*(\d{4}/\d{2}/\d{2})', main)[1].replace('/', '-')
        if update != review['source_updated']:
            raise ValueError('Land listing update date changed; re-review availability and terms')
    elif review['extraction'] == 'listing':
        match = re.search(r'売地南房総市\s*白浜町滝口\s*その他用地\s*([\d,]+)万円.*?([\d,.]+)㎡', text, re.S)
        if not match:
            raise ValueError('Shirahama listing no longer found')
        price, area = float(match[1].replace(',', '')) * 10000, float(match[2].replace(',', ''))
    else:
        cells = eba_rows(ROOT / source['local_path'])[review['listing_id']]
        # Site tables have separate unit cells. Read the cells at the labels confirmed in the original.
        area = float(cells[4].replace(',', ''))
        sold = '成約済' in ''.join(cells)
        price = None if not cells[-2] else float(cells[-2].replace(',', '')) * 10000
    if area != review['area_m2'] or price != review['asking_yen']:
        raise ValueError(f'Listing values changed; re-review original: {review["id"]}: {area}/{price}')
    expired = bool(review['source_expiry'] and date.fromisoformat(review['source_expiry']) < today)
    large = area >= PROJECT['area_m2']
    scope_control = review['id'] == 'eba_2298'
    status = '成約済・現行候補から除外' if sold else '面積不足' if not large else '比較エリア外の対照例' if scope_control else '面積条件のみ充足・取得条件未確認'
    if expired and not sold:
        status = '掲載期限経過・販売状況の再確認が必要'
    return {**review, 'source_url': source['url'], 'source_checked_at': source['checked_at'],
            'area_shortfall_m2': max(0, PROJECT['area_m2'] - area),
            'asking_yen_m2': price / area if price is not None else None,
            'land_type': '売出総額。成約価格ではない', 'sold': sold, 'expired': expired,
            'status': status, 'decision_ready': False,
            'whole_purchase_case': [whole_land_requirement(price, r) for r in [4,6,8,10]] if large and price is not None and not sold and not scope_control and not expired else []}


def build_data():
    catalog = load(ROOT / 'data/processed/area_feasibility_catalog.json')
    sources = {s['source_id']: s for s in catalog}
    for s in sources.values():
        if s['status'] != '取得済み' or hashlib.sha256((ROOT / s['local_path']).read_bytes()).hexdigest() != s['sha256']:
            raise ValueError(f'Original is missing, changed or not extracted: {s["source_id"]}')
    curated = load(ROOT / 'data/curated/area_feasibility.json')
    figure = curated['ofc_figure']
    if sources[figure['source_id']]['sha256'] != figure['source_sha256']:
        raise ValueError('OFC original updated. Re-review figure transcription instead of using old labels.')
    districts = []
    for d in figure['districts']:
        for year, adr, occ, revpar in d['values']:
            if abs(adr * occ / 100 - revpar) > adr * 0.0005 + 2:
                raise ValueError('OFC graph labels do not reconcile within published rounding')
            districts.append({'id':d['id'], 'name':d['name'], 'fiscal_year':year, 'period':f'{year}年4月〜{year+1}年3月',
                              'adr_yen':adr, 'occupancy_pct':occ, 'revpar_yen':revpar,
                              'premium_to_45000_pct': (45000/adr-1)*100,
                              'same_revenue_occupancy_pct':equivalent_occupancy(revpar),
                              'source_id':figure['source_id'], 'source_locator':'PDF12ページ・冊子11ページ・図表11',
                              'rate_definition':figure['rate_definition']})
    halves = inv_properties(sources['INV-2025H1-data'], 1) + inv_properties(sources['INV-2025-data'], 2)
    properties = []
    for code in ['D84','D65']:
        periods = [r for r in halves if r['id'] == code]
        summary = aggregate_periods(periods)
        properties.append({'id': code, 'name':periods[0]['name'], 'pref_code':'47', 'rooms':periods[1]['rooms'],
                           'period':'2025年1〜12月', 'complete_12months':True,
                           **summary, 'premium_to_45000_pct':(45000/summary['adr_yen']-1)*100,
                           'same_revenue_occupancy_pct':equivalent_occupancy(summary['revpar_yen']),
                           'source_ids':[p['source_id'] for p in periods], 'periods':periods,
                           'limit':'既存ブランド・ビーチフロントの個別実績。平久保の候補地とは立地が異なる。期末室数は期間全体の供給固定を保証しない。'})
    kimitsu = nhr_table('NHR-2025May-hotel',49,0,27046)
    recent = nhr_table('NHR-2025-hotel',52,1,30168)
    room_page = load(PROCESSED / 'NHR-2024-filing.pages.json')[134]['text']
    if not re.search(r'客室数\s*41\b', room_page) or '君津の森' not in room_page:
        raise ValueError('Kimitsu room count not found in official property description')
    properties.append({'id':'kimitsu', 'name':'大江戸温泉物語 君津の森', 'pref_code':'12', 'rooms':41,
                       'period':'2024年6月〜2025年5月', 'complete_12months':True,
                       'adr_yen':kimitsu['adr'][-1], 'occupancy_pct':kimitsu['occupancy'][-1], 'revpar_yen':kimitsu['revpar'][-1],
                       'premium_to_45000_pct':(45000/kimitsu['adr'][-1]-1)*100,
                       'same_revenue_occupancy_pct':equivalent_occupancy(kimitsu['revpar'][-1]),
                       'source_ids':['NHR-2025May-hotel','NHR-2025-hotel','NHR-2024-filing'],
                       'source_locator':'5月期PDF49ページ、11月期PDF52ページ、2024年有報PDF135ページ',
                       'limit':'41室の内房補助事例。南房総市の180室の根拠ではない。2025/8/29譲渡で直近開示は途切れる。税・食事は目標条件と未調整。'})
    nhr_months = [{'period':f'{2024+(m>12)}-{((m-1)%12)+1:02d}', 'adr_yen':kimitsu['adr'][i],
                   'occupancy_pct':kimitsu['occupancy'][i], 'revpar_yen':kimitsu['revpar'][i], 'source_id':'NHR-2025May-hotel'}
                  for i,m in enumerate(range(6,18))]
    recent_period = {'period':'2024年12月〜2025年8月・8/29譲渡まで', 'complete_12months':False,
                     'adr_yen':recent['adr'][-1], 'occupancy_pct':recent['occupancy'][-1], 'revpar_yen':recent['revpar'][-1],
                     'missing_months':['2025-09','2025-10','2025-11'], 'source_id':'NHR-2025-hotel'}
    today = datetime.now(timezone(timedelta(hours=9))).date()
    land = [land_evidence(r,sources,today) for r in curated['land_reviews']]
    investment = load(ROOT / 'public/data/investment.json')
    areas = [r for r in investment['areas'] if r['pref_code'] == '47' or r['area_name'] in ['千葉県外房','千葉県内房']]
    area_monthly = [r for r in investment['area_monthly'] if r['area_id'] in {a['area_id'] for a in areas}]
    for area in areas:
        rows = [r for r in area_monthly if r['area_id'] == area['area_id']]
        mapped = [{'month':r['month'], 'period':f'2025-{r["month"]:02d}',
                   'total_guest_nights':r['total_guest_nights'], 'inbound_guest_nights':r['inbound_guest_nights'],
                   'domestic_guest_nights':r['total_guest_nights']-r['inbound_guest_nights']
                   if r['total_guest_nights'] is not None and r['inbound_guest_nights'] is not None else None} for r in rows]
        area['seasonality'] = seasonality_metrics(mapped, 'all')
    context_source = next(s for s in investment['sources'] if s['source_id'] == 'D1-area-2025')
    return {'meta':{'generated_at':datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
                    'research_date':str(today), 'status':'価格帯の実績と取得条件の検証。最終出店先は未確定。'},
            'project':PROJECT, 'districts':districts, 'properties':properties, 'property_halves':halves,
            'kimitsu_monthly':nhr_months, 'kimitsu_recent_partial':recent_period,
            'land_listings':land, 'ofc_definition':figure, 'area_context':areas, 'area_context_monthly':area_monthly,
            'sources':catalog, 'context_source':context_source,
            'exclusions':[{'source_id':'JHR-2025-data', 'reason':'関東（東京除く）は成田・横浜等、沖縄は那覇を含む地域集計。房総やリゾート限定のADRに代入しない。'},
                          {'source_id':'JHR-2025-report', 'reason':'個別ホテルのADR・稼働率が得られない。NOIや鑑定利回りをホテル客室の投資式へ代入しない。'}],
            'rules':['45,000円固定時の稼働率を価格差だけから予測しない。価格弾力性・自社獲得率は未推計。',
                     'RevPAR÷45,000円は同じ売上になる稼働率の換算で、将来予測・下限・保守的推定ではない。',
                     '小規模施設の高稼働を180室へ拡張せず、下期を通年として扱わない。',
                     '売出総額を成約額と呼ばず、面積不足・成約済・エリア外は採否理由を表示。全体購入ケースは広告総額全額を使う。']}


def write_report(data):
    latest = [r for r in data['districts'] if r['fiscal_year']==2025]
    fusaki = next(r for r in data['properties'] if r['id']=='D84')
    land = next(r for r in data['land_listings'] if r['id']=='ishigaki_hirakubo')
    requirement = whole_land_requirement(land['asking_yen'], 6)
    island = next(r for r in latest if r['id']=='islands')
    increase = (requirement['required_revpar_yen']/island['revpar_yen']-1)*100
    lines = ['# 候補エリアの価格帯・用地検証', '', f'生成：{data["meta"]["generated_at"]}。固定条件は[課題設定](project_brief.md)。', '',
             '## 判断を前に進める問い', '',
             '前回は県の全価格帯の稼働実績と仮定地価の比較だった。今回は「45,000円で180室を売れる根拠があるか」「3万㎡の取得価格が投資条件を満たすか」を検証する。価格を上げても稼働率が同じという仮定を避け、同時に観測されたADR・稼働率・RevPARを比べた。', '',
             '個別REITの全数を市場代表とせず、千葉・沖縄で地域や商品を特定できる開示事例を採用。JHR地域合計は那覇・成田等を含むため用途不適合として除外。全県への一般化や回帰による価格弾力性の推計はしない。', '',
             '## 1. 沖縄は県内でも必要な価格上乗せが違う', '',
             '沖縄公庫の2025年度（2025/4〜2026/3）、継続提供したリゾート33ホテル。PDF12ページの地区別グラフを抽出・画像照合。全数ではなく、県全体の2025暦年と期間・対象が異なる。宿泊収入はサービス料と分離不能な食事料金を含む。税・食事の条件は目標価格と未調整。', '',
             '|地区|実現ADR 円/室泊|稼働率|実績RevPAR 円|45,000円との差|同じRevPARとなる45,000円の稼働率|', '|---|---:|---:|---:|---:|---:|']
    for r in latest:
        lines.append(f'|{r["name"]}|{r["adr_yen"]:,}|{r["occupancy_pct"]:.1f}%|{r["revpar_yen"]:,}|+{r["premium_to_45000_pct"]:.1f}%|{r["same_revenue_occupancy_pct"]:.1f}%|')
    lines += ['', '**右端は売上等価の算術換算であり、需要予測・下限・価格弾力性ではない。** 稼働率だけなら北部が高いが、実現RevPARは恩納村周辺が高い。固定45,000円の商品で県内地区を選ぶ際、現在の高稼働だけでなく、その時に実現している価格帯を併せて比較する根拠になる。', '',
              '## 2. 個別ホテルで価格と規模を確認', '',
              '|事例|対象期間|室数|実現ADR|稼働率|RevPAR|45,000円との差|', '|---|---|---:|---:|---:|---:|---:|']
    for r in data['properties']:
        lines.append(f'|{r["name"]}|{r["period"]}|{r["rooms"]}|{r["adr_yen"]:,.0f}円|{r["occupancy_pct"]:.1f}%|{r["revpar_yen"]:,.0f}円|{r["premium_to_45000_pct"]:+.1f}%|')
    lines += ['', f'フサキの下期ADRは約50,360円だが、上期は約31,874円。両期の客室収入÷ADRから販売室泊、同収入÷RevPARから販売可能室泊を復元し、2025年通年ではADR約{fusaki["adr_yen"]:,.0f}円・稼働約{fusaki["occupancy_pct"]:.1f}%となる。単純なADR平均や夏季の年率換算はしない。客室収入が千円未満切捨てのため、復元分母・通年値は近似。', '',
              '398室の既存事例は、石垣島で4.5万円に近い価格と一定規模の需要が共存する証拠になる。一方、既存ブランド・海沿い立地の効果は分離できず、平久保の別立地へこの稼働率を割り当てる根拠にはならない。', '',
              '君津の森は41室。完全12か月は2024/6〜2025/5で、2025暦年ではない。2025/8/29の譲渡で以後は欠測。直近開示の累計ADR31,137円・稼働89.4%も12か月に見せない。高稼働の存在は確認できたが、4.5万円で180室の需要は未証明。', '',
              '## 3. 土地は総額・面積・現況を組み合わせて判定', '',
              '|掲載土地|面積㎡|広告総額|広告単価円/㎡|判定|', '|---|---:|---:|---:|---|']
    for r in data['land_listings']:
        total = '非公開' if r['asking_yen'] is None else f'{r["asking_yen"]/1e8:.2f}億円'
        unit = '未算出' if r['asking_yen_m2'] is None else f'{r["asking_yen_m2"]:,.0f}'
        lines.append(f'|{r["name"]}|{r["area_m2"]:,.2f}|{total}|{unit}|{r["status"]}|')
    lines += ['', '売出値は成約額ではなく、取得可能性も未確認。白浜の29,861㎡は139㎡不足し、約3haとして採用しない。芝山の大規模土地は房総南部の対照価格にならない。成約済・価格非公開は候補から除外し、0円補完しない。', '',
              '### 石垣・平久保の条件付き計算', '',
              f'38,042.03㎡・広告総額2億円を確認（更新2026/12/7、掲載期限12/20）。現在の掲載時点判定：{land["status"]}。3万㎡だけの分割購入は未確認なので、全体購入を考える数学ケースでは**2億円全額**を使用。期限経過後は過去広告の仮定ケースであり現行価格ではない。単価を3万㎡に掛けて土地代を縮めない。厳密な3万㎡の候補取得条件はまだ確定していない。', '',
              f'仮に比較利回り6%なら、建設90億円＋土地2億円＝92億円に必要なのは、稼働{requirement["required_occupancy_pct"]:.1f}%、RevPAR約{requirement["required_revpar_yen"]:,.0f}円。宮古・八重山の観測RevPAR21,153円と比べ、必要な売上水準は約{increase:.1f}%高い。45,000円という価格だけでなく、この売上差を実現できる商品・立地の証拠が必要。6%は会社目標ではなく仮定。', '',
              '6筆、当該ホテル計画の許可、連続した有効敷地、分割取得や販売継続は未確認。広告中の周辺開発実績を当該計画の許可と読み替えない。費用65%・建設費は指定通り固定し、未指定の造成費等を恣意的に追加して順位を変えていない。', '',
              '## 4. 今回の優先順位と反証条件', '',
              '1. **沖縄の具体的エリア比較を優先**。恩納村周辺は目標単価への距離が相対的に小さく、石垣には規模のある高単価施設の個別実績がある。土地が安いだけで石垣を決定せず、売上に必要な上乗せと個別立地を照合する。',
              '2. **房総は県平均78.3%を使った優位判定を保留**。地元の高稼働事例はあるが、41室・約3万円帯から180室・4.5万円への移行が未証明。面積を満たす房総南部の取得条件も未取得。',
              '3. **最終決定を変える情報**は、同価格・同規模の競合または自社の販売室泊、候補地の3万㎡取得条件、正式な投資基準。現時点で取得するならどの県でも成立するという結論にはしない。', '',
              '## 再現・原典', '',
              '`npm run area:collect` → `npm run area:analyze`。原本13件と[出典・取得日時・ハッシュ](area_feasibility_sources.md)、グラフの転記・照合値は`data/curated/area_feasibility.json`。', '',
              'PDFに文字があってもpypdfで表が欠落するケースはPDFiumで再抽出し、原図で確認。価格差から需要曲線を作らず、税・食事・集計期間・規模の差を保持した。元の人泊データを室泊やADRへ混ぜていない。', '']
    lines += ['## 5. インバウンドの補完は、県内エリアでも別に確認', '',
              '同じ観光庁2025年広域表・全施設の人泊で比較。公庫のリゾート区分・年度・地区境界とは一致しないため、価格や稼働率への換算には使わない。CVは月の日数を調整し、国内だけと合計の相対変動を比べた。', '',
              '|エリア|外国人構成比|国内閑散3か月への外国人人泊配分|合計CVの減少率|', '|---|---:|---:|---:|']
    for area in data['area_context']:
        s = area['seasonality']
        def f(v):
            return '未算出' if v is None else f'{v:.1f}%'
        lines.append(f'|{area["area_name"]}|{f(s["inbound_share_pct"])}|{f(s["foreign_share_in_domestic_low3_pct"])}|{f(s["combined_cv_reduction_pct"])}|')
    lines += ['', '石垣・宮古の外国人構成比は約8.3%で、沖縄中部の約49.8%と大きく異なる。房総の外房・内房も約1.5%・2.7%。県全体の外国人増加を候補地へ均等配分する根拠はない。高価格帯の実績があることと、インバウンドが冬の空室を埋めることは別に検証する。', '',
              '**石垣・宮古では、今回の2025年全施設の記述的比較で、合計CVは国内のみより約8.4%大きく、国内閑散3か月への外国人人泊配分は約12.0%。この範囲ではインバウンドによる季節平準化仮説は支持されない。** 既存高単価ホテルの実績を理由に、外国人増が閑散期を自動的に埋める前提を加えない。将来施策の因果効果やリゾート限定の結果を示すものではない。', '',
              '合計CVの減少率は正なら相対変動の縮小、負なら拡大。閑散期への配分は国内の1日平均人泊が少ない3か月に外国人人泊の何%が配分されたかで、全室稼働の増分や因果効果ではない。[再利用した広域統計の出典](investment_data_sources.md#d1-area-2025)。', '']
    (ROOT / 'docs/area_feasibility_analysis.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    data = build_data()
    save_json(ROOT / 'public/data/area_feasibility.json', data)
    write_csv(ROOT / 'public/data/area_district_rates.csv', data['districts'])
    write_csv(ROOT / 'public/data/area_property_rates.csv', [{k:v for k,v in r.items() if not isinstance(v,(list,dict))} for r in data['properties']])
    write_csv(ROOT / 'public/data/area_property_halves.csv', data['property_halves'])
    write_csv(ROOT / 'public/data/area_land_listings.csv', [{k:v for k,v in r.items() if not isinstance(v,(list,dict))} for r in data['land_listings']])
    write_report(data)
    for name in ['area_feasibility_analysis.md','area_feasibility_sources.md']:
        (ROOT / 'public/data' / name).write_text((ROOT / 'docs' / name).read_text(encoding='utf-8'), encoding='utf-8')
    print(json.dumps({'properties':[{k:r[k] for k in ['name','adr_yen','occupancy_pct','revpar_yen']} for r in data['properties']],
                      'land':[{k:r[k] for k in ['name','area_m2','asking_yen','status']} for r in data['land_listings']]}, ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
