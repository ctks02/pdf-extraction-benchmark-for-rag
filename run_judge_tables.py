"""Phase 5 supplement: table-focused judging.

The primary pass scores only the first 3000 chars of each output, which on a
long, table-heavy filing is all narrative — the judge never sees a financial
table. This pass extracts a 3000-char window around the income statement (the
`table_anchor` string declared on the relevant inputs.json entries) from each
parser's output and has claude-haiku-4-5 score table_accuracy only. Written to
judge_scores_tables.json; spend appended to the local .api_spend.json.

The Anthropic API key is read only from the environment (ANTHROPIC_API_KEY).
"""
import json
import os
import re
import time
from pathlib import Path

import anthropic

from bench_io import load_inputs

BENCH = Path(__file__).resolve().parent
SPEND_LOG = BENCH / ".api_spend.json"
JUDGE_MODEL = "claude-haiku-4-5"

PROMPT = """You are evaluating financial-table extraction quality for a RAG pipeline.
The source PDF contains a dense financial table (e.g. a consolidated income
statement or an executive compensation table) anchored at the heading or row
label "{anchor}", with multiple labelled rows and several numeric value columns.

Parser: {parser_name}

Extracted region around that table (3000 chars):
{output_sample}

Score 0-3 on table_accuracy ONLY: can each row label be correctly associated
with its numeric values and column headers? 3 = rows/columns fully intact;
2 = minor merging but values recoverable; 1 = labels and values present but
association largely lost; 0 = table destroyed or missing.

Return JSON only: {{"table_accuracy": N, "reasoning": "one or two sentences"}}"""


def log_spend(in_tok, out_tok):
    data = (json.loads(SPEND_LOG.read_text())
            if SPEND_LOG.exists() else {"calls": [], "est_total_usd": 0.0})
    cost = in_tok / 1e6 * 1.0 + out_tok / 1e6 * 5.0
    data["calls"].append({"model": JUDGE_MODEL, "in": in_tok, "out": out_tok,
                          "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                          "purpose": "pdf_benchmark_table_judge"})
    data["est_total_usd"] = round(data["est_total_usd"] + cost, 4)
    SPEND_LOG.write_text(json.dumps(data))


def table_window(text: str, anchor: str) -> str:
    i = text.find(anchor)
    if i == -1:
        return ""
    start = max(0, i - 200)
    return text[start:start + 3000]


def main():
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    # only inputs that declare a table_anchor participate in this pass
    targets = [(i["label"], i["table_anchor"])
               for i in load_inputs() if i.get("table_anchor")]
    results = []
    for pdir in sorted(d for d in (BENCH / "outputs").iterdir() if d.is_dir()):
        for doc, anchor in targets:
            f = pdir / f"{doc}.txt"
            if not f.exists():
                continue
            sample = table_window(f.read_text(), anchor)
            if not sample:
                results.append({"parser": pdir.name, "document": doc,
                                "table_accuracy": 0,
                                "reasoning": "income statement anchor not found in output"})
                print(f"{pdir.name:22s} {doc:30s} table=0 (anchor missing)")
                continue
            msg = client.messages.create(
                model=JUDGE_MODEL, max_tokens=300,
                messages=[{"role": "user", "content": PROMPT.format(
                    parser_name=pdir.name, anchor=anchor, output_sample=sample)}])
            log_spend(msg.usage.input_tokens, msg.usage.output_tokens)
            m = re.search(r"\{.*\}", msg.content[0].text, re.DOTALL)
            scores = json.loads(m.group(0))
            results.append({"parser": pdir.name, "document": doc, **scores})
            print(f"{pdir.name:22s} {doc:30s} table={scores['table_accuracy']}")
            time.sleep(1)
    (BENCH / "judge_scores_tables.json").write_text(json.dumps(results, indent=2))
    print("Wrote judge_scores_tables.json")


if __name__ == "__main__":
    main()
