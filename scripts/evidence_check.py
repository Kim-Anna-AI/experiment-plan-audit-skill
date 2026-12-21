#!/usr/bin/env python3
"""Independently check source values, quoted evidence, and result arithmetic."""

import argparse
import ast
import csv
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
from contract_check import MISSING, pointer_value
from plan_search import evaluate, in_domain, to_json_value
from source_index import sha256

VERSION = "3.0.0"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Fraction)


def source_path(root, relative):
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError("source path must be relative to the input root")
    candidate = (root / relative_path).resolve()
    if root not in candidate.parents or not candidate.is_file():
        raise ValueError(f"source is absent or outside the input root: {relative}")
    return candidate


def direct_value(path, locator):
    if "json_pointer" in locator:
        value = pointer_value(read_json(path), locator["json_pointer"])
        if value is MISSING:
            raise ValueError("source JSON pointer not found")
        return value
    if "data_row" in locator and "column" in locator:
        row_index = locator["data_row"]
        if not isinstance(row_index, int) or row_index < 1:
            raise ValueError("data_row must be a one-based CSV/TSV data row")
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter="\t" if path.suffix.lower()==".tsv" else ",")
            for i, row in enumerate(reader, 1):
                if i == row_index:
                    return row[locator["column"]]
        raise ValueError("source data row not found")
    raise ValueError("use json_pointer or data_row+column for structured source values")


def normalized_text(value):
    return " ".join(value.split())


def load_index(directory):
    if directory is None:
        return {}, {}
    index = read_json(directory/"index.json")
    hashes = {row["file"]: row["sha256"] for row in index["files"]}
    records = {}
    with (directory/"records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            records.setdefault(row["file"], []).append(row)
    return hashes, records


def quote_exists(path, relative, locator, quote, hashes, records):
    expected = normalized_text(quote)
    if not expected:
        raise ValueError("quoted evidence is empty")
    if "line_start" in locator and "line_end" in locator:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        start, end = locator["line_start"], locator["line_end"]
        if not (1 <= start <= end <= len(lines)):
            raise ValueError("source line range unavailable")
        return expected in normalized_text("\n".join(lines[start-1:end]))
    if hashes.get(relative) != sha256(path):
        raise ValueError("missing or stale source index for this locator")
    matches = [row for row in records.get(relative, [])
               if all(row["locator"].get(k) == v for k, v in locator.items())]
    if not locator or not matches:
        raise ValueError("locator not present in the evidence index")
    return any(expected in normalized_text(row["text"]) for row in matches)


def equal_values(actual, expected, tolerance=None):
    if type(expected) in (int, Fraction) and type(actual) in (int, Fraction):
        return abs(Fraction(actual)-Fraction(expected)) <= (tolerance or 0)
    return in_domain(actual, [expected])


def verify_facts(model, root, hashes, records):
    env = {}
    results = []
    names = set()
    for fact in model["facts"]:
        name, relative, locator = fact["id"], fact["file"], fact["locator"]
        if not name.isidentifier() or name in names:
            raise ValueError(f"duplicate or invalid fact ID {name}")
        names.add(name)
        value = fact["value"]
        row = {"id": name, "file": relative, "locator": locator,
               "expected": value, "unit": fact.get("unit")}
        try:
            path = source_path(root, relative)
            if "quote" in fact:
                matched = quote_exists(path, relative, locator, fact["quote"], hashes, records)
                row.update(quote=fact["quote"], status="text_supported" if matched else "fail",
                           note="Quote matched at locator; semantic value/measurement interpretation requires review.")
                if matched:
                    env[name] = value
            else:
                actual = direct_value(path, locator)
                if type(value) in (int, Fraction) and isinstance(actual, str):
                    try:
                        actual = Fraction(actual.strip())
                    except (ValueError, ZeroDivisionError):
                        pass
                passed = equal_values(actual, value)
                row.update(actual=actual, status="pass" if passed else "fail")
                if passed:
                    env[name] = actual
        except (OSError, KeyError, ValueError, TypeError, UnicodeError) as exc:
            row.update(status="unknown", reason=str(exc))
        results.append(row)
    return env, results


def verify_calculations(model, env, result):
    reports = []
    names = {fact["id"] for fact in model["facts"]}
    for rule in model.get("calculations", []):
        name = rule["id"]
        if not name.isidentifier() or name in names:
            raise ValueError(f"duplicate or invalid calculation name {name}")
        names.add(name)
        row = {"id": name, "expr": rule["expr"], "unit": rule.get("unit")}
        try:
            tolerance = rule.get("tolerance")
            if tolerance is not None and (type(tolerance) not in (int, Fraction) or tolerance < 0):
                raise ValueError("tolerance must be an explicit nonnegative number")
            if tolerance is not None and not rule.get("tolerance_source"):
                raise ValueError("explicit tolerance needs its case/source locator")
            value = evaluate(ast.parse(rule["expr"], mode="eval").body, env)
            row["actual"] = value
            env[name] = value
            expected = rule.get("expected", MISSING)
            if "result_pointer" in rule:
                if result is None:
                    raise ValueError("result pointer supplied but no result.json given")
                from_result = pointer_value(result, rule["result_pointer"])
                if from_result is MISSING:
                    raise ValueError("required result pointer not found")
                row["result_pointer"] = rule["result_pointer"]
                row["result_value"] = from_result
                if expected is MISSING:
                    expected = from_result
                elif not equal_values(from_result, expected, tolerance):
                    row.update(status="fail", reason="explicit expected value and result disagree")
                    reports.append(row)
                    continue
            if expected is MISSING:
                row.update(status="computed", note="No comparison claimed.")
            else:
                row.update(expected=expected, status="pass" if equal_values(value, expected, tolerance) else "fail")
        except (ValueError, SyntaxError, TypeError, ArithmeticError, KeyError, IndexError) as exc:
            row.update(status="unknown", reason=str(exc))
        reports.append(row)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--index", type=Path, help="optional source_index output directory")
    parser.add_argument("--result", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        model = read_json(args.model)
        hashes, records = load_index(args.index)
        env, facts = verify_facts(model, args.input.resolve(), hashes, records)
        calculations = verify_calculations(model, env, read_json(args.result) if args.result else None)
        counts = {status: sum(row["status"] == status for row in facts+calculations)
                  for status in ("pass", "fail", "unknown", "text_supported", "computed")}
        status = "fail" if counts["fail"] else ("partial" if counts["unknown"] or counts["text_supported"] else "pass")
        report = {"version": VERSION, "status": status, "counts": counts,
                  "facts": facts, "calculations": calculations,
                  "scope": "Structured original values and separate arithmetic checked; matched source text requires scientific interpretation."}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, default=to_json_value, ensure_ascii=False, indent=2)+"\n",
                            encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"evidence check error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": status, "counts": counts}))
    return {"pass": 0, "fail": 1, "partial": 3}[status]


if __name__ == "__main__":
    sys.exit(main())
