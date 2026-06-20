"""Phase 2: run the fast parsers (pdfplumber, pymupdf4llm, camelot hybrid).

Each input PDF is fetched once from its EDGAR URL (see inputs.json) to a temp
file, run through every fast parser, then deleted. Raw output is saved to
outputs/{parser}/{label}.txt and timings to timings_fast.json.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

from bench_io import BENCH, fetch_to_temp, load_inputs


def fmt_table(rows):
    out = []
    for row in rows:
        cells = ["" if c is None else str(c).replace("\n", " ") for c in row]
        out.append(" | ".join(cells))
    return "\n".join(out)


def parse_pdfplumber(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        tables = [table for page in pdf.pages
                  for table in (page.extract_tables() or [])]
    parts = [text]
    if tables:
        parts.append("\n\n=== EXTRACTED TABLES ===\n")
        for i, t in enumerate(tables):
            parts.append(f"\n--- Table {i + 1} ---\n{fmt_table(t)}")
    return "\n".join(parts)


def parse_pymupdf4llm(path):
    import pymupdf4llm
    return pymupdf4llm.to_markdown(path)


def parse_camelot_hybrid(path):
    import pymupdf4llm
    import camelot
    narrative = pymupdf4llm.to_markdown(path)
    tables = camelot.read_pdf(path, pages="all", flavor="lattice")
    if len(tables) == 0:
        tables = camelot.read_pdf(path, pages="all", flavor="stream")
    parts = [narrative]
    if len(tables):
        parts.append("\n\n=== EXTRACTED TABLES (camelot) ===\n")
        for i, t in enumerate(tables):
            rows = t.df.values.tolist()
            parts.append(f"\n--- Table {i + 1} (page {t.page}) ---\n{fmt_table(rows)}")
    return "\n".join(parts)


PARSERS = {
    "pdfplumber": parse_pdfplumber,
    "pymupdf4llm": parse_pymupdf4llm,
    "camelot_pymupdf4llm": parse_camelot_hybrid,
}


def main():
    inputs = load_inputs()
    for parser_name in PARSERS:
        (BENCH / "outputs" / parser_name).mkdir(parents=True, exist_ok=True)

    timings = []
    for tf in inputs:
        label = tf["label"]
        path = fetch_to_temp(tf["url"])
        try:
            for parser_name, fn in PARSERS.items():
                outdir = BENCH / "outputs" / parser_name
                t0 = time.monotonic()
                try:
                    output = fn(path)
                    elapsed = time.monotonic() - t0
                    (outdir / f"{label}.txt").write_text(output)
                    rec = {"parser": parser_name, "document": label,
                           "pages": tf["pages"],
                           "wall_clock_seconds": round(elapsed, 2),
                           "seconds_per_page": round(elapsed / tf["pages"], 3),
                           "chars": len(output), "error": None}
                except Exception as e:
                    elapsed = time.monotonic() - t0
                    rec = {"parser": parser_name, "document": label,
                           "pages": tf["pages"],
                           "wall_clock_seconds": round(elapsed, 2),
                           "seconds_per_page": None, "chars": 0,
                           "error": f"{type(e).__name__}: {e}"}
                    traceback.print_exc()
                timings.append(rec)
                print(f"{parser_name:22s} {label:35s} "
                      f"{rec['wall_clock_seconds']:7.2f}s  {rec['chars']:8d} chars"
                      f"{'  ERROR: ' + rec['error'] if rec['error'] else ''}")
        finally:
            os.unlink(path)
    (BENCH / "timings_fast.json").write_text(json.dumps(timings, indent=2))
    print("\nWrote", BENCH / "timings_fast.json")


if __name__ == "__main__":
    sys.exit(main())
