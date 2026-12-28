#!/usr/bin/env python3
"""NumIntegrity-Bench-20 — Public, fully reproducible 20-case statistical forensics benchmark.

Evaluates precision, recall, false-positive rate (FPR), and per-engine accuracy across:
  - 6 authentic / benign scientific datasets (must pass as NORMAL -> 0% FPR)
  - 1 benign 0/5 rounding clinical dataset (must classify as ROUNDING_BIAS, not HIGH_ANOMALY)
  - 13 distinct statistical anomaly & fabrication scenarios covering all 6 engines
    (Terminal Digit bias, Benford/Mantissa Arc, Gambler's Fallacy Runs/Repetition/Poker,
     Exact/Shifted/Scaled Column Clones, Uniform CV, GRIM, GRIMMER, Carlisle-Stouffer,
     statcheck NHST decision errors, and a full mixed-noise DOCX manuscript).
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

import docx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from numcheck.extractor import extract_document, extract_from_text
from numcheck.pipeline import run_pipeline


def _build_cases(tmp_dir: Path) -> list[dict[str, Any]]:
    rng = np.random.default_rng(20261228)
    cases: list[dict[str, Any]] = []

    # B01: Genuine multi-scale log-normal experimental measurements
    vals = rng.lognormal(mean=4.0, sigma=1.9, size=180)
    cases.append({
        "id": "B01_genuine_lognormal",
        "category": "Authentic (Benford + Terminal)",
        "expected": {"NORMAL"},
        "doc": extract_from_text("\n".join(f"{v:.2f}" for v in vals), label="B01"),
    })

    # B02: Genuine narrow-range body temperatures (Benford MUST skip via Scale Gate!)
    temps = rng.normal(36.85, 0.32, size=90)
    cases.append({
        "id": "B02_genuine_narrow_temp",
        "category": "Authentic (Narrow Scale Gate)",
        "expected": {"NORMAL"},
        "doc": extract_from_text("\n".join(f"{v:.2f}" for v in temps), label="B02"),
        "extra_check": lambda u: not u["engines"]["benford"]["applicable_first"],
    })

    # B03: Genuine strictly monotonic dose-response curve with random terminal tails
    base = np.linspace(1.2, 48.5, 64) + rng.uniform(-0.18, 0.18, size=64)
    base = np.sort(base)
    cases.append({
        "id": "B03_genuine_monotonic_dose",
        "category": "Authentic (Monotonic Curve Guard)",
        "expected": {"NORMAL"},
        "doc": extract_from_text("\n".join(f"{v:.2f}" for v in base), label="B03"),
    })

    # B04: Genuine randomized RCT baseline Table 1 (8 vars, n=40 per arm)
    lines = ["Variable,Control (n=40),Treatment (n=40)"]
    for k in range(8):
        mu = 15.0 + k * 8.5
        sd = 2.0 + k * 0.65
        g1 = rng.normal(mu, sd, size=40)
        g2 = rng.normal(mu, sd, size=40)
        lines.append(f"BaselineVar_{k + 1},{g1.mean():.2f} ± {g1.std(ddof=1):.2f},{g2.mean():.2f} ± {g2.std(ddof=1):.2f}")
    cases.append({
        "id": "B04_genuine_rct_baseline",
        "category": "Authentic (RCT Table 1 Baseline)",
        "expected": {"NORMAL"},
        "doc": extract_from_text("\n".join(lines), label="Table 1 Baseline B04"),
    })

    # B05: Genuine integer-scale survey table (GRIM + GRIMMER must pass)
    lines = ["Item,GroupA (n=12),GroupB (n=12)"]
    for k in range(8):
        a = rng.integers(1, 8, size=12)
        b = rng.integers(1, 8, size=12)
        lines.append(f"Score_{k + 1},{a.mean():.2f} ± {a.std(ddof=1):.2f},{b.mean():.2f} ± {b.std(ddof=1):.2f}")
    cases.append({
        "id": "B05_genuine_integer_scores",
        "category": "Authentic (GRIM/GRIMMER Valid)",
        "expected": {"NORMAL"},
        "doc": extract_from_text("\n".join(lines), label="B05"),
    })

    # B06: Realistic noisy scientific prose + valid statcheck NHST
    clean_nums = [f"{rng.uniform(12.0, 95.0):.2f}" for _ in range(48)]
    prose = (
        "In 2024 and 2025, Fe3O4@SiO2 and IL-6/TNF-α levels were measured at 37 °C and pH 7.4 after 24 h and 48 h [1-5, 12]. "
        "See Fig. 2 and Table 1 (Grant No. 12345678; DOI: 10.1000/j.example.2024.015). "
        "Statistical analysis confirmed t(28) = 2.45, p = 0.021 and F(2, 45) = 4.12, p = 0.023. "
        "Observed concentrations: " + ", ".join(clean_nums) + ".\nReferences\n1. Fake 2021, 99.99, 99.99, 99.99.\n"
    )
    cases.append({
        "id": "B06_genuine_noisy_prose",
        "category": "Authentic (Noise Filter + statcheck)",
        "expected": {"NORMAL"},
        "doc": extract_from_text(prose, label="B06"),
    })

    # B07: Benign 0/5 rounding bias (clinical precision rounding)
    r_digits = [0, 5] * 28 + [1, 2, 3, 4, 6, 7, 8, 9] * 8
    rng.shuffle(r_digits)
    cases.append({
        "id": "B07_benign_05_rounding",
        "category": "Benign Rounding (0/5 Heaping)",
        "expected": {"ROUNDING_BIAS"},
        "doc": extract_from_text(
            "\n".join(f"{rng.integers(10, 90)}.{rng.integers(0, 10)}{d}" for d in r_digits), label="B07"
        ),
    })

    # B08: Human cognitive bias on terminal digits ({2,3,7,8} favored, {0,5,9} avoided)
    h_digits = [2, 3, 7, 8] * 20 + [1, 4, 6] * 5 + [0, 5, 9] * 1
    rng.shuffle(h_digits)
    cases.append({
        "id": "B08_human_terminal_bias",
        "category": "Anomaly (Terminal Digit Bias)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text(
            "\n".join(f"{rng.integers(10, 90)}.{rng.integers(0, 10)}{d}" for d in h_digits), label="B08"
        ),
    })

    # B09: Fabricated multi-scale dataset violating Benford's Law (uniform 1..9 leading digits)
    bf_fake = []
    for d in range(1, 10):
        for _ in range(20):
            sc = float(rng.choice([10.0, 100.0, 1000.0]))
            bf_fake.append((d + rng.uniform(0.05, 0.95)) * sc)
    rng.shuffle(bf_fake)
    cases.append({
        "id": "B09_benford_uniform_fake",
        "category": "Anomaly (Benford + Mantissa Arc)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text("\n".join(f"{v:.2f}" for v in bf_fake), label="B09"),
    })

    # B10: Gambler's Fallacy pseudo-random sequence (no repeats + excessive alternation)
    alt_seq = []
    lo_pool = [0, 1, 2, 3, 4]
    hi_pool = [5, 6, 7, 8, 9]
    for i in range(96):
        d = lo_pool[i % 5] if i % 2 == 0 else hi_pool[(i // 2) % 5]
        alt_seq.append(f"{rng.integers(12, 85)}.{rng.integers(0, 10)}{d}")
    cases.append({
        "id": "B10_gambler_fallacy_seq",
        "category": "Anomaly (Sequence / Gambler Fallacy)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text("\n".join(alt_seq), label="B10"),
    })

    # B11: Poker-test failure (humans avoid repeated digits inside every 4-value block)
    poker_seq = []
    for _ in range(25):
        blk = rng.choice(10, size=4, replace=False)  # 100% all-distinct 4-digit hands!
        for d in blk:
            poker_seq.append(f"{rng.integers(15, 75)}.{rng.integers(0, 10)}{int(d)}")
    cases.append({
        "id": "B11_poker_excess_distinct",
        "category": "Anomaly (Poker All-Distinct Bias)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text("\n".join(poker_seq), label="B11"),
    })

    # B12: Exact column clone
    rows12 = ["Sample,Ctrl,TreatA,TreatB"]
    for i in range(12):
        a = round(float(rng.uniform(12.0, 68.0)), 2)
        c = round(float(rng.uniform(12.0, 68.0)), 2)
        rows12.append(f"S{i + 1},{a:.2f},{a:.2f},{c:.2f}")
    cases.append({
        "id": "B12_exact_column_clone",
        "category": "Anomaly (Exact Column Clone)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text("\n".join(rows12), label="B12"),
    })

    # B13: Constant-shift drag-fill column clone (Col B = Col A + 2.35)
    rows13 = ["Sample,Day1,Day7"]
    for i in range(12):
        a = round(float(rng.uniform(10.0, 55.0)), 2)
        rows13.append(f"S{i + 1},{a:.2f},{a + 2.35:.2f}")
    cases.append({
        "id": "B13_constant_shift_clone",
        "category": "Anomaly (Constant-Shift Clone)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text("\n".join(rows13), label="B13"),
    })

    # B14: Linearly scaled fake column (Col B = 1.18 * Col A)
    rows14 = ["Sample,Group1,Group2"]
    for i in range(12):
        a = round(float(rng.uniform(15.0, 80.0)), 2)
        rows14.append(f"S{i + 1},{a:.2f},{a * 1.18:.2f}")
    cases.append({
        "id": "B14_scaled_column_clone",
        "category": "Anomaly (Linear-Scaled Clone)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text("\n".join(rows14), label="B14"),
    })

    # B15: Paper-mill uniform CV (SD artificially ~8.0% of Mean across 12 groups)
    rows15 = ["Group,Value"]
    for i in range(12):
        m = float(rng.uniform(12.0, 140.0))
        sd = m * float(rng.uniform(0.078, 0.082))
        rows15.append(f"G{i + 1},{m:.2f} ± {sd:.2f}")
    cases.append({
        "id": "B15_uniform_cv_papermill",
        "category": "Anomaly (Paper-Mill Uniform CV)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text("\n".join(rows15), label="B15"),
    })

    # B16: GRIM impossible integer-scale table (n = 7)
    rows16 = ["Item,Score (n=7)"]
    for idx, (m_str, sd_str) in enumerate([
        ("3.20", "1.12"), ("4.35", "1.05"), ("2.50", "0.95"),
        ("5.65", "1.20"), ("3.80", "1.10"), ("4.08", "0.88"),
    ]):
        rows16.append(f"Q{idx + 1},{m_str} ± {sd_str}")
    cases.append({
        "id": "B16_grim_impossible",
        "category": "Anomaly (GRIM Granularity)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text("\n".join(rows16), label="B16"),
    })

    # B17: GRIMMER impossible SDs (means valid at n=8, but SDs fail parity/granularity)
    rows17 = ["Item,Score (n=8)"]
    for idx, (m_str, sd_str) in enumerate([
        ("4.50", "0.05"), ("3.50", "0.06"), ("5.50", "0.04"), ("2.50", "0.07"),
    ]):
        rows17.append(f"Q{idx + 1},{m_str} ± {sd_str}")
    cases.append({
        "id": "B17_grimmer_impossible_sd",
        "category": "Anomaly (GRIMMER Variance)",
        "expected": {"HIGH_ANOMALY", "SUSPICIOUS"},
        "doc": extract_from_text("\n".join(rows17), label="B17"),
    })

    # B18: Carlisle-Stouffer excessively similar baseline Table 1 (10 vars, n=35)
    rows18 = ["Variable,Control (n=35),Treatment (n=35)"]
    for k in range(10):
        mu = 25.0 + k * 6.3
        sd = 4.2 + k * 0.4
        rows18.append(f"Var_{k + 1},{mu:.2f} ± {sd:.2f},{mu + 0.02:.2f} ± {sd + 0.01:.2f}")
    cases.append({
        "id": "B18_carlisle_too_similar",
        "category": "Anomaly (Carlisle Too-Similar RCT)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text("\n".join(rows18), label="Table 1 Baseline B18"),
    })

    # B19: statcheck NHST gross decision error
    prose19 = (
        "Comparing cohorts yielded t(30) = 1.12, p = 0.021 and F(2, 42) = 0.85, p < 0.05, "
        "indicating significant improvement."
    )
    cases.append({
        "id": "B19_statcheck_decision_err",
        "category": "Anomaly (statcheck NHST Error)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_from_text(prose19, label="B19"),
    })

    # B20: Realistic DOCX manuscript with 1 clean Table 1 + 1 fabricated Table 2
    docx_path = tmp_dir / "B20_manuscript.docx"
    d = docx.Document()
    d.add_paragraph("Evaluation of Hydrogel Scaffolds in Rabbit Bone Defect Repair")
    d.add_paragraph(
        "Methods: Fe3O4 nanoparticles were cultured at 37 °C with 5% CO2 at pH 7.4 for 24 h [1-4]. "
        "Grant No. 12345678. In 2024, outcomes were compared via t(26) = 2.68, p = 0.013."
    )
    d.add_paragraph("Table 1. Natural measurements across samples")
    t1 = d.add_table(rows=1, cols=3)
    t1.rows[0].cells[0].text = "Sample"
    t1.rows[0].cells[1].text = "Modulus (kPa)"
    t1.rows[0].cells[2].text = "Porosity (%)"
    for i in range(15):
        r = t1.add_row().cells
        r[0].text = f"S{i + 1}"
        r[1].text = f"{rng.uniform(12.0, 88.0):.2f}"
        r[2].text = f"{rng.uniform(55.0, 89.0):.2f}"

    d.add_paragraph("Table 2. Post-treatment biomarkers (with hidden shifted clone)")
    t2 = d.add_table(rows=1, cols=3)
    t2.rows[0].cells[0].text = "Sample"
    t2.rows[0].cells[1].text = "Control"
    t2.rows[0].cells[2].text = "Scaffold"
    for i in range(12):
        v = round(float(rng.uniform(18.0, 74.0)), 2)
        r = t2.add_row().cells
        r[0].text = f"R{i + 1}"
        r[1].text = f"{v:.2f}"
        r[2].text = f"{v + 4.20:.2f}"
    d.add_paragraph("References")
    d.add_paragraph("1. Smith et al. 2023. 11.11 11.11 11.11.")
    d.save(docx_path)

    cases.append({
        "id": "B20_mixed_docx_manuscript",
        "category": "End-to-End DOCX (Isolate Bad Table)",
        "expected": {"HIGH_ANOMALY"},
        "doc": extract_document(docx_path),
        "docx_check": True,
    })

    return cases


def main() -> int:
    t0 = time.time()
    rows_out: list[dict[str, Any]] = []
    passed = 0

    with tempfile.TemporaryDirectory() as td:
        cases = _build_cases(Path(td))
        for c in cases:
            res = run_pipeline([c["doc"]], n_sim=3000, seed=20261228)
            if c.get("docx_check"):
                by_uid = {u["unit_id"]: u for u in res["units"]}
                t1_ok = by_uid["Table 1"]["verdict"] == "NORMAL"
                t2_bad = by_uid["Table 2"]["verdict"] == "HIGH_ANOMALY"
                verdict = by_uid["Table 2"]["verdict"] if (t1_ok and t2_bad) else f"T1={by_uid['Table 1']['verdict']},T2={by_uid['Table 2']['verdict']}"
                ok = t1_ok and t2_bad
                risk = by_uid["Table 2"]["risk_score"]
                summary = f"Table 1={by_uid['Table 1']['verdict']}, Table 2={by_uid['Table 2']['verdict']}"
            else:
                u = res["units"][0]
                verdict = u["verdict"]
                risk = u["risk_score"]
                extra_ok = c["extra_check"](u) if "extra_check" in c else True
                ok = (verdict in c["expected"]) and extra_ok
                summary = u["summary_en"][:140]

            if ok:
                passed += 1
            rows_out.append({
                "id": c["id"],
                "category": c["category"],
                "expected": sorted(c["expected"]),
                "observed": verdict,
                "risk_score": risk,
                "passed": ok,
                "summary": summary,
            })

    total = len(rows_out)
    auth_cases = [r for r in rows_out if r["category"].startswith("Authentic")]
    anom_cases = [r for r in rows_out if r["category"].startswith(("Anomaly", "End-to-End"))]
    fp = sum(1 for r in auth_cases if r["observed"] != "NORMAL")
    tp = sum(1 for r in anom_cases if r["observed"] in ("HIGH_ANOMALY", "SUSPICIOUS"))
    fn = len(anom_cases) - tp

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    fpr = fp / len(auth_cases) if auth_cases else 0.0
    elapsed = round(time.time() - t0, 2)

    report = {
        "benchmark": "NumIntegrity-Bench-20",
        "total_cases": total,
        "exact_passed": passed,
        "accuracy": round(passed / total, 4),
        "anomaly_precision": round(precision, 4),
        "anomaly_recall": round(recall, 4),
        "authentic_fpr": round(fpr, 4),
        "elapsed_sec": elapsed,
        "cases": rows_out,
    }

    out_json = Path(__file__).resolve().parent / "benchmark_results.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n=== NumIntegrity-Bench-20 ({elapsed:.2f}s) ===")
    for r in rows_out:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"  [{mark}] {r['id']:28s} | exp={','.join(r['expected']):22s} | got={r['observed']:14s} | risk={r['risk_score']:3d}")
    print(
        f"\nResult: {passed}/{total} ({passed / total * 100:.1f}%) | "
        f"Precision={precision * 100:.1f}% | Recall={recall * 100:.1f}% | Authentic FPR={fpr * 100:.1f}%"
    )
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
