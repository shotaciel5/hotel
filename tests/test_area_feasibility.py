"""Check the evidential boundaries of achieved prices, seasonal samples and site conditions."""
from datetime import date
import json
from pathlib import Path
import unittest

from scripts.analyze_area_feasibility import (aggregate_periods, equivalent_occupancy,
    land_evidence, nhr_table, whole_land_requirement, parse_yen)

ROOT = Path(__file__).resolve().parents[1]


class AreaCalculationTests(unittest.TestCase):
    def test_half_years_are_combined_by_sold_and_available_denominators(self):
        periods = [{'id':'x','period':'2025-01/06','days':181,'room_revenue_yen':1000000,'adr_yen':10000,'revpar_yen':5000},
                   {'id':'x','period':'2025-07/12','days':184,'room_revenue_yen':6000000,'adr_yen':30000,'revpar_yen':20000}]
        result = aggregate_periods(periods)
        self.assertAlmostEqual(result['adr_yen'], 7000000/300)
        self.assertAlmostEqual(result['revpar_yen'], 7000000/500)
        self.assertAlmostEqual(result['occupancy_pct'], 60)
        self.assertNotEqual(result['adr_yen'], 20000)

    def test_summer_alone_or_different_hotels_cannot_become_an_annual_case(self):
        p = {'id':'a','period':'2025-07/12','days':184,'room_revenue_yen':6000000,'adr_yen':30000,'revpar_yen':20000}
        with self.assertRaises(ValueError):
            aggregate_periods([p])
        q = {**p,'id':'b','period':'2025-01/06','days':181}
        with self.assertRaises(ValueError):
            aggregate_periods([q,p])

    def test_full_asking_total_not_prorated_to_30000_m2(self):
        r = whole_land_requirement(200000000, 6)
        self.assertEqual(r['investment_yen'], 9200000000)
        self.assertAlmostEqual(r['required_occupancy_pct'], 552000000 / 1034775000 * 100)
        self.assertGreater(r['required_occupancy_pct'], whole_land_requirement(200000000/38042.03*30000,6)['required_occupancy_pct'])
        self.assertIsNone(whole_land_requirement(None,6))

    def test_equivalent_revenue_rate_is_an_identity_without_clipping(self):
        self.assertAlmostEqual(equivalent_occupancy(27028), 60.06222222222)
        self.assertGreater(equivalent_occupancy(50000),100)
        with self.assertRaises(ValueError):
            equivalent_occupancy(-1)

    def test_money_units_do_not_mix_yen_and_man(self):
        self.assertEqual(parse_yen('2億円'),200000000)
        self.assertEqual(parse_yen('3億7,268万円'),372680000)
        self.assertEqual(parse_yen('30,000万円'),300000000)


class AreaSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / 'public/data/area_feasibility.json').read_text(encoding='utf-8'))
        cls.sources = {s['source_id']:s for s in cls.data['sources']}

    def test_actual_annual_fusaki_and_398_rooms_are_source_based(self):
        r = next(r for r in self.data['properties'] if r['id']=='D84')
        self.assertEqual(r['rooms'],398)
        self.assertAlmostEqual(r['adr_yen'],41488.805368473564)
        self.assertAlmostEqual(r['occupancy_pct'],80.58649389667298)
        self.assertEqual(len(r['periods']),2)
        self.assertGreater(r['periods'][1]['adr_yen'],50000)
        self.assertLess(r['adr_yen'],45000)

    def test_kimitsu_full_year_and_post_sale_missingness_are_distinct(self):
        r = next(r for r in self.data['properties'] if r['id']=='kimitsu')
        self.assertEqual(r['rooms'],41)
        self.assertEqual(r['period'],'2024年6月〜2025年5月')
        self.assertEqual(len(self.data['kimitsu_monthly']),12)
        partial = self.data['kimitsu_recent_partial']
        self.assertFalse(partial['complete_12months'])
        self.assertEqual(len(partial['missing_months']),3)
        table = nhr_table('NHR-2025-hotel',52,1,30168)
        self.assertEqual(table['adr'][9:12],[None,None,None])
        self.assertEqual(table['adr'][-1],31137)

    def test_shortfall_control_site_and_sold_land_never_become_ready(self):
        rows = self.data['land_listings']
        shirahama = next(r for r in rows if r['id']=='shirahama_takiguchi')
        self.assertEqual(shirahama['area_shortfall_m2'],139)
        self.assertFalse(shirahama['whole_purchase_case'])
        control = next(r for r in rows if r['id']=='eba_2298')
        self.assertIn('対照',control['status'])
        self.assertFalse(control['whole_purchase_case'])
        sold = next(r for r in rows if r['id']=='eba_538')
        self.assertTrue(sold['sold'])
        self.assertIsNone(sold['asking_yen'])
        self.assertIsNone(sold['asking_yen_m2'])
        self.assertTrue(all(not r['decision_ready'] for r in rows))

    def test_expired_listing_requires_recheck_not_current_price(self):
        review = json.loads((ROOT / 'data/curated/area_feasibility.json').read_text(encoding='utf-8'))['land_reviews'][0]
        r = land_evidence(review,self.sources,date(2026,12,21))
        self.assertTrue(r['expired'])
        self.assertIn('期限経過',r['status'])
        self.assertFalse(r['whole_purchase_case'])

    def test_districts_keep_fiscal_period_scope_and_published_rounding(self):
        self.assertEqual(len(self.data['districts']),12)
        for r in self.data['districts']:
            self.assertIn('4月〜',r['period'])
            self.assertLess(abs(r['adr_yen']*r['occupancy_pct']/100-r['revpar_yen']), r['adr_yen']*.0005+2)
            self.assertAlmostEqual(r['same_revenue_occupancy_pct'],r['revpar_yen']/45000*100)

    def test_pdf_fallback_recovers_tables_and_all_originals_have_hashes(self):
        pages=json.loads((ROOT/'data/processed/area_sources/NHR-2025-hotel.pages.json').read_text(encoding='utf-8'))
        self.assertEqual(pages[51]['extraction_engine'],'PDFium fallback')
        self.assertIn('31,137',pages[51]['text'])
        self.assertEqual(len(self.sources),13)
        self.assertTrue(all(len(s['sha256'])==64 and s['status']=='取得済み' for s in self.sources.values()))
        self.assertTrue(all(s['checked_at']==s['downloaded_at'] for s in self.sources.values()))

    def test_context_keeps_people_nights_separate_and_complete(self):
        self.assertEqual(len(self.data['area_context']),6)
        self.assertEqual(len(self.data['area_context_monthly']),72)
        self.assertEqual(self.data['context_source']['source_id'],'D1-area-2025')
        island = next(r for r in self.data['area_context'] if r['area_name']=='沖縄県石垣・宮古')
        self.assertLess(island['seasonality']['combined_cv_reduction_pct'],0)
        self.assertAlmostEqual(island['seasonality']['foreign_share_in_domestic_low3_pct'],12.0,delta=.1)
        for area in self.data['area_context']:
            months=[r for r in self.data['area_context_monthly'] if r['area_id']==area['area_id']]
            self.assertEqual({r['month'] for r in months},set(range(1,13)))
            self.assertAlmostEqual(sum(r['total_guest_nights'] for r in months),area['total_guest_nights'],delta=100)
            self.assertEqual(area['seasonality']['complete_months'],12)
            self.assertTrue(all(0<=r['inbound_guest_nights']<=r['total_guest_nights'] for r in months))


if __name__ == '__main__':
    unittest.main()
