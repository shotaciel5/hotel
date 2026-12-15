"""Validate the financial decision boundaries and actual source population joins."""
import calendar
import json
import unittest
from pathlib import Path

from scripts.analyze_investment import (financials, required_occupancy, land_ceiling,
                                        equal_yield_land, weighted_occupancy, nondominated, parse_areas)

ROOT = Path(__file__).resolve().parents[1]


class InvestmentEconomicsTests(unittest.TestCase):
    def test_confirmed_per_room_price_and_construction(self):
        result = financials(70, 100000)
        self.assertEqual(result['construction_yen'], 9000000000)
        self.assertEqual(result['land_cost_yen'], 3000000000)
        self.assertEqual(result['revenue_yen'], 2069550000)
        self.assertAlmostEqual(result['specified_cost_profit_yen'], 724342500)
        self.assertAlmostEqual(result['simple_yield_pct'], 6.0361875)

    def test_required_rate_and_land_ceiling_are_inverse_at_boundary(self):
        for rate in [4, 6, 8, 10]:
            for land in [0, 10000, 50000, 200000]:
                occ = required_occupancy(land, rate)
                if occ <= 100:
                    self.assertAlmostEqual(land_ceiling(occ, rate), land)
                    self.assertAlmostEqual(financials(occ, land)['simple_yield_pct'], rate)

    def test_infeasible_conditions_are_not_clipped(self):
        self.assertLess(land_ceiling(50, 6), 0)
        self.assertGreater(required_occupancy(200000, 10), 100)
        self.assertIsNone(financials(0, 10000)['simple_payback_years'])

    def test_price_reversal_produces_equal_returns(self):
        price_b = equal_yield_land(78, 150000, 66)
        self.assertAlmostEqual(financials(78, 150000)['simple_yield_pct'], financials(66, price_b)['simple_yield_pct'])
        self.assertGreater(financials(66, price_b - 1000)['simple_yield_pct'], financials(78, 150000)['simple_yield_pct'])
        self.assertLess(equal_yield_land(80, 10000, 20), 0)

    def test_unphysical_values_are_rejected(self):
        for value in [-1, 101, float('nan'), True]:
            with self.assertRaises(ValueError):
                financials(value, 0)
        with self.assertRaises(ValueError):
            financials(50, -1)
        with self.assertRaises(ValueError):
            land_ceiling(50, 0)

    def test_equal_annual_occupancy_has_equal_profit_despite_seasonality(self):
        flat = [{'year': 2025, 'month': m, 'resort_occupancy': 60} for m in range(1, 13)]
        seasonal = [dict(r) for r in flat]
        seasonal[0]['resort_occupancy'] = 80
        seasonal[1]['resort_occupancy'] = 60 - 20 * 31 / 28
        self.assertAlmostEqual(weighted_occupancy(flat), weighted_occupancy(seasonal))
        self.assertAlmostEqual(financials(weighted_occupancy(flat), 50000)['revenue_yen'], financials(weighted_occupancy(seasonal), 50000)['revenue_yen'])

    def test_month_length_leap_year_and_missing_data(self):
        rows = [{'year': 2024, 'month': m, 'resort_occupancy': 70 if m == 2 else 50} for m in range(1, 13)]
        self.assertAlmostEqual(weighted_occupancy(rows), (50 * 366 + 20 * 29) / 366)
        self.assertIsNone(weighted_occupancy(rows[:-1]))
        rows[0]['resort_occupancy'] = None
        self.assertIsNone(weighted_occupancy(rows))

    def test_dominance_requires_all_criteria_and_at_least_one_strict(self):
        rows = [{'pref_code': 'a', 'x': 80, 'y': 60}, {'pref_code': 'b', 'x': 70, 'y': 55},
                {'pref_code': 'c', 'x': 65, 'y': 90}, {'pref_code': 'd', 'x': 80, 'y': 60}]
        self.assertEqual(nondominated(rows, ['x', 'y']), ['a', 'c', 'd'])


class InvestmentSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / 'public/data/investment.json').read_text(encoding='utf-8'))

    def test_all_prefectures_and_complete_years(self):
        data = self.data
        self.assertEqual(len(data['metrics']), 47)
        self.assertEqual(len(data['history']), 188)
        self.assertEqual(len(data['monthly']), 2256)
        self.assertEqual({r['pref_code'] for r in data['metrics']}, {f'{i:02d}' for i in range(1, 48)})
        for r in data['metrics']:
            self.assertIn('未確定', r['site_price_status'])
            self.assertNotIn('actual_site_price', r)
            self.assertEqual(len(r['land_price_scenarios']), 5)
            self.assertIn('forecast_wape_pct', r['inbound_evidence'])

    def test_area_municipality_joins_include_parenthetical_names(self):
        areas = parse_areas()
        self.assertEqual(len(areas), 1690)
        self.assertTrue(all(r['municipalities'] for r in areas))
        for name in ['京都府（京都市を除く）', '大阪府（大阪市を除く）']:
            row = next(r for r in areas if r['area_name'] == name)
            self.assertNotIn(name[:3] + '市', [c['name'] for c in row['municipalities']])
        for pref in {r['pref_code'] for r in self.data['areas']}:
            self.assertAlmostEqual(sum(r['share_of_pref_all_facility_pct'] for r in self.data['areas'] if r['pref_code'] == pref), 100)

    def test_financial_table_matches_observed_monthly_values(self):
        for metric in self.data['metrics']:
            rows = [r for r in self.data['monthly'] if r['pref_code'] == metric['pref_code'] and r['year'] == 2025]
            occ = sum(calendar.monthrange(2025, r['month'])[1] * r['reference_occupancy_pct'] for r in rows) / 365
            self.assertAlmostEqual(metric['reference_occupancy_pct'], occ)
            self.assertAlmostEqual(metric['land_ceilings']['6'], land_ceiling(occ, 6))
            self.assertAlmostEqual(metric['required_market_share_at_70_pct'], 45990 / metric['resort_sold_room_nights'] * 100)

    def test_all_sources_and_filtered_points_are_traceable(self):
        source_ids = {s['source_id'] for s in self.data['sources']}
        self.assertIn('L01-2026', source_ids)
        self.assertIn('D1-area-2025', source_ids)
        self.assertIn('D1-2025', source_ids)
        for source in self.data['sources']:
            self.assertEqual(len(source['sha256']), 64)
            self.assertTrue(source['downloaded_at'])
        self.assertEqual(self.data['land_audit']['all_point_count'], 25565)
        self.assertEqual(self.data['land_audit']['hospitality_count'], 64)
        self.assertEqual(self.data['land_audit']['hospitality_area_ge10000_count'], 0)
        self.assertTrue(all(p['area_m2'] < 10000 and p['source_id'] == 'L01-2026' for p in self.data['land_reference_points']))


if __name__ == '__main__':
    unittest.main()
