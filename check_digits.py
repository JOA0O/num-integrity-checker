#!/usr/bin/env python3
"""NumIntegrity Checker CLI — Automated Academic Number Distribution & Randomness Forensics.

Examples:
  python check_digits.py "paper.pdf"
  python check_digits.py "manuscripts_folder" -o "./audit_out" --recursive
  python check_digits.py "table1.xlsx" --n-hint 30 --sensitivity strict
  python check_digits.py --paste "12.34 15.67 18.23 ..."
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from numcheck import __version__
from numcheck.charts import render_unit_distribution_chart
from numcheck.extractor import SUPPORTED_EXTS, collect_input_files, extract_document, extract_from_text
from numcheck.pipeline import run_pipeline
from numcheck.reporter import build_excel_report, build_word_report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check_digits.py",
        description="NumIntegrity Checker — Multi-Test Academic Number Distribution & Randomness Forensics Tool",
    )
    p.add_argument("input", nargs="?", help="Input file or folder (PDF, DOCX, XLSX, CSV, TSV, TXT, MD)")
    p.add_argument("--paste", default="", help="Directly pass raw numbers or table text to audit")
    p.add_argument("-o", "--output", default="", help="Output directory (defaults to ./num_audit_out)")
    p.add_argument("-r", "--recursive", action="store_true", help="Recursively scan subfolders")
    p.add_argument("--no-strict-filter", action="store_true", help="Include protocol constants & small prose integers")
    p.add_argument("--n-hint", type=int, default=None, help="Optional sample size N per group for Carlisle/GRIM")
    p.add_argument("--force-grim-n", type=int, default=None, help="Force GRIM integer-mean test at specified sample size N")
    p.add_argument("--sensitivity", choices=["relaxed", "standard", "strict"], default="standard")
    p.add_argument("--n-sim", type=int, default=5000, help="Monte Carlo simulations for exact multinomial p-value (default: 5000)")
    p.add_argument("--seed", type=int, default=20261228, help="Deterministic random seed")
    p.add_argument("--charts", action="store_true", help="Also export standalone PNG distribution charts")
    p.add_argument("--json-only", action="store_true", help="Only export JSON (skip Excel and Word reports)")
    p.add_argument("--version", action="version", version=f"NumIntegrity Checker v{__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.input and not args.paste:
        parser.print_help()
        return 2

    docs = []
    strict_filter = not args.no_strict_filter

    if args.paste:
        docs.append(extract_from_text(args.paste, label="CLI_Paste", strict_filter=strict_filter, n_hint=args.n_hint))
        default_out = Path.cwd() / "num_audit_out"
    else:
        target = Path(args.input).resolve()
        if not target.exists():
            print(f"[ERROR] Input path not found: {target}", file=sys.stderr)
            return 1
        files = collect_input_files(target, recursive=args.recursive)
        if not files:
            print(f"[ERROR] No supported files ({', '.join(sorted(SUPPORTED_EXTS))}) found in: {target}", file=sys.stderr)
            return 1
        for fp in files:
            print(f"[Extract] {fp.name} ...")
            docs.append(extract_document(fp, strict_filter=strict_filter, n_hint=args.n_hint))
        default_out = (target.parent if target.is_file() else target) / "num_audit_out"

    result = run_pipeline(
        docs,
        n_sim=args.n_sim,
        seed=args.seed,
        force_grim_n=args.force_grim_n,
        default_n=args.n_hint,
        sensitivity=args.sensitivity,
        progress_cb=lambda msg: print(f"[Audit] {msg}"),
    )

    out_dir = Path(args.output).resolve() if args.output else default_out
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "数字分布与随机数检测明细.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Saved] JSON  : {json_path}")

    if not args.json_only:
        xlsx_path = build_excel_report(result, out_dir / "文献数字分布与随机数检测明细表.xlsx")
        docx_path = build_word_report(result, out_dir / "文献数字分布与随机数统计取证报告.docx")
        print(f"[Saved] Excel : {xlsx_path}")
        print(f"[Saved] Word  : {docx_path}")

    if args.charts:
        charts_dir = out_dir / "charts"
        for idx, u in enumerate(result.get("units") or []):
            if u["n_numbers"] >= 10:
                safe = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in f"{u['doc_id']}_{u['unit_id']}")[:64]
                cp = render_unit_distribution_chart(u, charts_dir / f"{idx + 1:02d}_{safe}.png")
                print(f"[Saved] Chart : {cp}")

    s = result["summary"]
    print(
        f"\nSummary: docs={s['total_docs']} | units={s['total_units']} | numbers={s['total_numbers']} | "
        f"HIGH={s['HIGH_ANOMALY']} | SUSPICIOUS={s['SUSPICIOUS']} | ROUNDING={s['ROUNDING_BIAS']} | NORMAL={s['NORMAL']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
