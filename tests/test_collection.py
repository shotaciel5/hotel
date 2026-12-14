"""Meaningful source-boundary checks using in-memory workbook cells."""
from pathlib import Path
import sys
import unittest

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from collect import number, prefecture_rows


class StatisticalCellTests(unittest.TestCase):
    def test_zero_is_observed_but_symbols_are_missing(self):
        missing = []
        self.assertEqual(number(0, context='D1!D8', missing=missing), 0)
        self.assertEqual(missing, [])
        self.assertIsNone(number('-', context='D1!D9', missing=missing))
        self.assertEqual(missing[0]['symbol'], '-')
        self.assertEqual(missing[0]['cell'], 'D1!D9')

    def test_unknown_or_invalid_cells_fail_before_publication(self):
        for value in ('new secret symbol', -1, float('nan'), float('inf'), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                number(value, context='D1!D8', missing=[])

    def test_only_47_prefectures_extracted_not_national_or_regions(self):
        sheet = Workbook().active
        sheet.append(['全国', 1_000])
        sheet.append(['関東運輸局', 500])
        for code in range(1, 48):
            sheet.append([f'　{code:02d}テスト県', code])
        result = prefecture_rows(sheet)
        self.assertEqual(len(result), 47)
        self.assertEqual(result['01'][0], 'テスト県')
        sheet.append(['　01テスト県', 1])
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            prefecture_rows(sheet)

    def test_incomplete_geography_fails(self):
        sheet = Workbook().active
        sheet.append(['　01北海道', 123])
        with self.assertRaisesRegex(ValueError, '47'):
            prefecture_rows(sheet)


if __name__ == '__main__':
    unittest.main()
