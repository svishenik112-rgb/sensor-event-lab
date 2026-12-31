"""Deterministic, synthetic IoT event fixtures for local integration testing."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator

VERSION = "0.1.0"
BASE = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc)
ROOM_RE = re.compile(r"^zone-[0-9]{3}$")
ID_RE = re.compile(r"^zone-[0-9]{3}:[1-9][0-9]*$")
KEYS = {"schema", "synthetic", "event_id", "zone", "sequence", "time", "kind", "value", "unit"}


def make_event(zone: int, seq: int, when: dt.datetime, kind: str, value, unit: str) -> dict:
    name = f"zone-{zone:03d}"
    return {"schema": 1, "synthetic": True, "event_id": f"{name}:{seq}",
            "zone": name, "sequence": seq,
            "time": when.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "kind": kind, "value": value, "unit": unit}


def generate(zones: int = 2, rounds: int = 12, seed: int = 42,
             interval_seconds: int = 30, scenario: str = "clean") -> Iterator[dict]:
    """One event per zone per round. Noise mode intentionally duplicates and drops records."""
    if type(zones) is not int or not 1 <= zones <= 999:
        raise ValueError("zones must be 1..999")
    if type(rounds) is not int or not 1 <= rounds <= 100_000:
        raise ValueError("rounds must be 1..100000")
    if zones * rounds > 1_000_000:
        raise ValueError("limit: one million generated base events")
    if type(interval_seconds) is not int or not 1 <= interval_seconds <= 86400:
        raise ValueError("interval must be 1..86400 seconds")
    if scenario not in ("clean", "network", "noise"):
        raise ValueError("unknown scenario")
    rng = random.Random(seed)
    for step in range(1, rounds + 1):
        when = BASE + dt.timedelta(seconds=(step - 1) * interval_seconds)
        for zone in range(1, zones + 1):
            if scenario == "noise" and step % 9 == 0:
                continue
            if scenario == "network" and step % 10 == 0:
                event = make_event(zone, step, when, "connection", "offline", "")
            elif scenario == "network" and step % 10 == 1:
                event = make_event(zone, step, when, "connection", "online", "")
            elif step % 3 == 0:
                event = make_event(zone, step, when, "motion", bool(rng.getrandbits(1)), "")
            elif step % 3 == 1:
                event = make_event(zone, step, when, "temperature", round(rng.uniform(17, 32), 2), "C")
            else:
                event = make_event(zone, step, when, "humidity", round(rng.uniform(25, 75), 2), "%")
            yield event
            if scenario == "noise" and step % 7 == 0:
                yield dict(event)


def validate(event) -> list[str]:
    if not isinstance(event, dict):
        return ["event must be an object"]
    if set(event) != KEYS:
        return ["missing or unexpected fields"]
    issues = []
    zone, seq, ident = event["zone"], event["sequence"], event["event_id"]
    if type(event["schema"]) is not int or event["schema"] != 1:
        issues.append("unknown schema version")
    if event["synthetic"] is not True:
        issues.append("synthetic flag must be true")
    if not isinstance(zone, str) or not ROOM_RE.fullmatch(zone) or zone == "zone-000":
        issues.append("invalid synthetic zone")
    if type(seq) is not int or seq < 1:
        issues.append("invalid sequence")
    if not isinstance(ident, str) or not ID_RE.fullmatch(ident) or ident != f"{zone}:{seq}":
        issues.append("event ID does not match zone and sequence")
    stamp = event["time"]
    try:
        if not isinstance(stamp, str) or not stamp.endswith("Z"):
            raise ValueError
        dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        issues.append("time must be UTC YYYY-MM-DDTHH:MM:SSZ")
    kind, value, unit = event["kind"], event["value"], event["unit"]
    if kind in ("temperature", "humidity"):
        lo, hi, expected = (-50, 100, "C") if kind == "temperature" else (0, 100, "%")
        numeric = type(value) in (int, float)
        if not numeric or not lo <= value <= hi or unit != expected:
            issues.append("reading value or unit invalid")
    elif kind == "motion":
        if type(value) is not bool or unit != "":
            issues.append("motion requires a boolean")
    elif kind == "connection":
        if value not in ("online", "offline") or unit != "":
            issues.append("connection must be online or offline")
    else:
        issues.append("unknown kind")
    return issues


def analyze(lines: Iterable[str]) -> dict:
    count = 0
    invalid = 0
    examples = []
    seen = set()
    last = {}
    gaps = duplicates = reordered = valid = 0
    kinds = Counter()
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        count += 1
        try:
            event = json.loads(line)
            issues = validate(event)
        except (ValueError, TypeError, OverflowError, RecursionError):
            issues = ["invalid JSON"]
        if issues:
            invalid += 1
            if len(examples) < 20:
                examples.append({"line": line_no, "issues": issues})
            continue
        valid += 1
        ident, zone, seq = event["event_id"], event["zone"], event["sequence"]
        if ident in seen:
            duplicates += 1
            continue
        seen.add(ident)
        kinds[event["kind"]] += 1
        previous = last.get(zone, 0)
        if seq <= previous:
            reordered += 1
        elif seq > previous + 1:
            gaps += seq - previous - 1
        last[zone] = max(previous, seq)
    return {"records": count, "valid": valid, "invalid": invalid,
            "unique_events": len(seen), "duplicate_records": duplicates,
            "sequence_gap_observations": gaps, "out_of_order_records": reordered,
            "zones": len(last), "events_by_kind": dict(sorted(kinds.items())),
            "first_invalid_records": examples}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="emit synthetic NDJSON")
    gen.add_argument("--zones", type=int, default=2)
    gen.add_argument("--rounds", type=int, default=12)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--interval", type=int, default=30, help="seconds")
    gen.add_argument("--scenario", choices=("clean", "network", "noise"), default="clean")
    check = sub.add_parser("check", help="validate NDJSON and summarize delivery anomalies")
    check.add_argument("file", nargs="?", default="-", help="NDJSON file or - for stdin")
    check.add_argument("--strict-delivery", action="store_true",
                       help="exit nonzero on duplicates, gaps or reordering")
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            for event in generate(args.zones, args.rounds, args.seed, args.interval, args.scenario):
                print(json.dumps(event, separators=(",", ":"), allow_nan=False))
            return 0
        if args.file == "-":
            result = analyze(sys.stdin)
        else:
            with Path(args.file).open(encoding="utf-8-sig") as f:
                result = analyze(f)
        print(json.dumps(result, indent=2))
        delivery = any(result[k] for k in ("duplicate_records", "sequence_gap_observations", "out_of_order_records"))
        return int(result["invalid"] > 0 or (args.strict_delivery and delivery))
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
