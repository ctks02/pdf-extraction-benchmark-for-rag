"""Phase 4: run Docling on the FIRST 10 PAGES of each input (quality benchmark).

Run with: nice -n 19 python run_docling.py
Abort criterion: if a doc averages >30 s/page, log and stop.

Each input PDF is fetched from its EDGAR URL (see inputs.json) to a temp file,
parsed, then deleted.
"""
import json
import os
import time
import traceback

from bench_io import BENCH, fetch_to_temp, load_inputs

MAX_PAGES = 10
ABORT_SPP = 30.0


def main():
    inputs = load_inputs()
    outdir = BENCH / "outputs" / "docling"
    outdir.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    from docling.document_converter import DocumentConverter
    converter = DocumentConverter()
    init_seconds = round(time.monotonic() - t0, 2)
    print(f"converter_init_seconds={init_seconds}")

    timings = []
    aborted = False
    for tf in inputs:
        if aborted:
            break
        label = tf["label"]
        pages_used = min(tf["pages"], MAX_PAGES)
        path = fetch_to_temp(tf["url"])
        t0 = time.monotonic()
        try:
            result = converter.convert(path, page_range=(1, MAX_PAGES))
            text = result.document.export_to_markdown()
            elapsed = time.monotonic() - t0
            (outdir / f"{label}.txt").write_text(text)
            spp = round(elapsed / pages_used, 3)
            rec = {"parser": "docling", "document": label,
                   "pages_parsed": pages_used, "pages_total": tf["pages"],
                   "wall_clock_seconds": round(elapsed, 2),
                   "seconds_per_page": spp, "chars": len(text), "error": None}
            if spp > ABORT_SPP:
                rec["note"] = "too slow for batch processing (>30s/page) — aborting remaining docs"
                aborted = True
        except Exception as e:
            elapsed = time.monotonic() - t0
            rec = {"parser": "docling", "document": label,
                   "pages_parsed": pages_used, "pages_total": tf["pages"],
                   "wall_clock_seconds": round(elapsed, 2),
                   "seconds_per_page": None, "chars": 0,
                   "error": f"{type(e).__name__}: {e}"}
            traceback.print_exc()
        finally:
            os.unlink(path)
        timings.append(rec)
        print(f"docling {label:35s} {rec['wall_clock_seconds']:8.2f}s "
              f"({rec['pages_parsed']}pg) {rec['chars']:8d} chars"
              f"{'  ERROR: ' + rec['error'] if rec['error'] else ''}"
              f"{'  ' + rec.get('note', '') if rec.get('note') else ''}")
    out = {"converter_init_seconds": init_seconds,
           "aborted_too_slow": aborted, "timings": timings}
    (BENCH / "timings_docling.json").write_text(json.dumps(out, indent=2))
    print("Wrote", BENCH / "timings_docling.json")


if __name__ == "__main__":
    main()
