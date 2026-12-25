"""Scan to table: receipts and invoices read into a table that shows where every value came from.

The browser sends each image to the local vision model twice: once for the whole document as
JSON, and once in overlapping horizontal bands, each transcribed on its own. This module turns
those replies into a row. A value counts as found again only when an independent band reading
contains it, and its location is the part of the image those bands share. Code, not the model,
re-adds line items, subtotal and tax. Anything not found again, any sum that does not add up and
any date that cannot be read with certainty puts the row in the review queue with the reason in
plain words. Tables are saved under Vulcaris home with copies of their images, never in a
Private Session.
"""

from __future__ import annotations

import base64
import csv
import datetime as _dt
import difflib
import io
import json
import re
import shutil
import threading
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import uuid4

from vulcaris.storage import vulcaris_home

MAX_TABLES = 200
MAX_ROWS = 300
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_BANDS = 40
MAX_ITEMS = 500
CENT = Decimal("0.01")
_lock = threading.Lock()

_COMMON = ('Copy each value exactly as printed, including any currency sign, or use null if it is not printed. '
           '"vendor" is the business name only. "items" is a list of {"description": ..., "amount": ...} for each purchased line. '
           'Return only the JSON object.')
PRESETS: dict[str, dict[str, Any]] = {
    "receipt": {
        "label": "Receipts",
        "fields": ["vendor", "date", "subtotal", "tax", "total"],
        "prompt": 'Read this receipt. Return a JSON object with the keys "vendor", "date", "subtotal", "tax", '
                  '"total" and "items". ' + _COMMON,
    },
    "invoice": {
        "label": "Invoices",
        "fields": ["vendor", "invoice_number", "date", "due_date", "subtotal", "tax", "total"],
        "prompt": 'Read this invoice. Return a JSON object with the keys "vendor", "invoice_number", "date", '
                  '"due_date", "subtotal", "tax", "total" and "items". "vendor" is the business that sent the '
                  'invoice. ' + _COMMON,
    },
}
KINDS = {"vendor": "name", "invoice_number": "code", "date": "date", "due_date": "date",
         "subtotal": "money", "tax": "money", "total": "money"}
LABELS = {"vendor": "Vendor", "invoice_number": "Invoice number", "date": "Date", "due_date": "Due date",
          "subtotal": "Subtotal", "tax": "Tax", "total": "Total"}
# Words printed next to a value, used to tell apart equal amounts such as a subtotal and a total.
_NEAR = {"subtotal": r"\bsub[\s-]*total\b", "tax": r"\b(tax|vat|gst|hst|tva|mwst|iva)\b",
         "total": r"(?<!sub)(?<!sub )(?<!sub-)\b(grand\s+)?total\b|\bamount\s+due\b|\bbalance\b",
         "date": r"\bdate\b", "due_date": r"\bdue\b", "invoice_number": r"\binvoice\b|\bno\b|#"}
BAND_PROMPT = "Transcribe all text in this image exactly as printed, line by line. Output only the text."
# A bare dollar sign is printed in many countries, so it stays "$" unless the document names a currency.
SYMBOLS = {"$": "$", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR", "₩": "KRW", "CHF": "CHF"}
_PREFIXES = {"USD": r"US ?\$", "AUD": r"AU? ?\$", "CAD": r"CA? ?\$", "NZD": r"NZ ?\$"}
_CODES = ("USD", "EUR", "GBP", "CAD", "AUD", "NZD", "JPY", "CHF", "INR", "MXN", "SEK", "NOK", "DKK", "PLN")
_DOLLARS = ("USD", "CAD", "AUD", "NZD")
# Currencies whose countries write the day first. CAD and a bare "$" settle nothing.
_DAY_FIRST = ("EUR", "GBP", "AUD", "NZD", "CHF", "INR", "MXN", "SEK", "NOK", "DKK", "PLN")
# Printed amounts that explain a gap between subtotal plus tax and the total.
_EXTRA = r"\b(tip|gratuity|service|shipping|delivery|postage|freight|discount|rounding|deposit|fee|surcharge)\b"
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_SIGN = r"\(?-?\s*(?:[$€£¥₹₩]\s*)?-?"
_MONEY_TOKEN = re.compile(_SIGN + r"\d(?:[\d.,']*\d)?\)?")
_SPACED_TOKEN = re.compile(_SIGN + r"(?<![\d.,])\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?(?![\d.,]*\d)\)?")


def presets() -> dict[str, Any]:
    return {key: {"label": p["label"], "fields": p["fields"], "prompt": p["prompt"]} for key, p in PRESETS.items()} | {
        "_band_prompt": BAND_PROMPT}


# ---------- reading model replies ----------

def parse_reply(text: Any, keys: Any = ()) -> dict[str, Any]:
    """The first JSON object in a model reply, with code fences and leading prose ignored.

    With keys, an object counts only when it has one of them, so a line item inside a cut-off reply
    is never taken for the document. A cut-off reply keeps what was complete and is marked "_cut".
    """
    raw = str(text or "")
    first = start = raw.find("{")
    while start != -1:
        try:
            value, _ = json.JSONDecoder().raw_decode(raw[start:])
            if isinstance(value, dict) and (not keys or any(k in value for k in keys)):
                return value
        except ValueError:
            pass
        start = raw.find("{", start + 1)
    if first != -1 and keys:
        body = raw[first:]
        cuts = [m.end() for m in re.finditer(r"\}", body)][-3:][::-1]
        for piece in [body[:c] + "]}" for c in cuts] + [body[:m.start()] + "}" for m in list(re.finditer(",", body))[-8:][::-1]]:
            try:
                value = json.loads(piece)
            except ValueError:
                continue
            if isinstance(value, dict) and any(k in value for k in keys):
                return {**value, "_cut": True}
    raise ValueError("The model did not return a table row.")


def _printed(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("text", value.get("value"))
    if value is None or isinstance(value, (dict, list)):
        return None
    text = " ".join(str(value).split())
    return text[:200] if text and text.casefold() not in ("null", "none", "n/a", "-") else None


# ---------- normalizing values ----------

def _names(code: str, text: str) -> bool:
    """True when text prints this currency as a code (AUD) or a dollar prefix (A$)."""
    prefix = _PREFIXES.get(code)
    return bool(re.search(r"(?<![A-Z])" + code + r"(?![A-Z])", text)
                or prefix and re.search(r"(?<![A-Z])" + prefix, text))


def currency_of(text: str | None) -> str | None:
    if not text:
        return None
    upper = text.upper()
    for code in _CODES:
        if _names(code, upper):
            return code
    for symbol, code in SYMBOLS.items():
        if symbol in text:
            return code
    return None


def money(text: str | None) -> Decimal | None:
    """A printed amount as a Decimal: $1,234.56, 1.234,56 €, (3.00) and -3.00 are all understood."""
    if not text:
        return None
    s = str(text).strip()
    first_digit = re.search(r"\d", s)
    negative = (s.startswith("(") and s.endswith(")")) or bool(first_digit and "-" in s[:first_digit.start()])
    digits = re.sub(r"[^\d.,]", "", s)
    if not re.search(r"\d", digits):
        return None
    if "," in digits and "." in digits:
        decimal_mark = "," if digits.rfind(",") > digits.rfind(".") else "."
    elif "," in digits:
        decimal_mark = "," if re.search(r",\d{1,2}$", digits) and digits.count(",") == 1 else None
    elif "." in digits:
        decimal_mark = "." if re.search(r"\.\d{1,2}$", digits) or digits.count(".") == 1 and not re.search(r"\.\d{3}$", digits) else None
    else:
        decimal_mark = None
    if decimal_mark:
        whole, _, frac = digits.rpartition(decimal_mark)
        whole = re.sub(r"[.,]", "", whole)
        number = (whole or "0") + "." + frac
    else:
        number = re.sub(r"[.,]", "", digits)
    try:
        value = Decimal(number)
    except InvalidOperation:
        return None
    return -value if negative else value


def _year(y: int) -> int:
    return y + 2000 if y < 70 else y + 1900 if y < 100 else y


def date_value(text: str | None, order: str = "mdy") -> tuple[str | None, str | None]:
    """An ISO date and, when the reading needed a guess, a note saying which guess was made."""
    if not text:
        return None, None
    s = text.casefold()
    found = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    try:
        if found:
            y, m, d = map(int, found.groups())
            return _dt.date(y, m, d).isoformat(), None
        found = re.search(r"(\d{1,2})\s+([a-z]{3})[a-z]*\.?,?\s+(\d{2,4})", s)
        if found and found.group(2) in _MONTHS:
            return _dt.date(_year(int(found.group(3))), _MONTHS[found.group(2)], int(found.group(1))).isoformat(), None
        found = re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{2,4})", s)
        if found and found.group(1) in _MONTHS:
            return _dt.date(_year(int(found.group(3))), _MONTHS[found.group(1)], int(found.group(2))).isoformat(), None
        found = re.search(r"(\d{1,2})([./-])(\d{1,2})\2(\d{2,4})", s)
        if found:
            a, sep, b, y = int(found.group(1)), found.group(2), int(found.group(3)), _year(int(found.group(4)))
            if sep == "." or a > 12:
                return _dt.date(y, b, a).isoformat(), None
            if b > 12:
                return _dt.date(y, a, b).isoformat(), None
            if a == b:
                return _dt.date(y, a, b).isoformat(), None
            if order == "dmy":
                return _dt.date(y, b, a).isoformat(), "Read as day first."
            return _dt.date(y, a, b).isoformat(), "Read as month first."
    except ValueError:
        return None, None
    return None, None


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", str(text).casefold())
    return re.sub(r"[^0-9a-z]+", "", "".join(ch for ch in folded if not unicodedata.combining(ch)))


# ---------- finding values again in the band readings ----------

def _bands(raw: Any, height: float) -> list[dict[str, Any]]:
    bands = []
    for band in (raw if isinstance(raw, list) else [])[:MAX_BANDS]:
        try:
            top, bottom = float(band["top"]), float(band["bottom"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= top < bottom <= max(height, bottom):
            lines = [" ".join(line.split()) for line in str(band.get("text") or "")[:4000].splitlines()]
            bands.append({"top": top, "bottom": bottom, "lines": [line for line in lines if line]})
    return bands


def _amounts(line: str) -> list[Decimal]:
    """Every amount on a line. "3 95.70 287.10" is a quantity and two prices, while "1 234,50" is one amount."""
    found = (money(tok) for tok in _MONEY_TOKEN.findall(line) + _SPACED_TOKEN.findall(line))
    return [a for a in found if a is not None]


def _code(value: str) -> str:
    """An invoice number for comparing: case and spaces are ignored, its dashes, slashes and dots are not."""
    return re.sub(r"[^\w/.-]|_", "", re.sub(r"[‐-―−]", "-", str(value)).lower()).strip("/.-")


def _codes(line: str) -> set[str]:
    """Every run of one to four whole words on a line, so a number missing a digit does not match."""
    words = [w for w in (_code(w) for w in re.split(r"[\s#:]+", line)) if w]
    return {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 4) + 1)}


def _read_differently(value: str, bands: list[dict[str, Any]]) -> bool:
    """True when as many strips show a slightly different number as show this one.

    Nothing adds up an invoice number, so readings that disagree are left to the owner.
    """
    want, same, near = _code(value), 0, 0
    for band in bands:
        codes = set().union(*map(_codes, band["lines"])) if band["lines"] else set()
        if want in codes:
            same += 1
        elif any(len(c) == len(want) and sum(x != y for x, y in zip(c, want)) <= 2 for c in codes):
            near += 1
    return near > 0 and near >= same


def _line_has(kind: str, value: Any, line: str) -> bool:
    if kind == "money":
        # A quantity of 3 does not confirm an amount of 3.00.
        cents = value.as_tuple().exponent < 0
        return any(a == value and (a.as_tuple().exponent < 0 or not cents) for a in _amounts(line))
    if kind == "date":
        return date_value(line)[0] == value or date_value(line, "dmy")[0] == value
    if kind == "code":
        return bool(_code(value)) and _code(value) in _codes(line)
    want = _plain(value)
    if not want:
        return False
    have = _plain(line)
    if want in have:
        return True
    if kind == "name":
        return False
    return len(want) >= 4 and difflib.SequenceMatcher(None, want, have).ratio() >= 0.85


def _row_start(lines: list[str], i: int) -> int:
    """The line a table row starts on. Some models write each cell on its own line: name, quantity, price, amount."""
    start = max(0, i - 1)
    while start > 0 and i - start < 4 and not any(re.search(r"[^\W\d_]", cell) for cell in lines[start:i + 1]):
        start -= 1
    return start


def locate(kind: str, value: Any, bands: list[dict[str, Any]], near: str | None = None,
           also: tuple[str, Any] | None = None) -> dict[str, float] | None:
    """Where a value was found again: the stretch shared by the overlapping bands that contain it.

    near is a pattern for a label printed on the same or the previous line, which picks the right
    stretch when one amount is printed twice. also is a second value that must appear in the same
    band, so an item's amount is only found on the line with its description.
    """
    if value is None:
        return None
    hits = []
    for index, band in enumerate(bands):
        lines = band["lines"]
        found = labelled = False
        for i in range(len(lines)):
            # A name can wrap onto a second line, so text is also tried against two lines joined.
            candidates = [lines[i]] + ([lines[i] + " " + lines[i + 1]] if kind in ("text", "name") and i + 1 < len(lines) else [])
            if not any(_line_has(kind, value, c) for c in candidates):
                continue
            if also and not any(_line_has(also[0], also[1], other) for other in lines[_row_start(lines, i):i + 2]):
                continue
            found = True
            context = " ".join(lines[max(0, i - 1):i + 1])
            labelled = labelled or bool(near and re.search(near, context, re.IGNORECASE))
        if found:
            hits.append((index, labelled))
    if not hits:
        return None
    groups: list[list[tuple[int, bool]]] = []
    for hit in hits:
        last = groups[-1][-1][0] if groups else None
        if last is not None and bands[hit[0]]["top"] < bands[last]["bottom"]:
            groups[-1].append(hit)
        else:
            groups.append([hit])
    group = next((g for g in groups if any(labelled for _, labelled in g)), groups[0])
    if near and not any(labelled for _, labelled in group) and len(groups) > 1:
        return None
    if any(labelled for _, labelled in group):
        group = [hit for hit in group if hit[1]]
    top = max(bands[i]["top"] for i, _ in group)
    bottom = min(bands[i]["bottom"] for i, _ in group)
    if top >= bottom:
        top, bottom = min(bands[i]["top"] for i, _ in group), max(bands[i]["bottom"] for i, _ in group)
    return {"top": round(top, 1), "bottom": round(bottom, 1)}


# ---------- building and checking a row ----------

def _named_currency(currency: str | None, bands: list[dict[str, Any]]) -> str | None:
    """The currency printed as a code next to an amount or a total, when a sign alone leaves it open."""
    if currency not in (None, "$"):
        return currency
    wanted = _DOLLARS if currency == "$" else _CODES
    found = {code for band in bands for line in band["lines"] if re.search(r"\d|total|currency", line, re.IGNORECASE)
             for code in wanted if _names(code, line)}
    return found.pop() if len(found) == 1 else currency


def _date_order(texts: list[str], currency: str | None) -> tuple[str, bool]:
    """How this document writes 05/12/2026, and whether anything printed on it settles that."""
    seen = set()
    for text in texts:
        for a, _, b in re.findall(r"(?<!\d)(\d{1,2})([/-])(\d{1,2})\2\d{2,4}(?!\d)", text):
            if (int(a) > 12) != (int(b) > 12):
                seen.add("dmy" if int(a) > 12 else "mdy")
    if len(seen) == 1:
        return seen.pop(), True
    if currency in _DAY_FIRST:
        return "dmy", not seen
    return "mdy", currency == "USD" and not seen


def _field(key: str, printed: str | None, order: str, edited: bool = False) -> dict[str, Any]:
    kind = KINDS[key]
    value: Any = printed
    note = None
    if kind == "money":
        amount = money(printed)
        value = str(amount.quantize(CENT)) if amount is not None else None
    elif kind == "date":
        value, note = date_value(printed, order)
    return {"printed": printed, "value": value, "kind": kind, "note": note, "edited": edited,
            "location": None, "found_again": False}


def _amount(field: dict[str, Any] | None) -> Decimal | None:
    try:
        return Decimal(field["value"]) if field and field.get("value") is not None else None
    except (InvalidOperation, TypeError):
        return None


def _fmt(amount: Decimal, currency: str | None) -> str:
    symbol = "$" if currency == "USD" else next((s for s, c in SYMBOLS.items() if c == currency and len(s) == 1), None)
    text = f"{abs(amount):,.2f}"
    return ("-" if amount < 0 else "") + (symbol + text if symbol else text + (" " + currency if currency else ""))


def build_row(preset: str, reply: Any, bands: Any = None, *, name: str = "", height: float = 0,
              date_order: str = "auto", edits: dict[str, Any] | None = None,
              angle: float = 0) -> dict[str, Any]:
    """A table row from the model's JSON reply and its band readings, with every check applied."""
    if preset not in PRESETS:
        raise ValueError("Choose receipts or invoices.")
    known = [*PRESETS[preset]["fields"], "items"]
    data = parse_reply(reply, known) if not isinstance(reply, dict) else reply
    edits = {k: v for k, v in (edits if isinstance(edits, dict) else {}).items()
             if k in PRESETS[preset]["fields"] or k in ("items", "currency", "reviewed")}
    fields_raw = {key: _printed(data.get(key)) for key in PRESETS[preset]["fields"]}
    item_edits = edits.get("items") if isinstance(edits.get("items"), list) else None
    items_raw = item_edits if item_edits is not None else (data.get("items") if isinstance(data.get("items"), list) else [])
    currency = (str(edits["currency"]).upper()[:3] if edits.get("currency") else None) or next(
        (c for c in map(currency_of, [fields_raw.get("total"), fields_raw.get("subtotal"),
                                      *(_printed(i.get("amount")) for i in items_raw if isinstance(i, dict))]) if c), None)
    band_list = _bands(bands, height)
    if not edits.get("currency"):
        currency = _named_currency(currency, band_list)
    order, settled = (date_order, True) if date_order in ("mdy", "dmy") else _date_order(
        [text for text in fields_raw.values() if text] + [line for band in band_list for line in band["lines"]], currency)

    fields = {}
    for key in PRESETS[preset]["fields"]:
        edited = key in edits and key != "items"
        fields[key] = _field(key, _printed(edits[key]) if edited else fields_raw[key], order, edited)
    items = []
    for raw in items_raw[:MAX_ITEMS]:
        if not isinstance(raw, dict):
            continue
        description = _printed(raw.get("description"))
        amount = money(_printed(raw.get("amount")))
        if description is None and amount is None:
            continue
        items.append({"description": description, "amount": str(amount.quantize(CENT)) if amount is not None else None,
                      "printed": _printed(raw.get("amount")), "edited": bool(raw.get("edited")) or item_edits is not None,
                      "location": None, "found_again": False})

    for key, field in fields.items():
        if field["edited"]:
            field["found_again"] = True
        elif field["value"] is not None:
            target = Decimal(field["value"]) if field["kind"] == "money" else field["value"]
            field["location"] = locate(field["kind"], target, band_list, _NEAR.get(key))
            field["found_again"] = field["location"] is not None and not (
                field["kind"] == "code" and _read_differently(target, band_list))
    for item in items:
        if item["edited"]:
            item["found_again"] = True
            continue
        if item["amount"] is not None:
            also = ("text", item["description"]) if item["description"] else None
            item["location"] = locate("money", Decimal(item["amount"]), band_list, None, also)
        elif item["description"]:
            item["location"] = locate("text", item["description"], band_list)
        item["found_again"] = item["location"] is not None

    row = {"name": str(name)[:200], "preset": preset, "currency": currency, "date_order": order,
           "date_order_choice": date_order if date_order in ("mdy", "dmy") else "auto",
           "fields": fields, "items": items, "reply": data, "bands": [
               {"top": b["top"], "bottom": b["bottom"], "text": "\n".join(b["lines"])} for b in band_list],
           "height": height, "angle": angle, "date_settled": settled, "edits": edits}
    row["checks"] = check(row)
    row["status"] = "checked" if all(c["ok"] for c in row["checks"]) else "review"
    row["reviewed"] = bool(edits.get("reviewed")) and row["status"] == "review"
    return row


def recheck(row: dict[str, Any], edits: Any = None, date_order: Any = None) -> dict[str, Any]:
    """The same row with the owner's edits applied on top of earlier ones and every check run again."""
    merged = dict(row.get("edits") or {})
    for key, value in (edits if isinstance(edits, dict) else {}).items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return build_row(row["preset"], row["reply"], row.get("bands"), name=row["name"], height=float(row.get("height") or 0),
                     date_order=str(date_order or row.get("date_order_choice") or "auto"), edits=merged,
                     angle=float(row.get("angle") or 0))


def _day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


def _extra(row: dict[str, Any], gap: Decimal) -> str | None:
    """A tip, delivery charge or discount printed on the document for exactly this gap."""
    for band in row.get("bands") or []:
        lines = band["text"].splitlines()
        for i, line in enumerate(lines):
            named = re.search(_EXTRA, line, re.IGNORECASE)
            # The amount can be on the next line when that line holds nothing else.
            if named and i + 1 < len(lines) and not re.search(r"\d", line) and not re.search(r"[^\W\d_]", lines[i + 1]):
                line += " " + lines[i + 1]
            if named and any(abs(a) == abs(gap) for a in _amounts(line)):
                if (gap < 0) == (named.group(1).lower() == "discount") or named.group(1).lower() == "rounding":
                    return named.group(1).lower()
    return None


def check(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Plain-language checks done by code. Every failed check is a reason to review the row."""
    fields, items, currency = row["fields"], row["items"], row.get("currency")
    out: list[dict[str, Any]] = []

    def add(cid: str, ok: bool, text: str) -> None:
        out.append({"id": cid, "ok": bool(ok), "text": text})

    total, subtotal, tax = _amount(fields.get("total")), _amount(fields.get("subtotal")), _amount(fields.get("tax"))
    amounts = [Decimal(i["amount"]) for i in items if i["amount"] is not None]
    add("total", total is not None, "Total found." if total is not None else "No total was read.")
    vendor = fields.get("vendor")
    if vendor and vendor["value"] is None:
        add("vendor", False, "No vendor was read.")
    if (row.get("reply") or {}).get("_cut") and not any(i.get("edited") for i in items):
        add("cut", False, "The model stopped before the end of this document, so lines may be missing.")
    if items and len(amounts) < len(items):
        add("items", False, f"{len(items) - len(amounts)} line item(s) have no amount.")
    items_sum = sum(amounts, Decimal("0"))
    if amounts and subtotal is not None:
        add("items_subtotal", items_sum == subtotal,
            f"Line items add up to the subtotal, {_fmt(subtotal, currency)}." if items_sum == subtotal else
            f"Line items add up to {_fmt(items_sum, currency)}, but the subtotal says {_fmt(subtotal, currency)}.")
    if subtotal is not None and total is not None:
        expected = subtotal + (tax or Decimal("0"))
        what = "Subtotal plus tax" if tax is not None else "Subtotal"
        extra = _extra(row, total - expected) if expected != total else None
        if extra:
            add("subtotal_total", True, f"{what} and {extra} equals the total, {_fmt(total, currency)}.")
        else:
            add("subtotal_total", expected == total,
                f"{what} equals the total, {_fmt(total, currency)}." if expected == total else
                f"{what} is {_fmt(expected, currency)}, but the total says {_fmt(total, currency)}.")
    elif amounts and total is not None:
        expected = items_sum + (tax or Decimal("0"))
        add("items_total", expected == total,
            f"Line items{' plus tax' if tax is not None else ''} add up to the total, {_fmt(total, currency)}."
            if expected == total else
            f"Line items{' plus tax' if tax is not None else ''} add up to {_fmt(expected, currency)}, "
            f"but the total says {_fmt(total, currency)}.")
    elif total is not None:
        add("adds_up", False, "There is nothing to add up on this document. Check the total against the image.")
    for key in ("date", "due_date"):
        field = fields.get(key)
        if not field or field["printed"] is None:
            if key == "date":
                add("date", False, "No date was read.")
            continue
        if field["value"] is None:
            add(key, False, f"{LABELS[key]} “{field['printed']}” could not be read as a date.")
            continue
        if field["note"] and not field["edited"] and not row.get("date_settled"):
            other = date_value(field["printed"], "dmy" if row["date_order"] == "mdy" else "mdy")[0]
            add(key + "_order", False, f"{LABELS[key]} “{field['printed']}” could be {_day(field['value'])} or {_day(other)}. Choose one.")
        year = int(field["value"][:4])
        today = _dt.date.today()
        if year < 1990 or field["value"] > (today + _dt.timedelta(days=400 if key == 'due_date' else 1)).isoformat():
            add(key, False, f"{LABELS[key]} {field['value']} looks wrong. Check the year.")
    missing = [LABELS[k] for k, f in fields.items() if f["value"] is not None and not f["found_again"]]
    missing += [f"line “{i['description'] or i['printed']}”" for i in items if not i["found_again"]]
    add("found_again", not missing,
        "Every value was found again in a second reading." if not missing else
        "Not found again in a second reading: " + ", ".join(missing[:6]) + ("…" if len(missing) > 6 else "") + ".")
    return out


# ---------- CSV ----------

def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    # Spreadsheets run cells that start with these characters as formulas.
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"-\d+(\.\d+)?", text) else text


def to_csv(table: dict[str, Any], kind: str = "rows") -> str:
    preset = table.get("preset", "receipt")
    rows = [r for r in table.get("rows", []) if isinstance(r, dict) and r.get("fields")]
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\r\n")
    if kind == "items":
        out.writerow(["File", "Vendor", "Date", "Description", "Amount", "Currency", "Status"])
        for r in rows:
            for item in r["items"]:
                out.writerow([_cell(v) for v in (r["name"], r["fields"]["vendor"]["value"], r["fields"]["date"]["value"],
                                                  item["description"], item["amount"], r.get("currency"), _status(r))])
    else:
        keys = PRESETS.get(preset, PRESETS["receipt"])["fields"]
        out.writerow(["File", *[LABELS[k] for k in keys], "Currency", "Line items", "Status", "Notes"])
        for r in rows:
            notes = " ".join(c["text"] for c in r.get("checks", []) if not c["ok"])
            edited = [LABELS[k] for k in keys if r["fields"][k].get("edited")]
            if any(i.get("edited") for i in r["items"]):
                edited.append("line items")
            if edited:
                notes = (notes + " " if notes else "") + "Edited by you: " + ", ".join(edited) + "."
            out.writerow([_cell(v) for v in (r["name"], *[r["fields"][k]["value"] for k in keys], r.get("currency"),
                                              len(r["items"]), _status(r), notes)])
    return buf.getvalue()


def _status(row: dict[str, Any]) -> str:
    return "Checked" if row.get("status") == "checked" else "Reviewed" if row.get("reviewed") else "Needs review"


# ---------- saved tables ----------

def _root(base_dir: Path | None = None) -> Path:
    return Path(base_dir) if base_dir else vulcaris_home() / "tables"


def _safe_id(tid: Any) -> str:
    if not isinstance(tid, str) or not re.fullmatch(r"[a-f0-9]{32}", tid):
        raise ValueError("Unknown table.")
    return tid


def _safe_name(name: Any) -> str:
    text = str(name or "").strip()
    if Path(text).name != text or "/" in text or "\\" in text:
        raise ValueError("Use a plain file name without folders.")
    if not re.fullmatch(r"[^<>:\"/\\|?*\x00-\x1f]{1,120}\.(png|jpe?g|webp|gif|bmp)", text, re.IGNORECASE) or text in (".", ".."):
        raise ValueError("Use a PNG, JPEG, WebP, GIF or BMP image with a plain file name.")
    return text


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _read(tid: str, base_dir: Path | None = None) -> dict[str, Any]:
    path = _root(base_dir) / _safe_id(tid) / "table.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Unknown table.") from exc


def _image_bytes(data_url: Any) -> tuple[bytes, str]:
    found = re.fullmatch(r"data:image/(png|jpeg|webp|gif|bmp);base64,([A-Za-z0-9+/=\s]+)", str(data_url or ""))
    if not found:
        raise ValueError("Send the image as a PNG, JPEG, WebP, GIF or BMP data URL.")
    blob = base64.b64decode(found.group(2), validate=False)
    if len(blob) > MAX_IMAGE_BYTES:
        raise ValueError("Each image can be up to 15 MB.")
    magic = {"png": b"\x89PNG", "jpeg": b"\xff\xd8\xff", "gif": b"GIF8", "bmp": b"BM", "webp": b"RIFF"}[found.group(1)]
    if not blob.startswith(magic):
        raise ValueError("That file is not the image type it claims to be.")
    return blob, found.group(1)


def create(title: Any, preset: Any, base_dir: Path | None = None) -> dict[str, Any]:
    if preset not in PRESETS:
        raise ValueError("Choose receipts or invoices.")
    root = _root(base_dir)
    with _lock:
        if root.exists() and sum(1 for p in root.iterdir() if p.is_dir()) >= MAX_TABLES:
            raise ValueError("Delete an older table first.")
        table = {"id": uuid4().hex, "title": " ".join(str(title or "").split())[:120] or PRESETS[preset]["label"],
                 "preset": preset, "created": _dt.datetime.now().isoformat(timespec="seconds"), "rows": []}
        _write(root / table["id"] / "table.json", table)
    return table


def put_image(tid: str, name: Any, data_url: Any, base_dir: Path | None = None) -> dict[str, Any]:
    name = _safe_name(name)
    blob, _ = _image_bytes(data_url)
    with _lock:
        table = _read(tid, base_dir)
        rows = table["rows"]
        if not any(r["name"] == name for r in rows):
            if len(rows) >= MAX_ROWS:
                raise ValueError(f"A table holds up to {MAX_ROWS} images.")
            rows.append({"name": name, "status": "pending"})
        folder = _root(base_dir) / tid / "images"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(blob)
        _write(_root(base_dir) / tid / "table.json", table)
    return summary(table)


def put_row(tid: str, row: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    name = _safe_name(row.get("name"))
    with _lock:
        table = _read(tid, base_dir)
        for index, existing in enumerate(table["rows"]):
            if existing["name"] == name:
                table["rows"][index] = row
                break
        else:
            raise ValueError("Add the image to the table first.")
        _write(_root(base_dir) / tid / "table.json", table)
    return table


def image_path(tid: str, name: Any, base_dir: Path | None = None) -> Path:
    path = _root(base_dir) / _safe_id(tid) / "images" / _safe_name(name)
    if not path.is_file():
        raise ValueError("Image not found.")
    return path


def get(tid: str, base_dir: Path | None = None) -> dict[str, Any]:
    """A saved table with today's checks applied, so rows read by an older version are held to them too."""
    with _lock:
        table = _read(tid, base_dir)
        rows = []
        for row in table["rows"]:
            try:
                rows.append(recheck(row) if row.get("fields") and row.get("reply") else row)
            except (KeyError, TypeError, ValueError):
                rows.append(row)
        if rows != table["rows"]:
            table["rows"] = rows
            _write(_root(base_dir) / tid / "table.json", table)
    return table


def summary(table: dict[str, Any]) -> dict[str, Any]:
    rows = table.get("rows", [])
    return {"id": table["id"], "title": table["title"], "preset": table["preset"], "created": table.get("created"),
            "count": len(rows), "pending": sum(1 for r in rows if r.get("status") == "pending"),
            "review": sum(1 for r in rows if r.get("status") == "review" and not r.get("reviewed"))}


def list_tables(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = _root(base_dir)
    out = []
    for folder in sorted(root.iterdir(), reverse=True) if root.exists() else []:
        try:
            out.append(summary(_read(folder.name, base_dir)))
        except ValueError:
            continue
    return sorted(out, key=lambda t: t.get("created") or "", reverse=True)


def rename(tid: str, title: Any, base_dir: Path | None = None) -> dict[str, Any]:
    with _lock:
        table = _read(tid, base_dir)
        table["title"] = " ".join(str(title or "").split())[:120] or table["title"]
        _write(_root(base_dir) / tid / "table.json", table)
    return summary(table)


def delete(tid: str, base_dir: Path | None = None) -> bool:
    folder = _root(base_dir) / _safe_id(tid)
    with _lock:
        if not folder.is_dir():
            return False
        shutil.rmtree(folder)
    return True


def remove_image(tid: str, name: Any, base_dir: Path | None = None) -> dict[str, Any]:
    name = _safe_name(name)
    with _lock:
        table = _read(tid, base_dir)
        table["rows"] = [r for r in table["rows"] if r.get("name") != name]
        (_root(base_dir) / tid / "images" / name).unlink(missing_ok=True)
        _write(_root(base_dir) / tid / "table.json", table)
    return table


# ---------- the bundled sample ----------

SAMPLE_DIR = Path(__file__).parent / "fixtures" / "receipts-v1"


def sample() -> list[dict[str, str]]:
    """Twelve made-up receipts. One prints a wrong total and one is faint and tilted."""
    files = sorted(SAMPLE_DIR.glob("receipt-*.png"))
    return [{"name": f.name, "data": "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()} for f in files]
