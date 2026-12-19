"""Reproducible multi-task local coding benchmark (`vulcaris eval-coding` v2).

Evaluates whether a local coding model on this PC can:
1. `single_file_bugfix`: Fix behavioral defects in a festival box-office ledger (`box_office.py`).
2. `multifile_refactor`: Extract venue fee/capacity policy across `venue_rules.py` and `booking.py`
   while preserving the public interface consumed by a read-only caller (`festival_desk.py`).
3. `edge_case_algorithm`: Repair an optimal festival screening scheduler (`scheduler.py`) handling
   unsorted inputs, exact walking handoff boundaries, missing routes, and deterministic tie-breakers.

Maintains compatibility with historical v1 single-task reports (`private_repo_ledger_fix`) without
reinterpreting them as three-task suite passes. Executes all model-generated Python inside the
verified isolated sandbox (`vulcaris.sandbox`), keeping authoritative grading tests and reference
solutions outside the model-editable workspace.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any, Callable

from uuid import uuid4

from vulcaris import __version__
from vulcaris.calibrate import ResourceSampler
from vulcaris.cases import compile_coding_assertions, digest, installation_id, validate_case
from vulcaris.engine import BenchEngine
from vulcaris.runtime_profiles import RUNTIME_PROFILES
from vulcaris.profiles import now_utc_iso
from vulcaris.sandbox import IsolationStatus, run_isolated_grading, verify_isolation_boundary
from vulcaris.storage import evals_dir

SUITE_ID = "night-signals-ops"
SUITE_VERSION = "2.0.0"
SUITE_TASK_TAG = "night-signals-ops-v2"
LEGACY_TASK_ID = "private_repo_ledger_fix"

MAX_REPLY_CHARS = 65536
MAX_EDIT_FILE_BYTES = 32768
TASK_SANDBOX_TIMEOUT_S = 10.0
TURN_STREAM_TIMEOUT_S = 120.0


@dataclass(frozen=True)
class CodingTaskSpec:
    task_id: str
    version: str
    title: str
    short_label: str
    summary: str
    starter_files: dict[str, str]
    editable_files: tuple[str, ...]
    starter_smoke_tests: str
    grading_tests: str
    reference_solution: dict[str, str]
    check_labels: dict[str, str]


# ---------------------------------------------------------------------------
# Legacy v1 fixture (preserved for historical compatibility & explicit --task)
# ---------------------------------------------------------------------------

FIXTURE_LEDGER_PY = '''"""Simple invoice subtotal and tier-discount calculator."""

from __future__ import annotations


def calculate_total(items: list[float], discount_threshold: float = 100.0, discount_rate: float = 0.10) -> float:
    """Return final invoice total rounded to 2 decimal places.

    Rules:
    - Raise ValueError if any item price is negative.
    - Return 0.0 if items is empty.
    - Apply `discount_rate` when subtotal is greater than OR EQUAL to `discount_threshold`.
    """
    if not items:
        return 0.0
    subtotal = sum(items)
    if subtotal > discount_threshold:
        subtotal = subtotal * (1.0 - discount_rate)
    return round(subtotal, 2)
'''

FIXTURE_TEST_LEDGER_PY = '''import unittest
from ledger import calculate_total


class TestLedger(unittest.TestCase):
    def test_empty_invoice(self) -> None:
        self.assertEqual(calculate_total([]), 0.0)

    def test_below_threshold_no_discount(self) -> None:
        self.assertEqual(calculate_total([40.0, 25.5]), 65.5)

    def test_exact_threshold_applies_discount(self) -> None:
        self.assertEqual(calculate_total([60.0, 40.0], discount_threshold=100.0, discount_rate=0.10), 90.0)

    def test_above_threshold_applies_discount(self) -> None:
        self.assertEqual(calculate_total([150.0], discount_threshold=100.0, discount_rate=0.20), 120.0)

    def test_negative_item_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            calculate_total([50.0, -5.0])


if __name__ == "__main__":
    unittest.main()
'''

REFERENCE_LEDGER_PY = '''"""Simple invoice subtotal and tier-discount calculator."""

from __future__ import annotations


def calculate_total(items: list[float], discount_threshold: float = 100.0, discount_rate: float = 0.10) -> float:
    if any(x < 0 for x in items):
        raise ValueError("Item prices cannot be negative.")
    if not items:
        return 0.0
    subtotal = sum(items)
    if subtotal >= discount_threshold:
        subtotal = subtotal * (1.0 - discount_rate)
    return round(subtotal, 2)
'''


# ---------------------------------------------------------------------------
# Suite v2 Task 1: single_file_bugfix (Night Signals Box-Office Ledger)
# ---------------------------------------------------------------------------

TASK1_STARTER_BOX_OFFICE = '''"""Night Signals Festival box-office order total calculator."""

from __future__ import annotations


def calculate_order_total(
    items: list[float],
    discount_threshold: float = 100.0,
    discount_rate: float = 0.10,
    voucher_credit: float = 0.0,
) -> float:
    """Return the final box-office order total rounded to 2 decimal places.

    Contract:
    1. Raise ValueError if any item price in `items` is negative, if `voucher_credit`
       is negative, or if `discount_rate` is outside [0.0, 1.0].
    2. Return 0.0 when `items` is empty (even when `voucher_credit` > 0).
    3. Compute `subtotal = sum(items)`. Apply `discount_rate` when `subtotal` is
       greater than OR EQUAL to `discount_threshold` (`subtotal * (1.0 - discount_rate)`).
    4. Subtract `voucher_credit` AFTER any percentage discount, clamp the result so
       it never drops below 0.0, and round to 2 decimal places.
    """
    subtotal = sum(items)
    if subtotal > discount_threshold:
        subtotal = subtotal * (1.0 - discount_rate)
    return round(subtotal - voucher_credit, 2)
'''

TASK1_SMOKE_TESTS = '''import unittest
from box_office import calculate_order_total


class TestBoxOfficeSmoke(unittest.TestCase):
    def test_exact_threshold_applies_discount(self) -> None:
        self.assertEqual(calculate_order_total([60.0, 40.0], discount_threshold=100.0, discount_rate=0.10), 90.0)

    def test_empty_with_voucher_is_zero(self) -> None:
        self.assertEqual(calculate_order_total([], voucher_credit=20.0), 0.0)

    def test_negative_item_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_order_total([40.0, -5.0])
'''

TASK1_GRADING_TESTS = '''import unittest
from box_office import calculate_order_total


class TestBoxOfficeGrading(unittest.TestCase):
    def test_empty_and_basic_totals(self) -> None:
        self.assertEqual(calculate_order_total([]), 0.0)
        self.assertEqual(calculate_order_total([], voucher_credit=25.0), 0.0)
        self.assertEqual(calculate_order_total([32.5, 17.25]), 49.75)

    def test_inclusive_threshold_boundary(self) -> None:
        self.assertEqual(calculate_order_total([60.0, 40.0], discount_threshold=100.0, discount_rate=0.10), 90.0)
        self.assertEqual(calculate_order_total([40.0, 40.0], discount_threshold=80.0, discount_rate=0.25), 60.0)
        self.assertEqual(calculate_order_total([99.99], discount_threshold=100.0, discount_rate=0.10), 99.99)

    def test_discount_before_voucher_clamp(self) -> None:
        self.assertEqual(
            calculate_order_total([120.0], discount_threshold=100.0, discount_rate=0.10, voucher_credit=15.0),
            93.0,
        )
        self.assertEqual(
            calculate_order_total([35.0], discount_threshold=100.0, discount_rate=0.10, voucher_credit=50.0),
            0.0,
        )

    def test_negative_and_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_order_total([50.0, -0.01])
        with self.assertRaises(ValueError):
            calculate_order_total([50.0], voucher_credit=-5.0)
        with self.assertRaises(ValueError):
            calculate_order_total([50.0], discount_rate=1.05)
        with self.assertRaises(ValueError):
            calculate_order_total([50.0], discount_rate=-0.05)
'''

TASK1_REFERENCE_BOX_OFFICE = '''"""Night Signals Festival box-office order total calculator."""

from __future__ import annotations


def calculate_order_total(
    items: list[float],
    discount_threshold: float = 100.0,
    discount_rate: float = 0.10,
    voucher_credit: float = 0.0,
) -> float:
    if voucher_credit < 0 or not (0.0 <= discount_rate <= 1.0) or any(price < 0 for price in items):
        raise ValueError("Prices, voucher credit, and discount rate must be valid non-negative values.")
    if not items:
        return 0.0
    subtotal = sum(items)
    if subtotal >= discount_threshold:
        subtotal = subtotal * (1.0 - discount_rate)
    return round(max(0.0, subtotal - voucher_credit), 2)
'''


# ---------------------------------------------------------------------------
# Suite v2 Task 2: multifile_refactor (Venue Policy & Caller Preservation)
# ---------------------------------------------------------------------------

TASK2_STARTER_VENUE_RULES = '''"""Night Signals venue configuration and surcharge policy."""

from __future__ import annotations

VENUES: dict[str, dict[str, float | int]] = {
    "glasshouse": {"capacity": 120, "base_fee": 4.50},
    "harbor_hall": {"capacity": 80, "base_fee": 2.00},
    "studio_b": {"capacity": 45, "base_fee": 0.00},
}

LATE_SHOW_FEE = 2.00


def venue_surcharge(venue_id: str) -> float:
    """Legacy daytime per-seat fee lookup."""
    return float(VENUES[venue_id]["base_fee"])
'''

TASK2_STARTER_BOOKING = '''"""Screening pass quoting service."""

from __future__ import annotations


def quote_screening_pass(
    venue_id: str,
    seats: int,
    base_price: float,
    is_late_show: bool = False,
    member: bool = False,
) -> dict[str, object]:
    """Quote a screening pass order.

    TODO: Refactor to delegate venue lookup, capacity, and late-show fee calculation
    to `venue_rules.resolve_venue_policy` while preserving existing caller keys.
    """
    fees = {"glasshouse": 4.50, "harbor_hall": 0.0}
    fee = fees.get(venue_id, 0.0)
    unit = base_price * (0.85 if member else 1.0)
    total = round((unit + fee) * seats, 2)
    return {
        "venue": venue_id,
        "seats": seats,
        "total": total,
    }
'''

TASK2_READONLY_FESTIVAL_DESK = '''"""Box-office desk caller (READ-ONLY consumer of `booking` and `venue_rules`)."""

from __future__ import annotations

from booking import quote_screening_pass
import venue_rules


def desk_quick_quote(venue_id: str, seats: int, base_price: float) -> str:
    """Legacy 3-argument positional caller used by lobby kiosks."""
    q = quote_screening_pass(venue_id, seats, base_price)
    return f"{q['venue']}:{q['seats']}:${q['total']:.2f}"


def desk_late_member_receipt(venue_id: str, seats: int, base_price: float) -> dict[str, object]:
    """Night-desk caller combining policy lookup and member booking quote."""
    policy = venue_rules.resolve_venue_policy(venue_id, is_late_show=True)
    quote = quote_screening_pass(
        venue_id,
        seats,
        base_price,
        is_late_show=True,
        member=True,
    )
    return {
        "venue": quote["venue"],
        "seats": quote["seats"],
        "fee": policy.per_seat_fee,
        "remaining": quote["capacity_remaining"],
        "total": quote["total"],
    }
'''

TASK2_SMOKE_TESTS = '''import unittest
import festival_desk


class TestRefactorSmoke(unittest.TestCase):
    def test_kiosk_caller_uses_venue_rules_fee(self) -> None:
        self.assertEqual(festival_desk.desk_quick_quote("harbor_hall", 2, 15.0), "harbor_hall:2:$34.00")

    def test_late_member_receipt_cross_file(self) -> None:
        receipt = festival_desk.desk_late_member_receipt("glasshouse", 4, 20.0)
        self.assertEqual(receipt["fee"], 6.50)
        self.assertEqual(receipt["remaining"], 116)
        self.assertEqual(receipt["total"], 94.00)
'''

TASK2_GRADING_TESTS = '''import unittest
import booking
import festival_desk
import venue_rules


class TestMultifileRefactorGrading(unittest.TestCase):
    def test_policy_module_contract(self) -> None:
        day = venue_rules.resolve_venue_policy("glasshouse", is_late_show=False)
        late = venue_rules.resolve_venue_policy("glasshouse", is_late_show=True)
        self.assertEqual(day.venue_id, "glasshouse")
        self.assertEqual(day.capacity, 120)
        self.assertEqual(day.per_seat_fee, 4.50)
        self.assertEqual(late.per_seat_fee, 6.50)
        self.assertEqual(venue_rules.venue_surcharge("harbor_hall"), 2.00)
        with self.assertRaises(KeyError):
            venue_rules.resolve_venue_policy("nonexistent_room")

    def test_cross_file_delegation(self) -> None:
        venue_rules.VENUES["rooftop_annex"] = {"capacity": 12, "base_fee": 3.25}
        try:
            q = booking.quote_screening_pass("rooftop_annex", 2, 10.0, is_late_show=True, member=False)
            self.assertEqual(q["per_seat_fee"], 5.25)
            self.assertEqual(q["capacity_remaining"], 10)
            self.assertEqual(q["total"], 30.50)
        finally:
            venue_rules.VENUES.pop("rooftop_annex", None)

    def test_legacy_caller_preserved(self) -> None:
        self.assertEqual(festival_desk.desk_quick_quote("harbor_hall", 2, 15.0), "harbor_hall:2:$34.00")
        self.assertEqual(festival_desk.desk_quick_quote("studio_b", 3, 12.0), "studio_b:3:$36.00")
        receipt = festival_desk.desk_late_member_receipt("glasshouse", 4, 20.0)
        self.assertEqual(
            receipt,
            {
                "venue": "glasshouse",
                "seats": 4,
                "fee": 6.50,
                "remaining": 116,
                "total": 94.00,
            },
        )

    def test_capacity_and_member_rules(self) -> None:
        exact_cap = booking.quote_screening_pass("studio_b", 45, 10.0, is_late_show=False, member=True)
        self.assertEqual(exact_cap["capacity_remaining"], 0)
        self.assertEqual(exact_cap["total"], 382.50)
        with self.assertRaises(ValueError):
            booking.quote_screening_pass("studio_b", 46, 10.0)
        with self.assertRaises(ValueError):
            booking.quote_screening_pass("studio_b", 0, 10.0)
        with self.assertRaises(ValueError):
            booking.quote_screening_pass("studio_b", 2, -5.0)
        with self.assertRaises(KeyError):
            booking.quote_screening_pass("unknown_stage", 1, 10.0)
'''

TASK2_REFERENCE_VENUE_RULES = '''"""Night Signals venue configuration and surcharge policy."""

from __future__ import annotations

from dataclasses import dataclass

VENUES: dict[str, dict[str, float | int]] = {
    "glasshouse": {"capacity": 120, "base_fee": 4.50},
    "harbor_hall": {"capacity": 80, "base_fee": 2.00},
    "studio_b": {"capacity": 45, "base_fee": 0.00},
}

LATE_SHOW_FEE = 2.00


@dataclass(frozen=True)
class VenuePolicy:
    venue_id: str
    capacity: int
    per_seat_fee: float


def venue_surcharge(venue_id: str) -> float:
    """Legacy daytime per-seat fee lookup."""
    return float(VENUES[venue_id]["base_fee"])


def resolve_venue_policy(venue_id: str, is_late_show: bool = False) -> VenuePolicy:
    entry = VENUES[venue_id]
    fee = round(float(entry["base_fee"]) + (LATE_SHOW_FEE if is_late_show else 0.0), 2)
    return VenuePolicy(
        venue_id=venue_id,
        capacity=int(entry["capacity"]),
        per_seat_fee=fee,
    )
'''

TASK2_REFERENCE_BOOKING = '''"""Screening pass quoting service."""

from __future__ import annotations

import venue_rules


def quote_screening_pass(
    venue_id: str,
    seats: int,
    base_price: float,
    is_late_show: bool = False,
    member: bool = False,
) -> dict[str, object]:
    policy = venue_rules.resolve_venue_policy(venue_id, is_late_show=is_late_show)
    if seats < 1 or seats > policy.capacity or base_price < 0:
        raise ValueError("Invalid seat count or negative base price.")
    discounted_base = base_price * (0.85 if member else 1.0)
    total = round((discounted_base + policy.per_seat_fee) * seats, 2)
    return {
        "venue": policy.venue_id,
        "seats": seats,
        "per_seat_fee": round(policy.per_seat_fee, 2),
        "capacity_remaining": policy.capacity - seats,
        "total": total,
    }
'''


# ---------------------------------------------------------------------------
# Suite v2 Task 3: edge_case_algorithm (Festival Itinerary & Handoff DP)
# ---------------------------------------------------------------------------

TASK3_STARTER_SCHEDULER = '''"""Night Signals Festival itinerary optimizer with walking handoffs."""

from __future__ import annotations


def _to_minutes(hhmm: str) -> int:
    h_str, m_str = hhmm.split(":")
    return int(h_str) * 60 + int(m_str)


def select_feasible_screenings(
    screenings: list[dict[str, object]],
    walk_minutes: dict[tuple[str, str], int],
) -> list[str]:
    """Return chronological screening IDs maximizing total priority under handoff rules.

    Contract:
    - Each dict in `screenings` has keys:
        "id": non-empty unique str
        "venue": str
        "start": "HH:MM" (24-hour same-day time, 00:00..23:59)
        "end": "HH:MM" (must satisfy end > start)
        "priority": int >= 1 (not bool)
      Raise ValueError if any screening has malformed "HH:MM" (must be two-digit
      00..23 and 00..59), end <= start, priority < 1 (or bool), empty/non-string id,
      or duplicate id.
    - Return [] if `screenings` is empty. `screenings` may be unsorted.
    - A chronological sequence [s_1, s_2, ..., s_k] is valid iff every consecutive
      pair (A, B) satisfies:
        * Same venue (`A["venue"] == B["venue"]`): `start_B >= end_A`
          (exact 0-minute back-to-back handoff `start_B == end_A` IS valid).
        * Different venues (`A["venue"] != B["venue"]`): look up walking time in
          `walk_minutes` checking `(A["venue"], B["venue"])` first, then symmetric
          `(B["venue"], A["venue"])`. If neither key is present (or walk < 0),
          direct transition A -> B is INFEASIBLE. Otherwise valid iff
          `start_B >= end_A + walk` (exact arrival `start_B == end_A + walk` IS valid).
    - Among all valid sequences, select the single best sequence by:
        1. Highest sum of `priority`
        2. Most screenings selected (`len(sequence)`)
        3. Earliest finish time of the final screening (`end` of `sequence[-1]`)
        4. Lexicographically smallest tuple of screening IDs `tuple(id_1, ..., id_k)`
    - Return the chosen screening IDs in chronological order.
    """
    chosen: list[dict[str, object]] = []
    for item in screenings:
        if not chosen:
            chosen.append(item)
            continue
        prev = chosen[-1]
        walk = walk_minutes.get((str(prev["venue"]), str(item["venue"])), 0)
        if _to_minutes(str(item["start"])) > _to_minutes(str(prev["end"])) + walk:
            chosen.append(item)
    return [str(x["id"]) for x in chosen]
'''

TASK3_SMOKE_TESTS = '''import unittest
from scheduler import select_feasible_screenings


class TestSchedulerSmoke(unittest.TestCase):
    def test_unsorted_and_exact_walk_handoff(self) -> None:
        screenings = [
            {"id": "glass_birds", "venue": "harbor", "start": "18:40", "end": "20:00", "priority": 6},
            {"id": "tide_lines", "venue": "glasshouse", "start": "17:00", "end": "18:30", "priority": 5},
        ]
        walks = {("glasshouse", "harbor"): 10}
        self.assertEqual(select_feasible_screenings(screenings, walks), ["tide_lines", "glass_birds"])

    def test_weighted_choice_beats_greedy(self) -> None:
        screenings = [
            {"id": "short_a", "venue": "v1", "start": "18:00", "end": "19:00", "priority": 3},
            {"id": "gala", "venue": "v1", "start": "18:30", "end": "20:30", "priority": 10},
        ]
        self.assertEqual(select_feasible_screenings(screenings, {}), ["gala"])
'''

TASK3_GRADING_TESTS = '''import unittest
from scheduler import select_feasible_screenings


class TestSchedulerGrading(unittest.TestCase):
    def test_unsorted_and_empty_inputs(self) -> None:
        self.assertEqual(select_feasible_screenings([], {}), [])
        screenings = [
            {"id": "s3", "venue": "main", "start": "20:00", "end": "21:15", "priority": 4},
            {"id": "s1", "venue": "main", "start": "17:00", "end": "18:00", "priority": 4},
            {"id": "s2", "venue": "main", "start": "18:15", "end": "19:45", "priority": 4},
        ]
        self.assertEqual(select_feasible_screenings(screenings, {}), ["s1", "s2", "s3"])

    def test_exact_walk_and_same_venue_handoff(self) -> None:
        walks = {("glasshouse", "harbor"): 10}
        # Exact 10-min walk (18:30 + 10 == 18:40) passes; 18:39 fails
        ok_pair = [
            {"id": "tide", "venue": "glasshouse", "start": "17:00", "end": "18:30", "priority": 5},
            {"id": "birds", "venue": "harbor", "start": "18:40", "end": "20:00", "priority": 6},
        ]
        self.assertEqual(select_feasible_screenings(ok_pair, walks), ["tide", "birds"])

        short_gap = [
            {"id": "tide", "venue": "glasshouse", "start": "17:00", "end": "18:30", "priority": 5},
            {"id": "birds", "venue": "harbor", "start": "18:35", "end": "20:00", "priority": 6},
        ]
        self.assertEqual(select_feasible_screenings(short_gap, walks), ["birds"])

        # Same-venue exact 0-min handoff (19:00 -> 19:00) is valid
        same_venue = [
            {"id": "p1", "venue": "studio", "start": "18:00", "end": "19:00", "priority": 4},
            {"id": "p2", "venue": "studio", "start": "19:00", "end": "20:00", "priority": 4},
        ]
        self.assertEqual(select_feasible_screenings(same_venue, {}), ["p1", "p2"])

    def test_symmetric_and_missing_routes(self) -> None:
        # Walk defined as (harbor, annex), needed as (annex, harbor)
        walks = {("harbor", "annex"): 15}
        sym = [
            {"id": "a1", "venue": "annex", "start": "14:00", "end": "15:00", "priority": 5},
            {"id": "h1", "venue": "harbor", "start": "15:15", "end": "16:30", "priority": 5},
        ]
        self.assertEqual(select_feasible_screenings(sym, walks), ["a1", "h1"])

        # Missing route between annex and pier -> cannot attend both!
        unlinked = [
            {"id": "a1", "venue": "annex", "start": "14:00", "end": "15:00", "priority": 5},
            {"id": "p1", "venue": "pier", "start": "17:00", "end": "18:00", "priority": 7},
        ]
        self.assertEqual(select_feasible_screenings(unlinked, walks), ["p1"])

    def test_weighted_optimum_and_tiebreakers(self) -> None:
        # Weighted DP beats greedy early-finish
        weighted = [
            {"id": "early_1", "venue": "v1", "start": "10:00", "end": "11:00", "priority": 3},
            {"id": "early_2", "venue": "v1", "start": "11:00", "end": "12:00", "priority": 3},
            {"id": "keynote", "venue": "v1", "start": "10:30", "end": "12:00", "priority": 9},
            {"id": "closing", "venue": "v1", "start": "12:00", "end": "13:00", "priority": 4},
        ]
        self.assertEqual(select_feasible_screenings(weighted, {}), ["keynote", "closing"])

        # Tie-breaker 1: equal total priority (8) -> prefer more screenings (2 > 1)
        tie_count = [
            {"id": "solo", "venue": "v1", "start": "10:00", "end": "12:00", "priority": 8},
            {"id": "duo_a", "venue": "v1", "start": "10:00", "end": "11:00", "priority": 4},
            {"id": "duo_b", "venue": "v1", "start": "11:00", "end": "12:00", "priority": 4},
        ]
        self.assertEqual(select_feasible_screenings(tie_count, {}), ["duo_a", "duo_b"])

        # Tie-breaker 2 & 3: equal priority & count -> earlier final end, then lexicographic IDs
        tie_end_and_lex = [
            {"id": "z_early", "venue": "v1", "start": "14:00", "end": "15:10", "priority": 6},
            {"id": "a_late", "venue": "v1", "start": "14:00", "end": "15:20", "priority": 6},
            {"id": "b_early", "venue": "v1", "start": "14:05", "end": "15:10", "priority": 6},
        ]
        self.assertEqual(select_feasible_screenings(tie_end_and_lex, {}), ["b_early"])

    def test_invalid_intervals_rejected(self) -> None:
        with self.assertRaises(ValueError):
            select_feasible_screenings(
                [{"id": "bad_order", "venue": "v1", "start": "18:00", "end": "18:00", "priority": 3}],
                {},
            )
        with self.assertRaises(ValueError):
            select_feasible_screenings(
                [{"id": "bad_clock", "venue": "v1", "start": "25:00", "end": "26:00", "priority": 3}],
                {},
            )
        with self.assertRaises(ValueError):
            select_feasible_screenings(
                [{"id": "bad_prio", "venue": "v1", "start": "10:00", "end": "11:00", "priority": 0}],
                {},
            )
        with self.assertRaises(ValueError):
            select_feasible_screenings(
                [
                    {"id": "dup", "venue": "v1", "start": "10:00", "end": "11:00", "priority": 2},
                    {"id": "dup", "venue": "v1", "start": "12:00", "end": "13:00", "priority": 2},
                ],
                {},
            )
'''

TASK3_REFERENCE_SCHEDULER = '''"""Night Signals Festival itinerary optimizer with walking handoffs."""

from __future__ import annotations


def _parse_hhmm(value: object) -> int:
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ValueError(f"Invalid HH:MM time: {value!r}")
    hh, mm = value[:2], value[3:]
    if not (hh.isdigit() and mm.isdigit()):
        raise ValueError(f"Invalid HH:MM digits: {value!r}")
    h, m = int(hh), int(mm)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"Out-of-range HH:MM time: {value!r}")
    return h * 60 + m


def select_feasible_screenings(
    screenings: list[dict[str, object]],
    walk_minutes: dict[tuple[str, str], int],
) -> list[str]:
    if not screenings:
        return []

    parsed: list[tuple[int, int, str, str, int]] = []
    seen_ids: set[str] = set()
    for raw in screenings:
        if not isinstance(raw, dict):
            raise ValueError("Screening entry must be a dict.")
        sid = raw.get("id")
        venue = raw.get("venue")
        prio = raw.get("priority")
        if not isinstance(sid, str) or not sid.strip() or sid in seen_ids:
            raise ValueError(f"Invalid or duplicate screening id: {sid!r}")
        if not isinstance(venue, str) or not venue.strip():
            raise ValueError("Invalid venue.")
        if isinstance(prio, bool) or not isinstance(prio, int) or prio < 1:
            raise ValueError(f"Invalid priority: {prio!r}")
        start_m = _parse_hhmm(raw.get("start"))
        end_m = _parse_hhmm(raw.get("end"))
        if end_m <= start_m:
            raise ValueError("Screening end must be strictly after start.")
        seen_ids.add(sid)
        parsed.append((start_m, end_m, sid, venue, prio))

    parsed.sort(key=lambda item: (item[0], item[1], item[2]))

    def _can_follow(prev: tuple[int, int, str, str, int], curr: tuple[int, int, str, str, int]) -> bool:
        _, prev_end, _, prev_venue, _ = prev
        curr_start, _, _, curr_venue, _ = curr
        if prev_venue == curr_venue:
            return curr_start >= prev_end
        walk = walk_minutes.get((prev_venue, curr_venue))
        if walk is None:
            walk = walk_minutes.get((curr_venue, prev_venue))
        if walk is None or walk < 0:
            return False
        return curr_start >= prev_end + walk

    # Rank key to MINIMIZE: (-total_priority, -count, final_end_minutes, ids_tuple)
    best_at: list[tuple[int, int, int, tuple[str, ...]]] = []
    overall_best: tuple[int, int, int, tuple[str, ...]] | None = None

    for i, curr in enumerate(parsed):
        _, end_m, sid, _, prio = curr
        cand = (-prio, -1, end_m, (sid,))
        for j in range(i):
            if _can_follow(parsed[j], curr):
                p_neg_prio, p_neg_cnt, _, p_ids = best_at[j]
                ext = (p_neg_prio - prio, p_neg_cnt - 1, end_m, p_ids + (sid,))
                if ext < cand:
                    cand = ext
        best_at.append(cand)
        if overall_best is None or cand < overall_best:
            overall_best = cand

    assert overall_best is not None
    return list(overall_best[3])
'''


SUITE_TASKS: tuple[CodingTaskSpec, ...] = (
    CodingTaskSpec(
        task_id="single_file_bugfix",
        version="2.0.0",
        title="Single-file bug fix · Box-office ledger",
        short_label="Single-file bug fix",
        summary="Fix inclusive discount boundary, voucher clamping, and negative-input validation in box_office.py.",
        starter_files={"box_office.py": TASK1_STARTER_BOX_OFFICE},
        editable_files=("box_office.py",),
        starter_smoke_tests=TASK1_SMOKE_TESTS,
        grading_tests=TASK1_GRADING_TESTS,
        reference_solution={"box_office.py": TASK1_REFERENCE_BOX_OFFICE},
        check_labels={
            "test_empty_and_basic_totals": "empty order and basic subtotals",
            "test_inclusive_threshold_boundary": "inclusive discount threshold (>=)",
            "test_discount_before_voucher_clamp": "discount before voucher clamp at 0.0",
            "test_negative_and_invalid_inputs_rejected": "negative price/voucher validation",
        },
    ),
    CodingTaskSpec(
        task_id="multifile_refactor",
        version="2.0.0",
        title="Multi-file refactor · Venue policy & caller contract",
        short_label="Multi-file refactor",
        summary="Coordinate venue_rules.py and booking.py while preserving the read-only festival_desk.py caller interface.",
        starter_files={
            "venue_rules.py": TASK2_STARTER_VENUE_RULES,
            "booking.py": TASK2_STARTER_BOOKING,
            "festival_desk.py": TASK2_READONLY_FESTIVAL_DESK,
        },
        editable_files=("venue_rules.py", "booking.py"),
        starter_smoke_tests=TASK2_SMOKE_TESTS,
        grading_tests=TASK2_GRADING_TESTS,
        reference_solution={
            "venue_rules.py": TASK2_REFERENCE_VENUE_RULES,
            "booking.py": TASK2_REFERENCE_BOOKING,
        },
        check_labels={
            "test_policy_module_contract": "venue_rules policy & surcharge API",
            "test_cross_file_delegation": "live cross-file delegation to venue_rules",
            "test_legacy_caller_preserved": "festival_desk caller interface preserved",
            "test_capacity_and_member_rules": "seat capacity & member discount rules",
        },
    ),
    CodingTaskSpec(
        task_id="edge_case_algorithm",
        version="2.0.0",
        title="Edge-case algorithm · Festival handoff scheduler",
        short_label="Schedule algorithm",
        summary="Select optimal non-overlapping screenings across unsorted inputs, exact walking handoffs, and missing routes.",
        starter_files={"scheduler.py": TASK3_STARTER_SCHEDULER},
        editable_files=("scheduler.py",),
        starter_smoke_tests=TASK3_SMOKE_TESTS,
        grading_tests=TASK3_GRADING_TESTS,
        reference_solution={"scheduler.py": TASK3_REFERENCE_SCHEDULER},
        check_labels={
            "test_unsorted_and_empty_inputs": "unsorted and empty screening lists",
            "test_exact_walk_and_same_venue_handoff": "exact walking & 0-min same-venue handoffs",
            "test_symmetric_and_missing_routes": "symmetric & missing walking routes",
            "test_weighted_optimum_and_tiebreakers": "weighted priority optimum & tie-breakers",
            "test_invalid_intervals_rejected": "malformed times & duplicate IDs rejected",
        },
    ),
)

LEGACY_TASK_SPEC = CodingTaskSpec(
    task_id=LEGACY_TASK_ID,
    version="1.0.0",
    title="Legacy single-task · Private-repo ledger fix",
    short_label="Legacy ledger fix (v1)",
    summary="Historical v1 single-file invoice discount and negative-item bug fix.",
    starter_files={"ledger.py": FIXTURE_LEDGER_PY},
    editable_files=("ledger.py",),
    starter_smoke_tests=FIXTURE_TEST_LEDGER_PY,
    grading_tests=FIXTURE_TEST_LEDGER_PY,
    reference_solution={"ledger.py": REFERENCE_LEDGER_PY},
    check_labels={
        "test_empty_invoice": "empty invoice returns 0.0",
        "test_below_threshold_no_discount": "subtotal below threshold",
        "test_exact_threshold_applies_discount": "inclusive threshold (>=)",
        "test_above_threshold_applies_discount": "subtotal above threshold",
        "test_negative_item_raises_value_error": "negative item raises ValueError",
    },
)

TASKS_BY_ID: dict[str, CodingTaskSpec] = {t.task_id: t for t in (*SUITE_TASKS, LEGACY_TASK_SPEC)}


def get_suite_metadata() -> dict[str, Any]:
    """Return suite metadata and isolation status for the UI and CLI."""
    iso = verify_isolation_boundary()
    return {
        "suite_id": SUITE_ID,
        "suite_version": SUITE_VERSION,
        "suite_tag": SUITE_TASK_TAG,
        "isolation": iso.to_dict(),
        "tasks": [
            {
                "task_id": t.task_id,
                "version": t.version,
                "title": t.title,
                "short_label": t.short_label,
                "summary": t.summary,
                "editable_files": list(t.editable_files),
                "readonly_files": [f for f in t.starter_files if f not in t.editable_files],
                "check_count": len(t.check_labels),
            }
            for t in SUITE_TASKS
        ],
    }


# ---------------------------------------------------------------------------
# Code extraction & path-boundary validation
# ---------------------------------------------------------------------------

def extract_python_file(reply: str, expected_symbol: str = "def calculate_total") -> str | None:
    """Backward-compatible single-file extractor (retained for v1 callers and tests)."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", reply or "", flags=re.IGNORECASE)
    blocks = re.findall(r"```(?:python|py)?[^\n]*\n([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    for b in blocks:
        if expected_symbol in b:
            return b.strip() + "\n"
    if blocks and expected_symbol == "":
        return blocks[0].strip() + "\n"
    if expected_symbol and expected_symbol in cleaned:
        return cleaned.strip() + "\n"
    return None


def _validate_candidate_filename(raw_name: str, editable_files: tuple[str, ...]) -> tuple[str | None, str | None]:
    """Validate a candidate relative filename against path traversal and fixture editable allowlist."""
    cand = raw_name.strip().strip("\"'`")
    if not cand:
        return None, None
    if (
        cand.startswith(("/", "\\"))
        or ":" in cand
        or ".." in cand.replace("\\", "/").split("/")
        or "\\" in cand
        or "/" in cand
    ):
        return None, f"Rejected path outside fixture root: {cand}"
    if cand not in editable_files:
        return None, f"Rejected edit to non-editable or unknown file: {cand} (allowed: {', '.join(editable_files)})"
    return cand, None


_FENCE_RE = re.compile(
    r"```(?:python|py)?(?P<hdr>[^\n]*)\n(?P<body>[\s\S]*?)```",
    flags=re.IGNORECASE,
)
_FILENAME_TOKEN_RE = re.compile(
    r"""(?:title|file|filename|path)\s*=\s*["']?([A-Za-z0-9_./\\:-]+\.py)["']?|([A-Za-z0-9_./\\:-]+\.py)"""
)


def extract_task_files(
    reply: str,
    editable_files: tuple[str, ...],
) -> tuple[dict[str, str], str | None]:
    """Extract and boundary-check updated Python file(s) from a model reply.

    Returns `(files_dict, error_reason)`. When `error_reason` is non-None, the edit
    must be rejected without executing untrusted changes.
    """
    if not isinstance(reply, str) or not reply.strip():
        return {}, "Model returned an empty response."

    bounded = reply[:MAX_REPLY_CHARS]
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", bounded, flags=re.IGNORECASE)

    extracted: dict[str, str] = {}
    untagged_bodies: list[str] = []

    for match in _FENCE_RE.finditer(cleaned):
        prefix_lines = cleaned[: match.start()].rstrip(" \t").splitlines()
        pre = prefix_lines[-1].strip() if prefix_lines else ""
        hdr = (match.group("hdr") or "").strip()
        body = match.group("body") or ""

        cand_name: str | None = None
        # 1. Check fence info string (e.g. ```python title="booking.py" or ```python booking.py)
        if hdr:
            m_hdr = _FILENAME_TOKEN_RE.search(hdr)
            if m_hdr:
                cand_name = m_hdr.group(1) or m_hdr.group(2)

        # 2. Check leading comment inside block (e.g. # filename: booking.py or # booking.py)
        if not cand_name:
            first_line = body.lstrip().splitlines()[0].strip() if body.strip() else ""
            if first_line.startswith("#"):
                m_c = _FILENAME_TOKEN_RE.search(first_line[1:])
                if m_c:
                    cand_name = m_c.group(1) or m_c.group(2)

        # 3. Check heading/marker line immediately preceding fence (e.g. --- booking.py --- or ### booking.py)
        if not cand_name and pre and (
            pre.startswith(("#", "-", "*", "File", "file")) or pre.endswith((":", "---", "**", "`"))
        ):
            m_pre = _FILENAME_TOKEN_RE.search(pre)
            if m_pre:
                cand_name = m_pre.group(1) or m_pre.group(2)

        if cand_name:
            valid_name, err = _validate_candidate_filename(cand_name, editable_files)
            if err:
                return {}, err
            assert valid_name is not None
            normalized = body.strip() + "\n"
            if len(normalized.encode("utf-8")) > MAX_EDIT_FILE_BYTES:
                return {}, f"Rejected {valid_name}: file exceeds {MAX_EDIT_FILE_BYTES // 1024} KiB limit."
            extracted[valid_name] = normalized
        else:
            untagged_bodies.append(body)

    # Single-file convenience fallback when exactly 1 editable file is expected and 1+ untagged python fence exists
    if not extracted and len(editable_files) == 1 and untagged_bodies:
        target = editable_files[0]
        # Prefer the last non-empty code block that defines a function/class
        chosen = next((b for b in reversed(untagged_bodies) if "def " in b or "class " in b), untagged_bodies[-1])
        normalized = chosen.strip() + "\n"
        if len(normalized.encode("utf-8")) > MAX_EDIT_FILE_BYTES:
            return {}, f"Rejected {target}: file exceeds {MAX_EDIT_FILE_BYTES // 1024} KiB limit."
        extracted[target] = normalized

    if not extracted:
        if len(editable_files) == 1:
            return {}, f"No valid ```python code block for `{editable_files[0]}` was returned."
        return {}, (
            f"Expected tagged ```python title=\"<filename>\" code blocks for: {', '.join(editable_files)}."
        )

    if len(extracted) > len(editable_files):
        return {}, "Too many files submitted."

    return extracted, None


# ---------------------------------------------------------------------------
# Prompt construction & sandbox grading helpers
# ---------------------------------------------------------------------------

def _build_task_initial_messages(task: CodingTaskSpec, smoke_failure_out: str) -> list[dict[str, str]]:
    editable_list = ", ".join(f"`{f}`" for f in task.editable_files)
    readonly_files = [f for f in task.starter_files if f not in task.editable_files]

    if len(task.editable_files) == 1:
        fname = task.editable_files[0]
        format_instr = (
            f"Return the COMPLETE updated contents of `{fname}` inside a fenced block tagged:\n"
            f'```python title="{fname}"\n...\n```\n'
            "Do not omit unchanged helpers or imports. Do not edit any other files."
        )
    else:
        examples = "\n\n".join(
            f'```python title="{fn}"\n# complete updated {fn}\n```' for fn in task.editable_files
        )
        format_instr = (
            f"Return the COMPLETE updated contents for each modified file among {editable_list} using "
            f"separate tagged code blocks:\n\n{examples}\n\n"
            + (
                f"Do NOT modify read-only caller file(s): {', '.join(f'`{r}`' for r in readonly_files)}."
                if readonly_files
                else ""
            )
        )

    file_sections: list[str] = []
    for fname, content in task.starter_files.items():
        role_tag = "EDITABLE" if fname in task.editable_files else "READ-ONLY CALLER — DO NOT EDIT"
        file_sections.append(f"--- {fname} ({role_tag}) ---\n```python\n{content.rstrip()}\n```")

    if task.task_id == "multifile_refactor":
        contract_block = (
            "Task Contract:\n"
            "1. In `venue_rules.py`, keep `VENUES`, `LATE_SHOW_FEE`, and `venue_surcharge(venue_id)` intact, and add:\n"
            "   - `VenuePolicy` (with attributes `venue_id: str`, `capacity: int`, `per_seat_fee: float`)\n"
            "   - `resolve_venue_policy(venue_id: str, is_late_show: bool = False) -> VenuePolicy` which looks up "
            "`VENUES[venue_id]` (raising `KeyError` if unknown) and adds `LATE_SHOW_FEE` (2.00) when `is_late_show=True`.\n"
            "2. In `booking.py`, refactor `quote_screening_pass(venue_id, seats, base_price, is_late_show=False, member=False)` to:\n"
            "   - Delegate dynamically to `venue_rules.resolve_venue_policy(venue_id, is_late_show=is_late_show)`.\n"
            "   - Raise `ValueError` if `seats < 1`, `seats > policy.capacity`, or `base_price < 0`.\n"
            "   - Apply the 15% `member` discount (`base_price * 0.85`) ONLY to `base_price` before adding `policy.per_seat_fee`.\n"
            "   - Return a dict preserving `'venue'`, `'seats'`, and `'total'` (rounded to 2 decimals) while also "
            "including `'per_seat_fee'` and `'capacity_remaining'` (`policy.capacity - seats`) so `festival_desk.py` passes.\n"
        )
    else:
        contract_block = (
            "Task Contract:\n"
            "Implement every requirement documented in the module docstring so all boundary cases and caller expectations pass.\n"
        )

    return [
        {
            "role": "system",
            "content": (
                "You are an expert Python engineer maintaining the Night Signals film-festival operations codebase. "
                "Follow the contract strictly and output complete, self-contained Python source files."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Task: {task.title} (`{task.task_id}` v{task.version})\n"
                f"{task.summary}\n\n"
                f"{contract_block}\n"
                + "\n\n".join(file_sections)
                + f"\n\n--- Initial failing smoke-test output ---\n{smoke_failure_out.strip()}\n\n"
                + format_instr
            ),
        },
    ]


def _summarize_task_diagnostic(
    task: CodingTaskSpec,
    status: str,
    checks: dict[str, bool],
    rejected_reason: str | None,
    raw_output: str,
) -> str:
    if status == "passed":
        return f"Passed all {len(task.check_labels)}/{len(task.check_labels)} verification checks."
    if status == "execution_unavailable":
        return "Isolated sandbox execution was unavailable on this machine; generated patch saved for inspection."
    if status == "timeout":
        return f"Timed out after {TASK_SANDBOX_TIMEOUT_S:.0f}s inside isolated sandbox (possible infinite loop)."
    if status == "invalid_edit" and rejected_reason:
        return rejected_reason
    failed_names = [label for key, label in task.check_labels.items() if not checks.get(key, False)]
    if failed_names:
        return "Failed checks: " + ", ".join(failed_names) + "."
    first_err = next(
        (ln.strip() for ln in reversed(raw_output.splitlines()) if "Error:" in ln or "FAILED" in ln),
        "Assertions failed during isolated test execution.",
    )
    return first_err[:220]


def grade_task_submission(
    task: CodingTaskSpec,
    submitted_files: dict[str, str],
    use_smoke_tests: bool = False,
) -> dict[str, Any]:
    """Run `task` inside the isolated sandbox with `submitted_files` overlaid onto `starter_files`."""
    for fname in submitted_files:
        _, err = _validate_candidate_filename(fname, task.editable_files)
        if err:
            return {
                "passed": False,
                "status": "invalid_edit",
                "timed_out": False,
                "checks": {k: False for k in task.check_labels},
                "output": err,
                "elapsed_ms": 0.0,
            }

    workspace = dict(task.starter_files)
    workspace.update(submitted_files)
    test_code = task.starter_smoke_tests if use_smoke_tests else task.grading_tests
    res = run_isolated_grading(
        workspace_files=workspace,
        grading_test_code=test_code,
        timeout_s=TASK_SANDBOX_TIMEOUT_S,
    )

    if res.timed_out:
        return {
            "passed": False,
            "status": "timeout",
            "timed_out": True,
            "checks": {k: False for k in task.check_labels},
            "output": f"Execution exceeded {TASK_SANDBOX_TIMEOUT_S:.1f}s timeout.\n{res.stderr}".strip(),
            "elapsed_ms": res.elapsed_ms,
        }

    verdict = res.verdict
    if not verdict:
        combined = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
        return {
            "passed": False,
            "status": "failed",
            "timed_out": False,
            "checks": {k: False for k in task.check_labels},
            "output": combined[-1200:] or f"Sandbox worker exited with code {res.returncode}.",
            "elapsed_ms": res.elapsed_ms,
        }

    raw_checks = verdict.get("checks") or {}
    if use_smoke_tests:
        checks = {k: bool(v) for k, v in raw_checks.items()}
        passed = bool(verdict.get("passed"))
    else:
        checks = {k: bool(raw_checks.get(k, False)) for k in task.check_labels}
        passed = bool(verdict.get("passed")) and all(checks.values()) and len(checks) == len(task.check_labels)

    return {
        "passed": passed,
        "status": "passed" if passed else "failed",
        "timed_out": False,
        "checks": checks,
        "output": str(verdict.get("output") or "").strip(),
        "elapsed_ms": res.elapsed_ms,
    }


def _stream_model_reply(
    engine: BenchEngine,
    model_id: str,
    messages: list[dict[str, str]],
    max_tokens: int = 2048,
) -> tuple[str, float, float, float | None, bool]:
    """Measure a turn and capture decode speed when the runtime reports it."""
    t_turn = time.perf_counter()
    ttft_ms: float | None = None
    chunks: list[str] = []
    decode_tps = None
    timed_out = False

    for raw in engine.stream_chat_completions(
        {
            "model": model_id,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": 0,
            "seed": 42,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
    ):
        if (time.perf_counter() - t_turn) > TURN_STREAM_TIMEOUT_S:
            timed_out = True
            break
        line = raw.decode("utf-8", errors="ignore").strip()
        if not line.startswith("data:") or line == "data: [DONE]":
            continue
        try:
            obj = json.loads(line[5:].strip())
            rate = (obj.get("timings") or {}).get("predicted_per_second")
            if isinstance(rate, (int, float)) and rate > 0:
                decode_tps = round(rate, 1)
            delta = obj["choices"][0]["delta"]
            piece = delta.get("content") or delta.get("reasoning_content") or ""
            if piece:
                if ttft_ms is None:
                    ttft_ms = round((time.perf_counter() - t_turn) * 1000.0, 1)
                if delta.get("content"):
                    chunks.append(delta["content"])
        except (ValueError, KeyError, IndexError):
            pass

    reply = "".join(chunks)[:MAX_REPLY_CHARS]
    turn_ms = round((time.perf_counter() - t_turn) * 1000.0, 1)
    return reply, (ttft_ms if ttft_ms is not None else turn_ms), turn_ms, decode_tps, timed_out


def _run_single_task(
    engine: BenchEngine,
    model_id: str,
    task: CodingTaskSpec,
    max_turns: int,
    iso: IsolationStatus,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    task_index: int = 1,
    task_total: int = 1,
) -> dict[str, Any]:
    """Execute one coding task independently in a fresh workspace."""
    t_task = time.perf_counter()
    current_editable: dict[str, str] = {}
    baseline_passed = False
    smoke_out = "Baseline checks failed (expected before fix)."

    if iso.available:
        base_grade = grade_task_submission(task, {}, use_smoke_tests=False)
        baseline_passed = bool(base_grade["passed"])
        smoke_grade = grade_task_submission(task, {}, use_smoke_tests=True)
        smoke_out = smoke_grade["output"] or base_grade["output"]

    history = _build_task_initial_messages(task, smoke_out)
    turn_logs: list[dict[str, Any]] = []
    passed = False
    final_status = "failed" if iso.available else "execution_unavailable"
    final_checks = {k: False for k in task.check_labels}
    last_output = smoke_out
    last_reject_reason: str | None = None
    attempts_used = 0

    for turn in range(1, max_turns + 1):
        attempts_used = turn
        if on_progress:
            on_progress(
                {
                    "phase": "running_task",
                    "task_id": task.task_id,
                    "task_title": task.title,
                    "task_index": task_index,
                    "task_total": task_total,
                    "attempt": turn,
                    "max_attempts": max_turns,
                }
            )

        reply, ttft_ms, turn_ms, tps, stream_timed_out = _stream_model_reply(engine, model_id, history)
        if stream_timed_out:
            final_status = "timeout"
            last_output = f"Model generation exceeded {TURN_STREAM_TIMEOUT_S:.0f}s turn limit."
            turn_logs.append(
                {
                    "turn": turn,
                    "ttft_ms": ttft_ms,
                    "turn_ms": turn_ms,
                    "tok_per_sec": tps,
                    "patch_extracted": False,
                    "files_extracted": [],
                    "rejected_reason": last_output,
                    "tests_passed": False,
                }
            )
            break

        extracted, err_reason = extract_task_files(reply, task.editable_files)
        if err_reason:
            last_reject_reason = err_reason
            final_status = "invalid_edit"
            last_output = err_reason
            turn_logs.append(
                {
                    "turn": turn,
                    "ttft_ms": ttft_ms,
                    "turn_ms": turn_ms,
                    "tok_per_sec": tps,
                    "patch_extracted": False,
                    "files_extracted": [],
                    "rejected_reason": err_reason,
                    "tests_passed": False,
                }
            )
        else:
            last_reject_reason = None
            # Merge extracted file(s) onto any prior turn's valid editable files within THIS task only
            candidate_files = {**current_editable, **extracted}
            current_editable = candidate_files

            if not iso.available:
                final_status = "execution_unavailable"
                last_output = iso.detail
                turn_logs.append(
                    {
                        "turn": turn,
                        "ttft_ms": ttft_ms,
                        "turn_ms": turn_ms,
                        "tok_per_sec": tps,
                        "patch_extracted": True,
                        "files_extracted": sorted(extracted.keys()),
                        "rejected_reason": None,
                        "tests_passed": False,
                    }
                )
                history.append({"role": "assistant", "content": reply})
                break

            grade = grade_task_submission(task, current_editable, use_smoke_tests=False)
            passed = bool(grade["passed"])
            final_status = str(grade["status"])
            final_checks = grade["checks"]
            last_output = grade["output"]

            turn_logs.append(
                {
                    "turn": turn,
                    "ttft_ms": ttft_ms,
                    "turn_ms": turn_ms,
                    "tok_per_sec": tps,
                    "patch_extracted": True,
                    "files_extracted": sorted(extracted.keys()),
                    "rejected_reason": None,
                    "tests_passed": passed,
                    "sandbox_ms": grade["elapsed_ms"],
                }
            )

        history.append({"role": "assistant", "content": reply})
        if passed:
            break

        if turn < max_turns:
            editable_remind = ", ".join(f"`{f}`" for f in task.editable_files)
            history.append(
                {
                    "role": "user",
                    "content": (
                        f"Verification did not pass:\n{last_output[-1200:]}\n\n"
                        f"Return complete corrected file(s) ({editable_remind}) using "
                        '` ```python title="<filename>" ` code blocks.'
                    ),
                }
            )

    elapsed_ms = round((time.perf_counter() - t_task) * 1000.0, 1)
    diagnostic = _summarize_task_diagnostic(task, final_status, final_checks, last_reject_reason, last_output)
    named_checks = {
        k: {
            "passed": bool(final_checks.get(k, False)),
            "label": label,
        }
        for k, label in task.check_labels.items()
    }

    return {
        "task_id": task.task_id,
        "task_version": task.version,
        "title": task.title,
        "short_label": task.short_label,
        "editable_files": list(task.editable_files),
        "baseline_passed": baseline_passed,
        "passed": passed,
        "status": final_status,
        "attempts": attempts_used,
        "max_attempts": max_turns,
        "elapsed_ms": elapsed_ms,
        "time_to_green_ms": elapsed_ms if passed else None,
        "checks": {k: bool(final_checks.get(k, False)) for k in task.check_labels},
        "check_details": named_checks,
        "checks_passed": sum(1 for v in final_checks.values() if v),
        "checks_total": len(task.check_labels),
        "diagnostic": diagnostic,
        "test_output": (last_output or "")[-1200:],
        "submitted_files": current_editable,
        "turns": turn_logs,
    }


def _file_stamp(value: str | None) -> list[Any] | None:
    if not value:
        return None
    p = Path(value)
    if not p.is_file():
        return None
    st = p.stat()
    return [p.name, st.st_size, st.st_mtime_ns]


def run_coding_eval(
    engine: BenchEngine,
    model_id: str,
    context_length: int | None = None,
    kv_quant: str | None = None,
    reserve_gb: float = 0.0,
    max_turns: int = 2,
    task_id: str | None = None,
    evals_root: Path | None = None,
    wait_timeout_s: float = 150.0,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    runtime_profile: str | None = None,
) -> tuple[dict[str, Any], Path]:
    """Run the reproducible v2 3-task coding suite (or a selected single task) and save a versioned JSON report."""
    ctx = int(context_length or engine.config.default_context)
    kv_q = str(kv_quant or RUNTIME_PROFILES[runtime_profile or engine.config.runtime_profile])
    res_gb = float(reserve_gb or 0.0)
    bounded_turns = max(1, min(4, int(max_turns)))

    if kv_q not in ("q8_0", "q4_0", "f16") or not (256 <= ctx <= 262144) or not (0.0 <= res_gb <= 1024.0):
        raise ValueError("Invalid runtime settings for coding benchmark.")

    if task_id in (None, "", "all", "suite"):
        selected_tasks: tuple[CodingTaskSpec, ...] = SUITE_TASKS
        mode = "suite"
        suite_id = SUITE_ID
        suite_version = SUITE_VERSION
        report_task_tag = SUITE_TASK_TAG
    else:
        if task_id not in TASKS_BY_ID:
            valid = ", ".join(["all", *TASKS_BY_ID.keys()])
            raise ValueError(f"Unknown coding task '{task_id}'. Choose from: {valid}")
        spec = TASKS_BY_ID[task_id]
        selected_tasks = (spec,)
        mode = "single_task"
        suite_id = "legacy-ledger" if spec.task_id == LEGACY_TASK_ID else SUITE_ID
        suite_version = spec.version
        report_task_tag = (
            LEGACY_TASK_ID if spec.task_id == LEGACY_TASK_ID else f"{SUITE_TASK_TAG}/{spec.task_id}"
        )

    model = engine.resolve_model(model_id)
    iso = verify_isolation_boundary()
    settings = {
        "runtime_profile": runtime_profile,
        "context_length": ctx,
        "kv_quant": kv_q,
        "reserve_gb": res_gb,
        "max_turns": bounded_turns,
    }
    hw_summary = {
        "gpu_name": engine.hardware.gpu_name,
        "gpu_vram_gb": engine.hardware.gpu_vram_gb,
        "ram_total_gb": engine.hardware.ram_total_gb,
        "os_name": engine.hardware.os_name,
    }

    if on_progress:
        on_progress(
            {
                "phase": "loading_model",
                "model_id": model.id,
                "model_name": model.name,
                "task_total": len(selected_tasks),
            }
        )

    # Stop any previously loaded model BEFORE starting ResourceSampler so outgoing VRAM doesn't pollute peak_vram_gb
    engine.stop()
    sampler = ResourceSampler(interval_s=0.4)
    sampler.start()
    t_setup = time.perf_counter()

    try:
        st = engine.launch(
            model_id, context_length=ctx, kv_quant=kv_quant, reserve_gb=res_gb, runtime_profile=runtime_profile,
        )
        deadline = time.monotonic() + wait_timeout_s
        while st["lifecycle"] == "loading" and time.monotonic() < deadline:
            time.sleep(0.3)
            st = engine.status()

        setup_ms = round((time.perf_counter() - t_setup) * 1000.0, 1)
        plan = engine.state.active_plan
        plan_dict = plan.to_dict() if plan else None
        if plan:
            settings.update(
                context_length=plan.recommended_context,
                kv_quant=plan.kv_quant,
                runtime_profile=st.get("runtime_profile"),
            )

        if st["lifecycle"] != "ready":
            err_msg = st.get("last_error") or "Model failed to reach ready state before timeout."
            failed_tasks = [
                {
                    "task_id": t.task_id,
                    "task_version": t.version,
                    "title": t.title,
                    "short_label": t.short_label,
                    "editable_files": list(t.editable_files),
                    "baseline_passed": False,
                    "passed": False,
                    "status": "startup_failed",
                    "attempts": 0,
                    "max_attempts": bounded_turns,
                    "elapsed_ms": 0.0,
                    "time_to_green_ms": None,
                    "checks": {k: False for k in t.check_labels},
                    "checks_passed": 0,
                    "checks_total": len(t.check_labels),
                    "diagnostic": f"Engine startup failed: {err_msg}",
                    "test_output": err_msg,
                    "submitted_files": {},
                    "turns": [],
                }
                for t in selected_tasks
            ]
            sampler.stop()
            peak_vram = sampler.peak_vram_gb
            peak_ram = sampler.peak_ram_used_gb if sampler.peak_ram_used_gb > 0 else None
            report = {
                "kind": "coding_eval",
                "schema_version": "2.0.0",
                "suite_id": suite_id,
                "suite_version": suite_version,
                "mode": mode,
                "task": report_task_tag,
                "installation": installation_id(),
                "vulcaris_version": __version__,
                "recorded_at_utc": now_utc_iso(),
                "backend_mode": st["backend_mode"],
                "execution_available": iso.available,
                "isolation": iso.to_dict(),
                "model_id": model.id,
                "model_name": model.name,
                "quantization": model.quantization,
                "settings": settings,
                "hardware": hw_summary,
                "plan": plan_dict,
                "setup_key": None,
                "baseline_passed": False,
                "passed": False,
                "status": "startup_failed",
                "tasks_passed": 0,
                "tasks_total": len(selected_tasks),
                "turns_used": 0,
                "setup_ms": setup_ms,
                "work_ms": 0.0,
                "time_to_pass_ms": None,
                "total_time_to_green_ms": None,
                "total_elapsed_ms": setup_ms,
                "peak_vram_gb": peak_vram,
                "peak_ram_gb": peak_ram,
                "reserve_met": (
                    None
                    if peak_vram is None
                    else (engine.hardware.gpu_vram_gb - peak_vram >= res_gb)
                ),
                "tasks": failed_tasks,
                "error": err_msg,
            }
            out = _save_eval(report, evals_root)
            return report, out

        setup_key = None
        if st["backend_mode"] == "llama-server" and plan_dict:
            setup_key = digest(
                [
                    suite_id,
                    suite_version,
                    mode,
                    [t.task_id for t in selected_tasks],
                    model.id,
                    {k: settings[k] for k in ("context_length", "kv_quant", "reserve_gb")},
                    hw_summary,
                    plan_dict.get("gpu_layers"),
                    plan_dict.get("moe_offload_pattern"),
                    _file_stamp(st.get("gguf_path")),
                    _file_stamp(engine.hardware.llama_server_path),
                ]
            )

        t_work = time.perf_counter()
        task_results: list[dict[str, Any]] = []
        for idx, t_spec in enumerate(selected_tasks, start=1):
            t_res = _run_single_task(
                engine=engine,
                model_id=model.id,
                task=t_spec,
                max_turns=bounded_turns,
                iso=iso,
                on_progress=on_progress,
                task_index=idx,
                task_total=len(selected_tasks),
            )
            task_results.append(t_res)

        work_ms = round((time.perf_counter() - t_work) * 1000.0, 1)
        total_elapsed_ms = round(setup_ms + work_ms, 1)
        sampler.stop()
        peak_vram = sampler.peak_vram_gb
        peak_ram = sampler.peak_ram_used_gb if sampler.peak_ram_used_gb > 0 else None

        tasks_passed = sum(1 for r in task_results if r["passed"])
        all_passed = iso.available and tasks_passed == len(selected_tasks)
        baseline_any_passed = any(r["baseline_passed"] for r in task_results)
        total_turns = sum(int(r["attempts"]) for r in task_results)
        suite_status = (
            "execution_unavailable"
            if not iso.available
            else ("passed" if all_passed else "failed")
        )

        # Keep flat `turns` & `final_test_output` populated on single-task runs for backward compatibility
        first_turns = task_results[0]["turns"] if len(task_results) == 1 else [
            {"task_id": r["task_id"], **turn}
            for r in task_results
            for turn in r["turns"]
        ]
        summary_error = None
        if not iso.available:
            summary_error = iso.detail
        elif not all_passed:
            failed_titles = [f"{r['short_label']}: {r['diagnostic']}" for r in task_results if not r["passed"]]
            summary_error = " | ".join(failed_titles)

        report = {
            "kind": "coding_eval",
            "schema_version": "2.0.0",
            "suite_id": suite_id,
            "suite_version": suite_version,
            "mode": mode,
            "task": report_task_tag,
            "installation": installation_id(),
            "vulcaris_version": __version__,
            "recorded_at_utc": now_utc_iso(),
            "backend_mode": st["backend_mode"],
            "execution_available": iso.available,
            "isolation": iso.to_dict(),
            "model_id": model.id,
            "model_name": model.name,
            "quantization": model.quantization,
            "settings": settings,
            "hardware": hw_summary,
            "plan": plan_dict,
            "setup_key": setup_key,
            "baseline_passed": baseline_any_passed,
            "passed": all_passed,
            "status": suite_status,
            "tasks_passed": tasks_passed,
            "tasks_total": len(selected_tasks),
            "turns_used": total_turns,
            "setup_ms": setup_ms,
            "work_ms": work_ms,
            "time_to_pass_ms": work_ms if all_passed else None,
            "total_time_to_green_ms": total_elapsed_ms if all_passed else None,
            "total_elapsed_ms": total_elapsed_ms,
            "peak_vram_gb": peak_vram,
            "peak_ram_gb": peak_ram,
            "reserve_met": (
                None
                if peak_vram is None
                else (engine.hardware.gpu_vram_gb - peak_vram >= res_gb)
            ),
            "tasks": task_results,
            "turns": first_turns,
            "final_test_output": task_results[-1]["test_output"][-600:] if task_results else "",
            "error": summary_error,
        }
        out = _save_eval(report, evals_root)
        return report, out
    finally:
        sampler.stop()


# ---------------------------------------------------------------------------
# Report listing, historical classification, comparison & scoped recommendation
# ---------------------------------------------------------------------------

def is_coding_report(report: dict[str, Any]) -> bool:
    if not isinstance(report, dict):
        return False
    if report.get("kind") == "coding_eval":
        return True
    task = str(report.get("task") or "")
    if task in ("night-signals-v1", "personal-case"):
        return False
    return task == LEGACY_TASK_ID or task.startswith(SUITE_TASK_TAG)


def classify_coding_report(report: dict[str, Any]) -> dict[str, Any]:
    """Normalize a v2 suite, v2 single-task, or historical v1 single-task report without conflating them."""
    schema = str(report.get("schema_version") or "1.0.0")
    task_field = str(report.get("task") or "")
    mode = report.get("mode")

    if schema.startswith("2.") and mode == "suite":
        return {
            "is_legacy": False,
            "is_suite": True,
            "comparable_suite_key": f"{report.get('suite_id', SUITE_ID)}@{report.get('suite_version', SUITE_VERSION)}",
            "label": f"{report.get('suite_id', SUITE_ID)} v{report.get('suite_version', SUITE_VERSION)} · 3-task suite",
            "tasks_passed": int(report.get("tasks_passed", 0)),
            "tasks_total": int(report.get("tasks_total", 3)),
        }
    if schema.startswith("2.") and mode == "single_task":
        sub_id = (report.get("tasks") or [{}])[0].get("task_id") or task_field.split("/")[-1]
        ver = (report.get("tasks") or [{}])[0].get("task_version") or report.get("suite_version", "2.0.0")
        return {
            "is_legacy": sub_id == LEGACY_TASK_ID,
            "is_suite": False,
            "comparable_suite_key": None,
            "label": f"Single task · {sub_id} v{ver}",
            "tasks_passed": int(report.get("tasks_passed", 1 if report.get("passed") else 0)),
            "tasks_total": 1,
        }

    # Historical v1.0.0 report (e.g. private_repo_ledger_fix)
    orig_task = task_field or LEGACY_TASK_ID
    return {
        "is_legacy": True,
        "is_suite": False,
        "comparable_suite_key": None,
        "label": f"Legacy single-task · {orig_task} v{schema}",
        "tasks_passed": 1 if report.get("passed") else 0,
        "tasks_total": 1,
    }


def summarize_coding_comparison(run_a: dict[str, Any], run_b: dict[str, Any]) -> dict[str, Any]:
    """Generate a grounded, assertion-driven comparison between two runs of the same coding suite version."""
    meta_a = classify_coding_report(run_a)
    meta_b = classify_coding_report(run_b)
    if not (meta_a["is_suite"] and meta_b["is_suite"]) or meta_a["comparable_suite_key"] != meta_b["comparable_suite_key"]:
        raise ValueError("Only full runs of the same coding suite version can be compared side by side.")

    name_a = str(run_a.get("model_name") or run_a.get("model_id"))
    name_b = str(run_b.get("model_name") or run_b.get("model_id"))
    if run_a.get("model_id") == run_b.get("model_id"):
        name_a = f"{name_a} (Run 1)"
        name_b = f"{name_b} (Run 2)"

    tasks_a = {t["task_id"]: t for t in (run_a.get("tasks") or [])}
    tasks_b = {t["task_id"]: t for t in (run_b.get("tasks") or [])}

    phrases: list[str] = []
    per_task_rows: list[dict[str, Any]] = []

    def _specific_diff_clause(winner_name: str, loser_task: dict[str, Any], spec: CodingTaskSpec) -> str:
        checks = loser_task.get("checks") or {}
        if spec.task_id == "single_file_bugfix":
            if not checks.get("test_inclusive_threshold_boundary", True):
                return f"Only {winner_name} handled the inclusive discount threshold in the single-file bug fix."
            if not checks.get("test_negative_and_invalid_inputs_rejected", True):
                return f"Only {winner_name} enforced negative-input validation in the single-file bug fix."
            return f"Only {winner_name} fixed the single-file box-office bug."
        if spec.task_id == "multifile_refactor":
            if not checks.get("test_legacy_caller_preserved", True):
                return f"Only {winner_name} preserved the caller during the multi-file refactor."
            if not checks.get("test_policy_module_contract", True):
                return f"Only {winner_name} preserved the venue_rules policy & surcharge contract during the refactor."
            if not checks.get("test_cross_file_delegation", True):
                return f"Only {winner_name} wired live cross-file delegation during the refactor."
            return f"Only {winner_name} completed the multi-file refactor."
        if spec.task_id == "edge_case_algorithm":
            if not checks.get("test_exact_walk_and_same_venue_handoff", True):
                return f"Only {winner_name} got the exact walking handoff boundaries right in the schedule algorithm."
            if not checks.get("test_weighted_optimum_and_tiebreakers", True):
                return f"Only {winner_name} found the weighted-priority optimum in the schedule algorithm."
            return f"Only {winner_name} solved the edge-case scheduling algorithm."
        return f"Only {winner_name} passed {spec.short_label}."

    both_phrases_map = {
        "single_file_bugfix": ("Both fixed the single-file bug.", "Neither fixed the single-file bug."),
        "multifile_refactor": (
            "Both preserved the caller across the multi-file refactor.",
            "Neither completed the multi-file refactor.",
        ),
        "edge_case_algorithm": (
            "Both solved the edge-case scheduling algorithm.",
            "Neither solved the edge-case scheduling algorithm.",
        ),
    }

    for spec in SUITE_TASKS:
        ta = tasks_a.get(spec.task_id, {})
        tb = tasks_b.get(spec.task_id, {})
        pa = bool(ta.get("passed"))
        pb = bool(tb.get("passed"))
        if pa and pb:
            phrases.append(both_phrases_map[spec.task_id][0])
        elif not pa and not pb:
            ca = int(ta.get("checks_passed") or sum(1 for v in (ta.get("checks") or {}).values() if v))
            cb = int(tb.get("checks_passed") or sum(1 for v in (tb.get("checks") or {}).values() if v))
            ct = len(spec.check_labels)
            if ca != cb and max(ca, cb) > 0:
                lead_name, lead_c, trail_c = (name_a, ca, cb) if ca > cb else (name_b, cb, ca)
                phrases.append(
                    f"{both_phrases_map[spec.task_id][1][:-1]} ({lead_name} passed {lead_c}/{ct} checks vs {trail_c}/{ct})."
                )
            else:
                phrases.append(both_phrases_map[spec.task_id][1])
        elif pa and not pb:
            phrases.append(_specific_diff_clause(name_a, tb, spec))
        else:
            phrases.append(_specific_diff_clause(name_b, ta, spec))

        per_task_rows.append(
            {
                "task_id": spec.task_id,
                "title": spec.short_label,
                "a_passed": pa,
                "b_passed": pb,
                "a_attempts": ta.get("attempts"),
                "b_attempts": tb.get("attempts"),
                "a_elapsed_ms": ta.get("elapsed_ms"),
                "b_elapsed_ms": tb.get("elapsed_ms"),
                "a_diagnostic": ta.get("diagnostic"),
                "b_diagnostic": tb.get("diagnostic"),
            }
        )

    score_a = int(run_a.get("tasks_passed", 0))
    score_b = int(run_b.get("tasks_passed", 0))
    total = int(run_a.get("tasks_total", 3))

    def _fmt_cost(run: dict[str, Any]) -> str:
        sec = f"{(run.get('total_elapsed_ms') or 0) / 1000.0:.1f} s"
        vram = run.get("peak_vram_gb")
        vram_s = f"{vram:.2f} GiB peak VRAM" if isinstance(vram, (int, float)) else "VRAM unmeasured"
        return f"{sec}, {vram_s}"

    if score_a == total and score_b == total:
        headline = (
            f"Both passed all {total}/{total} tasks on {SUITE_ID} v{SUITE_VERSION}. "
            f"{name_a} took {_fmt_cost(run_a)} vs {_fmt_cost(run_b)} for {name_b}."
        )
    else:
        headline = " ".join(phrases)

    return {
        "suite_id": run_a.get("suite_id", SUITE_ID),
        "suite_version": run_a.get("suite_version", SUITE_VERSION),
        "headline": headline,
        "task_notes": phrases,
        "model_a": {
            "model_id": run_a.get("model_id"),
            "model_name": name_a,
            "tasks_passed": score_a,
            "tasks_total": total,
            "passed": bool(run_a.get("passed")),
            "total_elapsed_ms": run_a.get("total_elapsed_ms"),
            "setup_ms": run_a.get("setup_ms"),
            "peak_vram_gb": run_a.get("peak_vram_gb"),
            "reserve_met": run_a.get("reserve_met"),
            "settings": run_a.get("settings"),
        },
        "model_b": {
            "model_id": run_b.get("model_id"),
            "model_name": name_b,
            "tasks_passed": score_b,
            "tasks_total": total,
            "passed": bool(run_b.get("passed")),
            "total_elapsed_ms": run_b.get("total_elapsed_ms"),
            "setup_ms": run_b.get("setup_ms"),
            "peak_vram_gb": run_b.get("peak_vram_gb"),
            "reserve_met": run_b.get("reserve_met"),
            "settings": run_b.get("settings"),
        },
        "tasks": per_task_rows,
    }


def recommend_coding_setup(
    reports: list[dict[str, Any]],
    suite_id: str = SUITE_ID,
    suite_version: str = SUITE_VERSION,
) -> dict[str, Any] | None:
    """Rank qualifying local setups on this exact coding suite version (median peak VRAM, then elapsed time)."""
    inst = installation_id()
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in reports:
        if (
            is_coding_report(r)
            and r.get("mode") == "suite"
            and r.get("suite_id") == suite_id
            and r.get("suite_version") == suite_version
            and r.get("installation") == inst
            and r.get("backend_mode") == "llama-server"
            and r.get("setup_key")
        ):
            groups[str(r["setup_key"])].append(r)

    ranked: list[dict[str, Any]] = []
    for records in groups.values():
        if not all(
            r.get("passed")
            and r.get("reserve_met") is not False
            and isinstance(r.get("peak_vram_gb"), (int, float))
            and isinstance(r.get("total_elapsed_ms"), (int, float))
            for r in records
        ):
            continue
        latest = records[0]
        ranked.append(
            {
                "suite_id": suite_id,
                "suite_version": suite_version,
                "model_id": latest["model_id"],
                "model_name": latest.get("model_name", latest["model_id"]),
                "settings": latest.get("settings", {}),
                "count": len(records),
                "peak_vram_gb": round(float(median(r["peak_vram_gb"] for r in records)), 2),
                "total_elapsed_ms": round(float(median(r["total_elapsed_ms"] for r in records)), 1),
                "setup_key": latest["setup_key"],
            }
        )

    return min(ranked, key=lambda x: (x["peak_vram_gb"], x["total_elapsed_ms"])) if ranked else None


def _personal_coding_workspace(case):
    starter = {file["name"]: file["content"] for file in case["starter_files"]}
    modules = list(dict.fromkeys([*case["editable_files"], *starter]))
    grading_code, labels = compile_coding_assertions(case["assertions"], modules)
    return starter, grading_code, labels


def dry_run_personal_coding_case(raw: dict[str, Any]) -> dict[str, Any]:
    """Grade the draft locally using the same sandbox and assertions as a model run."""
    case = validate_case(raw)
    if case.get("kind") != "coding":
        raise ValueError("Starter checks require a Python coding case.")
    workspace, grading_code, labels = _personal_coding_workspace(case)
    if not workspace:
        raise ValueError("Add Python starter code before testing the checks.")
    try:
        result = run_isolated_grading(
            workspace_files=workspace, grading_test_code=grading_code, timeout_s=TASK_SANDBOX_TIMEOUT_S
        )
    except (OSError, RuntimeError) as exc:
        return {"status": "unavailable", "passed": False, "checks": {}, "detail": str(exc)}
    if result.timed_out:
        return {"status": "timeout", "passed": False, "checks": {}, "detail": "Starter checks timed out."}
    verdict = result.verdict
    if not verdict:
        return {"status": "unavailable", "passed": False, "checks": {},
                "detail": "The isolated runner did not return a verified result."}
    raw_checks = verdict.get("checks") or {}
    checks = {label: bool(raw_checks.get(method)) for method, label in labels.items()}
    return {"status": "completed", "passed": bool(verdict.get("passed")) and all(checks.values()),
            "checks": checks, "detail": str(verdict.get("output") or "")[-1200:]}


def run_personal_coding_case(
    engine: BenchEngine,
    model_id: str,
    personal_case: dict[str, Any],
    evals_root: Path | None = None,
    reserve_gb: float = 0.0,
    context_length: int | None = None,
    kv_quant: str | None = None,
) -> tuple[dict[str, Any], Path]:
    """Replay a versioned personal coding case inside the isolated sandbox with hidden assertions."""
    start = time.perf_counter()
    case = validate_case(personal_case)
    if case.get("kind") != "coding":
        raise ValueError("Expected a personal coding case (kind='coding').")

    settings = {
        "context_length": int(context_length or engine.config.default_context),
        "kv_quant": str(kv_quant or RUNTIME_PROFILES[engine.config.runtime_profile]),
        "reserve_gb": float(reserve_gb or 0.0),
    }
    if (
        settings["kv_quant"] not in ("q8_0", "f16", "q4_0")
        or not (256 <= settings["context_length"] <= 262144)
        or not (0.0 <= settings["reserve_gb"] <= 1024.0)
    ):
        raise ValueError("Invalid runtime settings.")

    case_id = digest(case)
    model = engine.resolve_model(model_id)
    iso = verify_isolation_boundary()

    editable_files = tuple(case["editable_files"])
    starter_map, grading_code, method_to_label = _personal_coding_workspace(case)

    def _elapsed() -> float:
        return round((time.perf_counter() - start) * 1000.0, 1)

    report: dict[str, Any] = {
        "task": "personal-case",
        "case_kind": "coding",
        "case_id": case_id,
        "installation": installation_id(),
        "settings": settings,
        "schema_version": "2.0",
        "model_id": model.id,
        "model_name": model.name,
        "recorded_at_utc": now_utc_iso(),
        "passed": False,
        "backend_mode": "unavailable",
        "execution_available": iso.available,
        "isolation": iso.to_dict(),
        "ttft_ms": None,
        "setup_ms": None,
        "checks": {lbl: False for lbl in method_to_label.values()},
        "submitted_files": {},
        "test_output": "",
        "answer": "",
        "hardware": {
            "gpu": engine.hardware.gpu_name,
            "vram_gb": engine.hardware.gpu_vram_gb,
        },
    }

    sampler = ResourceSampler()
    try:
        engine.stop()
        sampler.start()
        st = engine.launch(
            model.id, context_length=settings["context_length"],
            kv_quant=kv_quant, reserve_gb=settings["reserve_gb"],
        )
        if st["active_plan"]:
            settings["kv_quant"] = st["active_plan"]["kv_quant"]
        while st["lifecycle"] == "loading" and _elapsed() < 150000:
            time.sleep(0.25)
            st = engine.status()

        report.update(
            setup_ms=_elapsed(),
            backend_mode=st["backend_mode"],
            plan=st.get("active_plan"),
        )
        if st["lifecycle"] != "ready":
            raise ValueError(st.get("last_error") or "Model failed to reach ready state.")

        plan = report["plan"]
        if st["backend_mode"] == "llama-server" and plan:
            report["setup_key"] = digest(
                [
                    case_id,
                    model.id,
                    settings,
                    report["hardware"],
                    plan.get("gpu_layers"),
                    plan.get("moe_offload_pattern"),
                    _file_stamp(st.get("gguf_path")),
                    _file_stamp(engine.hardware.llama_server_path),
                ]
            )

        file_sections: list[str] = []
        for fname, content in starter_map.items():
            tag = "EDITABLE" if fname in editable_files else "READ-ONLY CALLER — DO NOT EDIT"
            file_sections.append(f"--- {fname} ({tag}) ---\n```python\n{content.rstrip()}\n```")

        if len(editable_files) == 1:
            fn0 = editable_files[0]
            fmt_instr = (
                f"Write complete, self-contained Python code for `{fn0}` inside a fenced block:\n"
                f'```python title="{fn0}"\n...\n```'
            )
        else:
            blocks = "\n\n".join(f'```python title="{fn}"\n...\n```' for fn in editable_files)
            fmt_instr = (
                f"Return complete Python code for {', '.join(f'`{f}`' for f in editable_files)} "
                f"using separate tagged blocks:\n{blocks}"
            )

        user_prompt = case["prompt"]
        if file_sections:
            user_prompt += "\n\nStarter workspace:\n\n" + "\n\n".join(file_sections)
        user_prompt += "\n\n" + fmt_instr

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an expert Python programmer. Solve the task cleanly and return complete Python module(s) "
                    "matching the requested filenames and function/class signatures."
                ),
            },
            {"role": "user", "content": user_prompt},
        ]

        reply, ttft_ms, _turn_ms, _tps, stream_timed_out = _stream_model_reply(engine, model.id, messages)
        report["ttft_ms"] = ttft_ms
        if stream_timed_out:
            raise ValueError(f"Model generation timed out after {TURN_STREAM_TIMEOUT_S:.0f}s.")

        extracted, err_reason = extract_task_files(reply, editable_files)
        if err_reason:
            report["answer"] = reply[:4000]
            raise ValueError(err_reason)

        report["submitted_files"] = extracted
        formatted_code = "\n\n".join(f"# --- {fn} ---\n{code.rstrip()}" for fn, code in extracted.items())
        report["answer"] = formatted_code

        if not iso.available:
            report["error"] = (
                f"Sandbox unavailable ({iso.detail}). Generated code was saved for inspection without executing."
            )
        else:
            workspace = {**starter_map, **extracted}
            sbx_res = run_isolated_grading(
                workspace_files=workspace,
                grading_test_code=grading_code,
                timeout_s=TASK_SANDBOX_TIMEOUT_S,
            )
            if sbx_res.timed_out:
                report["test_output"] = f"Timed out after {TASK_SANDBOX_TIMEOUT_S:.0f}s inside isolated sandbox."
                raise ValueError(report["test_output"])

            verdict = sbx_res.verdict
            if not verdict:
                combined = ((sbx_res.stdout or "") + "\n" + (sbx_res.stderr or "")).strip()
                report["test_output"] = combined[-1200:]
                raise ValueError(report["test_output"] or "Isolated test runner failed before producing a verdict.")

            raw_checks = verdict.get("checks") or {}
            mapped_checks = {
                lbl: bool(raw_checks.get(m_name, False))
                for m_name, lbl in method_to_label.items()
            }
            report["checks"] = mapped_checks
            report["test_output"] = str(verdict.get("output") or "")[-1200:]
            report["passed"] = bool(verdict.get("passed")) and all(mapped_checks.values())
            if not report["passed"]:
                failed_lbls = [lbl for lbl, ok in mapped_checks.items() if not ok]
                report["error"] = "Failed checks: " + "; ".join(failed_lbls[:4])
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        report["total_elapsed_ms"] = _elapsed()
        sampler.stop()
        report["peak_vram_gb"] = sampler.peak_vram_gb
        report["reserve_met"] = (
            None
            if sampler.peak_vram_gb is None
            else (engine.hardware.gpu_vram_gb - sampler.peak_vram_gb >= settings["reserve_gb"])
        )

    root = Path(evals_root or evals_dir())
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"case_coding_{uuid4().hex}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    tmp.replace(path)
    return report, path


def list_eval_reports(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = base_dir or evals_dir()
    if not root.exists():
        return []
    reports: list[dict[str, Any]] = []
    for fp in sorted(root.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            reports.append(json.loads(fp.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return reports


def _save_eval(report: dict[str, Any], evals_root: Path | None) -> Path:
    root = evals_root or evals_dir()
    root.mkdir(parents=True, exist_ok=True)
    ts_ms = int(time.time() * 1000)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(report.get("model_id", "model")))
    out = root / f"eval_{safe_id}_{ts_ms}.json"
    tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    tmp.replace(out)
    return out
