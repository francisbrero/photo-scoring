"""Build the offline report from the saved public benchmark counts."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).parent


def render(data: dict) -> str:
    template = (HERE / "report.template.html").read_text(encoding="utf-8")
    comparisons = (HERE / "comparisons.mjs").read_text(encoding="utf-8")
    # Keep this builder usable with only the Python standard library.
    fixed = HERE.parents[1] / "photo_score" / "triage" / "_twelve.json"
    records = fixed.read_bytes().replace(b"\r\n", b"\n")
    if (
        sha256(records).hexdigest()
        != fixed.with_suffix(".sha256").read_text(encoding="ascii").strip()
    ):
        raise ValueError("The fixed travel comparison changed.")
    template = template.replace(
        "__TWELVE__", records.decode().strip().replace("<", r"\u003c")
    )
    for token, name in (
        ("__TRAVEL__", "editor"),
        ("__RESERVE__", "reserve"),
        ("__CONTENDERS__", "contender"),
        ("__VISUAL__", "visual"),
        ("__OPENING__", "opening"),
        ("__COVERAGE__", "coverage"),
        ("__HISTORY__", "history"),
    ):
        rows = (HERE / f"{name}-results.json").read_text(encoding="utf-8").strip()
        template = template.replace(token, rows.replace("<", r"\u003c"))
    payload = json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return template.replace("__COMPARISONS__", comparisons).replace(
        "__BENCHMARK__", payload.replace("<", r"\u003c")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.suffix.lower() != ".html" or args.out.is_symlink():
        parser.error("Choose an HTML file for the report.")
    data = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(data), encoding="utf-8")
