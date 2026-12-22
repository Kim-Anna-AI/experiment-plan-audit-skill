# Fictional minimum invocation example

This demonstration is an invented planning scenario to show the interface and arithmetic. All quantities are hypothetical; it contains no official test case, experimental measurements or benchmark result.

## Request and inputs

Design a comparison of two conditions using an independent material unit for each replicate. Each run needs two additional control units. Per-run capacity is 12 units. Choose 2–6 independent units per condition and one or two runs within a 90-minute shared window. One consumable pack provides five units and costs 20 fictional currency units; each run costs 15. Setup takes 10 min per run and processing takes 4 min per unit. Revised maximum budget is 100. Maximize independent replicates per condition, then minimize expense. Assume both conditions can be distributed evenly across runs, with required controls on each run. The synthetic candidates A–C are given in [demo_problem.json](demo_problem.json).

## Invoke

Ask an Agent to apply the Skill to the request. From the Skill directory, create a working directory outside the skill, then run the helpers (POSIX example):

```sh
mkdir -p /tmp/plan-demo
python3 scripts/plan_search.py examples/demo_problem.json --out /tmp/plan-demo/demo_report.json --top 5
python3 scripts/schedule_audit.py examples/demo_schedule.json --out /tmp/plan-demo/demo_schedule_report.json --search-earliest-finish
python3 scripts/contract_check.py --case examples/demo_case.json --inspect --out /tmp/plan-demo/contract-inventory.json
```

The arithmetic helper writes candidate audits and full enumeration. The schedule example checks a deliberately conflicting input start of minute 5 for the 48-minute measurement after a 10-minute setup. It enumerates the three start options, finds two feasible, and selects minute 10 with an end at minute 58. Its input audit identifies both overlapping instrument capacity and a predecessor violation.

To demonstrate a resource revision, copy demo_problem.json to the working directory, set its scenario to the pre-revision scenario and constants.budget_cap to 120. Run plan_search.py on that copy and save a baseline report. Re-run the unchanged revised example at budget 100 with `--baseline-report /tmp/plan-demo/baseline_report.json --revise-from training-B`. Candidate B changes from feasible to infeasible, and the new feasible design costs 35 less and has one fewer independent replicate per condition. This synthetic comparison illustrates how to document a real case's narrowed inference and resource changes.

For the sample interface only, fill a result.json with the fictional case_id, candidate_evaluations (copy the three evaluated candidate records), selected_plan with replicates/cost/minutes from the search report, and truthful status. Then:

```sh
python3 scripts/contract_check.py --case examples/demo_case.json --result /tmp/plan-demo/result.json --checklist examples/demo_checklist.json --out /tmp/plan-demo/contract-report.json
```

The validator checks the original example schema and equality against computed values. All helpers have no packages to install. A real Agent must use the original research question, source evidence and actual output contract to generate its prospective protocol, validation checks and required files.

## Illustrative expected result

| Plan | Independent units/condition | Runs | Total units incl. controls | Cost | Time (min) | Feasibility |
|---|---:|---:|---:|---:|---:|---|
| A v1 | 6 | 1 | 14 | 75 | 66 | Fails capacity, 14 > 12 |
| B v2 | 6 | 2 | 16 | 110 | 84 | Fails budget, 110 > 100 |
| C v3 | 4 | 1 | 10 | 55 | 50 | Feasible |
| Revised | 5 | 1 | 12 | 75 | 58 | Feasible |

Revised has 3 packages × 20 plus 1 run × 15 = 75, 25 remaining budget units, and 32 available minutes. Six independent units per condition cannot meet both the capacity and revised budget for either allowed run count. Five per condition is the highest feasible replication; one run is cheaper than two at equal replication. The scientific comparison still has two conditions with matched handling and two run controls. Any real protocol must identify the concrete assay, the two controls' roles, measurement units, QC/acceptance thresholds, material/safety and expert-confirmation prerequisites from supplied evidence. These are unspecified in the fictional arithmetic demonstration.

## Joint booking and scientific design example (v3)

In [demo_source_contract.json](demo_source_contract.json), the prospective booking ends at minute 50. Choices of replication count and measurement start are both finite; the same device is used for preparation and measurement, with setup completed first. The budget and physical capacity alone would admit five units per condition, but the measurement would end after the booking. [demo_joint_problem.json](demo_joint_problem.json) checks all actual booking constraints during the joint search.

```sh
python3 scripts/source_index.py --input examples --out /tmp/plan-demo/source-index --query "booking_end"
python3 scripts/plan_search.py examples/demo_joint_problem.json --out /tmp/plan-demo/joint-report.json --revise-from training-A
```

Expected fictional interface behavior: nine joint assignments, two feasible. The selected design has four independent units per condition, read start 10, end 50, ten measurement/control units, two packs and total cost 55. Candidate A fails booking (end 58), B fails precedence and resource overlap (read starts before setup ends), and C is feasible with less replication.

For the independent check, produce a synthetic example result.json from the joint report with selected_plan.replicates, cost and minutes, corresponding to the chosen design, cost and schedule_end. The source facts are re-read directly from the fictional source file:

```sh
python3 scripts/evidence_check.py --input examples --index /tmp/plan-demo/source-index --model examples/demo_evidence_model.json --result /tmp/plan-demo/result.json --out /tmp/plan-demo/evidence-report.json
```

The independent model verifies original data values at JSON pointers, domain membership and separately computed cost, finish time, packing, budget, capacity and booking checks. The example is solely a fictional invocation; formal scientific plans must use the actual case sources and output contract.

## Direct source-bound model (v4)

In the same fictional joint example, rather than copying the source's numeric values into the model, use the `source_bindings` interface. This complete reproducible snippet creates a bound copy of the bundled demo model. Run from the Skill root with the work directory created:

```python
import json
from pathlib import Path

model = json.loads(Path("examples/demo_joint_problem.json").read_text())
bindings = []
for name, source in model["constant_sources"].items():
    file, pointer = source.split("#", 1)
    bindings.append({"target": f"/constants/{name}", "file": file, "json_pointer": pointer})
model["constants"] = {}
for index, var in enumerate(model["variables"]):
    file, pointer = var["source"].split("#", 1)
    bindings.append({"target": f"/variables/{index}/values", "file": file, "json_pointer": pointer})
    del var["values"]
model["source_bindings"] = bindings
Path("/tmp/plan-demo/bound_problem.json").write_text(json.dumps(model, indent=2))
```

```sh
python3 scripts/plan_search.py /tmp/plan-demo/bound_problem.json --input-root examples --out /tmp/plan-demo/bound-report.json
```

The actual 12 direct source bindings produce the same nine assignments, two feasible assignments and winning result as the fictional joint example. The report contains source locations and hashes, while inputs such as unit conversions and scientific constraints remain explicit formulas.
