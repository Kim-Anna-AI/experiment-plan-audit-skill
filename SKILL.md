---
name: experiment-plan-audit
description: Generate or revise source-grounded experimental plans with hypotheses, controls, candidate audits, finite-domain resource optimization and verified deliverables. Use when research materials, scientific constraints, budgets or bookings determine which design is feasible.
---

# Experimental plan generation and revision

Deliver the actual case's scientifically interpretable, numerically feasible prospective plan and proof of selection. Prioritize real calculations, exact requested artifacts and the supplied validator.

## 1. Read requirements and source facts

In Harbor read `/input/case.json`, the supplied task.md, input files and validation instructions. Work in `/app/work`, write final artifacts in `/app/output`, including `result.json` with original `case_id`. Installed Skill path is `/skills/weekly-skill`.

Identify literal output field names/types, artifact names, original candidate IDs/versions, scenarios, objective/tie-break and every explicit hard limit. Inspect relevant original paper methods, tables/figures and candidate/resource contracts. Record decision-critical values, units, exact file/page/table/row or JSON pointer, and whether each is scientific source evidence or prospective organizer contract. Verify PDF table alignment; render/OCR unreadable relevant pages. Flag specific missing facts and affected decisions.

## 2. Calculate the scientific design and revision

- **Science:** State a falsifiable hypothesis and measurable comparison, intervention/levels, independent experimental unit, independent and technical repeat counts, operational measurement/units, calibration/QC and controls. For each control give the confound tested, purpose, recurrence/count, and failure criteria. Link settings, procedure and readout to actual source evidence. Prespecify analysis and interpretation for positive, negative or failed-QC outcomes. Keep required controls and contrasts in revisions.
- **Audit:** Evaluate every supplied candidate ID/version (including invalid candidates) under each requested scenario using identical scenario-specific formulas. For each hard rule provide actual value, operator, limit, unit, margin/violation, pass/fail/unknown and source. Check required sample/group/control counts, volumes/stock, package and purchasing rounding, itemized cost, resource capacity, actual booking windows, start/end times, overlap/dependencies, feasible parameters and valid scientific readout. Include all applicable terms. Compare original and revised scenarios.
- **Optimize:** Enumerate the actual finite allowed combinations in code, including time/resource choices when they affect feasibility. Apply every hard limit before the organizer's exact objective and tie-break; retain domain size, examined/feasible counts, objective and winner/alternatives. Report incomplete search or unresolved constraints honestly. Explain revision deltas, tradeoffs and attainable inference. One short script reading original JSON/CSV and asserting actual requirements is often the fastest approach. The bundled solver can bind original source values directly and jointly search bookings where helpful.

See [scientific design and risk review](references/planning.md) or [solver](references/solver.md) for details when needed.

## 3. Deliver the case output as early as possible

Use the literal case schema and filenames (all required fields, nested types, original IDs, statuses). Write the substantive candidate comparison and selected plan when computed, then refine. The plan should specify equipment/materials, concrete quantities, independent sample/condition layout, controls, steps, parameter units/ranges, itemized budget, timing and bookings, decision/QC rule, original-to-revised values and reasons, quantitative and scientific tradeoffs, and sources. For relevant failure modes state measurable trigger, stop/repeat/revise decision, allowed fallback and residual impact. Specify safety/ethics/equipment/availability confirmation and uncertainty. Never invent future results, safety approval or unsupported parameters.

## 4. Validate the actual delivery

Run supplied case validators with original arguments as soon as relevant artifacts exist. Fix mismatches and rerun; record observed command, exit code, outputs, and corrections. Independently recompute decisive counts, cost, schedule and hard-limit assertions from original inputs and reconcile the final JSON/tables. Check exact paths, IDs, versions, types, units, sources and required fields. If any check is unresolved, report the affected scope and honest status. In the 900 s/64-request Harbor budget, complete and save the core case calculations early; reserve time for real validation. Avoid repeated optional tool calls when the same requirement is already verified.

## Select helpers when they save work

Python 3.9+ standard library supports these scripts; optional PDF/workbook extraction uses available utilities. The case-specific program/validator is valid too.

| Helper | Use |
|---|---|
| [plan_search.py](scripts/plan_search.py) | Numeric margins, exact finite enumeration, original JSON/CSV bindings via `--input-root /input`, candidate/ scenario comparison and joint schedule feasibility. [Model format](references/solver.md). |
| [schedule_audit.py](scripts/schedule_audit.py) | Audit concrete schedules and finite start options. [Schedule format](references/validation.md). |
| [source_index.py](scripts/source_index.py) | Find source locators in long/multiple documents; direct read for simple inputs. [Evidence guide](references/evidence.md). |
| [evidence_check.py](scripts/evidence_check.py) | Verify independently transcribed source facts or recompute decisive quantities against result.json. [Evidence guide](references/evidence.md). |
| [contract_check.py](scripts/contract_check.py) | Check actual field/format/artifact requirements and cross-file values when the case validator lacks those checks. [Validation guide](references/validation.md). |

[Fictional invocation examples](examples/README.md) demonstrate interfaces. The actual source and acceptance contract govern every case.
