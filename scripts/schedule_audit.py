#!/usr/bin/env python3
"""Validate explicit experimental schedules and search finite start options."""

import argparse
import itertools
import json
import math
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

VERSION = "3.0.0"


def numeric(value, label):
    if type(value) not in (int, Fraction):
        raise ValueError(f"{label} must be a number")
    return Fraction(value)


def interval(raw, label):
    if not isinstance(raw, list) or len(raw) != 2:
        raise ValueError(f"{label} must contain start and end")
    start, end = (numeric(value, label) for value in raw)
    if start >= end:
        raise ValueError(f"{label} must have end > start")
    return start, end


def indexed(rows, label):
    result = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key or key in result:
            raise ValueError(f"blank or duplicate {label} ID: {key}")
        result[key] = row
    return result


def normalize(data):
    resources = indexed(data["resources"], "resource")
    tasks = indexed(data["tasks"], "task")
    if not tasks:
        raise ValueError("schedule requires at least one explicit task")
    horizon = interval(data["horizon"], "horizon") if "horizon" in data else None
    for key, row in resources.items():
        row["capacity"] = numeric(row["capacity"], f"{key} capacity")
        if row["capacity"] <= 0:
            raise ValueError(f"{key}: capacity must be positive")
        # Absent availability is unknown; an explicit empty set is unavailable.
        if "windows" in row:
            row["windows"] = [interval(w, f"{key} booking window") for w in row["windows"]]
    for key, task in tasks.items():
        task["duration"] = numeric(task["duration"], f"{key} duration")
        if task["duration"] <= 0:
            raise ValueError(f"{key}: duration must be positive")
        if "start" in task:
            task["start"] = numeric(task["start"], f"{key} start")
        if "start_options" in task:
            options = [numeric(value, f"{key} start option") for value in task["start_options"]]
            if not options or len(set(options)) != len(options):
                raise ValueError(f"{key}: empty or duplicate start options")
            task["start_options"] = options
        uses = task.get("uses", {})
        for resource, amount in uses.items():
            if resource not in resources:
                raise ValueError(f"{key}: undefined resource {resource}")
            uses[resource] = numeric(amount, f"{key} use of {resource}")
            if uses[resource] <= 0:
                raise ValueError(f"{key}: resource use must be positive")
        for dep in task.get("after", []):
            if dep["task"] not in tasks or dep["task"] == key:
                raise ValueError(f"{key}: invalid predecessor {dep['task']}")
            dep["min_lag"] = numeric(dep.get("min_lag", 0), f"{key} minimum lag")
            if dep["min_lag"] < 0:
                raise ValueError(f"{key}: negative minimum lag")
            if "max_lag" in dep:
                dep["max_lag"] = numeric(dep["max_lag"], f"{key} maximum lag")
                if dep["max_lag"] < dep["min_lag"]:
                    raise ValueError(f"{key}: maximum lag is below minimum lag")
    return resources, tasks, horizon


def check_record(kind, identifier, passed, **fields):
    status = "unknown" if passed is None else ("pass" if passed else "fail")
    return {"kind": kind, "id": identifier, "status": status, **fields}


def audit(resources, tasks, horizon, starts):
    checks = []
    rows = []
    timings = {}
    for key, task in tasks.items():
        if key not in starts:
            checks.append(check_record("start", key, None, reason="start time missing"))
            continue
        start = starts[key]
        end = start + task["duration"]
        timings[key] = (start, end)
        rows.append({"id": key, "start": start, "end": end,
                     "duration": task["duration"], "uses": task.get("uses", {})})
        if horizon is not None:
            checks.append(check_record("horizon", key, horizon[0] <= start and end <= horizon[1],
                                       start=start, end=end, horizon=horizon))
        if "start_options" in task:
            checks.append(check_record("start_domain", key, start in task["start_options"],
                                       actual=start, allowed=task["start_options"]))
        for resource, amount in task.get("uses", {}).items():
            r = resources[resource]
            checks.append(check_record("task_capacity", f"{key}:{resource}", amount <= r["capacity"],
                                       actual=amount, limit=r["capacity"], slack=r["capacity"]-amount,
                                       source=r.get("source")))
            windows = r.get("windows")
            if windows is None:
                checks.append(check_record("booking", f"{key}:{resource}", None,
                                           start=start, end=end, reason="availability windows missing"))
            else:
                matching = [w for w in windows if w[0] <= start and end <= w[1]]
                checks.append(check_record("booking", f"{key}:{resource}", bool(matching),
                                           start=start, end=end, windows=windows,
                                           matching_windows=matching, source=r.get("source")))

    for key, task in tasks.items():
        for dep in task.get("after", []):
            pred = dep["task"]
            dep_id = f"{pred}->{key}"
            if key not in timings or pred not in timings:
                checks.append(check_record("precedence", dep_id, None, reason="start not specified"))
                continue
            lag = timings[key][0] - timings[pred][1]
            low = dep["min_lag"]
            high = dep.get("max_lag")
            ok = lag >= low and (high is None or lag <= high)
            checks.append(check_record("precedence", dep_id, ok, actual_lag=lag,
                                       min_lag=low, max_lag=high))

    usage = {}
    for resource, res in resources.items():
        events = {}
        for key, task in tasks.items():
            if key not in timings or resource not in task.get("uses", {}):
                continue
            start, end = timings[key]
            amount = task["uses"][resource]
            events[start] = events.get(start, 0) + amount
            events[end] = events.get(end, 0) - amount
        points = sorted(events)
        active = 0
        peak = 0
        busy_time = 0
        resource_time = 0
        overloads = []
        for start, end in zip(points, points[1:]):
            # Half-open intervals: tasks ending at t release capacity at t.
            active += events[start]
            duration = end - start
            if active > 0:
                busy_time += duration
                resource_time += active * duration
            peak = max(peak, active)
            if active > res["capacity"]:
                overloads.append({"start": start, "end": end,
                                  "actual": active, "limit": res["capacity"],
                                  "slack": res["capacity"]-active})
        coverage_complete = all(key in timings for key, task in tasks.items()
                                if resource in task.get("uses", {}))
        passed = False if overloads else (True if coverage_complete else None)
        checks.append(check_record("concurrent_capacity", resource, passed, peak=peak,
                                   limit=res["capacity"], slack=res["capacity"]-peak,
                                   overloads=overloads, source=res.get("source")))
        usage[resource] = {"busy_time": busy_time, "capacity_time": resource_time, "peak": peak,
                           "total_duration_known": coverage_complete}
    failed = [c for c in checks if c["status"] == "fail"]
    unknown = [c for c in checks if c["status"] == "unknown"]
    start = min((t[0] for t in timings.values()), default=None)
    end = max((t[1] for t in timings.values()), default=None)
    status = "infeasible" if failed else ("indeterminate" if unknown else "feasible")
    return {"status": status, "tasks": rows, "checks": checks, "resource_usage": usage,
            "earliest_start": start, "latest_end": end,
            "elapsed_time": None if start is None or end is None else end-start,
            "failed_checks": [f'{c["kind"]}:{c["id"]}' for c in failed],
            "unknown_checks": [f'{c["kind"]}:{c["id"]}' for c in unknown]}


def run(data, search_requested, limit):
    resources, tasks, horizon = normalize(data)
    fixed = {key: task["start"] for key, task in tasks.items() if "start" in task}
    result = {
        "version": VERSION, "scenario": data.get("scenario"), "time_unit": data["time_unit"],
        "input_schedule": audit(resources, tasks, horizon, fixed),
        "search_status": "not_requested", "searched": 0,
    }
    if not search_requested:
        return result
    ids = list(tasks)
    domains = [tasks[key].get("start_options", [fixed[key]] if key in fixed else []) for key in ids]
    if any(not domain for domain in domains):
        result["search_status"] = "missing_start_domain"
        return result
    size = math.prod(map(len, domains))
    result["domain_size"] = size
    if size > limit:
        result["search_status"] = "domain_exceeds_limit"
        return result
    counts = Counter()
    failures = Counter()
    best = None
    ties = 0
    for values in itertools.product(*domains):
        report = audit(resources, tasks, horizon, dict(zip(ids, values)))
        counts[report["status"]] += 1
        failures.update(report["failed_checks"])
        if report["status"] != "feasible":
            continue
        # Explicit optional preference: earliest finishing schedule.
        if best is None or report["latest_end"] < best["latest_end"]:
            best, ties = report, 1
        elif report["latest_end"] == best["latest_end"]:
            ties += 1
    result.update(searched=size, counts=dict(counts), failed_rule_counts=dict(failures),
                  earliest_finish=best, earliest_finish_ties=ties)
    if counts["indeterminate"]:
        result["search_status"] = "completed_with_unknowns"
    else:
        result["search_status"] = "feasible_found" if best else "no_feasible_schedule"
    return result


def serialize(value):
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else float(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--search-earliest-finish", action="store_true")
    parser.add_argument("--max-combinations", type=int, default=50000)
    args = parser.parse_args()
    if args.max_combinations < 1:
        parser.error("--max-combinations must be positive")
    try:
        data = json.loads(args.model.read_text(encoding="utf-8-sig"), parse_float=Fraction)
        report = run(data, args.search_earliest_finish, args.max_combinations)
        serialized = json.dumps(report, ensure_ascii=False, indent=2, default=serialize, allow_nan=False)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(serialized+"\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        print(f"invalid schedule: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"input_status": report["input_schedule"]["status"],
                      "search_status": report["search_status"], "searched": report["searched"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
