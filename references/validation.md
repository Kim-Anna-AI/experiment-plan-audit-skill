# Schedule and deliverable verification

Both tools use Python 3.9+ standard library. Read the actual case and map every required scientific, numeric and structural check before using the tools. They verify explicit inputs, and can miss a requirement that was never encoded.

## 1. Check real booking windows and dependencies

Create a JSON schedule model for an actual candidate or revised plan. Use one numeric time scale (for example minutes from the start of the experimental day), and record the origin and conversion from the contract's original absolute time or day/session labels. Task durations must include or explicitly depend on required preparation, setup, washing, transfer, waiting and cleanup. Represent multiple resources with their actual allowed booking windows and capacities.

| Field | Meaning |
|---|---|
| scenario, time_unit | Candidate/version plus scenario and common time unit. |
| horizon | Optional `[start,end]` planning horizon. Omit only when no separate total horizon is supplied. |
| resources | List with `id`, positive numeric `capacity`, and `windows` as `[[start,end],...]`. Optional source gives the actual material locator. An empty window list means unavailable; missing windows are unknown. |
| tasks | List with `id`, positive `duration`, `start` (if known), and `uses` mapping resource IDs to positive quantities. A task without a resource requirement uses an empty map. |
| after | Optional task-level list `[{"task":"predecessor","min_lag":0,"max_lag":30}]`. Minimum lag defaults to zero; max_lag is optional. Lag is between predecessor's end and this task's start. |
| start_options | Optional task-level list of **permitted** discrete start values. If both start and start_options are present, start is the input candidate and the domain is available for revision. Use a singleton fixed domain (start alone) for immovable tasks/bookings. |

Audit the supplied complete assignment:

```sh
python3 /skills/weekly-skill/scripts/schedule_audit.py /app/work/schedule.json --out /app/work/schedule-report.json
```

The audit checks actual start/end and horizon; task occupancy wholly contained in a resource booking; individual and simultaneous capacity; all predecessor lags; and membership in explicit start domains. It uses half-open intervals [start,end), so an instrument released at t can be used immediately at t if the case allows. A task must fit inside one stated booking window. Merge adjacent windows only if the actual booking contract explicitly permits uninterrupted occupancy. Represent prebooked intervals as fixed tasks consuming capacity when that is how the input describes availability.

It also reports busy union time, capacity × occupied time and peak load per resource. Determine billable time using the real billing rule (these quantities are not necessarily invoiced time). If the case provides variable capacity, discontinuous tasks, calendar-day rules or other special constraints outside this model, encode the actual rule in case-specific validation.

If earliest finish is a valid objective or tie-break for the supplied case and all allowed starts can be listed, run:

```sh
python3 /skills/weekly-skill/scripts/schedule_audit.py /app/work/schedule.json --out /app/work/schedule-report.json --search-earliest-finish
```

The finite start-time search evaluates complete assignments; it reports coverage, failed rule counts, feasible options count, earliest-finishing schedule and ties. The start-time search limit is 50,000 combinations by default. Missing starts or unknown windows prevent certification. Do not claim a global scientific optimum from the scheduling objective alone. If schedules affect which experimental settings are feasible, include scheduling in the evaluation of every setting capable of attaining the best objective and provide evidence of coverage.

## 2. Inspect the case contract

```sh
python3 /skills/weekly-skill/scripts/contract_check.py --case /input/case.json --inspect --out /app/work/contract-inventory.json
```

The inventory reports exact input paths/sizes, case ID, literal output_contract and machine-recognized field pointers. Read task.md and the actual case as well, including prose requirements. Build a short checklist in the work directory from all explicit output requirements, using JSON Pointer paths (RFC 6901 style). Pointers beginning with / refer to object keys; escape a slash within a key as ~1 and a tilde as ~0. Array positions use zero-based indices. The contract's exact field names and statuses prevail.

Example normalized checklist shape, with fictional field names and numbers to illustrate the interface:

```json
{
  "coverage_note": "Mapped from case.json output_contract and task.md; checked all requested paths.",
  "fields": [
    {"pointer": "/candidate_evaluations", "type": "array", "minItems": 3},
    {"pointer": "/selected_plan/total_cost", "type": "number", "equal_to": {"file": "search-report.json", "pointer": "/top/0/derived/cost"}},
    {"pointer": "/selected_plan/plan_id", "type": "string", "nonempty": true},
    {"pointer": "/status", "type": "string", "enum": ["complete", "partial"]}
  ],
  "artifacts": [
    {"path": "candidate-comparison.csv", "type": "csv", "columns": ["id","version","status"], "min_rows": 3},
    {"path": "search-report.json", "type": "json"}
  ]
}
```

Field assertions support required (defaults true), type, nonempty, enum, equals/const, numeric min/max, string pattern, lengths and array item counts. `equal_to` checks equality to a JSON value in an actual supporting artifact relative to result.json's directory. Artifact entries check existence, nonzero size, JSON/CSV/text parseability, named CSV columns and minimum data rows where requested. If a supporting report must stay outside the final artifact set, assert independently with the original case validator or normalized expected value instead. Use numeric equality only for quantities that should be identical; if a case defines a tolerance, use its actual tolerance in a separate numeric assertion.

```sh
python3 /skills/weekly-skill/scripts/contract_check.py --case /input/case.json --result /app/output/result.json --checklist /app/work/output-checklist.json --out /app/work/contract-report.json
```

Exit code 0 means structural and mapped checks pass, 1 means a failure, 2 means malformed input or tool failure, and 3 means unresolved schema coverage. The checker recognizes standard required/properties/items JSON schema forms and explicit required_fields lists. Some contracts use narrative specifications, case-specific files or advanced JSON schema features. The report lists unsupported schema keywords and missing coverage; review them manually or with the actual case validator. Do not misstate a partial check as a full one.

## 3. Required validation and independent numerical review

Maintain an acceptance checklist with each explicit case requirement, source or validator command, the output location, observed status and discrepancy if any. If the case provides executable validation, run it on the actual completed artifacts with its original arguments and record return code and output. Repair any mismatch and rerun the validator. Validate exact versions/IDs and every required hard bound from the original plan and contracts. For critical totals and selection, cross-check independently from source counts, rates, package sizes, windows/units, and compare to the submitted result and the candidate table. Preserve source locators, executable models and validation evidence in the requested deliverables.
