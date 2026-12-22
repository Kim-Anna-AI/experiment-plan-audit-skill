# Auditable finite-domain search

The helper `scripts/plan_search.py` (v4.0.0) requires Python 3.9+ and uses only the standard library. Use a case-specific model from actual inputs when a reusable finite-domain search saves work. A short direct Python calculation can be faster for simple cases. Keep formula definitions, original units and contract versions traceable to evidence.

## Model and invocation

From the installed skill root (typically `/skills/weekly-skill`):

```sh
python3 /skills/weekly-skill/scripts/plan_search.py /app/work/problem.json --out /app/work/search-report.json --top 10
```

One model represents one resource/price/booking scenario. For revised constraints, preserve the prior model and create a new model using changed terms and original candidate IDs. The case-specific output schema remains the primary interface.

When the case requires a before/after scenario audit, pass the earlier search report with `--baseline-report /app/work/old-report.json` when running the updated model. The updated report compares matching original ID/version pairs, changed quantities, rule values and feasibility; it identifies unmatched pairs. Use comparable units and definitions across scenarios. If the case identifies a specific candidate to revise, add `--revise-from ORIGINAL_ID` and, when multiple versions share that ID, `--revise-from-version ORIGINAL_VERSION`. The report then compares that input candidate with the first reported feasible assignment and exposes numeric deltas and changed constraints. For a true tie use the case-defined tie-break and review the actual final selection. Changes against a previously serialized report inherit its numeric display precision. Reasons for revision and their consequences for science must still be explained with source evidence.

| Field | Meaning |
|---|---|
| scenario | Case/scenario/version identifier. |
| constants | Object with named case values. JSON numbers, strings, booleans, lists and maps can be read in expressions. Use common units and retain their source separately. |
| constant_sources | Optional object keyed by constant name, each with the original value, unit, file/version and locator. Copied into the search report. |
| source_bindings | Optional direct bindings from original JSON/CSV/TSV to model constants, variable domains, candidate fields or schedule values. See below. |
| variables | Ordered list of `{"id":"n","values":[2,3,4],"unit":"samples","source":"file + location"}`. Values must be actual permitted discrete values (numeric, string or boolean). |
| derived | Ordered list of `{"id":"total","expr":"n*unit_cost","unit":"CNY","source":"file + location"}`. Earlier derived values can be used in later formulas. |
| constraints | List of numeric comparisons such as `{"id":"budget","lhs":"total","op":"<=","rhs":"budget_cap","unit":"CNY","source":"file + location"}`, or compound Boolean predicates such as `{"id":"compatible","expr":"method in supported_methods","source":"..." }`. Include separate rows for independent hard limits. |
| objectives | Optional ordered list of `{"id":"cost","expr":"total","direction":"min","source":"case goal + location"}`. Lexicographic numeric objectives, in order, with direction min/max. Encode the given objective and specified tie-breaks exactly. Omit if only feasibility is requested. |
| candidates | Optional list of `{"id":"plan-id","version":"original-version","values":{"n":3}}`. Each ID/version pair is unique; preserve both even if the ID repeats. All decision variables need explicit values. Audit original candidates even when outside the domain. The same formula and constraint definitions are used by audit and enumeration. |
| schedule_models | Optional list of conditional schedule variants, each with `id`, `when` Boolean expression, `source` and a concrete schedule `model`. Each assignment must select exactly one variant. |

Use unique identifiers for variables, constants and derived quantities. Decision names and arithmetic names must be valid Python identifiers. Record original names in the corresponding source descriptions. Use exact numeric JSON values, especially for quantities, price and thresholds.

## Bind actual structured source data directly

When the organizer provides machine-readable input, use `source_bindings` to read the actual values instead of transcribing them twice. The target is a JSON pointer into the calculation model; its parent must exist. The source is a path relative to the actual input root and either an exact JSON pointer or a one-based CSV/TSV data row with a column name. Example:

```json
{
  "constants": {},
  "variables": [{"id":"n","unit":"units"}],
  "source_bindings": [
    {"target":"/constants/cap","file":"resource.json","json_pointer":"/budget"},
    {"target":"/constants/price","file":"prices.csv","data_row":2,"column":"price","type":"number"},
    {"target":"/variables/0/values","file":"case.json","json_pointer":"/allowed_replicates"}
  ]
}
```

Complete the model with derived formulas, constraints, objective and candidates. Run:

```sh
python3 /skills/weekly-skill/scripts/plan_search.py /app/work/problem.json --input-root /input --out /app/work/search-report.json
```

Binding preserves exact original numbers and structures. CSV values are strings by default; use type number/integer when needed for arithmetic. JSON numerical values and arrays are read directly. Do explicit unit conversions in derived formulas, and use the actual row/column and source unit. The report retains resolved source value, locator, target and SHA-256. A missing/invalid binding stops execution; correct it from actual input. Use these bindings only where the original file has unambiguous structured values. PDF/prose evidence must be read in context and scientifically interpreted before encoding a decision.

For a numeric comparison, `lhs` and `rhs` are both expressions, with the measured/calculated prospective quantity on the left and hard contractual limit on the right. Allowed operators: <=, <, >=, >, ==, !=. The report includes actual, limit, operator, source, unit and signed slack for inequalities (upper limit minus actual, or actual minus lower limit), absolute difference for numeric equality, and pass/fail/unknown. A strict inequality at equality fails despite zero slack. Use compound Boolean expressions for logical or categorical rules. Do not provide both `expr` and `lhs/op/rhs` in one row.

Expressions support arithmetic (+, -, *, /, //, %, bounded integer **), comparisons (including in/not in), Boolean operators, conditional expressions, lookup/indexing, list/tuple literals and `ceil`, `floor`, `abs`, `min`, `max`, `sum`, `len`. Strings are supported for category comparisons and indexed constants. Expressions are interpreted by an allowlisted AST; arbitrary code, attributes, imports and side effects are excluded. Use named JSON constants for high-precision decimal values.

## Joint design and booking search

When resource availability depends on the chosen design, include permitted start times/booking choices as decision variables in the same finite domain, and use `schedule_models` to check actual schedules inside every assignment. The input is the schedule schema in [validation.md](validation.md), with any value field replaceable by an object `{"$expr":"..." }` evaluated from the assignment and previously derived quantities. For example:

```json
{
  "id":"one-run",
  "when":"runs == 1",
  "source":"actual contract locator",
  "model":{
    "time_unit":"min",
    "horizon":[0,{"$expr":"booking_end"}],
    "resources":[{"id":"device","capacity":1,"windows":[[0,{"$expr":"booking_end"}]]}],
    "tasks":[
      {"id":"setup","start":0,"duration":{"$expr":"setup_minutes"},"uses":{"device":1}},
      {"id":"read","start":{"$expr":"read_start"},"duration":{"$expr":"units*minutes_per_unit"},"uses":{"device":1},"after":[{"task":"setup"}]}
    ]
  }
}
```

With one unconditional variant, omit when. With several run/layout choices, create mutually exclusive variants representing the actual task lists, and verify exactly one applies per assignment. Include every task's required start and duration, resource capacities/windows and predecessors. If the domain includes inactive start variables for other variants, enforce a canonical sentinel choice for inactive variables or parameterize the layout so counts are not multiplied by irrelevant decisions. Candidate values must preserve actual original starts; an unknown start is an unresolved candidate, not a zero or an automatically revised candidate.

All booking, capacity, precedence and start-domain checks participate as hard constraints before a plan is ranked. A candidate report contains the concrete schedule and its per-task checks, and the computed metrics `schedule_start`, `schedule_end`, `schedule_elapsed`, `schedule_usage` are available to further numeric rules and objectives (these names are reserved). For example, `schedule_end` can be minimized as a specified tie-break. If instrument time affects price, encode its billable duration using the same decision quantities and booking rules, then check the actual schedule and cost. For case-specific billing that needs computed schedule metrics, express the total directly in a constraint/objective from those metrics or use a case-specific validator. Any unknown schedule or template error prevents a certified optimum. A single numeric optimizer and a separate schedule check after selection would be insufficient whenever another parameter choice is favored by a feasible booking.

## Evidence and interpretation

- `report.candidates` preserves IDs/versions, decisions, computed quantities, per-rule values/thresholds/slack and statuses, violations and errors when using structured comparisons. Domain-invalid candidates still undergo arithmetic and other checks when possible. Missing decision values are reported as unknown. The report includes the original constant, decision, formula and constraint definitions. Include case-specific scientific explanations and actual source locators in the final candidate table.
- `domain_size` is the product of domain lengths. `searched`, feasible/infeasible/indeterminate counts, per-rule violation counts, errors and `complete_enumeration` document actual search coverage. Counts of violations overlap. The candidate list is audited separately from the domain search.
- `top` returns up to --top feasible assignments in objective order. The best vector is first; `best_tie_count` includes all assignments with the same best objective vector. Without an objective there is no certified best assignment. Equal objective vectors are listed in deterministic input-domain order; choose a tie only by a justified case criterion (or record equivalence). Arithmetic and ranking are exact rational calculations; JSON report numbers are serialized as integers or decimal approximations. Keep input formulas for full reproducibility.
- Search status `optimum_found` means every assignment evaluated without errors and objectives were supplied. `no_feasible_assignment` means every explicit assignment failed at least one hard rule with no evaluation errors. `completed_with_errors` requires resolving errors before claiming a proven global optimum or infeasibility. `audit_only` and `domain_exceeds_limit` do not imply exhaustive optimization.
- Default limit is 300,000 assignments. Estimate workload and time; use --max-combinations with a reason when more is tractable, or partition the domain with disjoint exhaustive subsets and reconcile their counts and optima. When a richer solver or schedule simulation is required, preserve explicit cases/constraints in a case-specific script, record its version/command, and independently check its final plan. Avoid replacing multi-resource scheduling by only a total-hours test.
- A helper report is evidence for a prospective decision, not the final scientific plan nor a substitute for required source/scientific checks. Confirm all necessary terms were encoded; a computationally feasible assignment can still be scientifically under-specified.

## Validation

Run an independent recomputation of the winner from original counts and contract terms. Check candidate inputs against original plan files, not just the normalized JSON. Confirm all applicable constraints are represented, including ranges, package rounding, real bookings and dependencies. Where the contract requires a specific external validator or assertions, execute and capture that validation. Record command, model/hash, solver version, completion and observed discrepancies. Distinguish arithmetic/tool errors from scientific unknowns.
