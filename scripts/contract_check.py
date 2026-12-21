#!/usr/bin/env python3
"""Inspect an actual case contract and validate a result/artifact checklist."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

VERSION = "3.0.0"
MISSING = object()


def reject_nonfinite(value):
    raise ValueError(f"non-finite JSON number: {value}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=reject_nonfinite)


def pointer_token(value):
    return str(value).replace("~", "~0").replace("/", "~1")


def pointer_value(document, pointer):
    if pointer == "":
        return document
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError(f"invalid JSON pointer: {pointer}")
    current = document
    for part in pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        try:
            if isinstance(current, list):
                if not part.isdigit():
                    return MISSING
                current = current[int(part)]
            elif isinstance(current, dict):
                current = current[part]
            else:
                return MISSING
        except (KeyError, IndexError):
            return MISSING
    return current


def safe_artifact(root, location):
    relative = Path(location)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"artifact must be relative to output directory: {location}")
    resolved = (root / relative).resolve()
    if root not in resolved.parents:
        raise ValueError(f"artifact leaves output directory: {location}")
    return resolved


def has_type(value, kind):
    if isinstance(kind, list):
        return any(has_type(value, item) for item in kind)
    return {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "number": lambda v: type(v) in (int, float),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }.get(kind, lambda v: False)(value)


def same_json(left, right):
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same_json(left[k], right[k]) for k in left)
    return left == right


def check_value(value, rule, pointer):
    errors = []
    if value is MISSING:
        return [f"{pointer}: required value missing"] if rule.get("required", True) else []
    if "type" in rule and not has_type(value, rule["type"]):
        errors.append(f"{pointer}: expected type {rule['type']}, found {type(value).__name__}")
    if rule.get("nonempty") and (value is None or value == [] or value == {} or
                                 (isinstance(value, str) and not value.strip())):
        errors.append(f"{pointer}: required value empty")
    if "enum" in rule and not any(same_json(value, expected) for expected in rule["enum"]):
        errors.append(f"{pointer}: value outside declared enum")
    if "equals" in rule and not same_json(value, rule["equals"]):
        errors.append(f"{pointer}: value differs from expected")
    if "const" in rule and not same_json(value, rule["const"]):
        errors.append(f"{pointer}: value differs from const")
    if type(value) in (int, float):
        for key, comparison in (
            ("minimum", lambda x, y: x >= y), ("maximum", lambda x, y: x <= y),
            ("exclusiveMinimum", lambda x, y: x > y), ("exclusiveMaximum", lambda x, y: x < y),
        ):
            if key in rule and not comparison(value, rule[key]):
                errors.append(f"{pointer}: violates {key}={rule[key]}")
    if isinstance(value, (str, list, dict)):
        low, high = {
            str: ("minLength", "maxLength"), list: ("minItems", "maxItems"),
            dict: ("minProperties", "maxProperties"),
        }[type(value)]
        if low in rule and len(value) < rule[low]:
            errors.append(f"{pointer}: violates {low}={rule[low]}")
        if high in rule and len(value) > rule[high]:
            errors.append(f"{pointer}: violates {high}={rule[high]}")
    if isinstance(value, str) and "pattern" in rule and re.search(rule["pattern"], value) is None:
        errors.append(f"{pointer}: value does not match pattern")
    return errors


SCHEMA_KEYS = {
    "$schema", "$id", "title", "description", "default", "examples", "$comment",
    "type", "required", "properties", "items", "additionalProperties", "enum", "const",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "minLength", "maxLength", "minItems", "maxItems", "minProperties", "maxProperties",
    "pattern",
}


def check_schema(value, schema, pointer, errors, unsupported):
    if isinstance(schema, bool):
        if not schema:
            errors.append(f"{pointer}: rejected by false schema")
        return
    if not isinstance(schema, dict):
        unsupported.append(f"{pointer}: unsupported schema node")
        return
    unsupported.extend(f"{pointer}: schema keyword {key}" for key in set(schema)-SCHEMA_KEYS)
    errors.extend(check_value(value, schema, pointer))
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{pointer}/{pointer_token(key)}: required value missing")
        properties = schema.get("properties", {})
        for key, child_schema in properties.items():
            if key in value:
                check_schema(value[key], child_schema, f"{pointer}/{pointer_token(key)}",
                             errors, unsupported)
        additional = schema.get("additionalProperties", True)
        for key in set(value)-set(properties):
            if additional is False:
                errors.append(f"{pointer}/{pointer_token(key)}: additional property disallowed")
            elif isinstance(additional, dict):
                check_schema(value[key], additional, f"{pointer}/{pointer_token(key)}",
                             errors, unsupported)
    if isinstance(value, list) and "items" in schema:
        items = schema["items"]
        if isinstance(items, (dict, bool)):
            for i, item in enumerate(value):
                check_schema(item, items, f"{pointer}/{i}", errors, unsupported)
        else:
            unsupported.append(f"{pointer}: tuple schema items")


def contract_views(contract):
    """Recognize explicit common machine-readable forms; keep prose for manual mapping."""
    if not isinstance(contract, dict):
        return []
    views = [contract]
    for key in ("result.json", "result_json", "result_schema", "schema"):
        if isinstance(contract.get(key), dict):
            views.append(contract[key])
    return views


def recognize(case):
    contract = case.get("output_contract")
    schema = None
    fields = []
    for view in contract_views(contract):
        if isinstance(view.get("properties"), dict) and (
            view.get("type") == "object" or isinstance(view.get("required"), list)
        ):
            schema = view
        for key in ("required_fields", "required_top_level_fields"):
            declared = view.get(key)
            if isinstance(declared, list) and all(isinstance(item, str) for item in declared):
                fields.extend("/"+pointer_token(item) for item in declared)
    return schema, list(dict.fromkeys(fields))


def inspect(case, root):
    schema, required = recognize(case)
    materials = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            materials.append({"file": str(path.relative_to(root)), "bytes": path.stat().st_size})
    return {"version": VERSION, "case_id": case.get("case_id"),
            "output_contract": case.get("output_contract"), "input_files": materials,
            "json_schema_recognized": schema is not None, "recognized_required_pointers": required,
            "note": "Read the complete task and map every additional explicit field, artifact and validation rule."}


def validate(case, result, root, checklist):
    errors, unsupported, passed = [], [], []
    if not isinstance(result, dict):
        errors.append("result.json: expected top-level object")
    expected_case = case.get("case_id", checklist.get("case_id", MISSING))
    if expected_case is MISSING:
        unsupported.append("case_id absent from case.json and explicit checklist")
    elif not same_json(pointer_value(result, "/case_id"), expected_case):
        errors.append("/case_id: missing or differs from actual case identifier")
    else:
        passed.append("/case_id")

    schema, recognized = recognize(case)
    if schema is not None:
        check_schema(result, schema, "", errors, unsupported)
    for pointer in recognized:
        if pointer_value(result, pointer) is MISSING:
            errors.append(f"{pointer}: required field missing according to output_contract")
        else:
            passed.append(pointer)

    for rule in checklist.get("fields", []):
        pointer = rule["pointer"]
        value = pointer_value(result, pointer)
        found_errors = check_value(value, rule, pointer)
        if "equal_to" in rule and not (value is MISSING and not rule.get("required", True)):
            target = rule["equal_to"]
            path = safe_artifact(root, target["file"])
            if not path.is_file():
                found_errors.append(f"{pointer}: comparison artifact missing: {target['file']}")
            else:
                other = pointer_value(read_json(path), target["pointer"])
                if other is MISSING or value is MISSING or not same_json(other, value):
                    found_errors.append(f"{pointer}: differs from {target['file']}#{target['pointer']}")
        errors.extend(found_errors)
        if not found_errors:
            passed.append(pointer)

    for spec in checklist.get("artifacts", []):
        location = spec["path"]
        path = safe_artifact(root, location)
        if not path.is_file():
            if spec.get("required", True):
                errors.append(f"artifact missing: {location}")
            continue
        if spec.get("nonempty", True) and path.stat().st_size == 0:
            errors.append(f"artifact empty: {location}")
            continue
        before = len(errors)
        try:
            if spec.get("type") == "json":
                read_json(path)
            elif spec.get("type") == "csv":
                with path.open(encoding="utf-8-sig", newline="") as file:
                    reader = csv.DictReader(file)
                    header = reader.fieldnames or []
                    missing = set(spec.get("columns", [])) - set(header)
                    if missing:
                        errors.append(f"{location}: missing CSV columns {sorted(missing)}")
                    rows = sum(1 for _ in reader)
                    if rows < spec.get("min_rows", 0):
                        errors.append(f"{location}: only {rows} data rows")
            elif spec.get("type") == "text":
                path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError, ValueError, csv.Error) as exc:
            errors.append(f"artifact not parseable: {location}: {exc}")
        if len(errors) == before:
            passed.append(location)

    # Even a recognized schema may omit prose/range/semantic requirements.
    if schema is None and not recognized and not checklist.get("fields"):
        unsupported.append("output_contract did not expose a recognized field schema; supply mapped checklist")
    if not checklist.get("coverage_note"):
        unsupported.append("no mapping note confirming additional contract/task instructions were checked")
    status = "fail" if errors else ("partial" if unsupported else "pass")
    return {"version": VERSION, "status": status, "recognized_schema": schema is not None,
            "recognized_required_pointers": recognized, "passed": passed, "errors": errors,
            "manual_review_needed": sorted(set(unsupported)),
            "coverage_note": checklist.get("coverage_note"),
            "scope": "Structural checks and explicit cross-artifact assertions only; scientific and resource validation is separate."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--result", type=Path)
    parser.add_argument("--checklist", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        case = read_json(args.case)
        if args.inspect:
            report = inspect(case, args.case.parent)
        else:
            if not args.result:
                parser.error("--result is required in validation mode")
            result = read_json(args.result)
            checklist = read_json(args.checklist) if args.checklist else {}
            report = validate(case, result, args.result.parent.resolve(), checklist)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"contract check error: {exc}", file=sys.stderr)
        return 2
    if args.inspect:
        print("Case contract and source inventory written.")
        return 0
    print(json.dumps({k: report[k] for k in ("status", "errors", "manual_review_needed")}, ensure_ascii=False))
    return {"pass": 0, "fail": 1, "partial": 3}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
