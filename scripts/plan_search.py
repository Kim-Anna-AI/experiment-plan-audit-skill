#!/usr/bin/env python3
"""Audit named experimental plans and search explicit finite parameter domains."""

import argparse
import ast
import csv
import hashlib
import itertools
import json
import math
import operator
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
VERSION = "4.0.0"
SCHEDULE_NAMES = {"schedule_start", "schedule_end", "schedule_elapsed", "schedule_usage"}

BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: lambda a, b: Fraction(a) / Fraction(b),
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
}
COMPARE = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
}
FUNCTIONS = {
    "ceil": math.ceil, "floor": math.floor, "abs": abs,
    "min": min, "max": max, "sum": sum, "len": len,
}
NUMERIC_OPERATORS = {
    "<=": operator.le, "<": operator.lt, ">=": operator.ge,
    ">": operator.gt, "==": operator.eq, "!=": operator.ne,
}


def evaluate(node, env):
    """Interpret a small, side-effect-free arithmetic/constraint language."""
    if isinstance(node, ast.Constant):
        value = node.value
        if type(value) in (int, float):
            return Fraction(str(value))
        if isinstance(value, (str, bool)) or value is None:
            return value
    elif isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"undefined name {node.id}")
        return env[node.id]
    elif isinstance(node, ast.BinOp):
        left, right = evaluate(node.left, env), evaluate(node.right, env)
        operation = BINARY.get(type(node.op))
        if operation is not None:
            return operation(left, right)
        if isinstance(node.op, ast.Pow):
            exponent = Fraction(right)
            if exponent.denominator != 1 or abs(exponent) > 32:
                raise ValueError("power requires an integer exponent between -32 and 32")
            return Fraction(left) ** int(exponent)
    elif isinstance(node, ast.UnaryOp):
        value = evaluate(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return +value
        if isinstance(node.op, ast.Not):
            return not value
    elif isinstance(node, ast.Compare):
        left = evaluate(node.left, env)
        for op, right_node in zip(node.ops, node.comparators):
            right = evaluate(right_node, env)
            comparator = COMPARE.get(type(op))
            if comparator is None:
                raise ValueError("unsupported comparison")
            if not comparator(left, right):
                return False
            left = right
        return True
    elif isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(evaluate(value, env) for value in node.values)
        if isinstance(node.op, ast.Or):
            return any(evaluate(value, env) for value in node.values)
    elif isinstance(node, ast.IfExp):
        branch = node.body if evaluate(node.test, env) else node.orelse
        return evaluate(branch, env)
    elif isinstance(node, (ast.List, ast.Tuple)):
        return [evaluate(value, env) for value in node.elts]
    elif isinstance(node, ast.Subscript):
        values, index = evaluate(node.value, env), evaluate(node.slice, env)
        if isinstance(index, Fraction) and index.denominator == 1:
            index = int(index)
        return values[index]
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id in FUNCTIONS and not node.keywords:
            return FUNCTIONS[node.func.id](*(evaluate(x, env) for x in node.args))
    raise ValueError(f"unsupported expression element {type(node).__name__}")


def compile_rows(rows):
    compiled = []
    for row in rows:
        try:
            tree = ast.parse(row["expr"], mode="eval").body
        except (KeyError, SyntaxError) as exc:
            raise ValueError(f"invalid expression row {row.get('id')}: {exc}") from exc
        compiled.append((row, tree))
    return compiled


def compile_constraints(rows):
    compiled = []
    for row in rows:
        structured = any(key in row for key in ("lhs", "op", "rhs"))
        if structured:
            if "expr" in row or row.get("op") not in NUMERIC_OPERATORS:
                raise ValueError(f"{row.get('id')}: specify a valid lhs/op/rhs without expr")
            try:
                lhs = ast.parse(row["lhs"], mode="eval").body
                rhs = ast.parse(row["rhs"], mode="eval").body
            except (KeyError, TypeError, SyntaxError) as exc:
                raise ValueError(f"invalid comparison row {row.get('id')}: {exc}") from exc
            compiled.append((row, (lhs, rhs)))
        else:
            compiled.extend(compile_rows([row]))
    return compiled


def compile_template(value):
    if isinstance(value, dict):
        if set(value) == {"$expr"}:
            return ast.parse(value["$expr"], mode="eval").body
        return {key: compile_template(item) for key, item in value.items()}
    if isinstance(value, list):
        return [compile_template(item) for item in value]
    return value


def materialize_template(value, env):
    if isinstance(value, ast.AST):
        return evaluate(value, env)
    if isinstance(value, dict):
        return {key: materialize_template(item, env) for key, item in value.items()}
    if isinstance(value, list):
        return [materialize_template(item, env) for item in value]
    return value


def compile_schedules(rows):
    require_unique_names([r["id"] for r in rows], "schedule variant IDs")
    return [(row, ast.parse(row.get("when", "True"), mode="eval").body,
             compile_template(row["model"])) for row in rows]


def integrated_schedule(variants, env):
    # Imported only for cases with explicitly encoded booking requirements.
    import schedule_audit
    try:
        matches = []
        for row, tree, template in variants:
            selected = evaluate(tree, env)
            if type(selected) is not bool:
                raise ValueError(f"schedule variant {row['id']} when must be Boolean")
            if selected:
                matches.append((row, template))
        if len(matches) != 1:
            raise ValueError(f"expected exactly one schedule variant, found {len(matches)}")
        row, template = matches[0]
        model = materialize_template(template, env)
        resources, tasks, horizon = schedule_audit.normalize(model)
        starts = {key: task["start"] for key, task in tasks.items() if "start" in task}
        report = schedule_audit.audit(resources, tasks, horizon, starts)
        report["variant_id"] = row["id"]
        report["time_unit"] = model["time_unit"]
        report["source"] = row.get("source")
        metrics = {
            "schedule_start": report["earliest_start"],
            "schedule_end": report["latest_end"],
            "schedule_elapsed": report["elapsed_time"],
            "schedule_usage": report["resource_usage"],
        }
        return report, metrics, None
    except (ValueError, ArithmeticError, TypeError, KeyError, IndexError, AttributeError) as exc:
        return None, {}, f"schedule: {exc}"


def require_unique_names(names, label):
    if any(not isinstance(name, str) or not name.strip() for name in names):
        raise ValueError(f"{label} must have nonempty string IDs")
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate {label}: {names}")


def in_domain(value, allowed):
    for choice in allowed:
        if type(value) in (int, Fraction) and type(choice) in (int, Fraction):
            if value == choice:
                return True
        elif type(value) is type(choice) and value == choice:
            return True
    return False


def build_problem(data):
    constants = data.get("constants", {})
    variables = data["variables"]
    derived = compile_rows(data.get("derived", []))
    constraints = compile_constraints(data["constraints"])
    objectives = compile_rows(data.get("objectives", []))
    candidates = data.get("candidates", [])
    variants = compile_schedules(data.get("schedule_models", []))
    names = list(constants) + [v["id"] for v in variables] + [r["id"] for r, _ in derived]
    require_unique_names(names, "constant/variable/derived names")
    if any(not name.isidentifier() or name in FUNCTIONS for name in names):
        raise ValueError("expression names must be identifiers distinct from helper functions")
    if variants and SCHEDULE_NAMES.intersection(names):
        raise ValueError("schedule metric names are reserved when integrated schedule models are used")
    require_unique_names([r["id"] for r, _ in constraints], "constraint IDs")
    require_unique_names([r["id"] for r, _ in objectives], "objective IDs")
    candidate_keys = []
    for candidate in candidates:
        candidate_id, version = candidate["id"], candidate.get("version")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("candidate IDs must be nonempty strings")
        if version is not None and type(version) not in (str, int):
            raise ValueError(f"{candidate_id}: version must be a string or integer")
        candidate_keys.append((candidate_id, version))
    if len(set(candidate_keys)) != len(candidate_keys):
        raise ValueError("duplicate candidate ID/version pair")
    for var in variables:
        domain = var["values"]
        if not isinstance(domain, list) or not domain:
            raise ValueError(f"empty or non-list domain for {var['id']}")
        if any(type(x) not in (str, bool, int, Fraction) for x in domain):
            raise ValueError(f"domain values must be scalar in {var['id']}")
        if any(in_domain(x, domain[:i]) for i, x in enumerate(domain)):
            raise ValueError(f"duplicate domain values in {var['id']}")
    for row, _ in objectives:
        if row["direction"] not in ("min", "max"):
            raise ValueError(f"invalid objective direction for {row['id']}")
    return constants, variables, derived, constraints, objectives, candidates, variants


def eval_row(row, tree, env):
    try:
        return evaluate(tree, env), None
    except (ValueError, ArithmeticError, TypeError, KeyError, IndexError, AttributeError) as exc:
        return None, f"{row['id']}: {exc}"


def check_rule(row, tree, env):
    check = {"id": row["id"]}
    for key in ("unit", "source", "reason"):
        if key in row:
            check[key] = row[key]
    if "op" not in row:
        check["expr"] = row["expr"]
        value, error = eval_row(row, tree, env)
    else:
        left, left_error = eval_row(row, tree[0], env)
        right, right_error = eval_row(row, tree[1], env)
        check.update(lhs=row["lhs"], rhs=row["rhs"], op=row["op"],
                     actual=left, limit=right)
        error = left_error or right_error
        value = None
        if error is None:
            try:
                if type(left) not in (int, Fraction) or type(right) not in (int, Fraction):
                    raise TypeError("structured numeric comparison requires numeric operands")
                value = NUMERIC_OPERATORS[row["op"]](left, right)
                if row["op"] in ("<=", "<"):
                    check["slack"] = right - left
                elif row["op"] in (">=", ">"):
                    check["slack"] = left - right
                elif row["op"] == "==":
                    check["absolute_difference"] = abs(left - right)
            except (TypeError, ValueError) as exc:
                error = f"{row['id']}: {exc}"
    if error is not None or type(value) is not bool:
        error = error or f"{row['id']}: constraint must evaluate to a boolean"
        check.update(status="unknown", error=error)
    else:
        check["status"] = "pass" if value else "fail"
    return check, error


def check_plan(values, problem):
    constants, variables, derived, constraints, objectives, _, variants = problem
    env = dict(constants)
    failures = []
    errors = []
    checks = []
    computed = {}
    allowed_names = {v["id"] for v in variables}
    extras = sorted(set(values) - allowed_names)
    if extras:
        errors.append(f"unrecognized decision fields: {extras}")

    for var in variables:
        name = var["id"]
        check_id = f"domain:{name}"
        if name not in values:
            checks.append({"id": check_id, "status": "unknown", "reason": "missing value"})
            errors.append(f"missing decision {name}")
            continue
        value = values[name]
        env[name] = value
        ok = in_domain(value, var["values"])
        checks.append({"id": check_id, "value": value, "allowed": var["values"],
                       "unit": var.get("unit"), "source": var.get("source"),
                       "status": "pass" if ok else "fail"})
        if not ok:
            failures.append(check_id)

    for row, tree in derived:
        value, error = eval_row(row, tree, env)
        if error is not None:
            errors.append(error)
        else:
            env[row["id"]] = value
            computed[row["id"]] = value

    schedule_report = None
    if variants:
        schedule_report, metrics, error = integrated_schedule(variants, env)
        if error:
            errors.append(error)
            checks.append({"id": "schedule", "status": "unknown", "error": error})
        else:
            env.update(metrics)
            computed.update(metrics)
            for schedule_check in schedule_report["checks"]:
                check_id = f'schedule:{schedule_check["kind"]}:{schedule_check["id"]}'
                checks.append({**schedule_check, "id": check_id})
                if schedule_check["status"] == "fail":
                    failures.append(check_id)
                elif schedule_check["status"] == "unknown":
                    errors.append(f"{check_id}: unresolved")

    for row, tree in constraints:
        check, error = check_rule(row, tree, env)
        if error is not None:
            errors.append(error)
        elif check["status"] == "fail":
            failures.append(row["id"])
        checks.append(check)

    score = []
    objective_values = {}
    # Compute the preference vector for complete feasible plans only.
    if not failures and not errors:
        for row, tree in objectives:
            value, error = eval_row(row, tree, env)
            if error is not None or type(value) not in (int, Fraction):
                errors.append(error or f"{row['id']}: objective must be numeric")
                continue
            objective_values[row["id"]] = value
            score.append(value if row["direction"] == "min" else -value)
    # A definite failed rule remains a failure even if another check is missing.
    if failures:
        status = "infeasible"
    elif errors:
        status = "indeterminate"
    else:
        status = "feasible"
    report = {
        "values": values, "derived": computed, "constraints": checks,
        "status": status, "violations": failures, "errors": errors,
        "objectives": objective_values,
    }
    if schedule_report is not None:
        report["schedule"] = schedule_report
    return report, tuple(score)


def search(data, top_k, limit, audit_only):
    problem = build_problem(data)
    _, variables, _, _, objectives, candidates, variants = problem
    ids = [var["id"] for var in variables]
    domains = [v["values"] for v in variables]
    combinations = math.prod(map(len, domains))
    audits = []
    for candidate in candidates:
        result, _ = check_plan(candidate["values"], problem)
        result.update(id=candidate["id"], version=candidate.get("version"))
        audits.append(result)

    report = {
        "solver_version": VERSION, "scenario": data.get("scenario"),
        "domain_size": combinations, "candidates": audits,
        "searched": 0, "feasible": 0, "infeasible": 0, "indeterminate": 0,
        "violation_counts": {}, "error_counts": {},
        "complete_enumeration": False, "best_tie_count": None,
        "ranked_by": [r for r, _ in objectives], "top": [],
        "decision_definitions": variables,
        "constants": data.get("constants", {}),
        "constant_sources": data.get("constant_sources", {}),
        "derived_formulas": [r for r, _ in problem[2]],
        "constraint_definitions": [r for r, _ in problem[3]],
        "schedule_model_definitions": data.get("schedule_models", []),
    }
    if audit_only or combinations > limit:
        report["search_status"] = "audit_only" if audit_only else "domain_exceeds_limit"
        return report

    top = []
    failures = Counter()
    errors = Counter()
    best_score = None
    ties = 0
    for order, point in enumerate(itertools.product(*domains)):
        result, score = check_plan(dict(zip(ids, point)), problem)
        report["searched"] += 1
        report[result["status"]] += 1
        failures.update(result["violations"])
        errors.update(result["errors"])
        if result["status"] != "feasible":
            continue
        if best_score is None or score < best_score:
            best_score, ties = score, 1
        elif score == best_score:
            ties += 1
        # Sorted bounded list. Stable domain order breaks output ties, not scientific ties.
        if len(top) < top_k or score < top[-1][0]:
            top.append((score, order, result))
            top.sort(key=lambda item: (item[0], item[1]))
            if len(top) > top_k:
                top.pop()

    report.update(
        violation_counts=dict(failures), error_counts=dict(errors),
        complete_enumeration=True, top=[row[2] for row in top],
        best_tie_count=ties if objectives and best_score is not None else None,
    )
    if errors:
        # Some assignments were not fully evaluated, so a global optimum is uncertified.
        report["search_status"] = "completed_with_errors"
    elif not report["feasible"]:
        report["search_status"] = "no_feasible_assignment"
    elif objectives:
        report["search_status"] = "optimum_found"
    else:
        report["search_status"] = "feasible_assignments_found"
    return report


def to_json_value(value):
    if isinstance(value, Fraction):
        if value.denominator == 1:
            return value.numerator
        return float(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def pointer_parts(pointer):
    if pointer == "":
        return []
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError(f"invalid JSON pointer: {pointer}")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def select_value(document, parts):
    for part in parts:
        if isinstance(document, list):
            if not part.isdecimal() or (len(part) > 1 and part.startswith("0")):
                raise ValueError(f"invalid array index: {part}")
            document = document[int(part)]
        else:
            document = document[part]
    return document


def set_bound_value(model, target, value):
    parts = pointer_parts(target)
    if not parts or parts[0] not in ("constants", "variables", "candidates", "schedule_models"):
        raise ValueError("source binding targets must be under constants, variables, candidates or schedule_models")
    if len(parts) < 2:
        raise ValueError("bind an explicit model value within its parent field")
    parent = select_value(model, parts[:-1])
    if isinstance(parent, list):
        if not parts[-1].isdecimal() or (len(parts[-1]) > 1 and parts[-1].startswith("0")):
            raise ValueError(f"invalid target array index: {parts[-1]}")
        parent[int(parts[-1])] = value
    elif isinstance(parent, dict):
        parent[parts[-1]] = value
    else:
        raise ValueError(f"source binding target has no writable parent: {target}")


def bind_source_values(model, input_root):
    """Read declared original structured facts directly, without retyping values."""
    bindings = model.get("source_bindings", [])
    if not bindings:
        return []
    if input_root is None:
        raise ValueError("source_bindings require --input-root pointing to original case files")
    root = input_root.resolve()
    sources = {}
    targets = []
    resolved = []
    for binding in bindings:
        target = binding["target"]
        parsed_target = pointer_parts(target)
        if any(parsed_target[:len(old)] == old or old[:len(parsed_target)] == parsed_target for old in targets):
            raise ValueError(f"duplicate or overlapping source binding target: {target}")
        targets.append(parsed_target)
        relative = Path(binding["file"])
        path = (root / relative).resolve()
        if relative.is_absolute() or ".." in relative.parts or root not in path.parents or not path.is_file():
            raise ValueError(f"source binding file absent or outside input root: {relative}")
        if path not in sources:
            raw = path.read_bytes()
            source_hash = hashlib.sha256(raw).hexdigest()
            if path.suffix.lower() == ".json":
                document = json.loads(raw.decode("utf-8-sig"), parse_float=Fraction)
            elif path.suffix.lower() in (".csv", ".tsv"):
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    document = list(csv.DictReader(stream, delimiter="\t" if path.suffix.lower() == ".tsv" else ","))
            else:
                raise ValueError(f"structured bindings support JSON, CSV and TSV: {relative}")
            sources[path] = document, source_hash
        document, source_hash = sources[path]
        if "json_pointer" in binding and path.suffix.lower() == ".json":
            value = select_value(document, pointer_parts(binding["json_pointer"]))
            locator = {"json_pointer": binding["json_pointer"]}
        elif "data_row" in binding and "column" in binding and path.suffix.lower() in (".csv", ".tsv"):
            row = binding["data_row"]
            if type(row) is not int or row < 1:
                raise ValueError("CSV data_row must be one-based")
            value = document[row-1][binding["column"]]
            locator = {"data_row": row, "column": binding["column"]}
        else:
            raise ValueError(f"binding locator does not match the source format: {relative}")
        cast = binding.get("type")
        if cast in ("number", "integer"):
            if type(value) not in (int, Fraction, str):
                raise ValueError(f"numeric source binding has invalid type: {target}")
            value = Fraction(value.strip() if isinstance(value, str) else value)
            if cast == "integer":
                if value.denominator != 1:
                    raise ValueError(f"nonintegral source value for {target}")
                value = value.numerator
        elif cast == "string":
            if not isinstance(value, str):
                raise ValueError(f"source value must be a string: {target}")
        elif cast is not None:
            raise ValueError(f"unsupported binding type: {cast}")
        set_bound_value(model, target, value)
        resolved.append({"target": target, "file": relative.as_posix(), "locator": locator,
                         "sha256": source_hash, "value": value})
    return resolved


def compare_plans(before, after):
    """Show changes in decision values, derived quantities and feasibility."""
    changes = {}
    for group in ("values", "derived"):
        left, right = before.get(group, {}), after.get(group, {})
        rows = []
        for key in dict.fromkeys([*left, *right]):
            old, new = left.get(key), right.get(key)
            if key in left and key in right and in_domain(old, [new]):
                continue
            row = {"id": key, "before": old, "after": new,
                   "before_present": key in left, "after_present": key in right}
            if type(old) in (int, Fraction) and type(new) in (int, Fraction):
                row["delta"] = new - old
            rows.append(row)
        changes[group] = rows
    left = {row["id"]: row for row in before["constraints"]}
    right = {row["id"]: row for row in after["constraints"]}
    rule_changes = []
    for key in dict.fromkeys([*left, *right]):
        a, b = left.get(key, {}), right.get(key, {})
        if a != b:
            rule_changes.append({"id": key, "before": a or None, "after": b or None})
    return {
        "before_status": before["status"], "after_status": after["status"],
        "before_violations": before["violations"], "after_violations": after["violations"],
        "changes": changes, "rule_changes": rule_changes,
    }


def compare_scenarios(before_report, after_report):
    def keyed(report):
        return {(row["id"], row.get("version")): row for row in report["candidates"]}
    old, new = keyed(before_report), keyed(after_report)
    matches = []
    for key in old.keys() & new.keys():
        matches.append({"id": key[0], "version": key[1], **compare_plans(old[key], new[key])})
    return {
        "before_scenario": before_report.get("scenario"), "after_scenario": after_report.get("scenario"),
        "comparisons": sorted(matches, key=lambda row: row["id"]),
        "before_only": [list(key) for key in old if key not in new],
        "after_only": [list(key) for key in new if key not in old],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--max-combinations", type=int, default=300000)
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--input-root", type=Path,
                        help="actual input directory for explicitly declared source bindings")
    parser.add_argument("--baseline-report", type=Path,
                        help="compare unchanged candidate IDs/versions across scenarios")
    parser.add_argument("--revise-from",
                        help="ID of the specific original candidate to compare with the best feasible assignment")
    parser.add_argument("--revise-from-version",
                        help="original version if the same ID occurs more than once")
    args = parser.parse_args()
    if args.top < 1 or args.max_combinations < 1:
        parser.error("--top and --max-combinations must be positive")
    raw = args.problem.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8-sig"), parse_float=Fraction)
        bindings = bind_source_values(data, args.input_root)
        report = search(data, args.top, args.max_combinations, args.audit_only)
        if bindings:
            report["resolved_source_bindings"] = bindings
        if args.baseline_report:
            previous = json.loads(args.baseline_report.read_text(encoding="utf-8-sig"),
                                  parse_float=Fraction)
            report["scenario_comparison"] = compare_scenarios(previous, report)
        if args.revise_from:
            matching = [c for c in report["candidates"] if c["id"] == args.revise_from
                        and (args.revise_from_version is None or str(c["version"]) == args.revise_from_version)]
            if len(matching) != 1:
                raise ValueError(f"revision source must resolve to exactly one candidate: {args.revise_from}")
            candidate = matching[0]
            if report["top"]:
                report["revision_comparison"] = {
                    "from_id": candidate["id"], "from_version": candidate["version"],
                    "to": "first reported feasible assignment",
                    **compare_plans(candidate, report["top"][0]),
                }
            else:
                report["revision_comparison"] = {"from_id": candidate["id"], "status": "no_reported_assignment"}
        report["problem_sha256"] = hashlib.sha256(raw).hexdigest()
        serialized = json.dumps(report, ensure_ascii=False, indent=2,
                                default=to_json_value, allow_nan=False)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, SyntaxError, IndexError) as exc:
        print(f"invalid problem: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(serialized + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "search_status", "domain_size", "searched", "feasible", "infeasible",
        "indeterminate", "complete_enumeration", "best_tie_count")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
