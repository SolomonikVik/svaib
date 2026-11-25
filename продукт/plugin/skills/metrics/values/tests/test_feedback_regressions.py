"""Регрессия обратной связи 15.10: роль/год, процентные пункты, полный ответ."""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import calculator
import read_metrics


class SourceSemantics(unittest.TestCase):
    def read_rows(self, rows, merges=(), **item_fields):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "source.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"
            for row in rows:
                ws.append(row)
            for cells in merges:
                ws.merge_cells(cells)
            wb.create_sheet("Unrelated")["A1"] = "посторонний лист"
            wb.save(book)
            wb.close()
            item = {"name": "Revenue", "sheet": "Data", "labels": ["Revenue"],
                    "unit": "руб", "scale": 1, **item_fields}
            return read_metrics.read(book, {"year": 2026, "strict_labels": True,
                                           "metrics": [item]}, upto="2026-03")[0]

    def test_plan_fact_percent_columns_never_return_plan_as_fact(self):
        for merges in [(), ("B1:D1", "E1:G1", "H1:J1")]:
            with self.subTest(merges=merges):
                row = self.read_rows([
                    ["Metric", "Jan", None, None, "Feb", None, None, "Mar", None, None],
                    [None, "план", "факт", "%", "план", "факт", "%", "план", "факт", "%"],
                    ["Revenue", 100, 80, .8, 110, 90, .82, 120, 95, .79],
                ], merges)
                self.assertEqual(row["status"], "refused")
                self.assertEqual(row["values"], {})
                self.assertIn("роль", row["reason"])

    def test_repeated_months_in_two_year_blocks_are_not_relabelled(self):
        row = self.read_rows([
            [None, 2025, None, None, 2026],
            ["Metric", "Jan", "Feb", "Mar", "Jan", "Feb", "Mar"],
            ["Revenue", 10, 20, 30, 100, 200, 300],
        ])
        self.assertEqual(row["status"], "refused")
        self.assertEqual(row["values"], {})

    def test_explicit_wrong_year_is_not_relabelled(self):
        row = self.read_rows([
            ["Metric", "2025-01", "2025-02", "2025-03"],
            ["Revenue", 10, 20, 30],
        ])
        self.assertEqual(row["status"], "refused")
        self.assertEqual(row["values"], {})
        self.assertIn("год", row["reason"])

    def test_date_blocks_refuse_until_a_verified_reader_is_selected(self):
        row = self.read_rows([
            [None, 2025, None, None, 2026],
            ["Metric", *[dt.datetime(2024, month, 1) for month in (1, 2, 3, 1, 2, 3)]],
            ["Revenue", 10, 20, 30, 100, 200, 300],
        ])
        self.assertEqual(row["status"], "refused")
        self.assertEqual(row["values"], {})

    def test_simple_book_and_row_shift_still_work(self):
        row = self.read_rows([
            ["Metric", "Jan", "Feb", "Mar"], [], ["Revenue", 80, 90, 95],
        ], expected_row=2)
        self.assertEqual(row["values"], {"2026-01": 80, "2026-02": 90, "2026-03": 95})
        self.assertIn("строка была 2, стала 3", " ".join(row["notes"]))

    def test_repeated_fact_column_refuses_instead_of_choosing_first_year(self):
        row = self.read_rows([
            [None, 2025, 2026], ["Metric", "fact", "fact"], ["Revenue", 80, 180],
        ], column_label="fact", period="2026-09")
        self.assertEqual(row["status"], "refused")
        self.assertEqual(row["values"], {})
        self.assertIn("неоднознач", row["reason"])

    def test_unrelated_sheet_and_empty_grid_growth_do_not_change_values(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Data"
        ws.append(["Metric", "Jan", "Feb", "Mar"])
        ws.append(["Revenue", 80, 90, 95])
        unrelated = wb.create_sheet("Unrelated")
        card = {"year": 2026, "strict_labels": True, "metrics": [
            {"name": "Revenue", "sheet": "Data", "labels": ["Revenue"],
             "unit": "руб", "scale": 1}]}
        before = read_metrics._read_workbook(wb, card, 2026, "2026-03", "факт")
        unrelated.title = "Renamed"
        unrelated["Z500"] = "постороннее значение"
        ws.cell(200, 40)  # Только рост пустой сетки нужного листа.
        after = read_metrics._read_workbook(wb, card, 2026, "2026-03", "факт")
        self.assertEqual(before, after)
        wb.close()

    def test_single_value_has_no_invented_closure_note_and_keeps_explicit_note(self):
        for address in ({"column_label": "fact"},
                        {"cell": "B2", "guard": {"cell": "A2", "label": "Revenue"}}):
            with self.subTest(address=address):
                row = self.read_rows([["Metric", "fact"], ["Revenue", 80]],
                                     period="2026-01", **address)
                self.assertEqual(row["values"], {"2026-01": 80})
                self.assertEqual(row["notes"], [])
                confirmed = self.read_rows([["Metric", "fact"], ["Revenue", 80]],
                                          period="2026-01", note="закрытый период", **address)
                self.assertEqual(confirmed["notes"], ["закрытый период"])

    def test_monthly_series_keeps_source_note_without_calendar_closure_claim(self):
        current = dt.date.today()
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "current.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"
            ws.append(["Metric", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                       "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
            ws.append(["Revenue"] + [80] * 12)
            wb.save(book)
            wb.close()
            item = {"name": "Revenue", "sheet": "Data", "labels": ["Revenue"],
                    "unit": "руб", "scale": 1}
            period = current.strftime("%Y-%m")
            plain = read_metrics.read(book, {"year": current.year, "strict_labels": True,
                                            "metrics": [item]}, upto=period)[0]
            marked = read_metrics.read(book, {"year": current.year, "strict_labels": True,
                                             "metrics": [{**item, "note": "предварительный результат источника"}]},
                                       upto=period)[0]
        self.assertEqual(plain["values"][period], 80)
        self.assertEqual(plain["notes"], [])
        self.assertEqual(marked["notes"], ["предварительный результат источника"])

    def test_complex_percent_format_is_normalized_for_all_read_modes(self):
        for mode in ("series", "column", "cell"):
            with self.subTest(mode=mode):
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "Data"
                ws.append(["Metric", "Jan", "Feb", "Mar"])
                ws.append(["Share", .24, .25, .26])
                for cell in ws[2][1:]:
                    cell.number_format = '0.0%;[Red](0.0%)'
                item = {"name": "Share", "sheet": "Data", "labels": ["Share"], "unit": "%"}
                if mode == "column": item.update(column_label="Jan", period="2026-01")
                if mode == "cell": item.update(cell="B2", guard={"cell": "A2", "label": "Share"}, period="2026-01")
                row = read_metrics._read_workbook(wb, {"strict_labels": True, "metrics": [item]},
                                                 2026, "2026-03", "факт")[0]
                self.assertEqual(row["values"]["2026-01"], 24)
                wb.close()

    def test_literal_percent_sign_is_not_a_numeric_percentage_format(self):
        for fmt in ('0.0"%"', r'0.0\%', '0.0" percent %"'):
            with self.subTest(format=fmt):
                self.assertFalse(read_metrics.is_percent_format(fmt))


class PercentAndCompleteReport(unittest.TestCase):
    def rows(self):
        return [
            {"metric": "Доля сырья", "unit": "%", "status": "ok", "notes": ["месяц предварительный"],
             "values": {"2026-09": 24, "2025-09": 27}, "plan": {"2026-09": 25}},
            {"metric": "Новые клиенты", "unit": "чел", "status": "refused",
             "reason": "Месячный источник не подключён", "notes": [], "values": {}, "plan": {}},
            {"metric": "Выручка", "unit": "руб", "status": "ok", "notes": [],
             "values": {}, "plan": {"2026-09": 100}},
        ]

    def test_percent_plan_and_year_ago_are_differences_in_points(self):
        result = calculator.derive(self.rows(), "2026-09")[0]
        self.assertEqual(result["fact"], 24)
        self.assertEqual(result["plan"], 25)
        self.assertEqual(result["year_ago"], 27)
        self.assertEqual(result["derived"]["отклонение от плана, п.п."], -1)
        self.assertEqual(result["derived"]["изменение к прошлому году, п.п."], -3)
        self.assertNotIn("выполнение плана, %", result["derived"])

    def test_zero_percent_plan_and_zero_year_ago_are_valid_comparisons(self):
        row = self.rows()[0]
        row["plan"]["2026-09"] = 0
        row["values"]["2025-09"] = 0
        result = calculator.derive([row], "2026-09")[0]
        self.assertEqual(result["derived"]["отклонение от плана, п.п."], 24)
        self.assertEqual(result["derived"]["изменение к прошлому году, п.п."], 24)

    def test_percent_companion_has_points_and_incompatible_units_are_ignored(self):
        row = self.rows()[0]
        del row["values"]["2025-09"]
        other = {"metric": "Доля сырья год назад", "unit": "руб", "companion": True,
                 "values": {"2025-09": 999}, "notes": []}
        self.assertNotIn("year_ago", calculator.derive([row, other], "2026-09")[0])
        other["unit"] = "%"
        other["values"]["2025-09"] = 27
        result = calculator.derive([row, other], "2026-09")[0]
        self.assertEqual(result["derived"]["изменение к прошлому году, п.п."], -3)

    def test_complete_report_keeps_unavailable_metric_and_plan_without_fact(self):
        rows = self.rows()
        report = calculator.build_report(rows, "2026-09")
        self.assertEqual(len(report), 3)
        self.assertEqual(report[0]["calculation"]["derived"]["изменение к прошлому году, п.п."], -3)
        self.assertEqual(report[1]["reason"], "Месячный источник не подключён")
        self.assertEqual(report[2]["values"], {})
        self.assertEqual(report[2]["plan"], {"2026-09": 100})
        self.assertNotIn("calculation", report[2])
        self.assertEqual(report[0]["notes"], ["месяц предварительный"])
        self.assertNotIn("calculation", rows[0])

    def test_reader_table_keeps_plan_period_without_fact(self):
        text = read_metrics.render(self.rows())
        self.assertIn("Месячный источник не подключён", text)
        self.assertIn("| план | 100 |", text)
        self.assertIn("| факт | — |", text)


if __name__ == "__main__":
    unittest.main()
