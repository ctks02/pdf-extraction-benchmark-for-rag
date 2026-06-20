"""Phase 5: LLM-as-judge scoring of parser outputs with claude-haiku-4-5.

Scores each (parser, document) output file in outputs/ on 4 dimensions (0-3)
and writes judge_scores.json. Spend is tracked in a local .api_spend.json and
hard-capped: the benchmark stops if its own spend exceeds $2.

The Anthropic API key is read only from the environment (ANTHROPIC_API_KEY);
it is never hardcoded or written anywhere.
"""
import json
import os
import re
import time
from pathlib import Path

import anthropic

BENCH = Path(__file__).resolve().parent
SPEND_LOG = BENCH / ".api_spend.json"
JUDGE_MODEL = "claude-haiku-4-5"
BENCH_SPEND_CAP = 2.0
# haiku 4.5 pricing: $1/M input, $5/M output
IN_RATE, OUT_RATE = 1.0, 5.0

PROMPT = """You are evaluating PDF parsing quality for financial document RAG pipelines.

Document type: {doc_type}
Parser: {parser_name}

Parsed output (first 3000 chars):
{output_sample}

Score 0-3 on each dimension:
- structure_preservation: are headings and sections correctly identified?
- table_accuracy: are financial tables extracted with rows/columns intact?
- reading_order: is text in correct sequence with no scrambling?
- completeness: is content complete with nothing missing or truncated?

Return JSON only:
{{
  "structure_preservation": N,
  "table_accuracy": N,
  "reading_order": N,
  "completeness": N,
  "reasoning": "one sentence per dimension"
}}"""

bench_spend = 0.0


def log_spend(in_tok: int, out_tok: int):
    global bench_spend
    data = (json.loads(SPEND_LOG.read_text())
            if SPEND_LOG.exists() else {"calls": [], "est_total_usd": 0.0})
    cost = in_tok / 1e6 * IN_RATE + out_tok / 1e6 * OUT_RATE
    bench_spend += cost
    data["calls"].append({"model": JUDGE_MODEL, "in": in_tok, "out": out_tok,
                          "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                          "purpose": "pdf_benchmark_judge"})
    data["est_total_usd"] = round(data["est_total_usd"] + cost, 4)
    SPEND_LOG.write_text(json.dumps(data))
    if bench_spend > BENCH_SPEND_CAP:
        raise RuntimeError(f"Benchmark spend cap exceeded: ${bench_spend:.2f}")


def judge(client, parser_name: str, sample: str) -> dict:
    msg = client.messages.create(
        model=JUDGE_MODEL, max_tokens=400,
        messages=[{"role": "user", "content": PROMPT.format(
            doc_type="financial_filing", parser_name=parser_name,
            output_sample=sample)}])
    log_spend(msg.usage.input_tokens, msg.usage.output_tokens)
    text = msg.content[0].text
    m = re.search(r"\{.*\}", text, re.DOTALL)
    return json.loads(m.group(0))


def main():
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    results = []
    parser_dirs = sorted(d for d in (BENCH / "outputs").iterdir() if d.is_dir())
    for pdir in parser_dirs:
        for f in sorted(pdir.glob("*.txt")):
            sample = f.read_text()[:3000]
            for attempt in range(3):
                try:
                    scores = judge(client, pdir.name, sample)
                    break
                except (json.JSONDecodeError, anthropic.APIError) as e:
                    if attempt == 2:
                        scores = {"error": str(e)}
                    time.sleep(5 * (attempt + 1))
            dims = ["structure_preservation", "table_accuracy",
                    "reading_order", "completeness"]
            if all(d in scores for d in dims):
                scores["avg"] = round(sum(scores[d] for d in dims) / 4, 2)
            results.append({"parser": pdir.name, "document": f.stem,
                            "scores": scores})
            print(f"{pdir.name:22s} {f.stem:35s} avg={scores.get('avg', 'ERR')}")
    (BENCH / "judge_scores.json").write_text(json.dumps(results, indent=2))
    print(f"\nWrote judge_scores.json — benchmark judge spend ${bench_spend:.3f}")


if __name__ == "__main__":
    main()
