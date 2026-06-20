"""Shared I/O for the benchmark runners.

The original benchmark ran against local PDF files. This public version fetches
each input from a SEC EDGAR URL (declared in inputs.json) to a temp file at
runtime, parses it, and discards the temp file — so no third-party PDFs are
redistributed in this repo.

SEC requires a descriptive User-Agent on every request. Set SEC_USER_AGENT to
your own "name email" string before running; the default is a placeholder.
"""
import json
import os
import tempfile
import urllib.request
from pathlib import Path

BENCH = Path(__file__).resolve().parent

SEC_USER_AGENT = os.environ.get(
    "SEC_USER_AGENT",
    "pdf-extraction-benchmark-for-rag (set SEC_USER_AGENT to your-name your@email)",
)


def load_inputs():
    """Return the list of resolvable benchmark inputs from inputs.json.

    Entries whose URL is missing or still a TODO placeholder are skipped so the
    runners operate only on documents that actually resolve.
    """
    data = json.loads((BENCH / "inputs.json").read_text())
    inputs = []
    for item in data["inputs"]:
        url = item.get("url", "")
        if not url or url.startswith("TODO"):
            print(f"skipping {item.get('label', '?')}: no resolvable URL (placeholder)")
            continue
        inputs.append(item)
    return inputs


def fetch_to_temp(url: str) -> str:
    """Download `url` to a temp .pdf file and return its path. Caller deletes it."""
    req = urllib.request.Request(url, headers={"User-Agent": SEC_USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    fd, path = tempfile.mkstemp(suffix=".pdf")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path
