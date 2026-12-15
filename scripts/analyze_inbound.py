"""Test inbound seasonality, validate forecasts, and export a local-app study."""
from __future__ import annotations

import calendar
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
from statistics import fmean, median, pstdev

try:
    from .analyze import correlation, growth, write_csv
    from .collect import ROOT, save_json
except ImportError:
    from analyze import correlation, growth, write_csv
    from collect import ROOT, save_json

MODELS = {
    'seasonal_naive': '季節ナイーブ',
    'seasonal_level': '季節性＋直近水準',
    'damped_trend': '季節性＋減衰トレンド',
}
TRAIN_START = '2023-01'
CV_ORIGINS = ['2024-12', '2025-03', '2025-06']
DAMPING = 0.85
SLOPE_RIDGE = 72.0
AS_OF_DATE = '2026-12-15'


def period_index(period):
    year, month = map(int, period.split('-'))
    return year * 12 + month - 1


def next_period(period, offset=1):
    index = period_index(period) + offset
    return f'{index // 12:04d}-{index % 12 + 1:02d}'


def days(period):
    year, month = map(int, period.split('-'))
    return calendar.monthrange(year, month)[1]


def cv(values):
    if len(values) != 12 or any(value is None for value in values) or fmean(values) <= 0:
        return None
    return pstdev(values) / fmean(values)


def ratio(numerator, denominator, scale=1):
    return None if numerator is None or denominator is None or denominator <= 0 else numerator / denominator * scale


def quantile(values, probability):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[min(lower + 1, len(ordered) - 1)] * weight


def scope_fields(scope):
    if scope == 'resort':
        return 'resort_domestic_guest_nights', 'resort_inbound_guest_nights', 'resort_guest_nights', 'resort_sold_room_nights', 'resort_occupancy'
    if scope == 'all':
        return 'domestic_guest_nights', 'inbound_guest_nights', 'total_guest_nights', 'total_sold_room_nights', 'total_occupancy'
    raise ValueError(f'Unknown facility scope: {scope}')


def validate_monthly(rows):
    if not rows:
        raise ValueError('Empty inbound input')
    lookup = {}
    for row in rows:
        key = row['period'], row['pref_code']
        if key in lookup:
            raise ValueError(f'Duplicate monthly input: {key}')
        lookup[key] = row
        if row['period'] != f'{row["year"]}-{row["month"]:02d}':
            raise ValueError('Date/key mismatch')
        for scope in ['resort', 'all']:
            domestic, inbound, total, sold, occupancy = scope_fields(scope)
            for field in [domestic, inbound, total, sold, occupancy]:
                value = row.get(field)
                if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0):
                    raise ValueError(f'Invalid value: {key}/{field}')
            values = [row.get(field) for field in [domestic, inbound, total]]
            if all(value is not None for value in values) and abs(values[0] + values[1] - values[2]) > 1e-6:
                raise ValueError(f'Domestic+inbound != total: {key}/{scope}')
            if row.get(occupancy) is not None and row[occupancy] > 100:
                raise ValueError('Occupancy >100')
    first, last = min(row['period'] for row in rows), max(row['period'] for row in rows)
    expected = {(next_period(first, offset), f'{code:02d}') for offset in range(period_index(last) - period_index(first) + 1) for code in range(1, 48)}
    if set(lookup) != expected:
        raise ValueError('History must have exactly 47 prefectures in every consecutive month')


def seasonality_metrics(rows, scope):
    domestic_key, foreign_key, total_key, _, occupancy_key = scope_fields(scope)
    ordered = sorted(rows, key=lambda row: row['month'])
    complete = len(ordered) == 12 and {row['month'] for row in ordered} == set(range(1, 13))
    result = {key: None for key in ['domestic_cv', 'inbound_cv', 'total_cv', 'inbound_to_domestic_cv', 'combined_cv_reduction_pct', 'domestic_inbound_correlation', 'inbound_share_pct', 'foreign_share_in_domestic_low3_pct', 'domestic_low3_occ']}
    result['complete_months'] = len(ordered)
    if not complete:
        return result
    domestic = [row.get(domestic_key) for row in ordered]
    foreign = [row.get(foreign_key) for row in ordered]
    total = [row.get(total_key) for row in ordered]
    if any(value is None for value in domestic + foreign + total):
        return result
    domestic_daily = [value / days(row['period']) for row, value in zip(ordered, domestic)]
    foreign_daily = [value / days(row['period']) for row, value in zip(ordered, foreign)]
    total_daily = [value / days(row['period']) for row, value in zip(ordered, total)]
    result.update(domestic_cv=cv(domestic_daily), inbound_cv=cv(foreign_daily), total_cv=cv(total_daily),
                  domestic_inbound_correlation=correlation(domestic_daily, foreign_daily),
                  inbound_share_pct=ratio(sum(foreign), sum(total), 100))
    result['inbound_to_domestic_cv'] = ratio(result['inbound_cv'], result['domestic_cv'])
    if result['domestic_cv'] is not None and result['total_cv'] is not None and result['domestic_cv'] > 0:
        result['combined_cv_reduction_pct'] = (1 - result['total_cv'] / result['domestic_cv']) * 100
    low_indices = sorted(range(12), key=lambda index: domestic_daily[index])[:3]
    result['foreign_share_in_domestic_low3_pct'] = ratio(sum(foreign[index] for index in low_indices), sum(foreign), 100)
    occupancies = [ordered[index].get(occupancy_key) for index in low_indices]
    result['domestic_low3_occ'] = fmean(occupancies) if all(value is not None for value in occupancies) else None
    return result


def seasonal_profile(training):
    """Log seasonal effects from the last two complete, observed non-pandemic years."""
    years = defaultdict(list)
    for row in training:
        years[int(row['period'][:4])].append(row)
    candidates = [year for year, values in years.items() if year not in (2020, 2021, 2022) and len(values) == 12 and {int(row['period'][5:]) for row in values} == set(range(1, 13)) and all(row['value'] is not None for row in values)]
    effects = defaultdict(list)
    for year in sorted(candidates)[-2:]:
        values = years[year]
        logs = [math.log1p(row['value'] / days(row['period'])) for row in values]
        center = fmean(logs)
        for row, value in zip(values, logs):
            effects[int(row['period'][5:])].append(value - center)
    if len(effects) != 12:
        raise ValueError('Two-year seasonal forecast needs at least one complete observed seasonal year')
    return {month: fmean(values) for month, values in effects.items()}


def predict(training, model, horizon=12):
    """No future rows allowed. 2026 is treated as a new level regime."""
    if model not in MODELS:
        raise ValueError('Unknown forecasting model')
    if len(training) < 24 or any(row['value'] is None for row in training):
        raise ValueError('Forecast requires >=24 months without imputation')
    training = sorted(training, key=lambda row: row['period'])
    if any(period_index(b['period']) - period_index(a['period']) != 1 for a, b in zip(training, training[1:])):
        raise ValueError('Forecast input has a monthly gap')
    end = training[-1]['period']
    targets = [next_period(end, index) for index in range(1, horizon + 1)]
    lookup = {row['period']: row for row in training}
    current_regime = 'new' if end >= '2026-01' else 'old'
    current = [row for row in training if ('new' if row['period'] >= '2026-01' else 'old') == current_regime]
    profile = seasonal_profile(training)
    if model == 'seasonal_naive':
        adjustment = 1.0
        if len(current) < 12:
            matched = [(row, lookup.get(next_period(row['period'], -12))) for row in current]
            ratios = [(row['value'] / days(row['period'])) / (prior['value'] / days(prior['period'])) for row, prior in matched if prior is not None and prior['value'] > 0]
            if not ratios:
                return predict(training, 'seasonal_level', horizon)
            adjustment = median(ratios)
        predicted = []
        for target in targets:
            reference = next_period(target, -12)
            while reference > end:
                reference = next_period(reference, -12)
            # At the 2026 break, rebase the entire prior-year seasonal pattern consistently.
            if len(current) < 12 and reference >= '2026-01':
                reference = next_period(reference, -12)
            row = lookup[reference]
            predicted.append(max(0, row['value'] / days(reference) * days(target) * adjustment))
        return predicted
    recent = current[-18:]
    z = [math.log1p(row['value'] / days(row['period'])) - profile[int(row['period'][5:])] for row in recent]
    if model == 'seasonal_level':
        level, slope = fmean(z[-12:]), 0.0
    else:
        x = list(range(-len(recent) + 1, 1))
        xm, zm = fmean(x), fmean(z)
        slope = sum((a - xm) * (b - zm) for a, b in zip(x, z)) / (sum((a - xm) ** 2 for a in x) + SLOPE_RIDGE)
        level = zm - slope * xm
    output = []
    for step, target in enumerate(targets, 1):
        trend = slope * sum(DAMPING ** offset for offset in range(1, step + 1))
        log_rate = level + trend + profile[int(target[5:])]
        output.append(max(0, math.expm1(log_rate)) * days(target))
    return output


def score(actual, predicted):
    if not actual or len(actual) != len(predicted):
        raise ValueError('Scores require equally sized nonempty actual and predicted series')
    errors = [abs(a - p) for a, p in zip(actual, predicted)]
    return {'mae': fmean(errors), 'rmse': math.sqrt(fmean([(a - p) ** 2 for a, p in zip(actual, predicted)])),
            'wape_pct': ratio(sum(errors), sum(actual), 100)}


def backtest(series):
    """Select using three 6-month folds; keep a separate 12-month diagnostic."""
    lookup = {row['period']: row for row in series}
    details, errors, results = [], defaultdict(list), []
    for model in MODELS:
        actual_pooled, predicted_pooled, fold_scores = [], [], []
        for origin in CV_ORIGINS:
            training = [row for row in series if TRAIN_START <= row['period'] <= origin]
            test = [lookup.get(next_period(origin, step)) for step in range(1, 7)]
            if len(training) < 24 or any(row is None or row['value'] is None for row in test) or any(row['value'] is None for row in training):
                continue
            predicted = predict(training, model, 6)
            actual = [row['value'] for row in test]
            metrics = score(actual, predicted)
            scale = fmean(row['value'] for row in training[-12:])
            errors[model].extend(abs(a - p) / scale for a, p in zip(actual, predicted) if scale > 0)
            fold_scores.append(metrics['wape_pct'])
            actual_pooled.extend(actual)
            predicted_pooled.extend(predicted)
            details.append({'model': model, 'origin': origin, 'horizon': 6, **metrics})
        twelve = None
        origin = '2024-12'
        test = [lookup.get(next_period(origin, step)) for step in range(1, 13)]
        training = [row for row in series if TRAIN_START <= row['period'] <= origin]
        if len(training) >= 24 and all(row is not None and row['value'] is not None for row in test) and all(row['value'] is not None for row in training):
            predicted12 = predict(training, model, 12)
            twelve = score([row['value'] for row in test], predicted12)
            details.append({'model': model, 'origin': origin, 'horizon': 12, **twelve})
        if actual_pooled:
            results.append({'model': model, 'label': MODELS[model], 'fold_count': len(fold_scores),
                            'test_points': len(actual_pooled), 'fold_wape_pct': fold_scores,
                            **score(actual_pooled, predicted_pooled), 'twelve_month': twelve})
    if not results or any(result['wape_pct'] is None for result in results):
        return None, results, details, errors
    baseline = next(result for result in results if result['model'] == 'seasonal_naive')
    best = min(results, key=lambda result: result['wape_pct'])
    wins = sum(a is not None and b is not None and a < b for a, b in zip(best['fold_wape_pct'], baseline['fold_wape_pct']))
    selected = best if best['wape_pct'] < baseline['wape_pct'] * 0.95 and wins >= 2 else baseline
    return selected, results, details, errors


def forecast_series(series):
    selected, comparisons, details, errors = backtest(series)
    training = [row for row in series if row['period'] >= TRAIN_START]
    if selected is None or len(training) < 24 or any(row['value'] is None for row in training):
        return {'available': False, 'reason': '学習・検証に必要な連続月次が不足（0補完なし）', 'models': comparisons, 'backtests': details, 'points': []}
    predicted = predict(training, selected['model'], 12)
    scale = fmean(row['value'] for row in training if row['period'] >= '2026-01') if training[-1]['period'] >= '2026-01' else fmean(row['value'] for row in training[-12:])
    q80 = quantile(errors[selected['model']], 0.8)
    # Include 12-month diagnostic error; width is an empirical reference, not a calibrated PI.
    diagnostic = selected['twelve_month']
    if diagnostic is not None and scale > 0:
        past_scale = fmean(row['value'] for row in training if '2025-01' <= row['period'] <= '2025-12')
        q80 = max(q80 or 0, diagnostic['mae'] / past_scale if past_scale > 0 else 0)
    points = []
    for step, point in enumerate(predicted, 1):
        width = (q80 or 0) * scale * math.sqrt(1 + step / 12)
        points.append({'period': next_period(training[-1]['period'], step), 'point': point,
                       'kind': 'nowcast' if next_period(training[-1]['period'], step) <= AS_OF_DATE[:7] else 'forecast',
                       'lower_reference': max(0, point - width), 'upper_reference': point + width})
    return {'available': True, 'model': selected['model'], 'model_label': selected['label'],
            'wape_pct': selected['wape_pct'], 'mae': selected['mae'], 'rmse': selected['rmse'],
            'twelve_month_wape_pct': diagnostic['wape_pct'] if diagnostic else None,
            'baseline_wape_pct': next(result['wape_pct'] for result in comparisons if result['model'] == 'seasonal_naive'),
            'models': comparisons, 'backtests': details, 'points': points,
            'train_start': training[0]['period'], 'train_end': training[-1]['period'],
            'current_regime_months': sum(row['period'] >= '2026-01' for row in training),
            'reference_band': '過去の予測誤差に基づく参考幅。将来の80%予測区間ではなく、被覆率を保証しない。'}


def capacity_scenario(rows, scope, increase_pct, persons_per_room=2.0, adr=20000):
    """Incremental regional room revenue, conditional on fixed observed 2025 supply."""
    if not -100 <= increase_pct <= 300 or persons_per_room <= 0 or adr < 0:
        raise ValueError('Invalid scenario assumptions')
    _, foreign, _, sold_key, occ_key = scope_fields(scope)
    rows = sorted(rows, key=lambda row: row['month'])
    if len(rows) != 12 or {row['month'] for row in rows} != set(range(1, 13)):
        return None
    if any(row.get(key) is None for row in rows for key in [foreign, sold_key, occ_key]) or any(row[occ_key] <= 0 for row in rows):
        return None
    capacity = baseline_sold = change_sold = requested_sold = 0.0
    for row in rows:
        available = row[sold_key] / (row[occ_key] / 100)
        delta = row[foreign] * increase_pct / 100 / persons_per_room
        actual_delta = min(max(delta, -row[sold_key]), max(0, available - row[sold_key]))
        capacity += available
        baseline_sold += row[sold_key]
        requested_sold += delta
        change_sold += actual_delta
    return {'increase_pct': increase_pct, 'persons_per_room': persons_per_room, 'adr': adr,
            'baseline_occupancy_pct': baseline_sold / capacity * 100,
            'scenario_occupancy_pct': (baseline_sold + change_sold) / capacity * 100,
            'occupancy_uplift_pp': change_sold / capacity * 100,
            'incremental_sold_room_nights': change_sold, 'requested_incremental_room_nights': requested_sold,
            'unabsorbed_room_nights': max(0, requested_sold - change_sold),
            'incremental_regional_room_revenue_yen': change_sold * adr,
            'capacity_estimate_room_nights': capacity}


def annual_sum(rows, field, year, months=None):
    matching = [row for row in rows if row['year'] == year and (months is None or row['month'] in months)]
    expected = 12 if months is None else len(months)
    if len(matching) != expected or any(row.get(field) is None for row in matching):
        return None
    return sum(row[field] for row in matching)


def build_study(monthly, sources):
    validate_monthly(monthly)
    groups = defaultdict(list)
    for row in monthly:
        groups[row['pref_code']].append(row)
    latest = max(row['period'] for row in monthly)
    full_year = max(year for year in {row['year'] for row in monthly} if all(sum(row['year'] == year for row in rows) == 12 for rows in groups.values()))
    season_rows, metrics, forecasts, model_scores = [], [], [], []
    for code, rows in sorted(groups.items()):
        for scope in ['resort', 'all']:
            _, foreign_key, _, _, _ = scope_fields(scope)
            for year in sorted({row['year'] for row in rows}):
                if year >= 2026:
                    continue
                season_rows.append({'pref_code': code, 'pref_name': rows[0]['pref_name'], 'year': year, 'scope': scope,
                                    **seasonality_metrics([row for row in rows if row['year'] == year], scope)})
            series = [{'period': row['period'], 'value': row[foreign_key]} for row in rows]
            forecast = forecast_series(series)
            forecast_record = {'pref_code': code, 'pref_name': rows[0]['pref_name'], 'scope': scope, **forecast}
            forecasts.append(forecast_record)
            for result in forecast.get('models', []):
                twelve = result.get('twelve_month') or {}
                model_scores.append({'pref_code': code, 'pref_name': rows[0]['pref_name'], 'scope': scope, 'model': result['model'],
                                     'label': result['label'], 'selected': forecast.get('model') == result['model'],
                                     'wape_pct': result['wape_pct'], 'mae': result['mae'], 'rmse': result['rmse'],
                                     'fold_count': result['fold_count'], 'twelve_month_wape_pct': twelve.get('wape_pct')})
            season = next(row for row in season_rows if row['pref_code'] == code and row['scope'] == scope and row['year'] == full_year)
            base = annual_sum(rows, foreign_key, full_year)
            prior = annual_sum(rows, foreign_key, full_year - 1)
            months_current = sorted(row['month'] for row in rows if row['year'] == 2026)
            current = annual_sum(rows, foreign_key, 2026, months_current)
            ytd_prior = annual_sum(rows, foreign_key, 2025, months_current)
            projected_comparable = [point for point in forecast['points'] if point['period'].startswith('2027-') and int(point['period'][5:]) in months_current]
            projected = sum(point['point'] for point in projected_comparable) if len(projected_comparable) == len(months_current) else None
            metric = {**season, 'inbound_2025': base, 'inbound_2024': prior, 'inbound_2026_ytd': current,
                      'actual_growth_2025_pct': growth(base, prior), 'ytd_growth_2026_pct_including_break': growth(current, ytd_prior),
                      'forecast_next12': sum(point['point'] for point in forecast['points']) if forecast['available'] else None,
                      'forecast_2027_comparable': projected, 'forecast_comparable_growth_pct': growth(projected, current),
                      'forecast_model': forecast.get('model_label'), 'forecast_wape_pct': forecast.get('wape_pct'),
                      'twelve_month_wape_pct': forecast.get('twelve_month_wape_pct'),
                      'baseline_wape_pct': forecast.get('baseline_wape_pct'),
                      'scenario_20pct': capacity_scenario([row for row in rows if row['year'] == full_year], scope, 20)}
            metrics.append(metric)
    for scope in ['resort', 'all']:
        selected = [metric for metric in metrics if metric['scope'] == scope]
        total_24 = sum(row['inbound_2024'] for row in selected if row['inbound_2024'] is not None)
        total_25 = sum(row['inbound_2025'] for row in selected if row['inbound_2025'] is not None)
        national_growth = growth(total_25, total_24)
        for row in selected:
            row['share_2025_pct'] = ratio(row['inbound_2025'], total_25, 100)
            old_share = ratio(row['inbound_2024'], total_24, 100)
            row['share_change_2025_pp'] = None if old_share is None or row['share_2025_pct'] is None else row['share_2025_pct'] - old_share
            row['growth_excess_national_pp'] = None if row['actual_growth_2025_pct'] is None or national_growth is None else row['actual_growth_2025_pct'] - national_growth
    summaries = []
    for scope in ['resort', 'all']:
        selected = [metric for metric in metrics if metric['scope'] == scope]
        cv_pairs = [row for row in selected if row['inbound_cv'] is not None and row['domestic_cv'] is not None]
        reductions = [row for row in selected if row['combined_cv_reduction_pct'] is not None]
        errors = [row['forecast_wape_pct'] for row in selected if row['forecast_wape_pct'] is not None]
        summaries.append({'scope': scope, 'year': full_year, 'prefectures': len(selected),
                          'foreign_flatter_count': sum(row['inbound_cv'] < row['domestic_cv'] for row in cv_pairs),
                          'comparable_cv_count': len(cv_pairs), 'median_inbound_cv': median(row['inbound_cv'] for row in cv_pairs),
                          'median_domestic_cv': median(row['domestic_cv'] for row in cv_pairs),
                          'combined_smoother_count': sum(row['combined_cv_reduction_pct'] > 0 for row in reductions),
                          'negative_correlation_count': sum(row['domestic_inbound_correlation'] is not None and row['domestic_inbound_correlation'] < 0 for row in selected),
                          'median_wape_pct': median(errors) if errors else None,
                          'models_selected': dict(Counter(row['forecast_model'] for row in selected))})
    sensitivity = []
    for scope in ['resort', 'all']:
        for year in [2019, 2024, 2025]:
            pairs = [row for row in season_rows if row['scope'] == scope and row['year'] == year and row['domestic_cv'] is not None and row['inbound_cv'] is not None]
            sensitivity.append({'scope': scope, 'year': year, 'foreign_flatter_count': sum(row['inbound_cv'] < row['domestic_cv'] for row in pairs),
                                'prefectures': len(pairs), 'median_domestic_cv': median(row['domestic_cv'] for row in pairs),
                                'median_inbound_cv': median(row['inbound_cv'] for row in pairs)})
    return {'meta': {'generated_at': datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
                     'first_period': min(row['period'] for row in monthly), 'latest_period': latest, 'baseline_year': full_year,
                     'forecast_first': next_period(latest), 'forecast_last': next_period(latest, 12),
                     'monthly_rows': len(monthly), 'source_count': len(sources), 'analysis_version': '2.0.0',
                     'as_of_date': AS_OF_DATE, 'nowcast_until': AS_OF_DATE[:7],
                     'forecast_comparable_label': '2027年1〜9月／2026年1〜9月（同じ層化基準）',
                     'methodology_break': '2026-01', 'forecast_train_start': TRAIN_START},
            'summary': summaries, 'sensitivity': sensitivity, 'metrics': metrics, 'seasonality': season_rows,
            'forecasts': forecasts, 'monthly': monthly, 'model_scores': model_scores, 'sources': sources,
            'method': {'models': MODELS, 'cv_origins': CV_ORIGINS, 'cv_horizon': 6, 'diagnostic_origin': '2024-12', 'diagnostic_horizon': 12,
                       'selection_rule': '季節ナイーブよりWAPEが5%以上改善し、3折中2折以上で改善した場合のみ複雑な候補を選ぶ。',
                       'damping': DAMPING, 'trend_ridge': SLOPE_RIDGE,
                       'band_label': '過去誤差の80%点等から作る参考幅（80%予測区間ではない）',
                       'limits': ['2026年は新基準9か月のみ。旧基準でのモデル検証がそのまま通用する保証はない。',
                                  '過去検証は現在取得した確定値を利用し、公表当時の速報版を再現するリアルタイム検証ではない。',
                                  '2020〜2022年は履歴表示に保持し、現在のモデル学習と季節性の基準から除外する。',
                                  '為替・航空供給・国籍・政策等の外生要因は未投入。統計的な継続条件付き予測。',
                                  '地域全体の人泊予測から新設ホテルの獲得需要・ADR・利益を識別できない。',
                                  '6か月評価のテスト期間は重複する。独立な3標本の評価とは解釈しない。',
                                  '12か月評価は2025年の1回のみ。モデル選択には使わず参考値として表示する。']}}


def fmt(value, digits=1, suffix=''):
    return '算出不可' if value is None else f'{value:,.{digits}f}{suffix}'


def write_report(study):
    meta = study['meta']
    lines = ['# インバウンド需要：季節性・地域差・条件付き予測', '',
             f'生成：{meta["generated_at"]}。観測期間：{meta["first_period"]}〜{meta["latest_period"]}。月次{meta["monthly_rows"]:,}行。', '',
             '## 1. 「外国人客は平坦か」の検証', '',
             '同じ縦軸で小さな系列が平坦に見える問題を避け、月間人泊を月の日数で割り、1日当たり人泊の変動係数CV（母標準偏差÷平均）で比較。人数の大小と相対変動を分ける。', '',
             '|施設範囲|外国人CV＜国内CVの県|国内CV中央値|外国人CV中央値|合計CV＜国内CVの県|国内外の相関＜0の県|', '|---|---:|---:|---:|---:|---:|']
    for summary in study['summary']:
        lines.append(f'|{"リゾートホテル" if summary["scope"] == "resort" else "全宿泊施設"}|{summary["foreign_flatter_count"]}/{summary["comparable_cv_count"]}|{fmt(summary["median_domestic_cv"],3)}|{fmt(summary["median_inbound_cv"],3)}|{summary["combined_smoother_count"]}/47|{summary["negative_correlation_count"]}/47|')
    lines += ['', '上表は2025年の完全な12か月による比較。年内の成長やイベントの影響も含む相対変動であり、純粋な季節成分だけの分散ではない。外国人客が平坦という一般的な仮説と、外国人客を組み合わせると合計が平準化されるという仮説は異なる。合計CVの低下は観測された構成の記述であり、外国人客を増やす施策の因果効果ではない。', '',
              '### 比較年を変えた感度確認', '',
              '|施設範囲|年|外国人CV＜国内CVの県|国内CV中央値|外国人CV中央値|', '|---|---:|---:|---:|---:|']
    for row in study['sensitivity']:
        lines.append(f'|{"リゾート" if row["scope"] == "resort" else "全施設"}|{row["year"]}|{row["foreign_flatter_count"]}/{row["prefectures"]}|{fmt(row["median_domestic_cv"],3)}|{fmt(row["median_inbound_cv"],3)}|')
    lines += ['',
              '## 2. 地域ごとの成長', '',
              '同一定義の2024→2025年を実績比較の中心とし、増減人泊・増減率・全国シェア変化を区別する。少数の外国人客からの高い伸び率を、大きな追加需要と同じ意味にしない。2026年の前年比には層化変更の影響を含む。', '',
              '## 3. 時系列予測と検証', '',
              f'予測範囲：{meta["forecast_first"]}〜{meta["forecast_last"]}。現在の学習対象は2023年1月以降。コロナ禍の急減・再開を長期の通常成長として外挿しない。', '',
              '- 3候補：季節ナイーブ（月の日数調整）、季節性＋直近水準、季節性＋減衰トレンド。大規模なSARIMA探索を47県の短い回復系列へ無条件に適用しない。',
              '- 分析基準日2026年12月15日。詳細統計未公表の2026年10〜12月は未公表月・当月の推計で、2027年1〜9月が将来予測。観測最終月から12か月の出力に両方を含む。',
              '- 季節指数は予測起点までの直近2つの完全暦年から、log(1＋1日当たり人泊)を年内中心化して推定する。',
              '- トレンド候補は季節調整後の直近18か月以内を使用し、傾きを0へ縮小（ridge=72）、将来への伸びを減衰（φ=0.85）。標準Holtモデルの尤度推定ではなく、実装を明示した小規模モデル。',
              '- 選択用：2024年12月、2025年3月、2025年6月を起点に各6か月予測。未来のデータは学習・季節指数作成に使わない。期間は重複する。',
              '- 過去検証には現在取得した確定値を使用する。過去の各公表日に入手可能だった速報版を再現したリアルタイム評価ではなく、改訂の影響を含みうる。',
              '- 選択規則：季節ナイーブのWAPEを5%以上改善し、3折のうち2折以上で改善する候補のみ採用。MAE・RMSE・WAPEを出力する。',
              '- 別診断：2024年末までで学習し2025年12か月を予測。選択には使わないが完全独立の最終テストでもなく、6か月評価の対象と重複する。12か月先の精度を強く保証するデータ量はない。',
              '- 2026年は新基準として水準を再推定。ナイーブは新基準で観測できた同月比の中央値で前年パターンを調整。他の2モデルの直近水準・傾きは2026年の観測だけで推定。季節パターンは過去完全年から借りる。',
              '- 主な成長見通しは2027年1〜9月の予測対2026年1〜9月の観測。比較する月と層化基準を揃える。基準変更の効果を推計・除去したという意味ではない。',
              '- 参考帯は過去誤差を現在の水準へ換算した幅。将来の80%予測区間・信頼区間とは呼ばず、被覆率も保証しない。2026年の基準変更、将来のショックや季節性変化の不確実性を網羅しない。', '',
              '|施設範囲|選択モデルの6か月WAPE中央値|採用モデルの県数|', '|---|---:|---|']
    for summary in study['summary']:
        lines.append(f'|{"リゾート" if summary["scope"] == "resort" else "全施設"}|{fmt(summary["median_wape_pct"],1,"%")}|{summary["models_selected"]}|')
    lines += ['', '## 4. リゾートホテル：県別結果', '',
              '出店推奨順位ではない。2025年外国人人泊の大きい順で、規模・成長・安定化・予測誤差を併記。', '',
              '|県|2025年外国人人泊|2025前年比|外国人CV|国内CV|合計CV低下率|2027年1〜9月の増減見通し|6か月WAPE|12か月WAPE|', '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for row in sorted([row for row in study['metrics'] if row['scope'] == 'resort'], key=lambda row: -(row['inbound_2025'] or 0)):
        lines.append(f'|{row["pref_name"]}|{fmt(row["inbound_2025"],0)}|{fmt(row["actual_growth_2025_pct"],1,"%")}|{fmt(row["inbound_cv"],3)}|{fmt(row["domestic_cv"],3)}|{fmt(row["combined_cv_reduction_pct"],1,"%")}|{fmt(row["forecast_comparable_growth_pct"],1,"%")}|{fmt(row["forecast_wape_pct"],1,"%")}|{fmt(row["twelve_month_wape_pct"],1,"%")}|')
    lines += ['', '## 5. 稼働率と売上への接続', '',
              '2025年の各月の利用客室数÷客室稼働率から販売可能客室泊数を逆算する（丸めを含む参考値）。外国人の増減人泊÷仮定の1室人数を増減客室泊数へ換算し、国内需要・供給を固定した条件付き試算を行う。各月の空室上限を適用するため、満室期へ集中する増加は全量を吸収できない。', '',
              '増減客室泊数×仮定ADRは**地域全体**の客室売上増分。新設ホテルがその売上を獲得するという予測ではない。平均1室人数・ADR・国内客との代替・供給増加を実証していない。2025年の供給を2027年の実測値と解釈しない。', '',
              '## 6. 出典と再現', '',
              '- [実際の原本取得記録・PDFの参照ページ](inbound_data_sources.md)',
              '- 取得：`python -X utf8 scripts/collect_inbound.py`',
              '- 再計算：`python -X utf8 scripts/analyze_inbound.py`',
              '- `public/data/inbound.json`、`inbound_metrics.csv`、`inbound_forecasts.csv`、`inbound_model_scores.csv`を生成。',
              '- 方法の参考：[Forecasting: Principles and Practice — 時系列交差検証](https://otexts.com/fpp3/tscv.html)、[ベンチマーク・予測の道具](https://otexts.com/fpp3/toolbox.html)。実装は本資料とソースコードに記した独自の小規模モデルであり、参照書のETS実装と同一ではない。', '']
    (ROOT / 'docs/inbound_analysis.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    rows = json.loads((ROOT / 'data/processed/inbound_monthly.json').read_text(encoding='utf-8'))
    sources = json.loads((ROOT / 'data/processed/inbound_catalog.json').read_text(encoding='utf-8'))
    study = build_study(rows, sources)
    save_json(ROOT / 'public/data/inbound.json', study)
    save_json(ROOT / 'data/processed/inbound_study.json', study)
    write_csv(ROOT / 'public/data/inbound_metrics.csv', [{key: value for key, value in row.items() if not isinstance(value, dict)} for row in study['metrics']])
    write_csv(ROOT / 'public/data/inbound_seasonality.csv', study['seasonality'])
    write_csv(ROOT / 'public/data/inbound_monthly.csv', rows)
    write_csv(ROOT / 'public/data/inbound_model_scores.csv', study['model_scores'])
    forecast_rows = []
    for row in study['forecasts']:
        for point in row['points']:
            forecast_rows.append({'pref_code': row['pref_code'], 'pref_name': row['pref_name'], 'scope': row['scope'], 'model': row.get('model'), **point})
    write_csv(ROOT / 'public/data/inbound_forecasts.csv', forecast_rows)
    write_report(study)
    for source, target in [('inbound_analysis.md', 'inbound_report.md'), ('inbound_data_sources.md', 'inbound_sources.md')]:
        (ROOT / 'public/data' / target).write_text((ROOT / 'docs' / source).read_text(encoding='utf-8'), encoding='utf-8')
    print(json.dumps({'meta': study['meta'], 'summary': study['summary']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
