# Experiment Plan Audit · 实验方案生成与优化

An Agent Skill for source-grounded experimental design, candidate comparison, joint resource optimization and validated deliverables. Version 4.0.0.

## Use

Load [SKILL.md](SKILL.md) with an Agent and provide the original research materials, candidate plans, resource contracts and output requirements. The Skill prioritizes the real candidate audit, feasible revision and case-specific validator. It produces a prospective design with hypotheses, variables, controls, parameter limits, resource calculations, booking feasibility, validation evidence and revision records. V4 supports direct binding of actual structured source data and optional reuse of computational tools when they save work.

Python 3.9+ with the standard library supports the computational tools. PDF and workbook indexing uses available optional local extractors. See the [fictional invocation example](examples/README.md) for reproducible commands and expected interface behavior.

## Components

- [Source index and independent source checks](references/evidence.md)
- [Finite-domain design and scheduling optimization](references/solver.md)
- [Scientific design and risk review](references/planning.md)
- [Schedule and deliverable validation](references/validation.md)
- [Submission overview](SUBMISSION.md)

All included demonstration data are fictional training inputs. The Skill obtains real case materials at execution time and records missing evidence, uncertainty and required expert confirmations.
