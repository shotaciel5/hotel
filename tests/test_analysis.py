"""Tests for statistical semantics and broken-data safeguards."""
import unittest

from scripts.analyze import (
    build_metrics, correlation, growth, ranks, safe_ratio, seasonality,
    spearman, validate_data,
)


def annual_row(code="01", year=2025, resort=1200, total=2400, occupancy=61.7):
    return {"pref_code": code, "pref_name": f"県{code}", "year": year,
            "total_guest_nights": total, "resort_guest_nights": resort,
            "domestic_guest_nights": total * .75, "inbound_guest_nights": total * .25,
            "resort_domestic_guest_nights": resort * .75, "resort_inbound_guest_nights": resort * .25,
            "annual_resort_occupancy": occupancy}


def months(code="01", year=2025):
    return [{"pref_code": code, "pref_name": f"県{code}", "year": year, "month": month,
             "total_guest_nights": 200, "resort_guest_nights": 100,
             "domestic_guest_nights": 150, "inbound_guest_nights": 50,
             "resort_domestic_guest_nights": 75, "resort_inbound_guest_nights": 25,
             "resort_occupancy": 40 + month} for month in range(1, 13)]


class AnalysisTests(unittest.TestCase):
    def test_missing_is_not_zero(self):
        self.assertIsNone(safe_ratio(None, 100))
        self.assertEqual(safe_ratio(0, 100), 0)
        self.assertIsNone(safe_ratio(100, 0))
        rows = [annual_row()]
        rows[0]["resort_guest_nights"] = None
        metric = build_metrics(rows, months())[0]
        self.assertIsNone(metric["resort_share"])
        self.assertIsNone(metric["rank_resort"])

    def test_incomplete_year_does_not_estimate_seasonality(self):
        result = seasonality(months()[:-1])
        self.assertEqual(result["monthly_coverage"], 11)
        for field in ("low_month_occupancy", "monthly_cv", "top3_share", "domestic_inbound_correlation", "resort_domestic_inbound_correlation"):
            self.assertIsNone(result[field], field)

    def test_missing_cell_only_invalidates_affected_metric(self):
        rows = months()
        rows[0]["resort_occupancy"] = None
        result = seasonality(rows)
        self.assertIsNone(result["low_month_occupancy"])
        self.assertEqual(result["monthly_cv"], 0)
        self.assertEqual(result["top3_share"], 25)

    def test_low_three_and_zero_cv(self):
        result = seasonality(months())
        self.assertEqual(result["low_month_occupancy"], 42)
        self.assertEqual(result["monthly_cv"], 0)
        self.assertEqual(result["top3_share"], 25)

    def test_annual_occupancy_preserved(self):
        result = build_metrics([annual_row(occupancy=61.7)], months())[0]
        self.assertEqual(result["annual_resort_occupancy"], 61.7)
        self.assertNotEqual(result["annual_resort_occupancy"], 46.5)

    def test_ties_competition_rank(self):
        rows = [{"pref_code": "01", "value": 10}, {"pref_code": "02", "value": 10},
                {"pref_code": "03", "value": 5}, {"pref_code": "04", "value": None}]
        self.assertEqual(ranks(rows, "value"), {"01": 1, "02": 1, "03": 3, "04": None})

    def test_growth_requires_nonzero_baseline(self):
        self.assertIsNone(growth(100, 0))
        self.assertIsNone(growth(100, None))
        self.assertEqual(growth(0, 100), -100)
        self.assertEqual(growth(150, 100), 50)

    def test_constant_correlation_undefined(self):
        self.assertIsNone(correlation([1] * 12, list(range(12))))
        self.assertIsNone(correlation([0] * 12, [0] * 12))
        self.assertAlmostEqual(correlation([1, 2, 3], [3, 2, 1]), -1)

    def test_spearman_tied_ranks(self):
        self.assertAlmostEqual(spearman([1, 1, 2, 3], [2, 2, 4, 6]), 1)

    def test_scope_specific_correlations(self):
        rows = months()
        for index, row in enumerate(rows):
            row["domestic_guest_nights"] = index + 1
            row["inbound_guest_nights"] = index + 2
            row["resort_domestic_guest_nights"] = index + 1
            row["resort_inbound_guest_nights"] = 12 - index
        result = seasonality(rows)
        self.assertAlmostEqual(result["domestic_inbound_correlation"], 1)
        self.assertAlmostEqual(result["resort_domestic_inbound_correlation"], -1)

    def fixture(self):
        annual, monthly = [], []
        for index in range(1, 48):
            code = f"{index:02d}"
            annual.append(annual_row(code))
            monthly.extend(months(code))
        return annual, monthly

    def test_validation_accepts_complete_data_and_rounding(self):
        annual, monthly = self.fixture()
        annual[0]["resort_guest_nights"] += 30
        annual[0]["resort_domestic_guest_nights"] += 30
        validate_data(annual, monthly)

    def test_validation_rejects_duplicate_and_missing_month(self):
        annual, monthly = self.fixture()
        with self.assertRaisesRegex(ValueError, "Duplicate monthly"):
            validate_data(annual, monthly + [monthly[0]])
        with self.assertRaisesRegex(ValueError, "12 distinct months"):
            validate_data(annual, monthly[1:])

    def test_validation_rejects_annual_join_loss(self):
        annual, monthly = self.fixture()
        with self.assertRaisesRegex(ValueError, "47 prefectures"):
            validate_data(annual[:-1], monthly)

    def test_validation_rejects_out_of_range(self):
        annual, monthly = self.fixture()
        monthly[0]["resort_occupancy"] = 101
        with self.assertRaisesRegex(ValueError, "Occupancy"):
            validate_data(annual, monthly)

    def test_validation_rejects_material_sum_gap(self):
        annual, monthly = self.fixture()
        monthly[0]["total_guest_nights"] += 200
        monthly[0]["domestic_guest_nights"] += 200
        with self.assertRaisesRegex(ValueError, "sum mismatch"):
            validate_data(annual, monthly)


if __name__ == "__main__":
    unittest.main()
