<p align="center">
  <img src="assets/app-icon.png" width="96" height="96" alt="NumIntegrity Checker App Icon" />
</p>

<h1 align="center">NumIntegrity Checker</h1>

<p align="center">
  <strong>Six-Engine Academic Number Distribution &amp; Randomness Forensics Tool</strong><br/>
  <sub>学术文献数字分布与随机数统计取证自检工具 · Terminal Digits · Benford + Mantissa Arc · Runs/Poker/Gap · Clones · GRIM/GRIMMER · Carlisle + statcheck</sub>
</p>

<p align="center">
  <strong>English</strong> &nbsp;|&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="https://github.com/JOA0O/num-integrity-checker/releases"><img src="https://img.shields.io/badge/release-v1.0.0-0F2942?style=flat-square" alt="Release v1.0.0" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square" alt="Python 3.10+" />
  <a href="docs/BENCHMARK.en.md"><img src="https://img.shields.io/badge/Bench--20_Accuracy-100%25_(20%2F20)-2E7D32?style=flat-square" alt="Benchmark 100%" /></a>
  <a href="docs/BENCHMARK.en.md"><img src="https://img.shields.io/badge/Authentic_FPR-0.0%25-059669?style=flat-square" alt="FPR 0%" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MITNC--1.1-475569?style=flat-square" alt="License: MITNC-1.1" /></a>
</p>

---

**NumIntegrity Checker** is a **100% offline, local-first** statistical forensics and self-checking toolkit for academic authors, peer reviewers, and journal research-integrity teams. Built as the numerical companion to **[Ref Integrity Checker](https://github.com/JOA0O/ref-integrity-checker)**, it parses **PDF**, **Word (`.docx`)**, **Excel (`.xlsx`)**, **CSV/TSV**, **Markdown/TXT**, or direct pasted data—isolating every table and section while stripping scientific text noise—and evaluates numerical distributions across **six complementary open-source-grounded statistical engines** with strict anti-false-positive guards.

> **中文简介**：面向科研作者投稿前自检与期刊编辑部初筛的 **100% 本地离线** 数字分布取证工具（与 **[Ref Integrity Checker](https://github.com/JOA0O/ref-integrity-checker)** 组成双引擎科研诚信自检套件）。支持 PDF / Word / Excel / CSV / 粘贴数据一键核查，集成 **末位数字均匀性（0/5修约分离）**、**本福特定律 + 尾数弧检验（含跨度门控）**、**行为随机性套件（游程/升降/4位扑克/间隔/重复回避）**、**列克隆/恒定平移检测（含生日悖论基线）**、**恒定 CV + GRIM/GRIMMER**、**Carlisle–Stouffer 基线 + 类 statcheck 统计量回算** 六大引擎，输出 5-Sheet 彩色 Excel、配高清图 Word 报告与免安装 Win11 Fluent 桌面软件。完整中文说明请查看 **[README.zh-CN.md](README.zh-CN.md)**。

---

## System Architecture

![NumIntegrity Checker Architecture](docs/architecture.en.svg)

---

## Six Forensic Engines & Open-Source Foundations

| Engine | Core Statistical Tests | Open-Source / Literature Basis | Built-in Anti-False-Positive Guard |
|---|---|---|---|
| **E1. Terminal Digit Forensics** | Exact Monte Carlo multinomial $\chi^2$ (5,000 draws), Normalized Shannon Entropy, Cognitive Bias (`{2,3,7,8}` vs `{0,5,9}`), 0/5 Heaping Ratio | Mosimann et al. (1995); Bolland et al. (2016) | Separates benign **`ROUNDING_BIAS`** (0/5 heaping with uniform remaining 8 digits) from non-0/5 bias; excludes quantized small-$N$ integer means (e.g. $k/12$) |
| **E2. Benford's Law + Mantissa Arc** | 1st-Digit (`1–9`), 2nd-Digit (`0–9`), First-Two Digits (`10–99`), finite-sample Nigrini MAD, Kuiper $V$, **Mantissa Arc $L^2$** (Rayleigh $p$), Summation share | `benford.analysis` (Cinelli); `pybenford`; Nigrini (2012) | **Strict Order-of-Magnitude Gate**: auto-skips narrow ranges (temp, pH, bounded `%`, Likert `1–10`) instead of raising false alarms |
| **E3. Sequence Randomness Suite** | Terminal-digit Wald–Wolfowitz Runs, Knuth **Runs Up-and-Down**, **4-Digit Poker Test**, **Gap Dispersion CV**, empirical-marginal adjacent repeat avoidance, Lag-1 $r$ | NIST SP 800-22; Knuth TAOCP Vol. 2; Nickerson (2002) | Operates on **terminal digits** so legitimate monotonic dose-response / time curves produce **0% false positives** |
| **E4. Duplicate & Column Clone Scan** | Exact multi-decimal collision check + pairwise table scan for **Exact**, **Constant-Shift (`+c`)**, and **Linear-Scale (`×k`)** column clones | Paper-mill Excel drag-fill forensics | **Birthday-Paradox Resolution Guard** subtracts expected collisions in narrow-range variables; skips arithmetic/geometric dose axes |
| **E5. Mean ± SD, CV & GRIM(MER)** | Artificially uniform CV detection, duplicated multi-decimal SDs, exact **GRIM** & **GRIMMER** (sum-of-squares parity + granularity) | `scrutiny` (Jung); `scrutipy`; Brown & Heathers (2017); Anaya (2016) | Auto-triggers GRIM/GRIMMER only on explicit integer-scale labels (or user `--force-grim-n`), accepting both `ddof=0/1` and half-up/half-even rounding |
| **E6. Carlisle–Stouffer + `statcheck`** | Welch $t$ / one-way ANOVA baseline balance via Stouffer's $Z$ + KS test; inline APA NHST recomputation (`t`, `F`, `χ²`, `r`) + P-value Caliper (`[0.04,0.05)` vs `(0.05,0.06]`) | Carlisle (2017); `statcheck` (Nuijten & Epskamp) | Flags **excessively similar** ($p_{\text{sim}} < 0.001$) unconditionally while never misflagging genuine outcome-difference tables |

---

## Benchmark Results (`NumIntegrity-Bench-20`)

Evaluated on **`NumIntegrity-Bench-20`**, a 100% offline, deterministic 20-case public benchmark (`python benchmarks/run_benchmark.py`):

| Metric | Measured Result |
|---|---|
| **Offline Unit Tests** (`tests/test_core.py`) | **12 / 12 passed** (`0.19 s`) |
| **Bench-20 Exact Accuracy** | **20 / 20 (100.0%)** (`0.14 s`) |
| **Anomaly Detection Precision / Recall** | **100.0% / 100.0%** |
| **Authentic Scientific Data False-Positive Rate** | **0.0% (0 / 6)** |
| **Benign 0/5 Clinical Rounding Properly Separated** | **100% (`ROUNDING_BIAS`, not `HIGH_ANOMALY`)** |
| **End-to-End Mixed-Noise DOCX Table Isolation** | **Table 1 = `NORMAL`, Table 2 (shifted clone) = `HIGH_ANOMALY`** |

> Full 20-case evaluation table & reproduction steps: **[Benchmark Report (docs/BENCHMARK.en.md)](docs/BENCHMARK.en.md)** ([中文版](docs/BENCHMARK.md)).

---

## Quick Start

### Option 1: Standalone Windows EXE (No Python Required)
1. Download `NumIntegrityChecker-v1.0.0-win64.exe` from **[GitHub Releases](https://github.com/JOA0O/num-integrity-checker/releases)** (~60.5 MB, 100% offline, ~1.6 s cold start).
2. Double-click to open the Win11 Fluent Desktop UI, drag & drop PDF / DOCX / XLSX / CSV / TXT files or folders, use the **Quick Self-Test Sandbox** (5 built-in presets), or pass `--cli` for headless automation.

### Option 2: Run from Python Source (Windows / macOS / Linux)
```bash
git clone https://github.com/JOA0O/num-integrity-checker.git
cd num-integrity-checker
pip install -r requirements.txt

# Build React UI (once) & launch Modern Win11 Fluent Desktop App
cd frontend && npm install && npm run build && cd ..
python desktop_app.py

# Or launch lightweight Tkinter GUI (no Node.js needed)
python gui_app.py

# Audit a manuscript or folder via CLI
python check_digits.py "path/to/manuscript.pdf"
python check_digits.py "path/to/tables_folder" -o "./audit_out" --recursive --charts

# Instant CLI paste self-test
python check_digits.py --paste "12.34 15.67 18.23 ..."
```

> Full CLI flag reference, deliverable schema, and PyInstaller build guide: **[Usage Guide (docs/USAGE.en.md)](docs/USAGE.en.md)** ([中文版](docs/USAGE.md)).

---

## Non-Accusatory Disclaimer

> Statistical distribution anomalies are **screening signals**, never standalone proof of research misconduct. Legitimate rounding rules, instrument quantization, biological bounds, or derived formulas can produce structured digit patterns. Always verify flagged tables against original unrounded acquisition logs.

## License

Released under the **[MIT + No Capture License (MITNC-1.1)](LICENSE)** — Copyright © 2026 JOA0O.
