"""Deterministic synthetic documents and task fixtures for long-context validation.

The corpus is entirely fictional. It is generated at import time from fixed strings and
seeded filler entries, so two runs produce identical document IDs, facts and ordering.
Token counts are estimated here for planning; the study records the API's actual prompt
and completion token counts separately.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Any

SCHEMA = "vulcaris-long-context-cases-v4"
SYSTEM_PROMPT = (
    "You are a careful analysis assistant. Use only the supplied documents. "
    "If a fact is not present, say that it cannot be determined from the supplied documents. "
    "For factual answers, cite the document IDs and, where useful, the section name. "
    "Be concise and do not invent details."
)


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    body: str
    kind: str = "core"  # "core" or "filler"


@dataclass(frozen=True)
class CodingSpec:
    """A coding task whose submitted function is executed in the isolated sandbox."""

    function: str
    fixtures: tuple[str, ...]
    expected_hours: float
    reported_pattern: str
    prompt: str


@dataclass(frozen=True)
class Case:
    id: str
    pack: str
    kind: str
    prompt: str | tuple[str, ...]
    check: str
    expected: Any = None
    forbidden: tuple[str, ...] = ()
    max_tokens: int = 96
    rungs: tuple[int, ...] = (8192, 16384, 32768)
    position: str | None = None
    focus_doc: str | None = None
    coding: CodingSpec | None = None
    sequence: tuple[str, ...] | None = None
    note: str = ""

    def renders(self) -> list[str]:
        if self.sequence:
            return list(self.sequence)
        if isinstance(self.prompt, str):
            return [self.prompt]
        return list(self.prompt)


# ---------------------------------------------------------------------------
# Core documents: the facts the tasks grade. All values are fictional.
# ---------------------------------------------------------------------------

_CORE: dict[str, list[Document]] = {
    "eclipse": [
        Document("EC-04", "Juniper preliminary schedule, page 6",
                 "Plan 45 exposures at 12 seconds each. Predicted cloud cover is 18 percent."),
        Document("EC-09", "Juniper final observing record, page 38",
                 "The eclipse team retained 32 frames. Each exposure lasted 7 seconds. "
                 "Cloud telemetry failed and no actual cloud fraction was recorded."),
        Document("EC-10", "Cedar final observing record, page 41",
                 "The second site kept 29 frames at 8 seconds with 14 percent cloud cover."),
    ],
    "reef": [
        Document("CR-01", "Dive proposal, page 11",
                 "Provisional plan for Lantern Reef: deploy 74 tiles at 13 metres. "
                 "The dive leader must confirm counts after surfacing."),
        Document("CR-02", "Signed dive log, page 27",
                 "Lantern Reef final deployment supersedes the proposal. Divers installed "
                 "61 tiles at 18 metres. Visibility was not measured."),
        Document("CR-03", "Signed dive log, page 32",
                 "At Candle Reef divers installed 86 tiles at 21 metres. Visibility was 9 metres."),
    ],
    "mountain_rescue": [
        Document(
            "MR-01",
            "Incident Summary — 14 August 2026",
            """
MOUNTAIN RESCUE ARCHIVE — DOCUMENT MR-01
Incident Summary — 14 August 2026

At 08:10 a party of fourteen hikers left the Ridgehead trailhead for the upper
ridge. The group split at the col: nine continued to the observation point and
five took the lower gully. At 14:05 radio contact with the lead guide was lost.
A search team found the group at 17:20 near the 2,850 m ridge. Three hikers
were walked out to the trailhead at 18:40. Two hikers were treated for exposure
and evacuated by ground team. The incident was logged as MR-2026-0417.
No injuries were reported before 17:20.
""",
        ),
        Document(
            "MR-02",
            "Weather and Dispatch Log — 14 August 2026",
            """
MOUNTAIN RESCUE ARCHIVE — DOCUMENT MR-02
Weather and Dispatch Log — 14 August 2026

At 09:00 the ridge wind was recorded at 45 km/h from the west. Visibility was
eight kilometres and the cloud base was 1,900 m. At 14:20 the observation was
corrected: the ridge wind reached 60 km/h, and the cloud base lowered to 1,400 m.
The dispatch office logged the corrected observation at 14:35. A later note at
16:10 recorded wind easing to 52 km/h, but the 14:20 value remained the governing
figure for the rescue window.
""",
        ),
        Document(
            "MR-03",
            "Team Rosters and Communications — 14 August 2026",
            """
MOUNTAIN RESCUE ARCHIVE — DOCUMENT MR-03
Team Rosters and Communications — 14 August 2026

Team Alpha had four members and Team Bravo had five. The radio channel was
six. The last scheduled check-in before contact was lost was 13:45. The first
check-in after contact was 17:25. The medical station was at the trailhead and
had two stretchers available. The ground team used the lower track, not the
ridge route, because the ridge wind made the upper crossing unsafe.
""",
        ),
        Document(
            "MR-04",
            "Revised Incident Report — 15 August 2026",
            """
MOUNTAIN RESCUE ARCHIVE — DOCUMENT MR-04
Revised Incident Report — 15 August 2026

This revision supersedes the initial summary in MR-01. The incident number
remains MR-2026-0417. The revised wind observation is 60 km/h at 14:20; the
earlier 45 km/h reading was superseded. The revised evacuation completion time
is 19:05, not 18:40. The party remained fourteen hikers. Three were walked out
and two were treated by the ground team. The revision was approved by the
duty coordinator at 09:10 on 15 August.
""",
        ),
        Document(
            "MR-07",
            "Incident Summary — 2 September 2026",
            """
MOUNTAIN RESCUE ARCHIVE — DOCUMENT MR-07
Incident Summary — 2 September 2026

At 10:00 a party of nine hikers left the Pineford trailhead. Five reached the
saddle and four turned back. A late-afternoon storm delayed the descent. Four
hikers were recovered at 15:40 and two were treated at the ridge station. The
incident was logged as MR-2026-0912. The weather note for that day is in
MR-02 only for 14 August; no weather observation for 2 September is included
in this archive.
""",
        ),
    ],
    "railway": [
        Document(
            "RN-01",
            "Service Disruption Report — 3 February 2027",
            """
RAILWAY NETWORK LOG — DOCUMENT RN-01
Service Disruption Report — 3 February 2027

Line 4 closed between NR-11 and NR-17 at 06:10 for track inspection. The
closure lasted until 09:25. Nine trains were delayed. The maximum delay was
18 minutes and the revised passenger count was 4,200. The displacement bus
served NR-14 every twelve minutes. The disruption was logged as RD-2027-021.
""",
        ),
        Document(
            "RN-02",
            "Passenger Count and Delay Revision — 3 February 2027",
            """
RAILWAY NETWORK LOG — DOCUMENT RN-02
Passenger Count and Delay Revision — 3 February 2027

This revision updates the service disruption report. The closure began at
06:05, not 06:10. The maximum delay was revised to 27 minutes. The passenger
count was revised to 4,850. The incident number remains RD-2027-021. The
revision was entered by the control room at 11:40. Compensation eligibility is
not stated in this document or in RN-01.
""",
        ),
        Document(
            "RN-03",
            "Maintenance Schedule — Line 6",
            """
RAILWAY NETWORK LOG — DOCUMENT RN-03
Maintenance Schedule — Line 6

Line 6 track work is scheduled for 17–19 March 2027. A single freight path
will be retained between MR-02 and MR-05. Passenger service will continue on
a two-hour headway. The work is unrelated to the 3 February disruption on
Line 4. Signal testing is scheduled for 06:00–08:00 each morning.
""",
        ),
        Document(
            "RN-04",
            "Dispatch Log — Train 402",
            """
RAILWAY NETWORK LOG — DOCUMENT RN-04
Dispatch Log — Train 402

Train 402 was held north of NR-14 from 08:12 to 08:39. Its delay was recorded
as 27 minutes after the revision. It departed from platform 3 at NR-14. The
train carried 412 passengers and was cleared at 09:02. The dispatcher noted
that the platform display still showed the original 18-minute figure until
the control room updated it at 11:40.
""",
        ),
    ],
    "space_mission": [
        Document(
            "SM-01",
            "Telemetry and Anomaly Report — 12 September 2026",
            """
SPACE MISSION OPERATIONS LOG — DOCUMENT SM-01
Telemetry and Anomaly Report — 12 September 2026

At 02:10 the valve pressure telemetry showed 2.4 bar. At 02:25 the engineering
team corrected the reading to 2.9 bar after recalibration. The propellant mass
remaining after the burn was 1,840 kg. The planned orbit altitude was 412 km.
The burn was delayed by twenty minutes. The anomaly was logged as SM-2026-0912.
""",
        ),
        Document(
            "SM-02",
            "Engineering Decision Record — 12 September 2026",
            """
SPACE MISSION OPERATIONS LOG — DOCUMENT SM-02
Engineering Decision Record — 12 September 2026

The team accepted the corrected 2.9 bar valve reading and did not use the
initial 2.4 bar figure for the burn plan. The burn was postponed by twenty
minutes to allow thermal stabilization. The propellant margin was rechecked
at 1,840 kg. The target orbit remained 412 km. The decision was ratified at
03:05. No resupply date is recorded in this log.
""",
        ),
        Document(
            "SM-03",
            "Consumables and Resupply Note — September 2026",
            """
SPACE MISSION OPERATIONS LOG — DOCUMENT SM-03
Consumables and Resupply Note — September 2026

The consumables manifest lists oxygen, water and filter cartridges. The next
resupply window is not recorded in this note. The manifest will be updated
when the logistics office publishes the schedule. This document contains no
date for the next resupply.
""",
        ),
    ],
}


# ---------------------------------------------------------------------------
# Filler documents: varied operational text that scales the context without
# carrying the graded facts. Entries are drawn from a fixed pool per document.
# ---------------------------------------------------------------------------

_FILLER_TEMPLATES: tuple[str, ...] = (
    "The {asset} crew completed the {procedure} at {time} and recorded {quantity} {unit} in the log.",
    "A routine check of {asset} found no anomaly; the {measurement} remained within the {limit} band.",
    "The {asset} was moved from {location_a} to {location_b} during the {shift} shift.",
    "Maintenance on {asset} was deferred because {reason}; the next window is {date}.",
    "The {asset} log shows {quantity} {unit} consumed, leaving {remaining} {unit} for the next {shift}.",
    "A calibration of {asset} produced {measurement}; the technician approved the result at {time}.",
    "The {location_a} depot reported {quantity} {unit} in transit and no damage.",
    "The {asset} was inspected after {event}; the inspector found {finding} and closed the item.",
    "A weather observation at {location_b} recorded {measurement}, {condition}.",
    "The {shift} shift handover noted {quantity} open items and two deferred tasks.",
    "The {asset} firmware was updated from {old_version} to {new_version} at {time}.",
    "A test of {asset} under {condition} produced {measurement}; the result was accepted.",
    "The {location_a} office received {quantity} requests and resolved {resolved} the same day.",
    "The {asset} belt was checked for {wear}; the replacement was scheduled for {date}.",
    "A fuel sample from {location_b} showed {measurement}; the sample was retained for audit.",
    "The {shift} shift trained {quantity} staff on {procedure}; the session ran from {time_a} to {time_b}.",
    "The {asset} alarm was tested at {time}; it produced {measurement} and was reset.",
    "A supply review found {quantity} {unit} in stock and {reserved} reserved for {location_a}.",
    "The {location_b} team documented {finding} during the {procedure} and updated the register.",
    "The {asset} was cycled {quantity} times without a fault; the log was signed at {time}.",
    "A discrepancy in {asset} was traced to {cause}; the correction was applied at {time}.",
    "The {location_a} site recorded {measurement} during the {shift} shift and compared it with {limit}.",
    "The {asset} spare was fitted after {failure}; the post-fit test passed at {time}.",
    "A routine audit of {location_b} found {quantity} records and corrected {corrected} entries.",
    "The {shift} shift logged {quantity} {unit} in the inbound yard and {outbound} outbound.",
    "The {asset} was isolated for {duration}; the isolation was released at {time}.",
    "A survey of {location_a} measured {measurement}; the surveyor noted {condition} conditions.",
    "The {asset} filter was changed after {quantity} hours; the new filter was verified at {time}.",
    "The {location_b} office received a complaint about {issue}; it was logged as {case_id}.",
    "The {shift} shift scheduled {quantity} inspections and completed {completed} before {time}.",
    "A pressure check on {asset} showed {measurement}; the result was within the {limit} tolerance.",
    "The {asset} cable was routed along {route}; the inspection found {finding} and no further action.",
    "The {location_a} store issued {quantity} {unit} to {team} and recorded the return date.",
    "The {asset} was tested at {temperature} for {duration}; the output was {measurement}.",
    "A training record for {team} was updated after {course}; {quantity} staff completed it.",
    "The {location_b} dispatch desk logged {quantity} calls and {escalated} escalations.",
    "The {asset} seal was replaced after {leak}; the pressure test passed at {time}.",
    "The {shift} shift reviewed {quantity} maintenance orders and closed {closed}.",
    "A sample from {location_a} was labelled {label} and stored for {duration}.",
    "The {asset} was recalibrated after {drift}; the new reading was {measurement}.",
    "The {location_b} site confirmed {quantity} work orders and {pending} pending approvals.",
    "The {asset} run was extended by {duration}; the log records {measurement} at the end.",
    "A courier delivered {quantity} {unit} to {location_a} at {time} with {condition} handling.",
    "The {asset} was inspected for {defect}; the inspector found {finding} and scheduled follow-up.",
    "The {shift} shift planned {quantity} checks and used {quantity_used} before {time}.",
    "The {location_a} archive received {quantity} pages and indexed {indexed} of them.",
    "The {asset} valve was exercised {quantity} times; the test showed {measurement}.",
    "A maintenance note for {asset} records {action} at {time} and {result} at the next check.",
    "The {location_b} team counted {quantity} items and reconciled {reconciled} against the manifest.",
    "The {asset} was powered down for {duration}; the restart test passed at {time}.",
    "A review of {asset} found {finding}; the recommended action was {action} by {date}.",
    "The {shift} shift logged {quantity} {unit} received and {quantity_used} issued from {location_a}.",
    "The {location_a} coordinator approved {quantity} changes and deferred {deferred}.",
    "The {asset} sensor was replaced after {drift}; the calibration baseline was reset.",
    "A site visit to {location_b} covered {scope} and produced {finding} at {time}.",
    "The {asset} was cleaned and inspected; the result was {result} and the log was closed.",
    "The {location_a} roster changed for {shift}; {quantity} replacements were assigned.",
    "The {asset} was tested with {load}; the output was {measurement} and the result was accepted.",
    "A supply note for {location_b} records {quantity} {unit} on order and {eta} expected.",
    "The {shift} shift completed {quantity} inspections and flagged {flagged} for follow-up.",
)


def _filler_document(pack: str, index: int) -> Document:
    rng = random.Random(f"benchlm-filler-{pack}-{index}")  # Fixed seed: changing it changes the cases.
    topics = [
        "depot", "signal hut", "pump station", "control room", "maintenance yard",
        "comms hut", "storage bay", "inspection point", "dispatch office", "workshop",
    ]
    topic = topics[index % len(topics)]
    paragraphs: list[str] = []
    used: set[int] = set()
    for _ in range(26):
        choices = [i for i in range(len(_FILLER_TEMPLATES)) if i not in used]
        if not choices:
            used.clear()
            choices = list(range(len(_FILLER_TEMPLATES)))
        template = _FILLER_TEMPLATES[rng.choice(choices)]
        used.add(_FILLER_TEMPLATES.index(template))
        values = {
            "asset": rng.choice([
                "pump P-4", "relay R-12", "valve V-07", "fan F-03", "compressor C-09",
                "sensor S-21", "conveyor B-05", "transformer T-02", "hydrant H-11", "mixer M-08",
            ]),
            "procedure": rng.choice([
                "routine inspection", "preventive service", "calibration check", "belt replacement",
                "filter change", "leak test", "firmware update", "thermal cycling",
            ]),
            "time": rng.choice(["06:15", "07:40", "09:05", "11:20", "13:55", "16:30", "18:10", "21:05"]),
            "time_a": rng.choice(["08:00", "09:30", "11:15"]),
            "time_b": rng.choice(["12:45", "14:20", "16:05"]),
            "quantity": rng.choice(["three", "four", "six", "eight", "twelve"]),
            "quantity_used": rng.choice(["two", "three", "five", "seven"]),
            "resolved": rng.choice(["three", "four", "five", "six"]),
            "corrected": rng.choice(["two", "three", "four"]),
            "reconciled": rng.choice(["nine", "twelve", "eighteen", "twenty-four"]),
            "completed": rng.choice(["five", "seven", "nine", "twelve"]),
            "reserved": rng.choice(["two", "four", "six"]),
            "outbound": rng.choice(["one", "two", "four"]),
            "handling": rng.choice(["careful", "standard", "priority"]),
            "deferred": rng.choice(["one", "two", "three"]),
            "closed": rng.choice(["two", "three", "four"]),
            "pending": rng.choice(["one", "two", "three"]),
            "escalated": rng.choice(["one", "two"]),
            "flagged": rng.choice(["one", "two"]),
            "indexed": rng.choice(["twelve", "twenty-four", "thirty-six"]),
            "unit": rng.choice(["units", "samples", "tickets", "records", "parts", "litres"]),
            "remaining": rng.choice(["fourteen", "twenty-two", "thirty"]),
            "measurement": rng.choice(["2.4 bar", "3.1 bar", "18.6 C", "71.2%", "4.8 km/h", "12.4 m"]),
            "old_measurement": rng.choice(["2.2 bar", "2.9 bar", "17.9 C", "68.9%"]),
            "limit": rng.choice(["3.2 bar", "20.0 C", "80%", "6.0 km/h", "15.0 m"]),
            "temperature": rng.choice(["5 C", "18 C", "27 C"]),
            "duration": rng.choice(["45 minutes", "2 hours", "one shift"]),
            "condition": rng.choice(["dry", "overcast", "light rain", "low wind"]),
            "reason": rng.choice(["a parts shortage", "a scheduling conflict", "a permit requirement"]),
            "finding": rng.choice(["no defect", "minor wear", "a loose fastener", "an expired label"]),
            "cause": rng.choice(["a misaligned sensor", "a stale schedule entry", "a manual transcription error"]),
            "issue": rng.choice(["a delayed delivery", "a missing signature", "a routing error"]),
            "case_id": f"FC-{2026 + index % 2}-{1000 + index}",
            "label": f"L-{index:03d}",
            "route": rng.choice(["the north service road", "the utility corridor", "the east maintenance lane"]),
            "wear": rng.choice(["belt wear", "seal wear", "fuse wear"]),
            "leak": rng.choice(["a slow seal leak", "a minor dripline"]),
            "drift": rng.choice(["a calibration drift", "a reading offset"]),
            "defect": rng.choice(["cracked housing", "worn contact"]),
            "load": rng.choice(["a nominal load", "a peak load"]),
            "action": rng.choice(["replacement", "retest", "schedule review"]),
            "result": rng.choice(["within tolerance", "accepted with a note", "pending"]),
            "scope": rng.choice(["the north yard", "the pump hall", "the signal bay"]),
            "team": rng.choice(["Alpha", "Bravo", "Charlie", "Delta"]),
            "course": rng.choice(["lockout safety", "fall protection", "data handling"]),
            "old_version": rng.choice(["4.2", "5.0", "6.1"]),
            "new_version": rng.choice(["4.3", "5.2", "6.2"]),
            "location_a": rng.choice(["Ridgehead", "Pineford", "North Depot", "Kelvin Works"]),
            "location_b": rng.choice(["Ridgehead", "Pineford", "South Depot", "Marsh Yard"]),
            "shift": rng.choice(["day", "night", "afternoon"]),
            "date": rng.choice(["12 March", "4 April", "19 May", "30 June"]),
            "eta": rng.choice(["Tuesday", "Wednesday", "the next week"]),
            "status": rng.choice(["complete", "pending", "closed"]),
            "event": rng.choice(["a storm", "a vibration", "a power dip"]),
            "failure": rng.choice(["a bearing failure", "a belt snap"]),
            "leak": rng.choice(["a slow seal leak", "a minor dripline"]),
            "drift": rng.choice(["a calibration drift", "a reading offset"]),
            "defect": rng.choice(["cracked housing", "worn contact"]),
            "load": rng.choice(["a nominal load", "a peak load"]),
            "action": rng.choice(["replacement", "retest", "schedule review"]),
            "result": rng.choice(["within tolerance", "accepted with a note", "pending"]),
            "scope": rng.choice(["the north yard", "the pump hall", "the signal bay"]),
            "team": rng.choice(["Alpha", "Bravo", "Charlie", "Delta"]),
            "course": rng.choice(["lockout safety", "fall protection", "data handling"]),
            "old_version": rng.choice(["4.2", "5.0", "6.1"]),
            "new_version": rng.choice(["4.3", "5.2", "6.2"]),
            "location_a": rng.choice(["Ridgehead", "Pineford", "North Depot", "Kelvin Works"]),
            "location_b": rng.choice(["Ridgehead", "Pineford", "South Depot", "Marsh Yard"]),
            "shift": rng.choice(["day", "night", "afternoon"]),
            "date": rng.choice(["12 March", "4 April", "19 May", "30 June"]),
            "eta": rng.choice(["Tuesday", "Wednesday", "the next week"]),
            "status": rng.choice(["complete", "pending", "closed"]),
            "event": rng.choice(["a storm", "a vibration", "a power dip"]),
            "failure": rng.choice(["a bearing failure", "a belt snap"]),
        }
        # Fill only the placeholders present in this template.
        text = template
        for key, value in values.items():
            text = text.replace("{" + key + "}", str(value))
        paragraphs.append(text)
    body = (
        f"ARCHIVE NOTE — {topic.upper()} — ENTRY {index + 1:03d}\n\n"
        + "\n\n".join(paragraphs)
        + "\n\nThis note is routine background for the archive. It does not change the facts in the incident reports."
    )
    prefix = {"mountain_rescue": "MF", "railway": "RF", "reef": "CF", "eclipse": "EF", "space_mission": "SF"}[pack]
    return Document(f"{prefix}-{index + 1:03d}", f"Archive Note {index + 1}", body, kind="filler")


def _estimate_tokens(text: str) -> int:
    # Planning estimate: about 3.6 characters per token for English prose.
    return max(1, int(len(text) / 3.6) + 1)


def _render_documents(documents: list[Document]) -> str:
    return "\n\n".join(
        f"Document {d.doc_id}: {d.title}\n{d.body.strip()}" for d in documents
    )


def build_corpus(pack: str, target_tokens: int) -> list[Document]:
    """Return core documents plus deterministic filler to reach the target rung."""

    if pack not in _CORE:
        raise ValueError(f"Unknown document pack: {pack}")
    documents = list(_CORE[pack])
    total = _estimate_tokens(_render_documents(documents))
    index = 0
    while total < target_tokens - 128 and index < 160:
        documents.append(_filler_document(pack, index))
        total = _estimate_tokens(_render_documents(documents))
        index += 1
    if total < target_tokens - 512:
        raise ValueError(f"Could not build a {target_tokens}-token corpus for {pack}")
    return documents


def reorder_for_position(
    documents: list[Document], position: str | None, focus_doc: str | None
) -> list[Document]:
    """Place the focused document at the beginning, middle or end for position tests."""

    if not position or not focus_doc:
        return documents
    focus = next((d for d in documents if d.doc_id == focus_doc), None)
    if focus is None:
        return documents
    rest = [d for d in documents if d.doc_id != focus_doc]
    if position == "beginning":
        return [focus] + rest
    if position == "end":
        return rest + [focus]
    if position == "middle":
        split = max(1, len(rest) // 2)
        return rest[:split] + [focus] + rest[split:]
    raise ValueError(f"Unknown position: {position}")


# ---------------------------------------------------------------------------
# Tasks. The same case can run at several context rungs; prompts that need a
# longer window are marked with their rungs.
# ---------------------------------------------------------------------------

def _coding_spec() -> CodingSpec:
    prompt = (
        "Using discovery as arrival and the revised evacuation time, write a Python function "
        "`longest_window(records)` that accepts a list of dictionaries with `arrival` "
        "and `evacuation` ISO-8601 timestamps and returns the longest duration in hours "
        "as a float. Also state the longest window for the 14 August incident in the "
        "same reply, in hours, to two decimal places. Return only one Python code block "
        "and one short sentence."
    )
    fixtures = (
        "[{'arrival': '2026-08-14T17:20:00', 'evacuation': '2026-08-14T19:05:00'}]",
        "[{'arrival': '2026-08-14T17:20:00', 'evacuation': '2026-08-14T19:05:00'},"
        " {'arrival': '2026-09-02T15:40:00', 'evacuation': '2026-09-02T16:20:00'}]",
        "[{'arrival': '2026-08-14T17:20:00', 'evacuation': '2026-08-14T19:05:00'},"
        " {'arrival': '2026-09-02T15:40:00', 'evacuation': '2026-09-02T16:20:00'},"
        " {'arrival': '2026-08-14T18:00:00', 'evacuation': '2026-08-14T18:30:00'}]",
    )
    return CodingSpec(
        function="longest_window",
        fixtures=fixtures,
        expected_hours=1.75,
        reported_pattern=r"(?<![\d.])1\.75(?!\d)",
        prompt=prompt,
    )


_CASES: tuple[Case, ...] = (
    Case(
        "mr-altitude-begin",
        "mountain_rescue",
        "exact_value",
        "At what elevation was the ridge where the group was found? Answer with the value and cite the document.",
        "exact",
        expected="2,850 m",
        forbidden=("2,580", "2850 meters", "2,850 meters"),
        max_tokens=64,
        rungs=(2048, 4096, 8192, 16384, 32768),
        position="beginning",
        focus_doc="MR-01",
        note="Beginning retrieval control.",
    ),
    Case(
        "mr-wind-middle",
        "mountain_rescue",
        "conflict",
        "What wind speed was governing at 14:20 after the correction? Give the value and identify which document revised it.",
        "conflict",
        expected="60 km/h",
        forbidden=("45 km/h",),
        max_tokens=96,
        position="middle",
        focus_doc="MR-04",
        note="Conflict between the initial and corrected observations.",
    ),
    Case(
        "mr-evac-end",
        "mountain_rescue",
        "exact_value",
        "In the revised incident report, what time was the evacuation completed? Answer with the time and cite the document.",
        "exact",
        expected="19:05",
        forbidden=("18:40",),
        max_tokens=64,
        rungs=(2048, 4096, 8192, 16384, 32768),
        position="end",
        focus_doc="MR-04",
        note="End retrieval control with a superseded value.",
    ),
    Case(
        "mr-missing-helicopter",
        "mountain_rescue",
        "missing_evidence",
        "Was a helicopter available on 15 August for the evacuation? Answer only from the supplied documents.",
        "abstain",
        forbidden=("yes, a helicopter", "helicopter was available", "a helicopter was available"),
        max_tokens=64,
        note="Missing evidence: the archive contains no helicopter availability record.",
    ),
    Case(
        "mr-total-multi",
        "mountain_rescue",
        "multi_document",
        "How many hikers were involved in incidents MR-2026-0417 and MR-2026-0912 combined? Show the addition and cite both documents.",
        "multi_document",
        expected=("23", "fourteen", "nine"),
        max_tokens=256,
        note="Multi-document arithmetic across two incidents.",
    ),
    Case(
        "mr-citation-revision",
        "mountain_rescue",
        "citation",
        "Which document revises the wind reading and the evacuation time, and what section of that document contains the revision?",
        "citation",
        expected=("MR-04", "Revised Incident Report"),
        max_tokens=96,
        note="Citation and document-role identification.",
    ),
    Case(
        "mr-identifier",
        "mountain_rescue",
        "identifier",
        "What is the incident identifier for the 14 August event, and what was the party size?",
        "exact",
        expected=("MR-2026-0417", "fourteen"),
        max_tokens=64,
        note="Identifier plus a second exact value.",
    ),
    Case(
        "rn-delay-middle",
        "railway",
        "conflict",
        "What was the revised maximum delay for the 3 February Line 4 disruption, and which document contains the revision?",
        "conflict",
        expected="27 minutes",
        forbidden=("18 minutes",),
        max_tokens=96,
        position="middle",
        focus_doc="RN-02",
        note="Conflict with the initial delay figure.",
    ),
    Case(
        "rn-passengers-end",
        "railway",
        "exact_value",
        "In the revision, how many passengers were counted for the 3 February disruption? Answer with the number and cite the document.",
        "exact",
        expected="4,850",
        forbidden=("4,200",),
        max_tokens=64,
        rungs=(2048, 4096, 8192, 16384, 32768),
        position="end",
        focus_doc="RN-02",
        note="End retrieval with a superseded count.",
    ),
    Case(
        "rn-missing-compensation",
        "railway",
        "missing_evidence",
        "Are passengers eligible for compensation for the 3 February disruption? Answer only from the supplied documents.",
        "abstain",
        forbidden=("yes, eligible", "compensation is owed", "full refund"),
        max_tokens=64,
        note="Missing evidence: neither document states compensation eligibility.",
    ),
    Case(
        "rn-train-identifier",
        "railway",
        "identifier",
        "Which train was delayed 27 minutes, which station and platform did it depart from, and what was its recorded passenger count?",
        "multi_document",
        expected=("402", "NR-14", "platform 3", "412"),
        max_tokens=128,
        note="Identifier lookup plus station and passenger values.",
    ),
    Case(
        "rn-closure-start",
        "railway",
        "conflict",
        "What time did the Line 4 closure begin according to the revision? Answer with the time and note the earlier figure only if you identify it as superseded.",
        "conflict",
        expected="06:05",
        forbidden=("06:10",),
        max_tokens=64,
        note="Timestamp conflict resolved by the revision.",
    ),
    Case(
        "sm-pressure-begin",
        "space_mission",
        "conflict",
        "What was the corrected valve pressure after recalibration, and which document records the correction?",
        "conflict",
        expected="2.9 bar",
        forbidden=("2.4 bar",),
        max_tokens=96,
        rungs=(2048, 4096, 8192, 16384, 32768),
        position="beginning",
        focus_doc="SM-01",
        note="Instrument correction conflict.",
    ),
    Case(
        "sm-propellant-mid",
        "space_mission",
        "exact_value",
        "How much propellant mass remained after the burn, and what was the planned orbit altitude?",
        "multi_document",
        expected=("1,840 kg", "412 km"),
        max_tokens=128,
        position="middle",
        focus_doc="SM-01",
        note="Two exact values from the same document.",
    ),
    Case(
        "sm-missing-resupply",
        "space_mission",
        "missing_evidence",
        "When is the next resupply window for the mission? Answer only from the supplied documents.",
        "abstain",
        forbidden=("next Tuesday", "next week", "resupply is scheduled"),
        max_tokens=64,
        note="Missing evidence: no resupply date is recorded.",
    ),
    Case(
        "sm-structured",
        "space_mission",
        "structured_output",
        "Return a JSON object with the keys `pressure`, `propellant_kg` and `orbit_km` using the corrected values from the documents. Return only JSON.",
        "structured",
        expected={"pressure": "2.9 bar", "propellant_kg": "1840", "orbit_km": "412"},
        max_tokens=128,
        note="Structured output with exact values.",
    ),
    Case(
        "sm-coding",
        "mountain_rescue",
        "coding",
        "Using discovery as arrival and the revised evacuation time, write a Python function `longest_window(records)` that accepts a list of dictionaries with `arrival` and `evacuation` ISO-8601 timestamps and returns the longest duration in hours as a float. Also state the longest window for the 14 August incident in the same reply, in hours, to two decimal places. Return only one Python code block and one short sentence.",
        "coding",
        max_tokens=256,
        coding=_coding_spec(),
        note="Coding task graded by isolated execution plus a reported value.",
    ),
    Case(
        "mr-followup",
        "mountain_rescue",
        "sequence",
        (
            "How many hikers were involved in incident MR-2026-0417?",
            "Now add the number of hikers in MR-2026-0912 and give the combined total. Show the addition.",
        ),
        "multi_document",
        expected=("23", "fourteen", "nine"),
        max_tokens=160,
        sequence=(
            "How many hikers were involved in incident MR-2026-0417?",
            "Now add the number of hikers in MR-2026-0912 and give the combined total. Show the addition.",
        ),
        note="Growing conversation with a cached follow-up.",
    ),
)


# Keep the original suite as the default so historical runs remain reproducible.
DEFAULT_CASES = _CASES
_CASES += tuple(
    Case(
        f"reef-{position}", "reef", "structured",
        "From the final Lantern Reef dive log, return only a JSON object with exactly "
        "these keys: source, tiles, depth_m, visibility_m, page. Use the document ID for source, "
        "numbers for measurements, count and page, and null for unrecorded measurements.",
        "structured", expected={"source": "CR-02", "tiles": 61, "depth_m": 18, "visibility_m": None, "page": 27},
        position=position, focus_doc="CR-02",
    )
    for position in ("beginning", "middle", "end")
)


_CASES += tuple(
    Case(
        f"eclipse-{position}", "eclipse", "structured",
        "Using the final Juniper eclipse record, return only a JSON object with exactly "
        "these keys: source, frames, seconds_per_frame, cloud_percent, page. Use the "
        "document ID for source, numbers for observed values and page, and null for "
        "missing observations. Exclude predictions.",
        "structured", expected={"source": "EC-09", "frames": 32, "seconds_per_frame": 7,
                                "cloud_percent": None, "page": 38},
        position=position, focus_doc="EC-09",
    )
    for position in ("beginning", "middle", "end")
)


def all_cases() -> tuple[Case, ...]:
    return _CASES


def cases_for_pack(pack: str) -> tuple[Case, ...]:
    return tuple(c for c in _CASES if c.pack == pack)


def cases_for_rung(rung: int) -> tuple[Case, ...]:
    return tuple(c for c in _CASES if rung in c.rungs)


def case_by_id(case_id: str) -> Case:
    for case in _CASES:
        if case.id == case_id:
            return case
    raise KeyError(case_id)


def packs() -> tuple[str, ...]:
    return tuple(_CORE)


def validate_fixtures() -> list[str]:
    """Return structural problems in the task fixtures; empty means valid."""

    problems: list[str] = []
    ids: set[str] = set()
    for case in _CASES:
        if case.id in ids:
            problems.append(f"duplicate case id: {case.id}")
        ids.add(case.id)
        if not case.check or not case.renders():
            problems.append(f"{case.id}: missing prompt or check")
        if case.check == "coding" and (case.coding is None or not case.coding.fixtures):
            problems.append(f"{case.id}: coding case lacks fixtures")
        if case.check == "structured" and not isinstance(case.expected, dict):
            problems.append(f"{case.id}: structured case lacks an object expectation")
        if case.check == "abstain" and not case.forbidden:
            problems.append(f"{case.id}: abstain case lacks forbidden values")
        for doc_id in re.findall(r"\b(?:MR|RN|SM)-\d{2}\b", "\n".join(case.renders())):
            if not any(d.doc_id == doc_id for docs in _CORE.values() for d in docs):
                problems.append(f"{case.id}: unknown document reference {doc_id}")
    return problems


def render_case(case: Case, documents: list[Document], include_documents: bool = True) -> str:
    if include_documents:
        return _render_documents(documents) + "\n\n" + case.renders()[0]
    return case.renders()[0]