"""Statistical, chronological and source-boundary regressions for the inbound study."""
import calendar
import copy
import unittest
from openpyxl import Workbook

from scripts.analyze_inbound import (backtest, capacity_scenario, cv, forecast_series, next_period,
                                    predict, score, seasonality_metrics, validate_monthly)
from scripts.collect_inbound import PREF_NAMES, prefecture_rows_compatible


def series(start='2023-01', length=45, daily=100):
    output = []
    for index in range(length):
        period = next_period(start, index)
        year, month = map(int, period.split('-'))
        output.append({'period': period, 'value': daily * calendar.monthrange(year, month)[1]})
    return output


def months(year=2025):
    return [{'pref_code': '01', 'pref_name': '北海道', 'year': year, 'month': month,
             'period': f'{year}-{month:02d}', 'domestic_guest_nights': 100 * calendar.monthrange(year, month)[1],
             'inbound_guest_nights': 10 * calendar.monthrange(year, month)[1],
             'total_guest_nights': 110 * calendar.monthrange(year, month)[1],
             'resort_domestic_guest_nights': 100 * calendar.monthrange(year, month)[1],
             'resort_inbound_guest_nights': 10 * calendar.monthrange(year, month)[1],
             'resort_guest_nights': 110 * calendar.monthrange(year, month)[1],
             'resort_sold_room_nights': 100, 'resort_occupancy': 50,
             'total_sold_room_nights': 100, 'total_occupancy': 50} for month in range(1, 13)]


class InboundSeasonalityTests(unittest.TestCase):
    def test_leap_and_month_length_do_not_create_daily_seasonality(self):
        result = seasonality_metrics(months(2024), 'resort')
        self.assertEqual(result['domestic_cv'], 0)
        self.assertEqual(result['inbound_cv'], 0)
        self.assertIsNone(result['inbound_to_domestic_cv'])

    def test_small_absolute_foreign_series_can_be_more_variable(self):
        rows = months()
        for index, row in enumerate(rows):
            row['resort_domestic_guest_nights'] = 10000 + index * 10
            row['resort_inbound_guest_nights'] = 1 if index < 6 else 100
            row['resort_guest_nights'] = row['resort_domestic_guest_nights'] + row['resort_inbound_guest_nights']
        result = seasonality_metrics(rows, 'resort')
        self.assertGreater(result['inbound_cv'], result['domestic_cv'])

    def test_missing_is_not_imputed_or_treated_as_zero(self):
        self.assertIsNone(cv([0] * 12))
        self.assertIsNone(cv([1] * 11))
        rows = months()
        rows[2]['resort_inbound_guest_nights'] = None
        self.assertIsNone(seasonality_metrics(rows, 'resort')['inbound_cv'])
        self.assertIsNone(seasonality_metrics(rows[:-1], 'resort')['domestic_cv'])

    def test_scope_keeps_resort_and_all_facility_separate(self):
        rows = months()
        rows[0]['resort_inbound_guest_nights'] *= 10
        rows[0]['resort_guest_nights'] = rows[0]['resort_domestic_guest_nights'] + rows[0]['resort_inbound_guest_nights']
        self.assertEqual(seasonality_metrics(rows, 'all')['inbound_cv'], 0)
        self.assertGreater(seasonality_metrics(rows, 'resort')['inbound_cv'], 0)


class InboundForecastTests(unittest.TestCase):
    def test_calendar_shift_and_daily_naive(self):
        self.assertEqual(next_period('2025-12'), '2026-01')
        self.assertEqual(next_period('2024-01', -1), '2023-12')
        training = series(length=24)
        predicted = predict(training, 'seasonal_naive', 12)
        self.assertEqual(predicted[1], 2800)

    def test_new_regime_level_is_applied_once(self):
        training = series()
        for row in training:
            if row['period'] >= '2026-01':
                row['value'] *= 2
        predicted = predict(training, 'seasonal_naive', 12)
        for offset, value in enumerate(predicted, 1):
            period = next_period('2026-09', offset)
            year, month = map(int, period.split('-'))
            self.assertEqual(value, 200 * calendar.monthrange(year, month)[1])

    def test_training_gap_and_missing_cell_rejected(self):
        training = series()
        with self.assertRaisesRegex(ValueError, 'gap'):
            predict(training[:10] + training[11:], 'damped_trend')
        training[4]['value'] = None
        with self.assertRaisesRegex(ValueError, 'imputation'):
            predict(training, 'seasonal_level')

    def test_future_data_cannot_enter_model_selection(self):
        training = series()
        before = backtest(training)
        altered = copy.deepcopy(training)
        for row in altered:
            if row['period'] >= '2026-01':
                row['value'] = 10 ** 12
        after = backtest(altered)
        self.assertEqual(before[1], after[1])
        self.assertEqual(before[2], after[2])

    def test_pandemic_is_not_learned_as_growth(self):
        training = series()
        history = series('2020-01', 36, daily=100000)
        self.assertEqual(forecast_series(training)['points'], forecast_series(history + training)['points'])

    def test_perfect_baseline_is_not_replaced(self):
        result = forecast_series(series())
        self.assertTrue(result['available'])
        self.assertEqual(result['model'], 'seasonal_naive')
        self.assertEqual(result['wape_pct'], 0)
        self.assertEqual(len(result['points']), 12)
        self.assertEqual(sum(row['kind'] == 'nowcast' for row in result['points']), 3)
        self.assertEqual(sum(row['kind'] == 'forecast' for row in result['points']), 9)
        self.assertTrue(all(0 <= row['lower_reference'] <= row['point'] <= row['upper_reference'] for row in result['points']))

    def test_zero_target_error_rate_is_undefined(self):
        self.assertIsNone(score([0, 0], [0, 0])['wape_pct'])
        with self.assertRaises(ValueError):
            score([1], [1, 2])
        result = forecast_series(series(daily=0))
        self.assertFalse(result['available'])


class CapacityScenarioTests(unittest.TestCase):
    def fixture(self):
        rows = months()
        for row in rows:
            row['resort_inbound_guest_nights'] = 100
        return rows

    def test_roomnight_conversion_and_capacity(self):
        result = capacity_scenario(self.fixture(), 'resort', 20, 2, 20000)
        self.assertEqual(result['incremental_sold_room_nights'], 120)
        self.assertEqual(result['occupancy_uplift_pp'], 5)
        self.assertEqual(result['incremental_regional_room_revenue_yen'], 2400000)

    def test_monthly_capacity_not_annual_spare_sum_caps_gain(self):
        rows = self.fixture()
        for row in rows:
            row['resort_occupancy'] = 100
        result = capacity_scenario(rows, 'resort', 300)
        self.assertEqual(result['scenario_occupancy_pct'], 100)
        self.assertEqual(result['incremental_sold_room_nights'], 0)
        self.assertGreater(result['unabsorbed_room_nights'], 0)

    def test_null_zero_capacity_and_invalid_scenarios(self):
        rows = self.fixture()
        rows[0]['resort_occupancy'] = None
        self.assertIsNone(capacity_scenario(rows, 'resort', 20))
        rows[0]['resort_occupancy'] = 0
        self.assertIsNone(capacity_scenario(rows, 'resort', 20))
        with self.assertRaises(ValueError):
            capacity_scenario(self.fixture(), 'resort', 20, 0)


class HistoricalSourceTests(unittest.TestCase):
    def test_code_free_names_join_exactly_not_position(self):
        sheet = Workbook().active
        sheet.append(['全国', 12345])
        for name in reversed(PREF_NAMES):
            sheet.append(['　' + name, 1])
        output = prefecture_rows_compatible(sheet)
        self.assertEqual(output['01'][0], '北海道')
        self.assertEqual(output['47'][0], '沖縄県')

    def test_mismatched_code_name_rejected(self):
        sheet = Workbook().active
        for name in PREF_NAMES:
            sheet.append([name, 1])
        sheet.cell(1, 1, '47北海道')
        with self.assertRaisesRegex(ValueError, 'mismatch'):
            prefecture_rows_compatible(sheet)

    def test_missing_entire_month_detected(self):
        rows = []
        for code in range(1, 48):
            for row in months():
                row['pref_code'] = f'{code:02d}'
                rows.append(row)
        validate_monthly(rows)
        with self.assertRaisesRegex(ValueError, 'consecutive'):
            validate_monthly([row for row in rows if row['month'] != 6])


if __name__ == '__main__':
    unittest.main()
