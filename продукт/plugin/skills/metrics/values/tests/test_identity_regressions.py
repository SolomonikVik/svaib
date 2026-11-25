"""Exact source identity and cell representation: regressions from 2026-10-22."""

import copy
import itertools
import sys
import unittest
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import calculator
import read_metrics


class ExactSourceIdentity(unittest.TestCase):
    def setUp(self):
        self.wb = openpyxl.Workbook()
        self.ws = self.wb.active
        self.ws.title = "Data"
        self.ws.append(["Metric", "Jan", "Feb", "Mar"])
        self.ws.append(["New MRR", 10, 20, 30])
        self.addCleanup(self.wb.close)

    def read(self, flags=None, **fields):
        item = {"name": "MRR", "sheet": "Data", "labels": ["MRR"],
                "unit": "USD", "scale": 1, **fields}
        card = {"metrics": [item], **(flags or {})}
        return read_metrics._read_workbook(self.wb, card, 2026, "2026-03", "факт")[0]

    def test_missing_or_false_strict_flag_cannot_enable_substring(self):
        for flags in ({}, {"strict_labels": False}, {"strict_labels": True}):
            with self.subTest(flags=flags):
                result = self.read(flags, strict_labels=False)
                self.assertEqual(result["status"], "refused")
                self.assertEqual(result["values"], {})

    def test_case_and_spaces_are_part_of_row_column_guard_and_sheet_names(self):
        self.ws["A2"] = "MRR"
        for label in ("mrr", " MRR", "MRR ", "M RR"):
            with self.subTest(label=label):
                result = self.read(labels=[label])
                self.assertEqual(result["status"], "refused")
                self.assertEqual(result["values"], {})
        for column in ("jan", " Jan", "Jan "):
            with self.subTest(column=column):
                self.assertEqual(self.read(column_label=column, period="2026-01")["status"], "refused")
        for label in ("mrr", " MRR", "MRR "):
            with self.subTest(guard=label):
                result = self.read(cell="B2", guard={"cell": "A2", "label": label}, period="2026-01")
                self.assertEqual(result["status"], "refused")
        self.ws.title = "Data old"
        self.assertEqual(self.read()["status"], "refused")

    def test_missing_or_false_strict_flag_cannot_enable_similar_sheet(self):
        self.ws.title = "Data old"
        self.ws["A2"] = "MRR"
        for flags in ({}, {"strict_labels": False}, {"strict_labels": True}):
            with self.subTest(flags=flags):
                result = self.read(flags)
                self.assertEqual(result["status"], "refused")
                self.assertEqual(result["values"], {})

    def test_exact_label_still_follows_row_insertion(self):
        self.ws["A2"] = "MRR"
        before = self.read()["values"]
        self.ws.insert_rows(2)
        after = self.read()
        self.assertEqual(before, {"2026-01": 10, "2026-02": 20, "2026-03": 30})
        self.assertEqual(after["values"], before)
        self.assertEqual(after["row"], 3)

    def test_ambiguous_exact_rows_do_not_choose_first(self):
        self.ws["A2"] = "MRR"
        self.ws.append(["MRR", 100, 200, 300])
        self.assertEqual(self.read()["status"], "refused")

    def test_same_sheet_plan_labels_are_also_literal(self):
        self.ws["A2"] = "MRR"
        self.ws.append(["New MRR plan", 100, 200, 300])
        result = self.read(plan_labels=["MRR plan"])
        self.assertEqual(result["values"]["2026-01"], 10)
        self.assertEqual(result["plan"], {})
        self.assertIn("план не прочитан", " ".join(result["notes"]))


class ExactYearAgoIdentity(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"metric": "MRR", "unit": "USD", "values": {"2026-09": 100}},
            {"metric": "Новый MRR", "unit": "USD", "values": {"2026-09": 20}},
            {"metric": "Новый MRR год назад", "unit": "USD", "companion": True,
             "values": {"2025-09": 1}},
            {"metric": "MRR год назад", "unit": "USD", "companion": True,
             "values": {"2025-09": 50}},
        ]

    def test_overlapping_names_are_correct_for_every_input_order(self):
        for rows in itertools.permutations(self.rows):
            with self.subTest(order=[r["metric"] for r in rows]):
                result = {r["metric"]: r for r in calculator.derive(rows, "2026-09")}
                self.assertEqual(result["MRR"]["year_ago"], 50)
                self.assertEqual(result["MRR"]["derived"]["рост к прошлому году, %"], 100)
                self.assertEqual(result["Новый MRR"]["year_ago"], 1)

    def test_only_foreign_companion_is_not_used(self):
        result = calculator.derive([self.rows[0], self.rows[2]], "2026-09")[0]
        self.assertNotIn("year_ago", result)
        self.assertIn("точным именем «MRR год назад»", " ".join(result["notes"]))

    def test_duplicate_candidates_are_not_silently_overwritten(self):
        for value in (50, 999):
            duplicate = copy.deepcopy(self.rows[3])
            duplicate["values"]["2025-09"] = value
            result = calculator.build_report([self.rows[0], self.rows[3], duplicate], "2026-09")
            self.assertEqual(len(result), 3)
            self.assertNotIn("year_ago", result[0]["calculation"])
            self.assertIn("неоднозначный", " ".join(result[0]["calculation"]["notes"]))

    def test_companion_identity_includes_case_spaces_unit_status_and_period(self):
        variants = [
            {"metric": "mrr год назад"}, {"metric": "MRR  год назад"},
            {"metric": "MRR год назад "}, {"unit": "EUR"}, {"status": "refused"},
            {"values": {"2025-08": 50}}, {"companion": False},
        ]
        for changes in variants:
            with self.subTest(changes=changes):
                companion = {**self.rows[3], **changes}
                result = calculator.derive([self.rows[0], companion], "2026-09")[0]
                self.assertNotIn("year_ago", result)

    def test_year_ago_inside_primary_series_keeps_priority(self):
        row = copy.deepcopy(self.rows[0])
        row["values"]["2025-09"] = 25
        result = calculator.derive([row, self.rows[2], self.rows[3]], "2026-09")[0]
        self.assertEqual(result["year_ago"], 25)


class PerCellRepresentation(unittest.TestCase):
    def test_fact_and_both_plan_paths_use_each_cells_own_format(self):
        for external_plan in (False, True):
            for reverse in (False, True):
                with self.subTest(external_plan=external_plan, reverse=reverse):
                    wb = openpyxl.Workbook()
                    try:
                        ws = wb.active
                        ws.title = "Data"
                        ws.append(["Metric", "Jan", "Feb", "Mar"])
                        values = [24, .25, .26] if not reverse else [.24, 25, .26]
                        formats = ["General", "0%", "0%"] if not reverse else ["0%", "General", "0%"]
                        ws.append(["Share", *values])
                        ws.append(["Share plan", *values])
                        for row in (2, 3):
                            for col, fmt in enumerate(formats, 2):
                                ws.cell(row, col).number_format = fmt
                        item = {"name": "Share", "unit": "%", "scale": 1, "sheet": "Data",
                                "labels": ["Share"], "plan_labels": ["Share plan"]}
                        if external_plan:
                            item.pop("plan_labels")
                            item["labels"] = ["Share plan"]
                        row = read_metrics._read_workbook(wb, {"metrics": [item]}, 2026,
                                                         "2026-03", "план" if external_plan else "факт")[0]
                        expected = {"2026-01": 24, "2026-02": 25, "2026-03": 26}
                        self.assertEqual(row["values"], expected)
                        if not external_plan:
                            self.assertEqual(row["plan"], expected)
                    finally:
                        wb.close()


class PeriodAndScaleIdentity(unittest.TestCase):
    def read_rows(self, rows, unit="шт", **fields):
        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = "Data"
            for row in rows:
                ws.append(row)
            item = {"name": "MRR", "sheet": "Data", "labels": ["MRR"], "unit": unit, **fields}
            return read_metrics._read_workbook(wb, {"metrics": [item]}, 2026, "2026-12", "факт")[0]
        finally:
            wb.close()

    def test_words_and_roles_are_not_month_names(self):
        for headers in (("Маржа", "Майка", "Декабрьский"),
                        ("Jan plan", "Feb plan", "Mar plan"),
                        ("Jan-25", "Feb-25", "Mar-25")):
            with self.subTest(headers=headers):
                result = self.read_rows([["Metric", *headers], ["MRR", 10, 20, 30]])
                self.assertEqual(result["status"], "refused")
                self.assertEqual(result["values"], {})

    def test_role_above_months_cannot_be_ignored(self):
        result = self.read_rows([["Metric", "plan", "plan", "plan"],
                                 ["Metric", "Jan", "Feb", "Mar"], ["MRR", 10, 20, 30]])
        self.assertEqual(result["status"], "refused")
        self.assertIn("роль", result["reason"])

    def test_year_above_months_is_not_replaced_by_card_year(self):
        for year, expected_status in ((2025, "refused"), (2026, "ok")):
            with self.subTest(year=year):
                result = self.read_rows([["Metric", year, year, year],
                                         ["Metric", "Jan", "Feb", "Mar"], ["MRR", 10, 20, 30]])
                self.assertEqual(result["status"], expected_status)
                if year == 2025:
                    self.assertEqual(result["values"], {})
                    self.assertIn("год", result["reason"])
                else:
                    self.assertEqual(result["values"]["2026-01"], 10)

    def test_multiple_calendar_axes_do_not_choose_first(self):
        result = self.read_rows([["Metric", "Jan", "Feb", "Mar"], ["Other", 1, 2, 3],
                                 ["Metric", "Apr", "May", "Jun"], ["MRR", 10, 20, 30]])
        self.assertEqual(result["status"], "refused")
        self.assertEqual(result["values"], {})
        self.assertIn("несколько осей", result["reason"])

    def test_absent_monetary_scale_means_one_without_a_false_gap(self):
        result = self.read_rows([["Metric", "Jan", "Feb", "Mar"], ["MRR", 10, 20, 30]], unit="USD")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["values"]["2026-01"], 10)
        self.assertNotIn("gap", result)
        self.assertEqual(result["notes"], [])

    def test_invalid_explicit_fact_scale_cannot_turn_into_a_different_number(self):
        for scale in (0, -1, True, "1000", float("nan"), float("inf")):
            with self.subTest(scale=scale):
                result = self.read_rows([["Metric", "Jan", "Feb", "Mar"], ["MRR", 10, 20, 30]],
                                        scale=scale)
                self.assertEqual(result["status"], "refused")
                self.assertEqual(result["values"], {})


if __name__ == "__main__":
    unittest.main()
