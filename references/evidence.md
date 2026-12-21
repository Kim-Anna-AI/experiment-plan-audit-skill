# Fast source discovery and independent proof

Use actual files from the case; a title, domain label or file name does not establish its scientific contents. Preserve original file names and versions.

## Source index

```sh
python3 /skills/weekly-skill/scripts/source_index.py --input /input --out /app/work/source-index --query "control" --query "budget"
```

Choose queries from the real task/method, such as actual chemical/assay names, units, sample preparation, equipment model, replicate, booking, price, resource and threshold. The tool records every indexed source's path, bytes, SHA-256, extraction method and warnings in index.json. records.jsonl contains source text with physical PDF page, JSON pointer, delimited file data row, workbook sheet/row, paragraph or line range. Inspect relevant records, then read the original source around each match. Query hits expose a limited number of excerpts; a missing hit does not prove absence.

PDF text uses an installed pdftotext layout extractor or available Python PDF library (no package installation required). A page with little extracted text must be visually rendered and read, or OCR'd with available tools. Confirm table/figure legends and units in the actual page. For spreadsheets, inspect cell formulas and cached/actual values where relevant. Unsupported or partially indexed materials are flagged for manual inspection; index text never establishes a scientific claim by itself.

## Evidence ledger and independent recomputation

For critical numeric decisions, transcribe raw source terms separately from the normalized search model. Using the same solver-derived number twice is only an output consistency check. Use the original data file, quantity, address and unit for each fact. For PDF or prose use a short exact excerpt and page/line locator, then verify the intended scientific interpretation.

Create a work-directory JSON model:

```json
{
  "facts":[
    {"id":"cap","file":"actual-constraints.json","locator":{"json_pointer":"/budget/cap"},"value":100,"unit":"CNY"},
    {"id":"pack_price","file":"actual-prices.csv","locator":{"data_row":2,"column":"price"},"value":20,"unit":"CNY/pack"},
    {"id":"pack_size","file":"actual-prices.csv","locator":{"data_row":2,"column":"package_size"},"value":5,"unit":"units/pack"}
  ],
  "calculations":[
    {"id":"demand","expr":"12","expected":12,"unit":"units"},
    {"id":"packs","expr":"ceil(demand/pack_size)","unit":"packs"},
    {"id":"cost","expr":"packs*pack_price","result_pointer":"/selected_plan/cost","unit":"CNY"},
    {"id":"affordable","expr":"cost <= cap","expected":true}
  ]
}
```

Names, numbers and paths here are illustrative. CSV/TSV data_row is one-based excluding the header; JSON pointers use RFC 6901. Structured facts are compared directly against actual source values; numeric strings are parsed as exact decimal values where a numeric fact was specified. A prose fact can include `"quote":"exact excerpt"` and locator such as `{"pdf_page":5}` or `{"line_start":2,"line_end":4}`. Quote matches are labeled text_supported and require domain review because finding the string does not independently prove the meaning of an inferred value. For indexed records the tool checks that the source hash still matches the index.

```sh
python3 /skills/weekly-skill/scripts/evidence_check.py --input /input --model /app/work/evidence-model.json --index /app/work/source-index --result /app/output/result.json --out /app/work/evidence-report.json
```

Each calculation is evaluated on separately checked facts and earlier intermediate calculations. Use explicit expected assertions and result pointers for all high-impact quantities. If a case specifies numeric tolerance, include tolerance and its tolerance_source; otherwise use exact equality. Check candidate and selected values, independent sample count, cost/booking/volume calculations, decision rule and relevant hard constraints. Unavailable operands are unresolved. Exit status 0 indicates checked assertions passed, 1 a mismatch, 2 invalid input, and 3 partial evidence (missing fact or text interpretation still required). Resolve mismatches, annotate scientific interpretation, and preserve the evidence records in the actual required files. This check complements original case-specific validators and scientific reasoning.
