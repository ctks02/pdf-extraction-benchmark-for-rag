# PDF Extraction Benchmark for RAG

**Which PDF parser should you put in front of a retrieval pipeline — and can you prove it?**

Most RAG systems are evaluated at the retrieval and generation layers. The layer
underneath — turning a PDF into text a retriever can index — is usually chosen on
vibes: someone picks `pymupdf` or a shiny ML parser, the chunks "look fine," and
nobody measures it again. But extraction is the **upstream bottleneck for
grounding**: if a parser scrambles a financial table or drops a section, no amount
of reranking or prompt engineering recovers the lost information. Every retrieval
and generation metric inherits that error silently.

This repo benchmarks five extraction approaches on born-digital financial PDFs,
scores them with an LLM judge across complexity tiers, and weighs quality against
speed and install footprint. The headline result: on clean, single-column
financial documents, the **cheapest pure-Python parser wins**, and the heavyweight
ML parsers add ~29–95× cost for *no* quality gain — and in some cases worse tables.

## Parsers compared

| Parser | Type | Notes |
|---|---|---|
| **pdfplumber** | pure Python | text + `extract_tables()` |
| **pymupdf4llm** | pure Python | PyMuPDF → Markdown |
| **camelot + pymupdf4llm** | pure Python | pymupdf4llm narrative + Camelot tables (lattice→stream) |
| **docling** | ML (layout models) | CPU torch; first 10 pages only |
| **marker** | ML (OCR + layout) | CPU torch; ~1.4 GB model cache |

## Methodology

- **Documents:** born-digital financial PDFs spanning complexity tiers — a short
  single-page filing, a mid-length document, and long, table-heavy filings. The
  published run scored 6 documents (1–12 pages).
- **LLM-as-judge:** each parser's output is scored 0–3 by `claude-haiku-4-5` on
  four dimensions — *structure preservation, table accuracy, reading order,
  completeness* (`run_judge.py`).
- **Table-focused pass:** the primary judge only sees the first 3000 chars, which
  on a long filing is all narrative — it never reaches a table. A second pass
  (`run_judge_tables.py`) windows the output around a known financial table and
  scores table fidelity *only*. This is the decisive tie-breaker.
- **Performance:** wall-clock seconds/page per parser (`timings_*.json`) and
  installed disk footprint (`install_sizes_mb.json`).

## Results (published run)

### Primary pass — first 3000 chars

| Parser | Structure | Tables | Reading order | Completeness | Avg |
|---|---|---|---|---|---|
| pdfplumber | 2.67 | 3.00 | 3.00 | 2.17 | **2.71** |
| marker | 3.00 | 3.00 | 3.00 | 1.83 | **2.71** |
| docling | 3.00 | 3.00 | 3.00 | 1.83 | **2.71** |
| pymupdf4llm | 3.00 | 2.83 | 3.00 | 1.83 | 2.67 |
| camelot+pymupdf4llm | 2.83 | 2.50 | 2.83 | 1.67 | 2.46 |

The first 3000 chars of the long results documents are entirely narrative, so this
pass never shows the judge a financial table, and completeness is depressed across
the board (the judge sees a truncated sample). It's a near-tie — which is exactly
why the table-focused pass matters.

### Table-focused pass — income-statement window, complex docs only

| Parser | Doc A | Doc B | Avg |
|---|---|---|---|
| **pdfplumber** | **3** | **3** | **3.0** |
| marker | 1 | 2 | 1.5 |
| docling | 1 | 2 | 1.5 |
| pymupdf4llm | 2 | 1 | 1.5 |
| camelot+pymupdf4llm | 2 | 1 | 1.5 |

This is the decisive result, confirmed by manual inspection:

- **pdfplumber** emits plain-text rows (`<line-item label> $ <val> $ <val> <chg>`) plus
  `extract_tables()` output — label↔value association fully intact on both docs.
- **pymupdf4llm** collapses the entire income statement into a few Markdown cells
  with `<br>`-joined contents — all labels in one cell, all values in another.
  Association destroyed.
- **camelot (stream fallback)** missed the income statement entirely; lattice found
  0 tables. The hybrid inherits pymupdf4llm's broken table for the row that matters.
- **docling** keeps rows but merges value columns (`306 $`, `275 11`) — recoverable
  but wrong boundaries.
- **marker** produces real Markdown tables; good on one doc, loses header/`$`-column
  alignment on the other.

### Speed

| Parser | Avg s/page | Notes |
|---|---|---|
| pdfplumber | **0.26** | pure Python, no ML deps |
| camelot+pymupdf4llm | 1.80 | runs pymupdf4llm + Camelot per doc |
| pymupdf4llm | 2.00 | |
| docling | 7.62 | first 10 pages only, `nice -n 19` |
| marker | 24.60 | CPU torch; +~99 s model load, ~1.4 GB model cache |

### Install footprint

`pdfplumber` (~0.4 MB) and `pymupdf4llm` (~0.5 MB over PyMuPDF's ~64 MB) are
negligible. The ML parsers pull `torch` (~752 MB), `opencv` (~146 MB), `scipy`
(~141 MB), `transformers` (~108 MB), plus model caches — a venv goes from ~0.9 GB
to ~2.6 GB before model downloads. See `install_sizes_mb.json`.

## Verdict

**Keep pdfplumber for born-digital, single-column financial PDFs.** It ties the ML
parsers on the overall judge sample, is the *only* parser scoring 3/3 on both
table-heavy documents in the table-focused pass, and is ~8× faster than pymupdf4llm
and ~95× faster than marker with zero ML dependencies.

The heavyweight parsers (marker, docling) earn their cost only when the corpus gains
**scanned PDFs, multi-column layouts, or image-based documents** where OCR/layout
models actually do work pure-Python extractors can't. Avoid pymupdf4llm for any
table-bearing financial document — its Markdown table rendering destroys
label↔value association on these PDFs.

## How to reproduce

> **Note:** the published results above were scored on a separate set of
> born-digital filings that are not redistributed here. `inputs.json` provides
> equivalent public SEC EDGAR documents so the methodology runs end-to-end —
> re-running reproduces the *comparison*, not the exact scores in the tables
> above (different source documents).

The committed `results.json` (and `judge_scores*.json`, `timings_*.json`) is the
**published run**. To re-run the methodology on public documents:

1. **Inputs.** `inputs.json` maps complexity tiers (`short` / `mid` / `complex`) to
   public **SEC EDGAR** filing URLs. The runners fetch each URL to a temp file at
   runtime and parse it — no third-party PDFs are redistributed in this repo.
   (SEC requires a descriptive User-Agent: set `SEC_USER_AGENT="your-name your@email"`.)
2. **Install.** `pip install -r requirements.txt` (Camelot also needs Ghostscript on
   `PATH`; marker downloads ~1.4 GB of models on first run).
3. **Run the parsers** (each writes `outputs/{parser}/{label}.txt` + `timings_*.json`):
   ```bash
   python run_fast_parsers.py     # pdfplumber, pymupdf4llm, camelot hybrid
   nice -n 19 python run_docling.py
   python run_marker.py
   ```
4. **Judge** (needs an Anthropic API key in the environment — never hardcoded):
   ```bash
   export ANTHROPIC_API_KEY=sk-ant-...
   python run_judge.py            # 4-dimension scoring → judge_scores.json
   python run_judge_tables.py     # table-focused pass → judge_scores_tables.json
   ```
   Judge spend is tracked in a local `.api_spend.json` and hard-capped at $2.
5. **Aggregate:** `python build_results.py` merges timings + scores into
   `results.json` and prints the summary table.

## Files

| File | What |
|---|---|
| `run_fast_parsers.py`, `run_docling.py`, `run_marker.py` | parser runners |
| `run_judge.py`, `run_judge_tables.py` | LLM-as-judge scoring |
| `build_results.py` | merge timings + scores → `results.json` |
| `inputs.json` | tier → EDGAR URL map (reproduction inputs) |
| `bench_io.py` | fetch-to-temp + input loading helpers |
| `results.json` | published per-(parser, doc) scores + performance + summary |
| `judge_scores.json`, `judge_scores_tables.json` | raw judge outputs |
| `timings_fast.json`, `timings_docling.json`, `timings_marker.json` | per-parser timings |
| `install_sizes_mb.json` | installed package sizes |

## License

MIT — see `LICENSE`.
