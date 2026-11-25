"""Regressions for measured zero and unavailable values in monthly XLSX data."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import openpyxl

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import read_metrics  # noqa: E402


NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def set_cached_value(path, coordinate, cached_value="0", cached_type=None):
    cached_path = path.with_suffix(".cached.xlsx")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(cached_path, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                root = ET.fromstring(data)
                cell = root.find(f".//main:c[@r='{coordinate}']", NS)
                if cached_type:
                    cell.set("t", cached_type)
                value = cell.find("main:v", NS)
                if value is None:
                    value = ET.SubElement(cell, f"{{{NS['main']}}}v")
                value.text = cached_value
                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            target.writestr(info, data)
    cached_path.replace(path)


def write_cached_formula(path, formula, inputs=(None, None), cached_value="0", cached_type=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["Metric", "Aug", "Sep", "Oct", "source 1", "source 2"])
    ws.append(["Orders", 10, 12, formula, *inputs])
    wb.save(path)
    wb.close()
    set_cached_value(path, "D2", cached_value, cached_type)


def card(*, plan=False):
    item = {"name": "Orders", "sheet": "Data", "labels": ["Orders"],
            "unit": "шт", "scale": 1}
    if plan:
        item["plan_labels"] = ["Orders plan"]
    return {"year": 2026, "strict_labels": True, "metrics": [item]}


class MeasuredZero(unittest.TestCase):
    def test_literal_zero_in_upto_month_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "literal-zero.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"
            ws.append(["Metric", "Aug", "Sep", "Oct"])
            ws.append(["Orders", 10, 12, 0])
            wb.save(book)
            wb.close()

            row = read_metrics.read(book, card(), upto="2026-10")[0]

        self.assertEqual(row["values"], {
            "2026-08": 10,
            "2026-09": 12,
            "2026-10": 0,
        })
        self.assertNotEqual(row["status"], "refused")

    def test_blank_upto_cell_is_missing_with_a_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "blank.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"
            ws.append(["Metric", "Aug", "Sep", "Oct"])
            ws.append(["Orders", 10, 12, None])
            wb.save(book)
            wb.close()

            row = read_metrics.read(book, card(), upto="2026-10")[0]

        self.assertEqual(row["values"], {"2026-08": 10, "2026-09": 12})
        self.assertIn("факт 2026-10: ячейка пуста", row["notes"])
        self.assertEqual(row["status"], "ok_with_notes")

    def test_formula_zero_from_empty_inputs_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "empty-sum.xlsx"
            write_cached_formula(book, "=SUM(E2:F2)")
            row = read_metrics.read(book, card(), upto="2026-10")[0]
        self.assertEqual(row["values"], {"2026-08": 10, "2026-09": 12, "2026-10": 0})
        self.assertEqual(row["notes"], [])

    def test_formula_zero_with_literal_zero_input_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "measured-zero-sum.xlsx"
            write_cached_formula(book, "=SUM(E2:F2)", inputs=(0, None))

            row = read_metrics.read(book, card(), upto="2026-10")[0]

        self.assertEqual(row["values"]["2026-10"], 0)
        self.assertNotIn("факт 2026-10: формула вернула 0 при пустых исходных ячейках",
                         row["notes"])

    def test_constant_and_conditional_formula_zero_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            for index, (formula, inputs) in enumerate([
                    ("=0", (None, None)), ('=IF(E2="",0,F2)', (None, 5))]):
                with self.subTest(formula=formula):
                    book = Path(directory) / f"formula-{index}.xlsx"
                    write_cached_formula(book, formula, inputs=inputs)
                    row = read_metrics.read(book, card(), upto="2026-10")[0]
                    self.assertEqual(row["values"]["2026-10"], 0)
                    self.assertEqual(row["notes"], [])

    def test_formula_error_is_not_reported_as_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "error.xlsx"
            write_cached_formula(book, "=1/0", cached_value="#DIV/0!", cached_type="e")

            row = read_metrics.read(book, card(), upto="2026-10")[0]

        self.assertNotIn("2026-10", row["values"])
        self.assertIn("факт 2026-10: ошибка в ячейке источника (#DIV/0!)", row["notes"])

    def test_stored_zero_blank_and_error_in_all_read_modes(self):
        cases = [
            ("literal zero", 0, None, None),
            ("empty SUM", "=SUM(E2:F2)", "0", None),
            ("constant", "=0", "0", None),
            ("conditional", '=IF(E2="",0,F2)', "0", None),
            ("formula without saved result", "=SUM(E2:F2)", None,
             "формула не имеет сохранённого результата"),
            ("blank", None, None, "ячейка пуста"),
            ("error", "=1/0", "#DIV/0!", "ошибка в ячейке источника"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, (name, value, cached, reason) in enumerate(cases):
                book = Path(directory) / f"case-{index}.xlsx"
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "Data"
                ws.append(["Metric", "Aug", "Sep", "Oct", "source 1", "source 2"])
                ws.append(["Orders", 10, 12, value, None, 5 if name == "conditional" else None])
                wb.save(book)
                wb.close()
                if isinstance(value, str) and value.startswith("=") and cached is not None:
                    set_cached_value(book, "D2", cached, "e" if name == "error" else None)
                for mode in ("series", "column", "cell"):
                    with self.subTest(case=name, mode=mode):
                        item = card()["metrics"][0]
                        if mode == "column":
                            item.update(column_label="Oct", period="2026-10")
                        elif mode == "cell":
                            item.update(cell="D2", period="2026-10",
                                        guard={"cell": "A2", "label": "Orders"})
                        row = read_metrics.read(book, {"year": 2026, "strict_labels": True,
                                                      "metrics": [item]}, upto="2026-10")[0]
                        if reason:
                            self.assertNotIn("2026-10", row["values"])
                            self.assertIn(reason, row.get("reason", "") + " ".join(row["notes"]))
                        else:
                            self.assertEqual(row["values"]["2026-10"], 0)
                            self.assertEqual(row["notes"], [])

    def test_explicit_preliminary_note_is_kept_for_zero_in_all_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "noted.xlsx"
            write_cached_formula(book, "=SUM(E2:F2)")
            for mode in ("series", "column", "cell"):
                with self.subTest(mode=mode):
                    item = card()["metrics"][0]
                    item["note"] = "предварительное значение по описанию"
                    if mode == "column":
                        item.update(column_label="Oct", period="2026-10")
                    elif mode == "cell":
                        item.update(cell="D2", period="2026-10",
                                    guard={"cell": "A2", "label": "Orders"})
                    row = read_metrics.read(book, {"year": 2026, "strict_labels": True,
                                                  "metrics": [item]}, upto="2026-10")[0]
                    self.assertEqual(row["values"]["2026-10"], 0)
                    self.assertEqual(row["notes"], [item["note"]])

    def test_fact_stops_at_upto_while_future_plan_remains(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "fact-plan.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Data"
            ws.append(["Metric", "Aug", "Sep", "Oct", "Nov"])
            ws.append(["Orders", 10, 0, 12, 15])
            ws.append(["Orders plan", 11, 13, 14, 16])
            wb.save(book)
            wb.close()

            row = read_metrics.read(book, card(plan=True), upto="2026-09")[0]

        self.assertEqual(row["values"], {"2026-08": 10, "2026-09": 0})
        self.assertEqual(row["plan"], {
            "2026-08": 11,
            "2026-09": 13,
            "2026-10": 14,
            "2026-11": 16,
        })


if __name__ == "__main__":
    unittest.main()
