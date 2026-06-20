"""Phase 3: run Marker on each input. Model load/download timed separately.

Each input PDF is fetched from its EDGAR URL (see inputs.json) to a temp file,
parsed, then deleted.
"""
import json
import os
import time
import traceback

from bench_io import BENCH, fetch_to_temp, load_inputs


def main():
    inputs = load_inputs()
    outdir = BENCH / "outputs" / "marker"
    outdir.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict
    converter = PdfConverter(artifact_dict=create_model_dict())
    model_load_seconds = round(time.monotonic() - t0, 2)
    print(f"model_load_seconds={model_load_seconds} (includes download on first run)")

    timings = []
    for tf in inputs:
        label = tf["label"]
        path = fetch_to_temp(tf["url"])
        t0 = time.monotonic()
        try:
            rendered = converter(path)
            text = rendered.markdown
            elapsed = time.monotonic() - t0
            (outdir / f"{label}.txt").write_text(text)
            rec = {"parser": "marker", "document": label, "pages": tf["pages"],
                   "wall_clock_seconds": round(elapsed, 2),
                   "seconds_per_page": round(elapsed / tf["pages"], 3),
                   "chars": len(text), "error": None}
        except Exception as e:
            elapsed = time.monotonic() - t0
            rec = {"parser": "marker", "document": label, "pages": tf["pages"],
                   "wall_clock_seconds": round(elapsed, 2),
                   "seconds_per_page": None, "chars": 0,
                   "error": f"{type(e).__name__}: {e}"}
            traceback.print_exc()
        finally:
            os.unlink(path)
        timings.append(rec)
        print(f"marker {label:35s} {rec['wall_clock_seconds']:8.2f}s "
              f"{rec['chars']:8d} chars"
              f"{'  ERROR: ' + rec['error'] if rec['error'] else ''}")
    out = {"model_load_seconds": model_load_seconds, "timings": timings}
    (BENCH / "timings_marker.json").write_text(json.dumps(out, indent=2))
    print("Wrote", BENCH / "timings_marker.json")


if __name__ == "__main__":
    main()
