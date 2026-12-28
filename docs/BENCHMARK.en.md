# Benchmark Report (`NumIntegrity-Bench-20`)

**NumIntegrity-Bench-20** is a 100% offline, deterministic, fully reproducible 20-case benchmark suite (`benchmarks/run_benchmark.py`) designed to validate both **high sensitivity to fabricated/anomalous numerical patterns** and **zero false-positive rate on authentic scientific datasets**.

## Summary Metrics

| Metric | Result |
|---|---|
| **Offline Unit Tests** (`tests/test_core.py`) | **12 / 12 passed** (`0.19 s`) |
| **Bench-20 Exact Accuracy** | **20 / 20 (100.0%)** (`0.14 s`) |
| **Anomaly Detection Precision** | **100.0%** |
| **Anomaly Detection Recall** | **100.0%** |
| **Authentic Scientific Data FPR** | **0.0% (0 / 6)** |
| **Benign 0/5 Rounding Separated** | **1 / 1 (`ROUNDING_BIAS`)** |

## Per-Case Evaluation Matrix

| Case ID | Scenario Category | Expected Verdict | Observed Verdict | Risk | Pass |
|---|---|---|---|---:|:---:|
| `B01_genuine_lognormal` | Authentic multi-scale log-normal ($n=180$) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B02_genuine_narrow_temp` | Authentic body temp `36.1–37.8°C` (Scale Gate + Birthday-Paradox Guard) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B03_genuine_monotonic_dose` | Authentic monotonic dose-response curve ($n=64$) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B04_genuine_rct_baseline` | Authentic randomized RCT Table 1 ($8$ vars, $n=40$) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B05_genuine_integer_scores` | Authentic integer Likert scores ($n=12$, GRIM/GRIMMER valid) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B06_genuine_noisy_prose` | Scientific prose (`Fe3O4`, `IL-6`, `37°C`, years, References + valid NHST) | `NORMAL` | `NORMAL` | 0 | PASS |
| `B07_benign_05_rounding` | Clinical 0/5 heaping (~46% on `0`/`5`, remaining 8 digits uniform) | `ROUNDING_BIAS` | `ROUNDING_BIAS` | 15 | PASS |
| `B08_human_terminal_bias` | Human cognitive preference (`{2,3,7,8}` favored, `{0,5,9}` avoided) | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B09_benford_uniform_fake` | Fabricated uniform leading digits across 3 decades (Benford + Mantissa Arc) | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 38 | PASS |
| `B10_gambler_fallacy_seq` | Human pseudo-random alternation + repeat avoidance | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 36 | PASS |
| `B11_poker_excess_distinct` | Excess all-distinct 4-digit hands (Knuth Poker Test) | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 36 | PASS |
| `B12_exact_column_clone` | Identical duplicated table column | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 84 | PASS |
| `B13_constant_shift_clone` | Excel drag-fill shift (`Col B = Col A + 2.35`) | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 48 | PASS |
| `B14_scaled_column_clone` | Linearly scaled fake column (`Col B = 1.18 × Col A`) | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 48 | PASS |
| `B15_uniform_cv_papermill` | Paper-mill fixed ~8% CV across 12 disparate groups | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B16_grim_impossible` | Integer-scale table ($n=7$) with GRIM-impossible means | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B17_grimmer_impossible_sd` | Integer-scale table ($n=8$) with GRIMMER parity-impossible SDs | `HIGH_ANOMALY` / `SUSPICIOUS` | `HIGH_ANOMALY` | 42 | PASS |
| `B18_carlisle_too_similar` | Fabricated RCT Table 1 with excessively similar means ($p_{\text{sim}}<0.001$) | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 92 | PASS |
| `B19_statcheck_decision_err` | Inline NHST `t`/`F` gross decision errors crossing `p = 0.05` | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 42 | PASS |
| `B20_mixed_docx_manuscript` | Full `.docx` with noise + clean Table 1 (`NORMAL`) + shifted-clone Table 2 (`HIGH_ANOMALY`) | `HIGH_ANOMALY` | `HIGH_ANOMALY` | 84 | PASS |

## Reproduce Locally

```bash
python tests/test_core.py
python benchmarks/run_benchmark.py
```
