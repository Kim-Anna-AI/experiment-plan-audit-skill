# Scientific design and review

Use the actual question and supplied materials to fill these checks. The case may require a particular domain-specific output and takes precedence over these suggested record shapes.

## 1. Source and constraint ledger

For every decision-critical fact, capture a short record such as:

| Field | Meaning |
|---|---|
| evidence_id | Stable ID for cross-reference |
| source | Exact file name/version or citation from supplied material |
| locator | PDF page (physical page and printed number if different), section, table/figure/row or JSON pointer, sheet/cell |
| observation | Relevant fact or concise faithful description |
| value / units | Source numeric/text value, with conversion separately recorded |
| role | scientific evidence, organizer contract, derived value, assumption, missing |
| use / limitation | Why it matters, applicable scope and uncertainty |

Read methods for the actual experimental system, controls, doses, conditions, readouts and measurement calibration. Check whether a source reports a general mechanism, the particular assay, instrument support, or only a result under its original conditions. A published condition can motivate a prospective choice without proving its success under the organizer's new scenario. A supplied hypothetical inventory/price/booking rule is binding for the planning arithmetic but is not an actual lab booking or vendor quote. For conflicting sources, report the difference and use the contract's precedence or explicitly unresolved status.

For source extraction use a decision-first map. List the source facts needed for the actual primary endpoint, control roles, required parameter ranges, candidate/domain values, quantities and resource caps; then locate each fact in original files. When a table has separate dose/time/condition columns, verify the row and experimental group in context. Record a calculation's operands with their individual source locations. Cite the organizer material as a planning contract and the original article as scientific evidence; if a necessary source value cannot be read, record the missing value/locator and the specific decision affected. Keep the relevant exact values in structured evidence.

## 2. Interpretable experiment

- Phrase a directional or comparative hypothesis grounded in the material; define what observation would support it and what would falsify or leave it unresolved. Separate primary and secondary endpoints.
- Experimental unit is the smallest independently assigned/intervened unit. Identify repeated reads, technical replicates, subsampling and independent biological/material batches. Compute effective independent sample size, even if the number of reads/wells is much greater. Do not silently claim statistical power without justified effect/variance and the appropriate design.
- For each factor give levels or domain, units, handling/timing, operational definition and measurement method. For each endpoint specify instrument/readout, calibration, units, normalization, usable range, measurement time and acceptance rule.
- Controls serve distinct purposes: a baseline/untreated or vehicle-matched comparison isolates the intended contrast; blank/background and negative controls check contamination/background; an appropriate positive/reference control verifies assay responsiveness or instrument suitability. Include only biologically/physically appropriate controls and explain each. Preserve them during optimization unless the contract permits a scientifically justified replacement.
- Manage nuisances such as sample preparation/batch, operator, temperature, position, instrument and run order. Where appropriate, randomize within blocks, keep paired observations linked, balance across sessions/plates, use reproducible allocation and blind measurement/analysis. Explicitly identify residual confounding or unidentifiable interactions.
- Prespecify comparison, effect/decision threshold, normalization, treatment of missing, excluded or failed runs, repeat policy and analysis at the independent-unit level. A failed positive control may invalidate a run even if the sample's readout looks plausible.

Make the decision chain inspectable as rows of `hypothesis or contrast | independent unit | manipulation + levels | control + confound excluded | endpoint/readout + unit | source/protocol parameter | QC/acceptance | analysis and inference`. Each scientific constraint must link to a design row and an actual source or explicit planning assumption. For example, if a source reports a response only in a particular preparation or instrument readout, state which condition must be reproduced for an interpretable comparison. If a revised condition uses another method, identify the required bridging/calibration control or limit the inference to what that new method measures.

For protocols with screening and confirmation stages, preserve independent discovery/validation units, specify the gate and the allowable transition between phases, and separate prospective selection from observed future outcomes. For quantitative readouts, specify blank correction/calibration and linear/usable range when grounded in the source. For destructive sampling or repeated time points, identify the independent unit and whether samples can be paired. For optimization, preserve all interactions needed for the stated inference; a narrower factor domain or omitted contrast changes what can be claimed. The exact case may require other domain-specific checks; determine these from the source.

Write outcome interpretation before data collection: primary QC valid and expected contrast observed; primary QC valid and contrast absent/opposite; QC failed or observations inconclusive. Provide the planned action and the scientific conclusion allowed in each branch. Avoid ungrounded universal sample sizes or thresholds; record source-defined quantitative criteria, or mark the proposed decision rule for expert confirmation.

## 3. Constraint arithmetic and feasibility

Build a ledger starting from the exact proposed plan, including all groups, controls, independent replicates, technical repeats, time points, standards, blanks, QC, losses/overage and repeats when specified. Do not assume an omitted term is zero.

| Check | Method |
|---|---|
| Count reconciliation | Derive total units, runs/loadings and aliquots from the design; handle shared controls exactly once at their true batch level. |
| Material | Per-step consumption × actual repetitions + fixed/overage quantities; convert to common units; distinguish usable inventory, dead volume and expired/unavailable stock. |
| Cost | Round packages/orders up to real lot sizes (and minimum order when applicable); include all required line items, fixed and per-run charges, and case-specified billing rounding. Report currency and scenario/version. |
| Equipment | Confirm actual equipment model or stipulated ID, compatible measurement range, physical sample/reagent limits, calibration/uncertainty, full group/plate capacity and required consumables. Record an unavailable or unverified dependency. |
| Schedule | Account for booking windows, durations, setup/cleanup, loading, idle time, incubation, swaps and allowed parallelism at actual throughput. Use start/end times with resource IDs; check resource overlaps, ordering, capacity per session, calendar horizon and booking boundary. Distinguish elapsed time, hands-on time and billed instrument time. |
| Domain | Check each chosen setting in the exact discrete set or allowed interval in its stated unit. Do not round a forbidden value into the domain. |
| Coupling | Include dependencies such as required control count per batch, exclusive consumables, incompatible conditions, shared resources, valid parameter combinations and dependencies between process steps. |
| Budget and slack | Compute actual totals, cap − total for upper limits, total − minimum for lower limits. Expose each violation magnitude even when another condition already fails. |

For purchasing, explicitly distinguish demand, existing usable stock, shortage, size per order/pack, ordered count, acquired quantity, remaining stock and cost. A common rule when stated is `shortage=max(0,demand-usable_stock)`, `packs=ceil(shortage/pack_size)`, and `cost=packs*pack_price`; incorporate taxes, minimum orders, tiering, wastage and billing exactly as the actual contract specifies. Each control, repeated read and fixed setup charge must be counted at the appropriate recurrence level. Reconcile nominal working volume, dead volume and stock consumption in the same units.

For each resource show the actual task/run block interval, capacity, start-end allowed booking and use quantity. Check whether the complete task fits one booking, whether simultaneous tasks share capacity, and whether dependencies (including minimum/maximum waiting times and setup/cleanup) hold. A shared stock, charge or booking should not be counted independently in every candidate component. Use the supplied schedule validator when concrete slots can be extracted.

Candidate ledger row example (schematic): `scenario | plan_id | version | constraint_id | source | expression | actual | operator | threshold | units | signed_slack | status`. Separate one hard limit per row; identical constraint IDs across comparable plans make differences inspectable. Reject plans that violate hard requirements before any scoring. For a revised plan, rerun every affected comparison, not only the violated row.

Compare all supplied plan versions independently before selecting the revision. A candidate can satisfy its aggregate budget and fail a specific booking window or control requirement. Do not average constraints or trade a hard limit for a better objective. Re-evaluate costs/time/controls after every change. If a constraint is unresolved, mark feasibility conditional until evidence resolves it.

## 4. Revision, interpretation and risks

Use a before/after table with candidate/version, old and new values/units, reason linked to violated constraint or objective, numerical deltas, impact on controls/measurement and conclusion scope. Prefer changes that retain the hypothesis, adequate independent comparisons and mandatory controls, then optimize the case-defined objective. Quantify tradeoffs between feasible alternatives. If scope is reduced (levels removed, fewer units, alternate endpoint), explain what inference is lost and preserve the most valuable interpretable comparison possible within the contract.

For the final plan give step-specific resource, quantity, timing/dependency and parameter, plus checkpoint and decision. Connect risks to actual materials and causal failure modes. A useful risk row includes failure mode, signal/trigger, prevention, diagnostic action, stop/repeat/revise criterion, allowed fallback and residual impact. Address relevant contamination, instrument saturation/drift, missing samples, control failure, lost booking, budget/capacity conflict and reproducibility.

Specify prerequisite safety/ethics/equipment and specialist confirmation items. Distinguish approval-required actions from preparatory planning. Stay within the source and available tools; do not invent a safety range, consent status or formal approval.

## 5. Review checklist

- Literal case ID, output-contract names/types, artifact paths, source locators and plan IDs/versions match input.
- All three supplied candidates audited when present, with numeric feasibility and reasons, plus revised selection and search coverage.
- Final settings and all intermediate conversions reproducible from source terms and calculations. Validate exact boundary values, rounding and selected plan independently.
- Hypothesis, variables, controls, equipment/materials, time/cost, parameter range, QC/decision and risk/exception all connect to the chosen plan.
- Explicit treatment of unknowns, failed checks, unavailable resources and confirmation items with honest status.
- No measured outcome, approval or benchmark score asserted without actual evidence.
