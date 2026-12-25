import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from vulcaris import scan_table as st


def bands_for(lines, per=3, overlap=1, line_h=30.0):
    """Overlapping bands over a list of printed lines, as the browser would cut them."""
    out, start = [], 0
    while start < len(lines):
        chunk = lines[start:start + per]
        out.append({"top": start * line_h, "bottom": (start + len(chunk)) * line_h, "text": "\n".join(chunk)})
        start += per - overlap
    return out


RECEIPT = ["SUMMIT AUTO PARTS", "142 Main St", "Date: 11/14/2026", "Oil filter $8.99", "Synthetic oil 5qt $27.49",
           "Wiper blades $19.98", "Subtotal $56.46", "Tax $3.95", "TOTAL $60.41", "Thank you"]
REPLY = """Here you go:
```json
{"vendor": "SUMMIT AUTO PARTS", "date": "11/14/2026", "subtotal": "$56.46", "tax": "$3.95", "total": "$60.41",
 "items": [{"description": "Oil filter", "amount": "$8.99"}, {"description": "Synthetic oil 5qt", "amount": "$27.49"},
           {"description": "Wiper blades", "amount": "$19.98"}]}
```"""


class TestValues(unittest.TestCase):
    def test_money(self):
        cases = {"$1,234.56": "1234.56", "1.234,56 €": "1234.56", "€8,30": "8.30", "(3.00)": "-3.00",
                 "-$3.00": "-3.00", "USD 12": "12", "£0.83": "0.83", "1 234,50": "1234.50", "abc": None}
        for text, want in cases.items():
            got = st.money(text)
            self.assertEqual(None if got is None else str(got), want, text)

    def test_currency(self):
        self.assertEqual(st.currency_of("€9.13"), "EUR")
        self.assertEqual(st.currency_of("CAD 12.00"), "CAD")
        self.assertEqual(st.currency_of("$5"), "$")
        self.assertEqual(st.currency_of("US$5"), "USD")
        self.assertIsNone(st.currency_of("12.00"))

    def test_dates(self):
        self.assertEqual(st.date_value("Date: 08.11.2026"), ("2026-11-08", None))
        self.assertEqual(st.date_value("11/14/2026"), ("2026-11-14", None))
        self.assertEqual(st.date_value("14/11/2026"), ("2026-11-14", None))
        self.assertEqual(st.date_value("Nov 15, 2026"), ("2026-11-15", None))
        self.assertEqual(st.date_value("20 Nov 2026"), ("2026-11-20", None))
        self.assertEqual(st.date_value("11/03/26"), ("2026-11-03", "Read as month first."))
        self.assertEqual(st.date_value("11/03/26", "dmy"), ("2026-03-11", "Read as day first."))
        self.assertEqual(st.date_value("31/02/2026"), (None, None))

    def test_parse_reply(self):
        self.assertEqual(st.parse_reply('noise {"a": 1} tail')["a"], 1)
        with self.assertRaises(ValueError):
            st.parse_reply("no json here")


class TestRows(unittest.TestCase):
    def test_clean_receipt_is_checked_and_located(self):
        row = st.build_row("receipt", REPLY, bands_for(RECEIPT), name="r.png", height=300)
        self.assertEqual(row["status"], "checked", row["checks"])
        self.assertEqual(row["currency"], "$")
        self.assertEqual(row["fields"]["total"]["value"], "60.41")
        total = row["fields"]["total"]["location"]
        self.assertLessEqual(total["top"], 8 * 30)
        self.assertGreaterEqual(total["bottom"], 9 * 30)
        self.assertTrue(all(i["found_again"] for i in row["items"]))

    def test_wrong_total_goes_to_review_with_reason(self):
        lines = RECEIPT[:8] + ["TOTAL $60.12", "Thank you"]
        row = st.build_row("receipt", REPLY.replace("$60.41", "$60.12"), bands_for(lines), name="r.png", height=300)
        self.assertEqual(row["status"], "review")
        failed = [c["text"] for c in row["checks"] if not c["ok"]]
        self.assertEqual(failed, ["Subtotal plus tax is $60.41, but the total says $60.12."])

    def test_value_the_model_made_up_is_not_found_again(self):
        row = st.build_row("receipt", REPLY.replace('"$3.95"', '"$3.59"').replace("$60.41", "$60.05"),
                           bands_for(RECEIPT), name="r.png", height=300)
        self.assertEqual(row["status"], "review")
        self.assertFalse(row["fields"]["tax"]["found_again"])
        self.assertIsNone(row["fields"]["tax"]["location"])
        self.assertIn("Tax", next(c["text"] for c in row["checks"] if c["id"] == "found_again"))

    def test_equal_subtotal_and_total_use_their_labels(self):
        lines = ["DOWNTOWN PARKING", "Date: 11/21/2026", "Parking 3 hours", "$12.00", "Subtotal", "$12.00", "x", "x", "x",
                 "TOTAL", "$12.00"]
        reply = {"vendor": "DOWNTOWN PARKING", "date": "11/21/2026", "subtotal": "$12.00", "total": "$12.00",
                 "items": [{"description": "Parking 3 hours", "amount": "$12.00"}]}
        row = st.build_row("receipt", reply, bands_for(lines, per=3, overlap=1), name="p.png", height=330)
        self.assertEqual(row["status"], "checked", row["checks"])
        self.assertGreaterEqual(row["fields"]["total"]["location"]["top"], 8 * 30)
        self.assertLessEqual(row["fields"]["subtotal"]["location"]["bottom"], 7 * 30)

    def test_vendor_on_two_lines_and_accents(self):
        lines = ["CAFÉ", "LUMIÈRE", "Date: 08.11.2026", "Croissant €2.40", "TOTAL €2.40"]
        reply = {"vendor": "Cafe Lumiere", "date": "08.11.2026", "total": "€2.40",
                 "items": [{"description": "Croissant", "amount": "€2.40"}]}
        row = st.build_row("receipt", reply, bands_for(lines), name="c.png", height=150)
        self.assertTrue(row["fields"]["vendor"]["found_again"])
        self.assertEqual(row["date_order"], "dmy")
        self.assertEqual(row["status"], "checked", row["checks"])

    def test_item_amount_must_be_on_its_own_line(self):
        lines = ["SHOP", "Apples", "Bread $4.29", "TOTAL $4.29"]
        reply = {"vendor": "SHOP", "date": None, "total": "$4.29", "items": [{"description": "Apples", "amount": "$4.29"}]}
        row = st.build_row("receipt", reply, bands_for(lines, per=1, overlap=0), name="s.png", height=120)
        self.assertFalse(row["items"][0]["found_again"])

    def test_edits_recheck_and_count_as_confirmed(self):
        lines = RECEIPT[:8] + ["TOTAL $60.12", "Thank you"]
        row = st.build_row("receipt", REPLY.replace("$60.41", "$60.12"), bands_for(lines), name="r.png", height=300)
        fixed = st.recheck(row, {"total": "60.41"})
        self.assertEqual(fixed["status"], "checked", fixed["checks"])
        self.assertTrue(fixed["fields"]["total"]["edited"])
        back = st.recheck(fixed, {"total": None})
        self.assertEqual(back["status"], "review")
        self.assertIn("Edited by you: Total.", st.to_csv({"preset": "receipt", "rows": [fixed]}))
        reviewed = st.recheck(row, {"reviewed": True})
        self.assertTrue(reviewed["reviewed"])

    def test_missing_total_and_bad_date(self):
        row = st.build_row("receipt", {"vendor": "X", "date": "13/45/2026", "items": []}, [], name="x.png", height=10)
        failed = {c["id"] for c in row["checks"] if not c["ok"]}
        self.assertTrue({"total", "date"} <= failed)
        with self.assertRaises(ValueError):
            st.build_row("menu", {}, [])

    def test_invoice_preset(self):
        lines = ["ACME SUPPLY", "Invoice # INV-2041", "Date: 2026-11-02", "Due: 2026-12-02", "Widgets $100.00",
                 "Subtotal $100.00", "VAT $20.00", "Amount due $120.00"]
        reply = {"vendor": "ACME SUPPLY", "invoice_number": "INV-2041", "date": "2026-11-02", "due_date": "2026-12-02",
                 "subtotal": "$100.00", "tax": "$20.00", "total": "$120.00",
                 "items": [{"description": "Widgets", "amount": "$100.00"}]}
        row = st.build_row("invoice", reply, bands_for(lines), name="i.png", height=240)
        self.assertEqual(row["status"], "checked", row["checks"])


class TestNoWrongValuePassesAsChecked(unittest.TestCase):
    """Each of these was once marked Checked with a wrong value, or could have been."""

    def row(self, lines, preset="receipt", **reply):
        return st.build_row(preset, {"vendor": lines[0], "items": [], **reply}, bands_for(lines), name="x.png", height=30 * len(lines))

    def failed(self, row):
        return [c["text"] for c in row["checks"] if not c["ok"]]

    def test_date_and_currency_come_from_the_whole_document(self):
        lines = ["HARBOUR CAFE", "Date 05/12/2026", "Coffee $4.50", "Subtotal $4.50", "GST $0.45", "Total AUD $4.95"]
        reply = dict(date="05/12/2026", subtotal="$4.50", tax="$0.45", total="$4.95",
                     items=[{"description": "Coffee", "amount": "$4.50"}])
        row = self.row(lines, **reply)
        self.assertEqual((row["currency"], row["fields"]["date"]["value"]), ("AUD", "2026-12-05"))
        self.assertEqual(row["status"], "checked", row["checks"])
        # A bare dollar sign settles neither the country nor the date.
        row = self.row([l.replace("AUD ", "") for l in lines], **reply)
        self.assertEqual((row["currency"], row["status"]), ("$", "review"))
        self.assertIn("could be 12 May 2026 or 5 December 2026", self.failed(row)[0])
        # Choosing the order settles it, and another date printed on the document does too.
        self.assertEqual(st.recheck(row, {}, "dmy")["status"], "checked")
        row = self.row([l.replace("AUD ", "") for l in lines] + ["Printed 13/12/2026"], **reply)
        self.assertEqual((row["fields"]["date"]["value"], row["status"]), ("2026-12-05", "checked"))

    def test_invoice_number_must_match_exactly(self):
        lines = ["ACME", "Invoice no.", "INV-20417", "Date 2026-11-14", "Work $10.00", "Subtotal $10.00", "Total $10.00"]
        reply = dict(date="2026-11-14", subtotal="$10.00", total="$10.00", items=[{"description": "Work", "amount": "$10.00"}])
        self.assertEqual(self.row(lines, "invoice", invoice_number="INV-20417", **reply)["status"], "checked")
        for wrong in ("INV-20477", "INV-2041", "20417", "INV-204179", "INV20417", "INV/20417"):
            row = self.row(lines, "invoice", invoice_number=wrong, **reply)
            self.assertEqual(row["status"], "review", wrong)
            self.assertFalse(row["fields"]["invoice_number"]["found_again"], wrong)

    def test_strips_that_disagree_about_an_invoice_number_need_review(self):
        bands = [{"top": 0, "bottom": 60, "text": "Invoice INV-20417"}, {"top": 30, "bottom": 90, "text": "Invoice INV-20477"}]
        row = st.build_row("invoice", {"vendor": None, "invoice_number": "INV-20417"}, bands, name="x", height=90)
        self.assertFalse(row["fields"]["invoice_number"]["found_again"])

    def test_missing_vendor_or_nothing_to_add_up_needs_review(self):
        lines = ["SHOP", "Date 2026-11-14", "Total $10.00"]
        self.assertEqual(self.failed(self.row(lines, date="2026-11-14", total="$10.00")),
                         ["There is nothing to add up on this document. Check the total against the image."])
        row = self.row(lines + ["Work $10.00"], vendor=None, date="2026-11-14", total="$10.00",
                       items=[{"description": "Work", "amount": "$10.00"}])
        self.assertEqual(self.failed(row), ["No vendor was read."])

    def test_quantity_and_unit_price_columns(self):
        self.assertEqual([str(a) for a in st._amounts("Oak shelf bracket 3 95.70 287.10")], ["3", "95.70", "287.10"])
        self.assertIn(Decimal("1234.50"), st._amounts("Total 1 234,50"))
        self.assertTrue(st._line_has("money", Decimal("287.10"), "Oak shelf bracket 3 95.70 287.10"))
        self.assertFalse(st._line_has("money", Decimal("3.00"), "Oak shelf bracket 3 95.70 287.10"))

    def test_a_row_with_each_cell_on_its_own_line(self):
        text = "Oak bracket\n3\n95.70\n287.10\nBirch panel\n2\n44.24\n88.48\nSubtotal\n375.58\nTip\n4.42\nTotal\n380.00"
        bands = [{"top": 0, "bottom": 400, "text": "ACME\nDate 2026-11-14\n" + text}]
        reply = {"vendor": "ACME", "date": "2026-11-14", "subtotal": "375.58", "total": "380.00",
                 "items": [{"description": "Oak bracket", "amount": "287.10"}, {"description": "Birch panel", "amount": "88.48"}]}
        row = st.build_row("receipt", reply, bands, name="x", height=400)
        self.assertEqual(row["status"], "checked", row["checks"])
        # An amount from the next row is not this item's amount.
        reply["items"][0]["amount"], reply["items"][1]["amount"] = "88.48", "287.10"
        row = st.build_row("receipt", reply, bands, name="x", height=400)
        self.assertFalse(row["items"][0]["found_again"])
        self.assertEqual(row["status"], "review")

    def test_printed_tip_or_discount_explains_the_total(self):
        lines = ["LUCE", "Date 2026-11-28", "Lasagne 48.40", "Subtotal 48.40", "Tax 4.36", "Tip 9.68", "Total 62.44"]
        reply = dict(date="2026-11-28", subtotal="48.40", tax="4.36", total="62.44", items=[{"description": "Lasagne", "amount": "48.40"}])
        row = self.row(lines, **reply)
        self.assertEqual(row["status"], "checked", row["checks"])
        self.assertIn("Subtotal plus tax and tip equals the total, 62.44.", [c["text"] for c in row["checks"]])
        self.assertEqual(self.row([l for l in lines if "Tip" not in l], **reply)["status"], "review")

    def test_cut_off_reply_is_never_a_blank_or_checked_row(self):
        whole = json.dumps({"vendor": "ACME", "date": "2026-11-14", "subtotal": "$3.00", "total": "$3.00",
                            "items": [{"description": f"Part {i}", "amount": "$1.00"} for i in range(3)]})
        cut = whole[:whole.index("Part 2") + 3]
        lines = ["ACME", "Date 2026-11-14", "Part 0 $1.00", "Part 1 $1.00", "Part 2 $1.00", "Subtotal $3.00", "Total $3.00"]
        row = st.build_row("receipt", cut, bands_for(lines), name="x", height=210)
        self.assertEqual((row["fields"]["vendor"]["value"], len(row["items"]), row["status"]), ("ACME", 2, "review"))
        self.assertIn("The model stopped before the end of this document, so lines may be missing.", self.failed(row))
        with self.assertRaises(ValueError):
            st.build_row("receipt", '[{"description": "Part", "amount": "$1.00"}', [], name="x", height=1)

    def test_rows_saved_by_an_older_version_are_checked_again(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            table = st.create("Old", "receipt", base)
            row = self.row(["SHOP", "Date 05/12/2026", "Tea $4.00", "Total $4.00"], date="05/12/2026", total="$4.00",
                           items=[{"description": "Tea", "amount": "$4.00"}])
            path = base / table["id"] / "table.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["rows"] = [dict(row, status="checked", checks=[])]
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(st.get(table["id"], base)["rows"][0]["status"], "review")


class TestCsvAndStorage(unittest.TestCase):
    def test_csv_guards_formulas_and_lists_items(self):
        row = st.build_row("receipt", {"vendor": "=HYPERLINK(\"x\")", "date": "2026-11-01", "total": "$1.00",
                                       "items": [{"description": "@cmd", "amount": "$1.00"}]}, [], name="a.png", height=1)
        text = st.to_csv({"preset": "receipt", "rows": [row]})
        self.assertIn("'=HYPERLINK", text)
        self.assertIn("Needs review", text)
        items = st.to_csv({"preset": "receipt", "rows": [row]}, "items")
        self.assertIn("'@cmd", items)
        self.assertIn("1.00", items)

    def test_table_lifecycle(self):
        png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            table = st.create("November", "receipt", base)
            summary = st.put_image(table["id"], "r1.png", png, base)
            self.assertEqual(summary["pending"], 1)
            row = st.build_row("receipt", REPLY, bands_for(RECEIPT), name="r1.png", height=300)
            saved = st.put_row(table["id"], row, base)
            self.assertEqual(saved["rows"][0]["status"], "checked")
            self.assertTrue(st.image_path(table["id"], "r1.png", base).is_file())
            self.assertEqual(st.list_tables(base)[0]["pending"], 0)
            for bad in ("../x.png", "a.exe", "con\x00.png"):
                with self.assertRaises(ValueError):
                    st.put_image(table["id"], bad, png, base)
            with self.assertRaises(ValueError):
                st.put_image(table["id"], "r2.png", "data:image/png;base64,AAAA", base)
            with self.assertRaises(ValueError):
                st.put_row(table["id"], dict(row, name="other.png"), base)
            with self.assertRaises(ValueError):
                st.get("../../etc", base)
            st.remove_image(table["id"], "r1.png", base)
            self.assertEqual(st.get(table["id"], base)["rows"], [])
            self.assertTrue(st.delete(table["id"], base))
            self.assertEqual(st.list_tables(base), [])

    def test_sample_and_answers(self):
        files = st.sample()
        self.assertEqual(len(files), 12)
        self.assertTrue(all(f["data"].startswith("data:image/png;base64,iVBOR") for f in files))
        answers = json.loads((st.SAMPLE_DIR / "answers.json").read_text(encoding="utf-8"))
        wrong = [a for a in answers if Decimal(str(a["total"])) != Decimal(str(a["true_total"]))]
        self.assertEqual([a["file"] for a in wrong], ["receipt-07.png"])


class TestServerActions(unittest.TestCase):
    def test_private_session_saves_nothing_and_rows_are_rechecked(self):
        from unittest import mock
        from vulcaris import server
        from vulcaris.airlock import AIRLOCK
        with tempfile.TemporaryDirectory() as td, mock.patch.object(st, "_root", lambda base_dir=None: Path(td)):
            with mock.patch.object(AIRLOCK, "_ephemeral_mode", True):
                with self.assertRaises(ValueError):
                    server.scan_table_action({"action": "create", "preset": "receipt"})
                row = server.scan_table_action({"action": "build", "preset": "receipt", "reply": REPLY,
                                                "bands": bands_for(RECEIPT), "name": "r.png", "height": 300})
                self.assertEqual(row["status"], "checked")
            self.assertEqual(list(Path(td).iterdir()), [])
            table = server.scan_table_action({"action": "create", "preset": "receipt", "title": "T"})
            png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
            server.scan_table_action({"action": "put_image", "table_id": table["id"], "name": "r.png", "data": png})
            forged = dict(row, status="checked")
            forged["fields"] = dict(row["fields"])
            forged["reply"] = dict(st.parse_reply(REPLY), total="$99.00")
            server.scan_table_action({"action": "put_row", "table_id": table["id"], "row": forged})
            stored = server.scan_table_action({"action": "get", "table_id": table["id"]})["rows"][0]
            self.assertEqual(stored["status"], "review")
            with self.assertRaises(ValueError):
                server.scan_table_action({"action": "nope"})


if __name__ == "__main__":
    unittest.main()
