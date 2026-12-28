# Usage Guide

## 1. Windows Standalone Desktop App (Recommended)

Download `NumIntegrityChecker-v1.0.0-win64.exe` from [GitHub Releases](https://github.com/JOA0O/num-integrity-checker/releases) and double-click to launch the frameless Windows 11 Fluent UI (~1.6 s cold start, 100% offline):

- **Manuscript Audit**: Drag & drop any `.pdf`, `.docx`, `.xlsx`, `.csv`, `.tsv`, `.txt`, or `.md` file or folder, optionally specify a group sample size `n`, and click **Run 6-Engine Audit**.
- **Quick Self-Test**: Paste raw columns from Excel, CSV/Markdown tables, `Mean ± SD` pairs, or Results text for instant (<100 ms) interactive charts, or try the 5 built-in presets.
- **Headless CLI via EXE**:
  ```powershell
  .\NumIntegrityChecker-v1.0.0-win64.exe --cli "manuscript.pdf" -o ".\audit_out" --charts
  ```

## 2. Python CLI Flags

```bash
python check_digits.py <file_or_folder> [options]
python check_digits.py --paste "12.34 15.67 ..." [options]
```

| Flag | Description | Default |
|---|---|---|
| `-o, --output DIR` | Output directory for Excel, Word, JSON, and charts | `<input>/num_audit_out` |
| `-r, --recursive` | Recursively scan subfolders | Off |
| `--n-hint INT` | Group sample size $N$ hint for Carlisle / GRIM | Auto-parsed from headers |
| `--force-grim-n INT` | Force GRIM/GRIMMER integer check at specified $N$ | Off |
| `--sensitivity {relaxed,standard,strict}` | Anomaly scoring sensitivity | `standard` |
| `--no-strict-filter` | Include lab protocol constants (`37°C`, `24h`) and small prose integers | Strict filter ON |
| `--n-sim INT` | Monte Carlo draws for exact multinomial $p$-value | `5000` |
| `--charts` | Also save standalone high-DPI PNG distribution charts | Off |
| `--json-only` | Export JSON only (skip Excel & Word reports) | Off |

## 3. Deliverables Schema

- **5-Sheet Color-Coded Excel (`.xlsx`)**:
  1. `检测总览` — Executive KPIs and per-document verdicts
  2. `单元评估明细` — Per-table/sheet/body verdicts, risk scores, and engine stats
  3. `数字分布频率表` — Terminal-digit (`0–9`), Benford 1st (`1–9`), and Benford 2nd (`0–9`) frequency tables
  4. `异常证据与统计自洽` — Column clones/shifts, GRIM/GRIMMER failures, uniform CV, Carlisle, and `statcheck` NHST mismatches
  5. `噪声过滤审计台账` — Auditable log of every excluded year, citation, DOI, chemical formula, and protocol constant
- **Illustrated Word Report (`.docx`)**: Executive summary, unit verdict table, high-DPI dual-panel Terminal Digit + Benford PNG charts, and non-accusatory benign-cause self-check guidance.
- **Full JSON (`.json`)**: Machine-readable structured output for downstream scripts or UI reload.

## 4. Build Windows EXE from Source

```bash
pip install -r requirements.txt pyinstaller
cd frontend && npm install && npm run build && cd ..
pyinstaller --noconfirm --clean NumIntegrityChecker.spec
```
