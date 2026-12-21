#!/usr/bin/env python3
"""Build a local, locator-preserving evidence index from actual case files."""

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

VERSION = "3.0.0"
TEXT_EXTENSIONS = {".txt", ".md", ".rst", ".log", ".yaml", ".yml", ".py", ".toml", ".xml"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024*1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record(locator, text, **extra):
    return {"locator": locator, "text": text, **extra}


def line_records(text, chunk=20):
    lines = text.splitlines()
    for start in range(0, len(lines), chunk):
        end = min(len(lines), start+chunk)
        yield record({"line_start": start+1, "line_end": end}, "\n".join(lines[start:end]))


def pointer_part(part):
    return str(part).replace("~", "~0").replace("/", "~1")


def json_records(data, pointer=""):
    if isinstance(data, (dict, list)):
        items = data.items() if isinstance(data, dict) else enumerate(data)
        if not data:
            yield record({"json_pointer": pointer}, json.dumps(data, ensure_ascii=False))
        for key, value in items:
            yield from json_records(value, pointer+"/"+pointer_part(key))
    else:
        yield record({"json_pointer": pointer}, pointer+" = "+json.dumps(data, ensure_ascii=False),
                     value=data)


def pdf_records(path):
    warnings = []
    pdf_command = shutil.which("pdftotext")
    if pdf_command:
        try:
            process = subprocess.run([pdf_command, "-layout", "-enc", "UTF-8", str(path), "-"],
                                     capture_output=True, timeout=90, check=True)
            text = process.stdout.decode("utf-8", errors="replace")
            pages = text.split("\f")
            if pages and not pages[-1].strip():
                pages.pop()
            rows = [record({"pdf_page": i+1}, page, needs_visual_review=len(page.strip()) < 80)
                    for i, page in enumerate(pages)]
            if rows:
                return "pdftotext-layout", rows, warnings
        except (OSError, subprocess.SubprocessError) as exc:
            warnings.append(f"pdftotext: {exc}")
    try:
        import pymupdf
        with pymupdf.open(path) as document:
            rows = []
            for page in document:
                text = page.get_text(sort=True)
                rows.append(record({"pdf_page": page.number+1}, text,
                                   needs_visual_review=len(text.strip()) < 80))
        return "pymupdf", rows, warnings
    except (ImportError, OSError, RuntimeError) as exc:
        warnings.append(f"pymupdf: {exc}")
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        rows = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            rows.append(record({"pdf_page": i+1}, text,
                               needs_visual_review=len(text.strip()) < 80))
        return "pypdf", rows, warnings
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        warnings.append(f"pypdf: {exc}")
    return "unavailable", [], warnings


def xlsx_records(path):
    try:
        import openpyxl
    except ImportError:
        return "unavailable", [], ["openpyxl unavailable; open the actual workbook with an available tool"]
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False)
    rows = []
    try:
        for sheet in workbook:
            for row in sheet.iter_rows():
                values = [f"{cell.column_letter}={cell.value}" for cell in row
                          if cell.value is not None and hasattr(cell, "column_letter")]
                if values:
                    row_index = next(cell.row for cell in row if hasattr(cell, "row"))
                    rows.append(record({"sheet": sheet.title, "row": row_index}, " | ".join(values)))
    finally:
        workbook.close()
    return "openpyxl-formulas-visible", rows, []


def docx_records(path):
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    rows = []
    for index, paragraph in enumerate(root.findall(".//w:p", ns), 1):
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
        if text.strip():
            rows.append(record({"paragraph_including_tables": index}, text))
    return "docx-xml", rows, ["Verify table structure and layout in the original document when relevant."]


def extract(path):
    extension = path.suffix.lower()
    if extension == ".pdf":
        return pdf_records(path)
    if extension == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return "json-pointer", json_records(data), []
    if extension in (".csv", ".tsv"):
        rows = []
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter="\t" if extension == ".tsv" else ",")
            for i, row in enumerate(reader, 1):
                rows.append(record({"data_row": i, "ending_line": reader.line_num},
                                   " | ".join(f"{key}={value}" for key, value in row.items()),
                                   values=row))
        return "delimited-rows", rows, []
    if extension == ".xlsx":
        return xlsx_records(path)
    if extension == ".docx":
        return docx_records(path)
    if extension in TEXT_EXTENSIONS:
        return "text-lines", line_records(path.read_text(encoding="utf-8-sig")), []
    return "unavailable", [], ["Inspect the actual file with the appropriate available tool."]


def snippet(text, query, width=250):
    position = text.casefold().find(query.casefold())
    if position < 0:
        return None
    start, end = max(0, position-width), min(len(text), position+len(query)+width)
    return text[start:end].strip()


def build_index(root, output, queries, hits_per_query, max_records):
    if output == root or root in output.parents:
        raise ValueError("source index output directory must be outside the input tree")
    output.mkdir(parents=True, exist_ok=True)
    inventory = []
    query_results = {query: [] for query in queries}
    total = 0
    with (output/"records.jsonl").open("w", encoding="utf-8") as stream:
        for path in sorted(root.rglob("*")):
            if path.is_symlink() or not path.is_file() or root not in path.resolve().parents:
                continue
            relative = path.relative_to(root).as_posix()
            file_info = {"file": relative, "bytes": path.stat().st_size, "sha256": sha256(path)}
            index_count = 0
            warnings = []
            try:
                method, rows, warnings = extract(path)
                for row in rows:
                    if index_count >= max_records:
                        warnings.append("record limit reached; file only partially indexed")
                        break
                    row["file"] = relative
                    stream.write(json.dumps(row, ensure_ascii=False)+"\n")
                    index_count += 1
                    if row.get("needs_visual_review"):
                        warnings.append(f"PDF page {row['locator']['pdf_page']} has sparse extracted text; render/OCR")
                    for q, hits in query_results.items():
                        if len(hits) >= hits_per_query:
                            continue
                        excerpt = snippet(row["text"], q)
                        if excerpt is not None:
                            hits.append({"file": relative, "locator": row["locator"], "excerpt": excerpt})
                status = "indexed" if method != "unavailable" and index_count else "unavailable_or_empty"
                if warnings and index_count:
                    status = "review_required"
            except Exception as exc:
                method, status = "failed", "extraction_failed"
                warnings.append(f"{type(exc).__name__}: {exc}")
            file_info.update(method=method, status=status, records=index_count, warnings=warnings)
            inventory.append(file_info)
            total += index_count
    result = {"version": VERSION, "files": inventory, "records": total,
              "query_hits": query_results,
              "scope": "Search aid. PDF pages are physical page indices (1-based); confirm table layout, actual values and printed page numbers in the source."}
    (output/"index.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--query", action="append", default=[])
    parser.add_argument("--hits", type=int, default=8)
    parser.add_argument("--max-records-per-file", type=int, default=20000)
    args = parser.parse_args()
    if args.hits < 1 or args.max_records_per_file < 1:
        parser.error("limits must be positive")
    try:
        source = args.input.resolve()
        if not source.is_dir():
            raise ValueError("input must be the actual input directory")
        report = build_index(source, args.out.resolve(), args.query, args.hits, args.max_records_per_file)
    except (OSError, ValueError) as exc:
        print(f"source index error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"files": len(report["files"]), "records": report["records"],
                      "review_required": sum(f["status"] != "indexed" for f in report["files"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
