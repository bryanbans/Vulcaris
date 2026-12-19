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
        self.assertEqual(st.currency_of("$5"), "USD")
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
        self.assertEqual(row["currency"], "USD")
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
