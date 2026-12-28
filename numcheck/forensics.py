"""Six-engine statistical forensics suite for academic number distribution analysis.

Engines:
  1. Terminal Digit Uniformity & 0/5 Heaping vs Human Cognitive Bias (Mosimann / Bolland)
  2. Newcomb-Benford's Law (1st & 2nd Significant Digit) with Order-of-Magnitude Gate (Nigrini)
  3. Sequence Randomness & Human Pseudo-Randomness (Terminal-Digit Runs, Repetition Avoidance, Lag-1 r)
  4. Multi-Decimal Duplicate Collisions & Constant-Shift / Scaled Column Clones
  5. Mean ± SD Consistency, Coefficient of Variation (CV) Uniformity & GRIM Test (Brown & Heathers)
  6. Carlisle-Stouffer Baseline Randomization Test & Reported P-Value Caliper Audit (Carlisle)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import math
import re
from typing import Any, Sequence

import numpy as np

from .stats_math import (
    anova_from_summary,
    binomial_two_tailed_p,
    chi2_sf,
    ks_uniform_test,
    kuiper_discrete_test,
    multinomial_chi2_mc,
    normal_cdf,
    normal_ppf,
    normal_two_tailed_p,
    pearson_corr,
    shannon_entropy_normalized,
)

# Expected Benford probabilities
BENFORD_FIRST_PROBS = [math.log10(1.0 + 1.0 / d) for d in range(1, 10)]
BENFORD_SECOND_PROBS = [
    sum(math.log10(1.0 + 1.0 / (10 * d1 + d2)) for d1 in range(1, 10)) for d2 in range(10)
]
UNIFORM_10_PROBS = [0.1] * 10
UNIFORM_8_PROBS = [0.125] * 8

# Common non-suspicious exact constants to exclude from duplicate collision alarms
COMMON_EXACT_CONSTANTS = {
    0.0, 0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 0.75,
    1.0, 2.0, 5.0, 10.0, 50.0, 100.0,
}

# Explicit integer/discrete scale hints for automatic GRIM/GRIMMER triggering (prevents false alarms on continuous lab vars)
INTEGER_SCALE_HINT_RE = re.compile(
    r"(?:(?<![A-Za-z])(?:scores?|items?|likert|ratings?|scales?|points?|counts?|questions?|VAS|NRS|MMSE|MoCA|GCS)(?![A-Za-z])|"
    r"\bQ\d+\b|评分|得分|分值|量表|题项|次数|例数)",
    re.IGNORECASE,
)
# Physical/continuous units where integer-score GRIM does NOT apply
# Single-letter units (m, g, s, d, h, L, K, V, W, A, J) require explicit unit brackets or numeric prefix to avoid matching words like "Item" or "Score"
CONTINUOUS_UNIT_RE = re.compile(
    r"(?:(?<![A-Za-z])(?:mg|ug|μg|ng|pg|kg|ml|mL|uL|μL|mm|cm|nm|um|μm|km|mol|mM|μM|uM|nM|"
    r"kPa|MPa|Pa|GPa|mmHg|°C|℃|Hz|kHz|MHz|mV|mA|mW|kJ|kcal|"
    r"ms|min|hr|hrs|day|days|wk|mo|yr|ppm|ppb|rpm|U/L|IU/L|g/L|mg/dL|mmol/L|mg/mL|μg/mL|ug/mL)(?![A-Za-z])|"
    r"(?:\(\s*(?:m|g|s|d|h|L|K|V|W|A|J|%)\s*\))|(?:%))",
    re.IGNORECASE,
)

SCI_NUM_RE = re.compile(
    r"^[+-]?(?:(?:\d+(?:\.\d*)?)|(?:\.\d+))(?:[eE][+-]?\d+)?$"
)


@dataclass
class NumberRecord:
    """Single extracted numerical observation with full provenance."""

    raw: str
    value: float
    decimals: int
    sig_digits: str
    first_digit: int | None
    second_digit: int | None
    last_digit: int | None
    source_type: str = "raw_value"
    unit_id: str = "Document"
    col_name: str = ""
    row_idx: int | None = None
    col_idx: int | None = None
    page: int | None = None
    context: str = ""
    measurement_unit: str = ""

    @property
    def is_decimal(self) -> bool:
        return self.decimals > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "value": self.value,
            "decimals": self.decimals,
            "sig_digits": self.sig_digits,
            "first_digit": self.first_digit,
            "second_digit": self.second_digit,
            "last_digit": self.last_digit,
            "source_type": self.source_type,
            "unit_id": self.unit_id,
            "col_name": self.col_name,
            "row_idx": self.row_idx,
            "col_idx": self.col_idx,
            "page": self.page,
            "context": self.context,
            "measurement_unit": self.measurement_unit,
        }


@dataclass
class MeanSDPair:
    """Extracted Mean ± SD (or Mean (SD) / Mean ± SEM) observation."""

    mean_raw: str
    sd_raw: str
    mean: float
    sd: float
    mean_decimals: int
    sd_decimals: int
    is_sem: bool = False
    n_hint: int | None = None
    unit_id: str = "Document"
    row_label: str = ""
    col_name: str = ""
    page: int | None = None
    measurement_unit: str = ""
    context: str = ""

    def to_dict(self) -> dict[str, Any]:
        cv = (self.sd / abs(self.mean)) if abs(self.mean) > 1e-12 else None
        return {
            "mean_raw": self.mean_raw,
            "sd_raw": self.sd_raw,
            "mean": self.mean,
            "sd": self.sd,
            "mean_decimals": self.mean_decimals,
            "sd_decimals": self.sd_decimals,
            "cv": round(cv, 5) if cv is not None else None,
            "is_sem": self.is_sem,
            "n_hint": self.n_hint,
            "unit_id": self.unit_id,
            "row_label": self.row_label,
            "col_name": self.col_name,
            "page": self.page,
            "measurement_unit": self.measurement_unit,
            "context": self.context,
        }


@dataclass
class PValueRecord:
    """Extracted reported p-value."""

    raw: str
    comparator: str  # "=", "<", ">", "<=", ">="
    value: float
    unit_id: str = "Document"
    page: int | None = None
    context: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "comparator": self.comparator,
            "value": self.value,
            "unit_id": self.unit_id,
            "page": self.page,
            "context": self.context,
        }


@dataclass
class NHSTStatRecord:
    """Extracted APA-style NHST test statistic for statcheck-style p-value verification."""

    raw: str
    stat_type: str  # "t", "F", "chi2", "r", "z"
    stat_val: float
    df1: float
    df2: float | None
    reported_cmp: str
    reported_p: float
    unit_id: str = "Document"
    page: int | None = None
    context: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "stat_type": self.stat_type,
            "stat_val": self.stat_val,
            "df1": self.df1,
            "df2": self.df2,
            "reported_cmp": self.reported_cmp,
            "reported_p": self.reported_p,
            "unit_id": self.unit_id,
            "page": self.page,
            "context": self.context,
        }


@dataclass
class StructuredTableData:
    """Structured table extracted from PDF / DOCX / XLSX / CSV / Markdown."""

    unit_id: str
    title: str
    source_kind: str  # "pdf_table", "docx_table", "excel_sheet", "csv_table", "md_table", "pasted"
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    page: int | None = None
    is_baseline_hint: bool = False
    col_sample_sizes: dict[int, int] = field(default_factory=dict)
    records: list[NumberRecord] = field(default_factory=list)
    mean_sd_pairs: list[MeanSDPair] = field(default_factory=list)
    p_values: list[PValueRecord] = field(default_factory=list)
    nhst_stats: list[NHSTStatRecord] = field(default_factory=list)


def parse_number_token(
    raw: str,
    *,
    source_type: str = "raw_value",
    unit_id: str = "Document",
    col_name: str = "",
    row_idx: int | None = None,
    col_idx: int | None = None,
    page: int | None = None,
    context: str = "",
    measurement_unit: str = "",
) -> NumberRecord | None:
    """Parse a raw numeric string preserving exact decimals and trailing zeros."""
    cleaned = raw.strip().replace(",", "").replace("−", "-").replace("–", "-")
    if not cleaned or not SCI_NUM_RE.match(cleaned):
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None

    # Split mantissa from scientific exponent so decimals & trailing zeros stay intact
    mantissa = re.split(r"[eE]", cleaned, maxsplit=1)[0].lstrip("+-")
    if "." in mantissa:
        int_part, frac_part = mantissa.split(".", 1)
        decimals = len(frac_part)
        digits_only = int_part + frac_part
    else:
        decimals = 0
        digits_only = mantissa

    sig_digits = digits_only.lstrip("0")
    first_digit = int(sig_digits[0]) if len(sig_digits) >= 1 else None
    second_digit = int(sig_digits[1]) if len(sig_digits) >= 2 else None
    last_digit = int(digits_only[-1]) if digits_only else None

    return NumberRecord(
        raw=raw.strip(),
        value=val,
        decimals=decimals,
        sig_digits=sig_digits,
        first_digit=first_digit,
        second_digit=second_digit,
        last_digit=last_digit,
        source_type=source_type,
        unit_id=unit_id,
        col_name=col_name,
        row_idx=row_idx,
        col_idx=col_idx,
        page=page,
        context=context,
        measurement_unit=measurement_unit,
    )


# ---------------------------------------------------------------------------
# Engine 1: Terminal Digit Forensics (Uniformity + 0/5 Heaping vs Human Bias)
# ---------------------------------------------------------------------------

def analyze_terminal_digits(
    records: Sequence[NumberRecord],
    *,
    n_sim: int = 5000,
    seed: int = 20261228,
    exclude_small_n_int_means: bool = False,
) -> dict[str, Any]:
    """Analyze terminal-digit uniformity, separating benign 0/5 rounding from human bias."""
    pool = (
        [r for r in records if r.source_type != "mean_sd_mean"]
        if exclude_small_n_int_means
        else list(records)
    )
    decimal_recs = [r for r in pool if r.is_decimal and r.last_digit is not None and len(r.sig_digits) >= 2]
    multi_recs = [r for r in pool if r.last_digit is not None and len(r.sig_digits) >= 2]

    if len(decimal_recs) >= 15:
        target = decimal_recs
        scope = "decimal_only"
    elif len(multi_recs) >= 15:
        target = multi_recs
        scope = "all_multi_digit"
    else:
        target = decimal_recs if len(decimal_recs) >= len(multi_recs) else multi_recs
        scope = "insufficient"

    n = len(target)
    counts = [0] * 10
    for r in target:
        assert r.last_digit is not None
        counts[r.last_digit] += 1

    if n < 15:
        return {
            "applicable": False,
            "scope": scope,
            "n": n,
            "counts": counts,
            "observed_probs": [round(c / n, 4) if n > 0 else 0.0 for c in counts],
            "expected_probs": UNIFORM_10_PROBS,
            "status": "INSUFFICIENT_DATA",
            "reason": f"Only {n} eligible measurements (minimum 15 required for terminal-digit inference).",
        }

    chi2_stat, asymp_p, mc_p = multinomial_chi2_mc(counts, UNIFORM_10_PROBS, n_sim=n_sim, seed=seed)
    entropy_norm = shannon_entropy_normalized(counts)
    exp_c = n * 0.1
    z_scores = [round((c - exp_c) / math.sqrt(n * 0.1 * 0.9), 3) for c in counts]
    obs_probs = [round(c / n, 4) for c in counts]

    # 0/5 Heaping analysis
    c05 = counts[0] + counts[5]
    ratio_05 = c05 / n
    p_05 = binomial_two_tailed_p(c05, n, 0.20)

    # Non-0/5 uniformity test (digits 1,2,3,4,6,7,8,9)
    non05_counts = [counts[d] for d in (1, 2, 3, 4, 6, 7, 8, 9)]
    n_non05 = sum(non05_counts)
    if n_non05 >= 12:
        chi2_non05, _, p_non05 = multinomial_chi2_mc(non05_counts, UNIFORM_8_PROBS, n_sim=min(n_sim, 3000), seed=seed + 1)
    else:
        chi2_non05, p_non05 = 0.0, 1.0

    # Human cognitive preference index: over-selecting {2,3,7,8} (exp 0.40) and avoiding {0,5,9} (exp 0.30)
    c_2378 = counts[2] + counts[3] + counts[7] + counts[8]
    ratio_2378 = c_2378 / n
    p_2378 = binomial_two_tailed_p(c_2378, n, 0.40)

    c_059 = counts[0] + counts[5] + counts[9]
    ratio_059 = c_059 / n
    p_059 = binomial_two_tailed_p(c_059, n, 0.30)

    # Anti-false-positive decision logic
    is_pure_05_heaping = (ratio_05 > 0.28 and p_05 < 0.01 and p_non05 >= 0.05)
    is_05_avoidance = (ratio_05 < 0.12 and p_05 < 0.01)
    is_human_2378_bias = (ratio_2378 > 0.52 and p_2378 < 0.01)
    is_human_059_avoid = (ratio_059 < 0.18 and p_059 < 0.01)

    if is_pure_05_heaping:
        status = "ROUNDING_BIAS"
        signal_kind = "0_5_HEAPING"
        note_en = (
            f"Terminal digits heap on 0 and 5 ({ratio_05:.1%} vs expected 20.0%, p={p_05:.4g}), "
            f"while the remaining 8 digits are consistent with uniformity (p={p_non05:.3f}). "
            "Most commonly caused by rounding or coarse instrument resolution."
        )
        note_zh = (
            f"末位数字在 0 与 5 上显著聚集（占比 {ratio_05:.1%}，理论 20.0%，p={p_05:.4g}），"
            f"其余 8 个数字分布均匀（p={p_non05:.3f}）。通常源于数据四舍五入、人为读数偏好或仪器分辨率限制，优先核查修约规则。"
        )
    elif mc_p < 0.001 or (p_non05 < 0.001 and n_non05 >= 20) or (is_human_2378_bias and is_human_059_avoid and mc_p < 0.005):
        status = "HIGH_ANOMALY"
        signal_kind = "HUMAN_DIGIT_BIAS" if (is_human_2378_bias or is_05_avoidance or is_human_059_avoid) else "SEVERE_NON_UNIFORM"
        note_en = (
            f"Severe terminal-digit non-uniformity (chi2={chi2_stat:.2f}, exact MC p={mc_p:.4g}, "
            f"entropy={entropy_norm:.3f}; digits {{2,3,7,8}}={ratio_2378:.1%}, {{0,5}}={ratio_05:.1%})."
        )
        note_zh = (
            f"末位数字呈现强非均匀偏移（χ²={chi2_stat:.2f}，精确蒙特卡洛 p={mc_p:.4g}，"
            f"归一化熵={entropy_norm:.3f}；{{2,3,7,8}} 占比 {ratio_2378:.1%}，{{0,5}} 占比 {ratio_05:.1%}），"
            "非单纯 0/5 修约所致，建议复核原始测定记录。"
        )
    elif mc_p < 0.01 or (p_non05 < 0.01 and n_non05 >= 20) or is_05_avoidance or is_human_2378_bias:
        status = "SUSPICIOUS"
        signal_kind = "HUMAN_DIGIT_BIAS" if (is_human_2378_bias or is_05_avoidance) else "MODERATE_NON_UNIFORM"
        note_en = (
            f"Notable deviation in terminal-digit distribution (chi2={chi2_stat:.2f}, MC p={mc_p:.4g}, "
            f"{{2,3,7,8}}={ratio_2378:.1%}, {{0,5}}={ratio_05:.1%})."
        )
        note_zh = (
            f"末位数字分布出现明显偏离（χ²={chi2_stat:.2f}，MC p={mc_p:.4g}，"
            f"{{2,3,7,8}} 占比 {ratio_2378:.1%}，{{0,5}} 占比 {ratio_05:.1%}），建议对照原始数据核验。"
        )
    else:
        status = "NORMAL"
        signal_kind = "UNIFORM"
        note_en = f"Terminal digits are consistent with Uniform(0-9) (chi2={chi2_stat:.2f}, MC p={mc_p:.3f}, entropy={entropy_norm:.3f})."
        note_zh = f"末位数字与 0–9 均匀分布一致（χ²={chi2_stat:.2f}，MC p={mc_p:.3f}，归一化熵={entropy_norm:.3f}）。"

    ci_half = 1.96 * math.sqrt(0.1 * 0.9 / n)
    return {
        "applicable": True,
        "scope": scope,
        "n": n,
        "counts": counts,
        "observed_probs": obs_probs,
        "expected_probs": UNIFORM_10_PROBS,
        "ci95_low": round(max(0.0, 0.1 - ci_half), 4),
        "ci95_high": round(min(1.0, 0.1 + ci_half), 4),
        "z_scores": z_scores,
        "chi2": round(chi2_stat, 4),
        "asymp_p": round(asymp_p, 6),
        "mc_p": round(mc_p, 6),
        "entropy_norm": round(entropy_norm, 4),
        "ratio_05": round(ratio_05, 4),
        "p_05": round(p_05, 6),
        "chi2_non05": round(chi2_non05, 4),
        "p_non05": round(p_non05, 6),
        "ratio_2378": round(ratio_2378, 4),
        "p_2378": round(p_2378, 6),
        "ratio_059": round(ratio_059, 4),
        "p_059": round(p_059, 6),
        "signal_kind": signal_kind,
        "status": status,
        "note_en": note_en,
        "note_zh": note_zh,
    }


# ---------------------------------------------------------------------------
# Engine 2: Benford's Law (1st & 2nd Digit) with Strict Scale Applicability Gate
# ---------------------------------------------------------------------------

def _classify_mad_first(mad: float) -> str:
    if mad < 0.006:
        return "CLOSE_CONFORMITY"
    if mad < 0.012:
        return "ACCEPTABLE"
    if mad < 0.015:
        return "MARGINALLY_ACCEPTABLE"
    return "NONCONFORMITY"


def _classify_mad_second(mad: float) -> str:
    if mad < 0.008:
        return "CLOSE_CONFORMITY"
    if mad < 0.010:
        return "ACCEPTABLE"
    if mad < 0.012:
        return "MARGINALLY_ACCEPTABLE"
    return "NONCONFORMITY"


def analyze_benford(
    records: Sequence[NumberRecord],
    *,
    n_sim: int = 5000,
    seed: int = 20261228,
) -> dict[str, Any]:
    """Run First-Digit and Second-Digit Benford analysis with Order-of-Magnitude Gate."""
    pos_recs = [r for r in records if abs(r.value) > 0.0 and r.first_digit is not None]
    vals = np.array([abs(r.value) for r in pos_recs], dtype=np.float64)
    n1 = len(pos_recs)

    first_counts = [0] * 9
    for r in pos_recs:
        assert r.first_digit is not None
        first_counts[r.first_digit - 1] += 1

    sec_recs = [r for r in pos_recs if r.second_digit is not None]
    n2 = len(sec_recs)
    second_counts = [0] * 10
    for r in sec_recs:
        assert r.second_digit is not None
        second_counts[r.second_digit] += 1

    if n1 == 0:
        return {
            "applicable_first": False,
            "applicable_second": False,
            "n_first": 0,
            "n_second": 0,
            "span_full_decades": 0.0,
            "span_robust_decades": 0.0,
            "status": "INSUFFICIENT_DATA",
            "gate_reason_en": "No positive non-zero values available.",
            "gate_reason_zh": "无有效正实数样本。",
            "first": {"counts": first_counts, "observed_probs": [0.0] * 9, "expected_probs": [round(p, 4) for p in BENFORD_FIRST_PROBS]},
            "second": {"counts": second_counts, "observed_probs": [0.0] * 10, "expected_probs": [round(p, 4) for p in BENFORD_SECOND_PROBS]},
        }

    vmin = float(np.min(vals))
    vmax = float(np.max(vals))
    p05 = float(np.percentile(vals, 5))
    p95 = float(np.percentile(vals, 95))
    span_full = math.log10(vmax / vmin) if vmin > 0 and vmax > vmin else 0.0
    span_robust = math.log10(p95 / p05) if p05 > 0 and p95 > p05 else 0.0

    # Detect capped/constrained domains (e.g. percentages 0-100, Likert 1-5, narrow physiology)
    pct_ratio = sum(1 for r in pos_recs if r.measurement_unit == "%") / n1
    small_int_ratio = sum(1 for r in pos_recs if not r.is_decimal and 1.0 <= abs(r.value) <= 10.0) / n1

    first_gate_reasons_en: list[str] = []
    first_gate_reasons_zh: list[str] = []
    if n1 < 50:
        first_gate_reasons_en.append(f"sample size n={n1} < 50")
        first_gate_reasons_zh.append(f"样本量 n={n1} < 50")
    if span_full < 1.8 or span_robust < 1.1:
        first_gate_reasons_en.append(f"narrow scale span ({span_full:.2f} full / {span_robust:.2f} P5–P95 decades; requires >=1.8 / >=1.1)")
        first_gate_reasons_zh.append(f"数量级跨度不足（全跨度 {span_full:.2f} / P5–P95 跨度 {span_robust:.2f} 个数量级，需 ≥1.8 / ≥1.1）")
    if pct_ratio > 0.7 and span_full < 2.2:
        first_gate_reasons_en.append("bounded percentage scale (0–100%)")
        first_gate_reasons_zh.append("主体为受限百分比刻度（0–100%）")
    if small_int_ratio > 0.6:
        first_gate_reasons_en.append("predominantly small discrete integers (1–10)")
        first_gate_reasons_zh.append("主体为小范围离散整数（1–10）")

    applicable_first = len(first_gate_reasons_en) == 0

    second_gate_reasons_en: list[str] = []
    second_gate_reasons_zh: list[str] = []
    if n2 < 40:
        second_gate_reasons_en.append(f"sample size n={n2} < 40")
        second_gate_reasons_zh.append(f"有效次位样本 n={n2} < 40")
    if span_full < 1.0 or span_robust < 0.55:
        second_gate_reasons_en.append(f"narrow scale span ({span_full:.2f} / {span_robust:.2f} decades)")
        second_gate_reasons_zh.append(f"数量级跨度偏窄（{span_full:.2f} / {span_robust:.2f}）")
    if small_int_ratio > 0.6:
        second_gate_reasons_en.append("predominantly small discrete integers")
        second_gate_reasons_zh.append("主体为小范围离散整数")

    applicable_second = len(second_gate_reasons_en) == 0

    # First-digit statistics
    obs1 = [c / n1 for c in first_counts]
    mad1 = float(sum(abs(o - e) for o, e in zip(obs1, BENFORD_FIRST_PROBS)) / 9.0)
    chi2_1, asymp_p1, mc_p1 = multinomial_chi2_mc(first_counts, BENFORD_FIRST_PROBS, n_sim=n_sim if applicable_first else 0, seed=seed + 10)
    kuiper_v1, kuiper_p1 = kuiper_discrete_test(obs1, BENFORD_FIRST_PROBS, n1)
    z1 = [
        round((c - n1 * e) / math.sqrt(n1 * e * (1.0 - e)), 3) if n1 * e * (1.0 - e) > 0 else 0.0
        for c, e in zip(first_counts, BENFORD_FIRST_PROBS)
    ]
    mad1_band = _classify_mad_first(mad1)

    # Second-digit statistics
    if n2 > 0:
        obs2 = [c / n2 for c in second_counts]
        mad2 = float(sum(abs(o - e) for o, e in zip(obs2, BENFORD_SECOND_PROBS)) / 10.0)
        chi2_2, asymp_p2, mc_p2 = multinomial_chi2_mc(second_counts, BENFORD_SECOND_PROBS, n_sim=n_sim if applicable_second else 0, seed=seed + 11)
        kuiper_v2, kuiper_p2 = kuiper_discrete_test(obs2, BENFORD_SECOND_PROBS, n2)
        z2 = [
            round((c - n2 * e) / math.sqrt(n2 * e * (1.0 - e)), 3) if n2 * e * (1.0 - e) > 0 else 0.0
            for c, e in zip(second_counts, BENFORD_SECOND_PROBS)
        ]
        mad2_band = _classify_mad_second(mad2)
    else:
        obs2 = [0.0] * 10
        mad2, chi2_2, asymp_p2, mc_p2, kuiper_v2, kuiper_p2 = 0.0, 0.0, 1.0, 1.0, 0.0, 1.0
        z2 = [0.0] * 10
        mad2_band = "INSUFFICIENT_DATA"

    # Mantissa Arc Test (Nigrini / benford.analysis): mantissa = log10(|x|) mod 1 ~ Uniform(0,1)
    mantissas = np.mod(np.log10(vals), 1.0)
    angles = 2.0 * math.pi * mantissas
    m_x = float(np.mean(np.cos(angles)))
    m_y = float(np.mean(np.sin(angles)))
    mantissa_l2 = m_x * m_x + m_y * m_y
    mantissa_arc_p = float(math.exp(-n1 * mantissa_l2))
    mantissa_mean = float(np.mean(mantissas))
    mantissa_var = float(np.var(mantissas))

    # Summation Test (Nigrini / pybenford): share of total value sum per leading digit 1..9 (expected ~1/9 each)
    total_sum = float(np.sum(vals))
    sum_by_digit = [0.0] * 9
    for r in pos_recs:
        assert r.first_digit is not None
        sum_by_digit[r.first_digit - 1] += abs(r.value)
    sum_shares = [round(s / total_sum, 4) if total_sum > 0 else 0.0 for s in sum_by_digit]
    max_sum_share = max(sum_shares) if sum_shares else 0.0

    # First-Two Digits Test (10..99, Nigrini MAD: <0.0012 close, <0.0018 acceptable, <0.0022 marginal, >0.0022 nonconformity)
    ftd_recs = [r for r in pos_recs if r.first_digit is not None and r.second_digit is not None]
    n_ftd = len(ftd_recs)
    ftd_mad = 0.0
    ftd_band = "INSUFFICIENT_DATA"
    if n_ftd >= 90:
        ftd_counts = [0] * 90
        for r in ftd_recs:
            idx = (int(r.first_digit) * 10 + int(r.second_digit)) - 10
            if 0 <= idx < 90:
                ftd_counts[idx] += 1
        ftd_exp = [math.log10(1.0 + 1.0 / d) for d in range(10, 100)]
        ftd_mad = float(sum(abs((c / n_ftd) - e) for c, e in zip(ftd_counts, ftd_exp)) / 90.0)
        if ftd_mad < 0.0012:
            ftd_band = "CLOSE_CONFORMITY"
        elif ftd_mad < 0.0018:
            ftd_band = "ACCEPTABLE"
        elif ftd_mad < 0.0022:
            ftd_band = "MARGINALLY_ACCEPTABLE"
        else:
            ftd_band = "NONCONFORMITY"

    # Determine status respecting applicability gates & finite-sample Nigrini MAD adjustment
    # For moderate n (50..250), expected Benford MAD under H0 scales ~ 0.24 / sqrt(n)
    mad1_sev_thresh = max(0.015, 0.24 / math.sqrt(max(1, n1)))
    mad1_mod_thresh = max(0.012, 0.20 / math.sqrt(max(1, n1)))
    mad2_sev_thresh = max(0.014, 0.22 / math.sqrt(max(1, n2)))
    mad2_mod_thresh = max(0.011, 0.18 / math.sqrt(max(1, n2)))

    if not applicable_first and not applicable_second:
        status = "NOT_APPLICABLE"
        note_en = "Benford's Law skipped by scale applicability gate: " + "; ".join(first_gate_reasons_en) + "."
        note_zh = "受本福特定律适用性门控保护（不误报）：" + "；".join(first_gate_reasons_zh) + "。"
    else:
        severe_1 = applicable_first and mad1 > mad1_sev_thresh and (mc_p1 < 0.005 or (kuiper_p1 < 0.005 and mc_p1 < 0.02) or (mantissa_arc_p < 0.001 and mc_p1 < 0.02))
        mod_1 = applicable_first and mad1 > mad1_mod_thresh and (mc_p1 < 0.02 or kuiper_p1 < 0.02)
        severe_2 = applicable_second and mad2 > mad2_sev_thresh and (mc_p2 < 0.005 or kuiper_p2 < 0.005)
        mod_2 = applicable_second and mad2 > mad2_mod_thresh and (mc_p2 < 0.02 or kuiper_p2 < 0.02)

        if (severe_1 and (not applicable_second or mod_2 or mad1 > 0.025 or mantissa_arc_p < 0.001)) or (severe_1 and severe_2):
            status = "HIGH_ANOMALY"
            note_en = (
                f"Strong Benford nonconformity on multi-scale data ({span_full:.2f} decades): "
                f"1st-digit MAD={mad1:.4f} ({mad1_band}, p={mc_p1:.4g}), Mantissa Arc L2={mantissa_l2:.4f} (p={mantissa_arc_p:.4g}), "
                f"2nd-digit MAD={mad2:.4f} (p={mc_p2:.4g})."
            )
            note_zh = (
                f"跨数量级数据（{span_full:.2f} 数量级）显著偏离本福特定律："
                f"首位 MAD={mad1:.4f}（{mad1_band}，p={mc_p1:.4g}），尾数弧检验 L²={mantissa_l2:.4f}（p={mantissa_arc_p:.4g}），"
                f"次位 MAD={mad2:.4f}（p={mc_p2:.4g}）。"
            )
        elif severe_1 or severe_2 or (mod_1 and mod_2):
            status = "SUSPICIOUS"
            note_en = (
                f"Notable Benford deviation ({span_full:.2f} decades): "
                f"1st-digit MAD={mad1:.4f} (p={mc_p1:.4g}), Mantissa Arc p={mantissa_arc_p:.4g}, 2nd-digit MAD={mad2:.4f}."
            )
            note_zh = (
                f"数据分布存在本福特偏离（跨度 {span_full:.2f} 数量级）："
                f"首位 MAD={mad1:.4f}（p={mc_p1:.4g}），尾数弧 p={mantissa_arc_p:.4g}，次位 MAD={mad2:.4f}，建议结合物理量纲复核。"
            )
        else:
            status = "NORMAL"
            note_en = (
                f"Conforms to Benford expectations ({span_full:.2f} decades): "
                f"1st-digit MAD={mad1:.4f} ({mad1_band}), Mantissa Arc p={mantissa_arc_p:.3f}, 2nd-digit MAD={mad2:.4f}."
            )
            note_zh = (
                f"符合本福特定律预期（跨度 {span_full:.2f} 数量级）："
                f"首位 MAD={mad1:.4f}（{mad1_band}），尾数弧 p={mantissa_arc_p:.3f}，次位 MAD={mad2:.4f}。"
            )

    return {
        "applicable_first": applicable_first,
        "applicable_second": applicable_second,
        "n_first": n1,
        "n_second": n2,
        "span_full_decades": round(span_full, 3),
        "span_robust_decades": round(span_robust, 3),
        "gate_reason_en": "; ".join(first_gate_reasons_en) if first_gate_reasons_en else "Passed multi-order scale gate.",
        "gate_reason_zh": "；".join(first_gate_reasons_zh) if first_gate_reasons_zh else "通过跨数量级适用性校验。",
        "status": status,
        "note_en": note_en,
        "note_zh": note_zh,
        "mantissa_arc": {
            "l2": round(mantissa_l2, 5),
            "p_value": round(mantissa_arc_p, 6),
            "mean": round(mantissa_mean, 4),
            "variance": round(mantissa_var, 4),
            "expected_mean": 0.5,
            "expected_variance": 0.0833,
        },
        "summation_shares": sum_shares,
        "max_summation_share": round(max_sum_share, 4),
        "first_two_digits": {
            "n": n_ftd,
            "mad": round(ftd_mad, 5),
            "mad_band": ftd_band,
        },
        "first": {
            "counts": first_counts,
            "observed_probs": [round(p, 4) for p in obs1],
            "expected_probs": [round(p, 4) for p in BENFORD_FIRST_PROBS],
            "z_scores": z1,
            "mad": round(mad1, 5),
            "mad_band": mad1_band,
            "chi2": round(chi2_1, 4),
            "asymp_p": round(asymp_p1, 6),
            "mc_p": round(mc_p1, 6),
            "kuiper_v": round(kuiper_v1, 4),
            "kuiper_p": round(kuiper_p1, 6),
        },
        "second": {
            "counts": second_counts,
            "observed_probs": [round(p, 4) for p in obs2],
            "expected_probs": [round(p, 4) for p in BENFORD_SECOND_PROBS],
            "z_scores": z2,
            "mad": round(mad2, 5),
            "mad_band": mad2_band,
            "chi2": round(chi2_2, 4),
            "asymp_p": round(asymp_p2, 6),
            "mc_p": round(mc_p2, 6),
            "kuiper_v": round(kuiper_v2, 4),
            "kuiper_p": round(kuiper_p2, 6),
        },
    }


# ---------------------------------------------------------------------------
# Engine 3: Sequence Randomness & Human Pseudo-Randomness
# ---------------------------------------------------------------------------

def _wald_wolfowitz_binary(bits: Sequence[int]) -> tuple[int, float, float, float]:
    """Wald-Wolfowitz runs test on a binary {0, 1} sequence -> (runs, expected_runs, z, p_two_tailed)."""
    n = len(bits)
    n1 = sum(1 for b in bits if b == 1)
    n0 = n - n1
    if n < 10 or n0 < 2 or n1 < 2:
        return 0, 0.0, 0.0, 1.0
    runs = 1 + sum(1 for i in range(1, n) if bits[i] != bits[i - 1])
    exp_r = 1.0 + (2.0 * n0 * n1) / n
    var_r = (2.0 * n0 * n1 * (2.0 * n0 * n1 - n)) / (n * n * (n - 1))
    if var_r <= 0.0:
        return runs, exp_r, 0.0, 1.0
    z = (runs - exp_r) / math.sqrt(var_r)
    return runs, exp_r, z, normal_two_tailed_p(z)


def analyze_sequence_randomness(records: Sequence[NumberRecord]) -> dict[str, Any]:
    """Detect Gambler's Fallacy (repetition avoidance / over-alternation) or copy-paste streaks.

    Operates on terminal digits so genuine monotonic dose/time curves do NOT false-alarm.
    """
    ordered = [r for r in records if r.is_decimal and r.last_digit is not None and len(r.sig_digits) >= 2]
    if len(ordered) < 16:
        ordered = [r for r in records if r.last_digit is not None and len(r.sig_digits) >= 2]

    n = len(ordered)
    if n < 16:
        return {
            "applicable": False,
            "n": n,
            "status": "INSUFFICIENT_DATA",
            "note_en": f"Only {n} ordered multi-digit measurements (requires >= 16).",
            "note_zh": f"有序多位有效数字仅 {n} 个（序列随机性检验至少需 16 个）。",
        }

    digits = [int(r.last_digit) for r in ordered if r.last_digit is not None]
    n = len(digits)
    n_pairs = n - 1

    # 1. Adjacent terminal-digit repetition rate (tested against empirical marginal collision rate!)
    counts = Counter(digits)
    emp_repeat_prob = sum((c / n) ** 2 for c in counts.values())
    # Clamp baseline to sensible range [0.10, 0.60]
    exp_repeat_prob = max(0.10, min(0.60, emp_repeat_prob))
    adj_repeats = sum(1 for i in range(n_pairs) if digits[i] == digits[i + 1])
    adj_repeat_rate = adj_repeats / n_pairs
    p_adj_repeat = binomial_two_tailed_p(adj_repeats, n_pairs, exp_repeat_prob)

    # 2. Within-number identical last-two-digit rate (e.g., 12.33, 45.77 — humans strongly avoid!)
    two_digit_recs = [r for r in ordered if len(r.sig_digits) >= 3 and r.is_decimal]
    if len(two_digit_recs) >= 20:
        same_pair = sum(1 for r in two_digit_recs if r.sig_digits[-1] == r.sig_digits[-2])
        within_repeat_rate = same_pair / len(two_digit_recs)
        p_within_repeat = binomial_two_tailed_p(same_pair, len(two_digit_recs), 0.10)
    else:
        within_repeat_rate = None
        p_within_repeat = 1.0

    # 3. Terminal-digit Wald-Wolfowitz Runs Test (high >=5 vs low <5)
    td_bits = [1 if d >= 5 else 0 for d in digits]
    runs_obs, runs_exp, runs_z, runs_p = _wald_wolfowitz_binary(td_bits)

    # 4. Terminal-digit Lag-1 Autocorrelation
    lag1_r = pearson_corr(digits[:-1], digits[1:])
    lag1_z = lag1_r * math.sqrt(max(1, n_pairs))
    lag1_p = normal_two_tailed_p(lag1_z)

    # 5. Knuth 4-Digit Poker Test (all-distinct vs 1-pair vs 3+-of-a-kind/2-pair on non-overlapping blocks)
    # Theoretical probs for 4 independent uniform digits: 4 distinct=0.504, 3 distinct=0.432, <=2 distinct=0.064
    n_hands = n // 4
    poker_chi2, poker_p, poker_all_diff_rate = 0.0, 1.0, None
    if n_hands >= 12:
        hands = [0, 0, 0]  # [all_4_distinct, exactly_3_distinct, <=2_distinct]
        for h_i in range(n_hands):
            blk = digits[4 * h_i : 4 * h_i + 4]
            uniq = len(set(blk))
            if uniq == 4:
                hands[0] += 1
            elif uniq == 3:
                hands[1] += 1
            else:
                hands[2] += 1
        poker_all_diff_rate = hands[0] / n_hands
        poker_chi2, _, poker_p = multinomial_chi2_mc(hands, [0.504, 0.432, 0.064], n_sim=3000, seed=20261231)

    # 6. Knuth Runs Up-and-Down Test (direction reversals on non-tied adjacent steps)
    signs = [1 if digits[i + 1] > digits[i] else -1 for i in range(n_pairs) if digits[i + 1] != digits[i]]
    updown_z, updown_p = 0.0, 1.0
    if len(signs) >= 16:
        m_ud = len(signs) + 1
        ud_runs = 1 + sum(1 for i in range(1, len(signs)) if signs[i] != signs[i - 1])
        exp_ud = (2.0 * m_ud - 1.0) / 3.0
        var_ud = (16.0 * m_ud - 29.0) / 90.0
        if var_ud > 0:
            updown_z = (ud_runs - exp_ud) / math.sqrt(var_ud)
            updown_p = normal_two_tailed_p(updown_z)

    # 7. Gap Test (under-dispersion of recurrence gaps for high-digits >=5 vs geometric(p=0.5): var/mean ~ 2.0)
    hi_pos = [i for i, d in enumerate(digits) if d >= 5]
    gap_cv, gap_underdispersed = None, False
    if len(hi_pos) >= 15:
        gaps = np.diff(hi_pos) - 1  # number of low digits between consecutive high digits (Geom(0.5), mean=1, std=sqrt(2))
        g_mean = float(np.mean(gaps))
        g_std = float(np.std(gaps))
        if g_mean > 0.2:
            gap_cv = g_std / g_mean
            # For true Geom(0.5), theoretical CV = sqrt(2) ~= 1.414; humans spacing evenly produce CV < 0.70
            if gap_cv < 0.65 and len(gaps) >= 20:
                gap_underdispersed = True

    # Direction & verdict
    rep_avoidance = (adj_repeat_rate < exp_repeat_prob * 0.45 and p_adj_repeat < 0.01 and n_pairs >= 25)
    within_avoidance = (
        within_repeat_rate is not None and within_repeat_rate < 0.03 and p_within_repeat < 0.01 and len(two_digit_recs) >= 35
    )
    over_alternating = (runs_z > 2.58 and runs_p < 0.01) or (lag1_r < -0.35 and lag1_p < 0.005) or (updown_z > 2.81 and updown_p < 0.005)
    sticky_streaks = (runs_z < -2.81 and runs_p < 0.005) or (adj_repeat_rate > exp_repeat_prob * 2.2 and p_adj_repeat < 0.005)
    poker_flag = (n_hands >= 15 and poker_p < 0.005 and poker_all_diff_rate is not None and poker_all_diff_rate > 0.72)

    flags: list[str] = []
    if rep_avoidance:
        flags.append("ADJACENT_REPEAT_AVOIDANCE")
    if within_avoidance:
        flags.append("WITHIN_NUMBER_DOUBLE_DIGIT_AVOIDANCE")
    if over_alternating:
        flags.append("EXCESSIVE_ALTERNATION")
    if sticky_streaks:
        flags.append("STICKY_REPEAT_STREAKS")
    if poker_flag:
        flags.append("POKER_EXCESS_ALL_DISTINCT")
    if gap_underdispersed:
        flags.append("GAP_UNDERDISPERSION")

    if len(flags) >= 2 or runs_p < 0.001 or (p_adj_repeat < 0.001 and (rep_avoidance or sticky_streaks)) or (poker_flag and poker_p < 0.001):
        status = "HIGH_ANOMALY"
        note_en = (
            f"Strong sequence randomness anomaly ({', '.join(flags)}): "
            f"runs Z={runs_z:+.2f} (p={runs_p:.4g}), up-down Z={updown_z:+.2f}, "
            f"adj-repeat={adj_repeat_rate:.1%} vs {exp_repeat_prob:.1%} (p={p_adj_repeat:.4g}), "
            f"poker p={poker_p:.4g}, lag-1 r={lag1_r:+.3f}."
        )
        note_zh = (
            f"序列随机性显著异常（{', '.join(flags)}）："
            f"末位游程 Z={runs_z:+.2f}（p={runs_p:.4g}），升降游程 Z={updown_z:+.2f}，"
            f"相邻同尾数重复率 {adj_repeat_rate:.1%}（期望 {exp_repeat_prob:.1%}，p={p_adj_repeat:.4g}），"
            f"扑克检验 p={poker_p:.4g}，滞后一阶 r={lag1_r:+.3f}（典型人类“赌徒谬误”伪随机或拖拉复制特征）。"
        )
    elif len(flags) == 1 or runs_p < 0.01:
        status = "SUSPICIOUS"
        note_en = (
            f"Moderate sequence randomness deviation ({', '.join(flags) or 'RUNS_SHIFT'}): "
            f"runs Z={runs_z:+.2f} (p={runs_p:.4g}), adj-repeat={adj_repeat_rate:.1%} (p={p_adj_repeat:.4g}), poker p={poker_p:.4g}, lag-1 r={lag1_r:+.3f}."
        )
        note_zh = (
            f"序列随机性出现偏离（{', '.join(flags) or '游程偏移'}）："
            f"游程 Z={runs_z:+.2f}（p={runs_p:.4g}），相邻重复率 {adj_repeat_rate:.1%}（p={p_adj_repeat:.4g}），"
            f"扑克检验 p={poker_p:.4g}，lag-1 r={lag1_r:+.3f}，建议核查表格数据排序或录入方式。"
        )
    else:
        status = "NORMAL"
        note_en = (
            f"Sequential terminal digits pass randomness suite (runs Z={runs_z:+.2f}, up-down Z={updown_z:+.2f}, "
            f"adj-repeat={adj_repeat_rate:.1%} vs {exp_repeat_prob:.1%}, poker p={poker_p:.3f}, lag-1 r={lag1_r:+.3f})."
        )
        note_zh = (
            f"末位数字序列通过随机性套件检验（游程 Z={runs_z:+.2f}，升降 Z={updown_z:+.2f}，"
            f"相邻重复率 {adj_repeat_rate:.1%} vs 期望 {exp_repeat_prob:.1%}，扑克 p={poker_p:.3f}，自相关 r={lag1_r:+.3f}）。"
        )

    return {
        "applicable": True,
        "n": n,
        "runs_observed": runs_obs,
        "runs_expected": round(runs_exp, 2),
        "runs_z": round(runs_z, 3),
        "runs_p": round(runs_p, 6),
        "updown_z": round(updown_z, 3),
        "updown_p": round(updown_p, 6),
        "poker_hands": n_hands,
        "poker_all_diff_rate": round(poker_all_diff_rate, 4) if poker_all_diff_rate is not None else None,
        "poker_chi2": round(poker_chi2, 4),
        "poker_p": round(poker_p, 6),
        "gap_cv": round(gap_cv, 4) if gap_cv is not None else None,
        "gap_underdispersed": gap_underdispersed,
        "adj_repeats": adj_repeats,
        "adj_pairs": n_pairs,
        "adj_repeat_rate": round(adj_repeat_rate, 4),
        "expected_repeat_rate": round(exp_repeat_prob, 4),
        "p_adj_repeat": round(p_adj_repeat, 6),
        "within_double_digit_rate": round(within_repeat_rate, 4) if within_repeat_rate is not None else None,
        "p_within_double_digit": round(p_within_repeat, 6),
        "lag1_r": round(lag1_r, 4),
        "lag1_p": round(lag1_p, 6),
        "flags": flags,
        "status": status,
        "note_en": note_en,
        "note_zh": note_zh,
    }


# ---------------------------------------------------------------------------
# Engine 4: Multi-Decimal Duplicates & Constant-Shift / Scaled Column Clones
# ---------------------------------------------------------------------------

def _is_trivial_progression(vals: Sequence[float]) -> bool:
    """Detect simple monotonic index/dose/time axes like [1,2,3,4,5] or [0,10,20,30] to avoid false clone flags."""
    if len(vals) < 4:
        return True
    arr = np.asarray(vals, dtype=np.float64)
    diffs = np.diff(arr)
    if np.all(np.abs(diffs) < 1e-9):
        return True
    if np.std(diffs) < 1e-6 * max(1.0, abs(float(np.mean(diffs)))):
        return True
    # Pure geometric progression (e.g. serial dilution 1, 2, 4, 8, 16)
    if np.all(arr > 0):
        ratios = arr[1:] / arr[:-1]
        if np.std(ratios) < 1e-5 * max(1.0, float(np.mean(ratios))):
            return True
    return False


def analyze_duplicates_and_shifts(
    records: Sequence[NumberRecord],
    table: StructuredTableData | None = None,
) -> dict[str, Any]:
    """Detect exact multi-decimal collisions and constant-shift / linearly-scaled column clones."""
    # 1. Exact multi-decimal value collisions
    prec_recs = [
        r for r in records
        if (r.decimals >= 2 or len(r.sig_digits) >= 4)
        and abs(r.value) not in COMMON_EXACT_CONSTANTS
        and r.source_type != "p_value"
    ]
    n_prec = len(prec_recs)
    val_groups: dict[str, list[NumberRecord]] = {}
    for r in prec_recs:
        # Canonical key preserves precision string
        key = f"{r.value:.{max(r.decimals, 2)}f}" if abs(r.value) < 1e7 else r.raw
        val_groups.setdefault(key, []).append(r)

    repeated_values: list[dict[str, Any]] = []
    dup_occurrences = 0
    for key, grp in sorted(val_groups.items(), key=lambda kv: -len(kv[1])):
        if len(grp) >= 2:
            dup_occurrences += len(grp) - 1
        if len(grp) >= 3 or (len(grp) >= 2 and grp[0].decimals >= 3):
            repeated_values.append({
                "value_str": key,
                "count": len(grp),
                "decimals": grp[0].decimals,
                "locations": [
                    f"{g.col_name or g.unit_id}" + (f" R{g.row_idx}" if g.row_idx is not None else "")
                    for g in grp[:8]
                ],
            })
    duplicate_rate = (dup_occurrences / n_prec) if n_prec > 0 else 0.0

    # Birthday-paradox / discrete resolution-space guard:
    # If values lie in a narrow range relative to decimal step (e.g., 90 body temps in [36.1, 37.6] at 0.01 step),
    # exact repeats are mathematically expected by the pigeonhole principle -> compute expected random collision rate!
    expected_dup_rate = 0.0
    if n_prec >= 8:
        pvals_arr = np.asarray([r.value for r in prec_recs], dtype=np.float64)
        median_dec = int(np.median([r.decimals for r in prec_recs]))
        step = 10.0 ** (-max(1, median_dec))
        p05, p95 = float(np.percentile(pvals_arr, 5)), float(np.percentile(pvals_arr, 95))
        eff_bins = max(1.0, (p95 - p05) / step)
        # Expected duplicate fraction under uniform draws into eff_bins: 1 - (eff_bins / n) * (1 - (1 - 1/eff_bins)^n)
        # Add 1.35x factor for Gaussian concentration around the mean
        lam = (n_prec / eff_bins) * 1.35
        expected_dup_rate = max(0.0, 1.0 - ((1.0 - math.exp(-lam)) / max(1e-9, lam)))

    # 2. Structured table column clone / constant-shift / linear-scale check
    clone_alerts: list[dict[str, Any]] = []
    if table is not None and table.records:
        # Build column -> {row_idx: value} map using primary cell values (means or raw cells)
        col_map: dict[int, dict[int, float]] = {}
        col_names: dict[int, str] = {}
        for r in table.records:
            if r.col_idx is None or r.row_idx is None:
                continue
            if r.source_type == "mean_sd_sd":
                continue
            col_map.setdefault(r.col_idx, {})
            if r.row_idx not in col_map[r.col_idx]:
                col_map[r.col_idx][r.row_idx] = r.value
            if r.col_name and r.col_idx not in col_names:
                col_names[r.col_idx] = r.col_name

        col_ids = sorted(col_map.keys())
        for i in range(len(col_ids)):
            for j in range(i + 1, len(col_ids)):
                ci, cj = col_ids[i], col_ids[j]
                shared_rows = sorted(set(col_map[ci].keys()) & set(col_map[cj].keys()))
                if len(shared_rows) < 5:
                    continue
                xs = [col_map[ci][r] for r in shared_rows]
                ys = [col_map[cj][r] for r in shared_rows]
                if _is_trivial_progression(xs) or _is_trivial_progression(ys):
                    continue
                ax = np.asarray(xs, dtype=np.float64)
                ay = np.asarray(ys, dtype=np.float64)
                std_x = float(np.std(ax))
                std_y = float(np.std(ay))
                if std_x < 1e-9 or std_y < 1e-9:
                    continue

                diffs = ay - ax
                exact_match_ratio = float(np.mean(np.abs(diffs) < 1e-9))
                diff_std = float(np.std(diffs))
                diff_mean = float(np.mean(diffs))
                r_corr = pearson_corr(xs, ys)

                name_a = col_names.get(ci, f"Col {ci + 1}")
                name_b = col_names.get(cj, f"Col {cj + 1}")

                if exact_match_ratio >= 0.80:
                    clone_alerts.append({
                        "kind": "EXACT_COLUMN_CLONE",
                        "col_a": name_a,
                        "col_b": name_b,
                        "shared_rows": len(shared_rows),
                        "match_ratio": round(exact_match_ratio, 4),
                        "pearson_r": round(r_corr, 6),
                        "detail_en": f"Columns '{name_a}' and '{name_b}' share {exact_match_ratio:.0%} identical values across {len(shared_rows)} rows.",
                        "detail_zh": f"列「{name_a}」与「{name_b}」在 {len(shared_rows)} 行中有 {exact_match_ratio:.0%} 数值完全一致。",
                    })
                elif diff_std < max(1e-6, 0.008 * std_x) and abs(diff_mean) > 1e-6:
                    clone_alerts.append({
                        "kind": "CONSTANT_SHIFT_CLONE",
                        "col_a": name_a,
                        "col_b": name_b,
                        "shared_rows": len(shared_rows),
                        "mean_shift": round(diff_mean, 5),
                        "shift_sd": round(diff_std, 6),
                        "pearson_r": round(r_corr, 6),
                        "detail_en": (
                            f"Column '{name_b}' equals '{name_a}' + {diff_mean:+.4g} (SD of diff={diff_std:.4g}, r={r_corr:.5f}) across {len(shared_rows)} rows."
                        ),
                        "detail_zh": (
                            f"列「{name_b}」与「{name_a}」呈恒定平移关系（差值均值 {diff_mean:+.4g}，差值标准差 {diff_std:.4g}，r={r_corr:.5f}，共 {len(shared_rows)} 行），疑似拖拉平移复制。"
                        ),
                    })
                elif abs(r_corr) > 0.9995 and len(shared_rows) >= 6:
                    # Check pure multiplicative scaling on positive values
                    if np.all(np.abs(ax) > 1e-9):
                        ratios = ay / ax
                        ratio_mean = float(np.mean(ratios))
                        ratio_cv = float(np.std(ratios) / max(1e-9, abs(ratio_mean)))
                        if ratio_cv < 0.008:
                            clone_alerts.append({
                                "kind": "SCALED_COLUMN_CLONE",
                                "col_a": name_a,
                                "col_b": name_b,
                                "shared_rows": len(shared_rows),
                                "scale_factor": round(ratio_mean, 5),
                                "ratio_cv": round(ratio_cv, 6),
                                "pearson_r": round(r_corr, 6),
                                "detail_en": (
                                    f"Column '{name_b}' is nearly an exact multiple ({ratio_mean:.4g}x, CV={ratio_cv:.4g}, r={r_corr:.5f}) of '{name_a}'."
                                ),
                                "detail_zh": (
                                    f"列「{name_b}」近似为「{name_a}」的固定倍率缩放（倍率 {ratio_mean:.4g}x，倍率 CV={ratio_cv:.4g}，r={r_corr:.5f}）。"
                                ),
                            })

    excess_dup = duplicate_rate - expected_dup_rate
    severe_dup = (n_prec >= 12 and duplicate_rate >= 0.30 and excess_dup >= 0.20 and any(x["count"] >= 3 for x in repeated_values))
    mod_dup = (n_prec >= 12 and duplicate_rate >= 0.20 and excess_dup >= 0.14 and len(repeated_values) >= 2)

    if clone_alerts or severe_dup:
        status = "HIGH_ANOMALY"
        note_en = (
            f"Detected {len(clone_alerts)} column clone/shift alert(s) and "
            f"{len(repeated_values)} multi-decimal repeated value cluster(s) (dup rate={duplicate_rate:.1%})."
        )
        note_zh = (
            f"检出 {len(clone_alerts)} 组列复制/恒定平移/等比缩放异常，"
            f"以及 {len(repeated_values)} 组多位小数重复碰撞（重复率 {duplicate_rate:.1%}）。"
        )
    elif mod_dup:
        status = "SUSPICIOUS"
        note_en = f"Elevated multi-decimal duplicate rate ({duplicate_rate:.1%} across n={n_prec} precise values)."
        note_zh = f"多位小数数值重复率偏高（{n_prec} 个高精度值中重复率 {duplicate_rate:.1%}），建议核查是否存在复制粘贴误填。"
    else:
        status = "NORMAL" if (n_prec >= 8 or table is not None) else "INSUFFICIENT_DATA"
        note_en = f"No abnormal column clones or suspicious multi-decimal collisions (dup rate={duplicate_rate:.1%}, n={n_prec})."
        note_zh = f"未检出异常列克隆或多位小数异常碰撞（高精度样本 n={n_prec}，重复率 {duplicate_rate:.1%}）。"

    return {
        "applicable": n_prec >= 8 or table is not None,
        "n_precise": n_prec,
        "duplicate_rate": round(duplicate_rate, 4),
        "repeated_values": repeated_values[:20],
        "clone_alerts": clone_alerts[:15],
        "status": status,
        "note_en": note_en,
        "note_zh": note_zh,
    }


# ---------------------------------------------------------------------------
# Engine 5: Mean ± SD Consistency, CV Uniformity & GRIM Test
# ---------------------------------------------------------------------------

def grim_valid_sums(mean_val: float, decimals: int, n: int) -> list[int]:
    """Return all integer sums S such that S / n rounds (half-even or half-up) to mean_val."""
    if n <= 0 or decimals < 1 or decimals > 2:
        return []
    scale = 10 ** decimals
    target_scaled = round(mean_val * scale)
    half = 0.5 / scale
    lo = math.floor((mean_val - half - 1e-9) * n)
    hi = math.ceil((mean_val + half + 1e-9) * n)
    valid: list[int] = []
    for total in range(lo, hi + 1):
        exact = total / n
        r_even = round(exact * scale)
        r_up = int(math.floor(exact * scale + 0.5 + 1e-12)) if exact >= 0 else int(math.ceil(exact * scale - 0.5 - 1e-12))
        if r_even == target_scaled or r_up == target_scaled:
            valid.append(total)
    return valid


def grim_is_possible(mean_val: float, decimals: int, n: int) -> bool:
    """Exact GRIM check (Brown & Heathers 2017; scrutiny): can an integer sum / n round to mean_val?"""
    if n <= 0 or decimals < 1 or decimals > 2:
        return True
    if n >= 10 ** decimals:
        return True
    return len(grim_valid_sums(mean_val, decimals, n)) > 0


def grimmer_is_possible(mean_val: float, mean_dec: int, sd_val: float, sd_dec: int, n: int) -> bool:
    """Exact GRIMMER check (Anaya 2016; Allard 2018; scrutiny): can integer data yield (mean, sd, n)?

    Checks both parity (sum(x_i^2) == sum(x_i) mod 2) and variance granularity bounds, accepting
    sample SD (ddof=1) or population SD (ddof=0) and half-up/half-even rounding for zero false positives.
    """
    if n < 2 or sd_val < 0.0 or mean_dec not in (1, 2) or sd_dec not in (1, 2):
        return True
    if n >= 10 ** sd_dec * 2:
        return True
    candidate_sums = grim_valid_sums(mean_val, mean_dec, n)
    if not candidate_sums:
        return False

    sd_scale = 10 ** sd_dec
    target_sd_scaled = round(sd_val * sd_scale)
    sd_half = 0.5 / sd_scale
    sd_lo = max(0.0, sd_val - sd_half - 1e-9)
    sd_hi = sd_val + sd_half + 1e-9

    for total_s in candidate_sums:
        s2_over_n = (total_s * total_s) / n
        for denom in (n - 1, n):
            q_lo = max(math.ceil(s2_over_n - 1e-9), math.floor(denom * (sd_lo * sd_lo) + s2_over_n) - 1)
            q_hi = math.ceil(denom * (sd_hi * sd_hi) + s2_over_n) + 1
            if q_hi - q_lo > 5000:
                return True  # Wide interval always contains matching parity integer
            for q in range(q_lo, q_hi + 1):
                if (q - total_s) % 2 != 0:
                    continue
                var = (q - s2_over_n) / denom
                if var < -1e-12:
                    continue
                cand_sd = math.sqrt(max(0.0, var))
                r_even = round(cand_sd * sd_scale)
                r_up = int(math.floor(cand_sd * sd_scale + 0.5 + 1e-12))
                if r_even == target_sd_scaled or r_up == target_sd_scaled:
                    return True
    return False


def analyze_mean_sd_and_grim(
    pairs: Sequence[MeanSDPair],
    *,
    force_grim_n: int | None = None,
) -> dict[str, Any]:
    """Analyze Mean ± SD pairs for artificially uniform CV, duplicated SDs, GRIM and GRIMMER."""
    n_pairs = len(pairs)
    if n_pairs == 0:
        return {
            "applicable": False,
            "n_pairs": 0,
            "status": "INSUFFICIENT_DATA",
            "cv_values": [],
            "grim_checked": 0,
            "grim_failed": [],
            "grimmer_checked": 0,
            "grimmer_failed": [],
            "invalid_sd": [],
            "note_en": "No Mean ± SD pairs found in this unit.",
            "note_zh": "本分析单元未提取到 Mean ± SD / Mean (SD) 成对统计量。",
        }

    invalid_sd: list[dict[str, Any]] = []
    cvs: list[float] = []
    sd_raws: list[str] = []
    grim_checked = 0
    grim_failed: list[dict[str, Any]] = []
    grimmer_checked = 0
    grimmer_failed: list[dict[str, Any]] = []

    for p in pairs:
        if p.sd < 0.0:
            invalid_sd.append({
                "mean": p.mean_raw, "sd": p.sd_raw, "reason": "Negative SD",
                "location": f"{p.row_label or p.col_name or p.unit_id}",
            })
        elif abs(p.mean) > 1e-9 and p.sd > 0.0:
            cvs.append(p.sd / abs(p.mean))
        if p.sd_decimals >= 2 and p.sd > 0.0:
            sd_raws.append(f"{p.sd:.{p.sd_decimals}f}")

        # GRIM / GRIMMER eligibility:
        # Requires explicit small N, non-continuous physical unit, AND either user-forced N or integer-scale label hint
        n_eff = force_grim_n if force_grim_n is not None else p.n_hint
        unit_is_continuous = bool(p.measurement_unit and CONTINUOUS_UNIT_RE.search(p.measurement_unit))
        label_str = f"{p.col_name} {p.row_label} {p.unit_id}"
        ctx_is_continuous = bool(CONTINUOUS_UNIT_RE.search(label_str))
        has_int_scale_hint = bool(INTEGER_SCALE_HINT_RE.search(label_str))
        if (
            n_eff is not None
            and 2 <= n_eff <= 99
            and p.mean_decimals in (1, 2)
            and n_eff < 10 ** p.mean_decimals
            and (force_grim_n is not None or (has_int_scale_hint and not unit_is_continuous and not ctx_is_continuous))
        ):
            grim_checked += 1
            if not grim_is_possible(p.mean, p.mean_decimals, n_eff):
                grim_failed.append({
                    "mean_raw": p.mean_raw,
                    "sd_raw": p.sd_raw,
                    "n": n_eff,
                    "decimals": p.mean_decimals,
                    "row_label": p.row_label,
                    "col_name": p.col_name,
                    "context": p.context[:140],
                })
            elif not p.is_sem and p.sd_decimals in (1, 2) and p.sd >= 0.0:
                grimmer_checked += 1
                if not grimmer_is_possible(p.mean, p.mean_decimals, p.sd, p.sd_decimals, n_eff):
                    grimmer_failed.append({
                        "mean_raw": p.mean_raw,
                        "sd_raw": p.sd_raw,
                        "n": n_eff,
                        "row_label": p.row_label,
                        "col_name": p.col_name,
                        "context": p.context[:140],
                    })

    # CV Uniformity check (paper-mill hallmark: SD = fixed % of Mean)
    cv_uniform_flag = False
    cv_summary: dict[str, Any] = {}
    if len(cvs) >= 6:
        arr_cv = np.asarray(cvs, dtype=np.float64)
        cv_med = float(np.median(arr_cv))
        cv_mean = float(np.mean(arr_cv))
        cv_sd = float(np.std(arr_cv))
        q25, q75 = float(np.percentile(arr_cv, 25)), float(np.percentile(arr_cv, 75))
        cv_iqr = q75 - q25
        rel_sd = (cv_sd / cv_mean) if cv_mean > 1e-9 else 1.0
        rel_iqr = (cv_iqr / cv_med) if cv_med > 1e-9 else 1.0
        # Also verify that the means themselves span nontrivial variation (not all the exact same number)
        means_arr = np.asarray([abs(p.mean) for p in pairs if abs(p.mean) > 1e-9 and p.sd > 0.0], dtype=np.float64)
        mean_spread_cv = float(np.std(means_arr) / max(1e-9, float(np.mean(means_arr))))
        cv_summary = {
            "count": len(cvs),
            "median_cv": round(cv_med, 4),
            "mean_cv": round(cv_mean, 4),
            "sd_of_cv": round(cv_sd, 4),
            "iqr_of_cv": round(cv_iqr, 4),
            "rel_sd_of_cv": round(rel_sd, 4),
            "rel_iqr_of_cv": round(rel_iqr, 4),
            "mean_spread_cv": round(mean_spread_cv, 4),
        }
        # Flag if CVs are eerily tight across varying means
        if rel_sd < 0.14 and rel_iqr < 0.14 and mean_spread_cv > 0.15 and 0.01 <= cv_med <= 0.35:
            cv_uniform_flag = True

    # Repeated precise SD check
    sd_dup_rate = 0.0
    sd_dup_flag = False
    if len(sd_raws) >= 6:
        sd_dup_rate = 1.0 - (len(set(sd_raws)) / len(sd_raws))
        if sd_dup_rate >= 0.45:
            sd_dup_flag = True

    grim_fail_rate = (len(grim_failed) / grim_checked) if grim_checked > 0 else 0.0
    total_gran_fails = len(grim_failed) + len(grimmer_failed)

    if invalid_sd or (cv_uniform_flag and len(cvs) >= 8 and cv_summary.get("rel_sd_of_cv", 1.0) < 0.08) or (total_gran_fails >= 3 and (len(grim_failed) >= 3 or len(grimmer_failed) >= 3)):
        status = "HIGH_ANOMALY"
    elif cv_uniform_flag or sd_dup_flag or total_gran_fails >= 2:
        status = "SUSPICIOUS"
    else:
        status = "NORMAL"

    parts_en: list[str] = []
    parts_zh: list[str] = []
    if cv_uniform_flag:
        parts_en.append(
            f"Artificially uniform CV across {len(cvs)} groups (median CV={cv_summary['median_cv']:.1%}, rel-SD={cv_summary['rel_sd_of_cv']:.2%})"
        )
        parts_zh.append(
            f"{len(cvs)} 组 Mean±SD 的变异系数（CV）异常恒定（中位 CV={cv_summary['median_cv']:.1%}，离散度仅 {cv_summary['rel_sd_of_cv']:.2%}，疑似按固定比例生成标准差）"
        )
    if sd_dup_flag:
        parts_en.append(f"High exact repetition of multi-decimal SDs ({sd_dup_rate:.0%})")
        parts_zh.append(f"多位小数标准差（SD）完全重复率过高（{sd_dup_rate:.0%}）")
    if grim_failed:
        parts_en.append(f"GRIM failures: {len(grim_failed)}/{grim_checked} means impossible for integer scores at given N")
        parts_zh.append(f"GRIM 粒度核查发现 {len(grim_failed)}/{grim_checked} 个均值在对应样本量 N 下不可能由整数评分算得")
    if grimmer_failed:
        parts_en.append(f"GRIMMER failures: {len(grimmer_failed)}/{grimmer_checked} SDs inconsistent with integer variance parity/granularity")
        parts_zh.append(f"GRIMMER 标准差粒度核查发现 {len(grimmer_failed)}/{grimmer_checked} 个 SD 与整数方差奇偶/粒度约束矛盾")
    if invalid_sd:
        parts_en.append(f"{len(invalid_sd)} invalid negative SD value(s)")
        parts_zh.append(f"存在 {len(invalid_sd)} 处非法负值标准差")

    if not parts_en:
        note_en = f"Inspected {n_pairs} Mean ± SD pairs; CV dispersion, GRIM and GRIMMER granularity appear plausible."
        note_zh = f"共核查 {n_pairs} 组 Mean ± SD 数据，变异系数离散度、GRIM 与 GRIMMER 粒度自洽性正常。"
    else:
        note_en = "; ".join(parts_en) + "."
        note_zh = "；".join(parts_zh) + "。"

    return {
        "applicable": True,
        "n_pairs": n_pairs,
        "cv_summary": cv_summary,
        "cv_uniform_flag": cv_uniform_flag,
        "sd_dup_rate": round(sd_dup_rate, 4),
        "sd_dup_flag": sd_dup_flag,
        "grim_checked": grim_checked,
        "grim_failed": grim_failed[:20],
        "grimmer_checked": grimmer_checked,
        "grimmer_failed": grimmer_failed[:20],
        "invalid_sd": invalid_sd,
        "status": status,
        "note_en": note_en,
        "note_zh": note_zh,
    }


# ---------------------------------------------------------------------------
# Engine 6: Carlisle-Stouffer Baseline Randomization & P-Value Caliper Audit
# ---------------------------------------------------------------------------

def _recompute_nhst_p(rec: NHSTStatRecord) -> float | None:
    """Recompute two-tailed p-value from NHST test statistic (statcheck-style)."""
    from .stats_math import f_sf, student_t_two_tailed_p

    st = rec.stat_type.lower()
    if st == "t" and rec.df1 > 0:
        return student_t_two_tailed_p(rec.stat_val, rec.df1)
    if st == "f" and rec.df1 > 0 and rec.df2 and rec.df2 > 0:
        return f_sf(rec.stat_val, rec.df1, rec.df2)
    if st == "chi2" and rec.df1 > 0:
        return chi2_sf(rec.stat_val, rec.df1)
    if st == "z":
        return normal_two_tailed_p(rec.stat_val)
    if st == "r" and rec.df1 > 0 and abs(rec.stat_val) < 1.0:
        t_val = rec.stat_val * math.sqrt(rec.df1 / max(1e-12, 1.0 - rec.stat_val * rec.stat_val))
        return student_t_two_tailed_p(t_val, rec.df1)
    return None


def analyze_carlisle_and_pvalues(
    table: StructuredTableData | None,
    p_values: Sequence[PValueRecord],
    *,
    nhst_stats: Sequence[NHSTStatRecord] = (),
    default_n: int | None = None,
) -> dict[str, Any]:
    """Run Carlisle-Stouffer baseline balance test, statcheck NHST verification, and p-value caliper."""
    carlisle: dict[str, Any] = {"applicable": False, "status": "INSUFFICIENT_DATA"}

    if table is not None and table.mean_sd_pairs:
        # Group MeanSDPair by row_label (or row index embedded in context/row)
        rows_map: dict[str, list[MeanSDPair]] = {}
        for p in table.mean_sd_pairs:
            key = p.row_label.strip() or f"row_{len(rows_map)}"
            rows_map.setdefault(key, []).append(p)

        var_results: list[dict[str, Any]] = []
        for rlabel, plist in rows_map.items():
            # Deduplicate columns in same row
            seen_cols: set[str] = set()
            groups: list[tuple[float, float, int]] = []
            for p in plist:
                ck = p.col_name or str(len(seen_cols))
                if ck in seen_cols:
                    continue
                seen_cols.add(ck)
                n_val = p.n_hint or default_n
                if n_val is None or n_val < 2 or p.sd < 0.0:
                    continue
                # If SEM, convert to SD = SEM * sqrt(n)
                sd_eff = p.sd * math.sqrt(n_val) if p.is_sem else p.sd
                groups.append((p.mean, sd_eff, n_val))
            if len(groups) >= 2:
                f_stat, df1, df2, p_val = anova_from_summary(groups)
                var_results.append({
                    "variable": rlabel,
                    "k_groups": len(groups),
                    "f_stat": round(f_stat, 4),
                    "p_value": round(p_val, 6),
                })

        if len(var_results) >= 3:
            p_list = [v["p_value"] for v in var_results]
            # Clip strictly inside (0, 1) for Stouffer Z
            z_list = [normal_ppf(1.0 - min(1.0 - 1e-9, max(1e-9, pv))) for pv in p_list]
            stouffer_z = float(sum(z_list) / math.sqrt(len(z_list)))
            # p_similar: probability of observing means AT LEAST this similar under true randomization
            p_similar = normal_cdf(stouffer_z)
            # p_different: probability of observing means AT LEAST this divergent
            p_different = 1.0 - p_similar
            p_two_tailed = min(1.0, 2.0 * min(p_similar, p_different))
            ks_d, ks_p = ks_uniform_test(p_list)

            # Anti-false-positive domain rule:
            # - Excessively SIMILAR (p_similar < 0.005) is always suspicious (even if table title wasn't tagged Baseline!)
            # - Excessively DIFFERENT (p_different < 0.005) is ONLY flagged when table is a Baseline/Randomized Table 1
            if p_similar < 0.001:
                c_status = "HIGH_ANOMALY"
                c_dir = "EXCESSIVELY_SIMILAR"
                c_en = (
                    f"Carlisle-Stouffer baseline test flags excessively similar group means across {len(var_results)} variables "
                    f"(Stouffer Z={stouffer_z:+.2f}, p_similar={p_similar:.4g}, KS p={ks_p:.4g})."
                )
                c_zh = (
                    f"Carlisle–Stouffer 基线检验提示 {len(var_results)} 项变量的组间均值“过度相似”（远超随机抽样预期："
                    f"Stouffer Z={stouffer_z:+.2f}，同质侧 p={p_similar:.4g}，KS 均匀性 p={ks_p:.4g}），为随机对照表数据异常的经典信号。"
                )
            elif p_similar < 0.01:
                c_status = "SUSPICIOUS"
                c_dir = "EXCESSIVELY_SIMILAR"
                c_en = (
                    f"Group means are unusually similar across {len(var_results)} variables "
                    f"(Stouffer Z={stouffer_z:+.2f}, p_similar={p_similar:.4g})."
                )
                c_zh = (
                    f"{len(var_results)} 项变量的组间均值偏于“过度接近”（Stouffer Z={stouffer_z:+.2f}，p={p_similar:.4g}），建议核查随机分组原始数据。"
                )
            elif table.is_baseline_hint and p_different < 0.001:
                c_status = "SUSPICIOUS"
                c_dir = "EXCESSIVELY_DIFFERENT_BASELINE"
                c_en = (
                    f"Baseline table shows extreme inter-group imbalance across {len(var_results)} variables "
                    f"(Stouffer Z={stouffer_z:+.2f}, p_diff={p_different:.4g}); verify randomization or non-randomized design."
                )
                c_zh = (
                    f"基线特征表呈现显著组间失衡（Stouffer Z={stouffer_z:+.2f}，p={p_different:.4g}），建议核查随机化过程或确认是否为非随机对照表。"
                )
            else:
                c_status = "NORMAL"
                c_dir = "BALANCED" if not (p_different < 0.01) else "OUTCOME_DIFFERENCE"
                c_en = (
                    f"Carlisle-Stouffer test over {len(var_results)} variables shows no excessive-similarity signal "
                    f"(Stouffer Z={stouffer_z:+.2f}, p_similar={p_similar:.3f})."
                )
                c_zh = (
                    f"Carlisle–Stouffer 检验覆盖 {len(var_results)} 项变量，未见“过度相似”异常（Stouffer Z={stouffer_z:+.2f}，同质侧 p={p_similar:.3f}）。"
                )

            carlisle = {
                "applicable": True,
                "is_baseline_table": table.is_baseline_hint,
                "n_variables": len(var_results),
                "stouffer_z": round(stouffer_z, 3),
                "p_similar": round(p_similar, 6),
                "p_different": round(p_different, 6),
                "p_two_tailed": round(p_two_tailed, 6),
                "ks_d": round(ks_d, 4),
                "ks_p": round(ks_p, 6),
                "direction": c_dir,
                "variables": var_results[:30],
                "status": c_status,
                "note_en": c_en,
                "note_zh": c_zh,
            }

    # Reported P-value audit
    exact_ps = [p for p in p_values if p.comparator == "=" and 0.0 < p.value < 1.0]
    invalid_ps = [p.to_dict() for p in p_values if p.value < 0.0 or p.value > 1.0]
    just_below = [p for p in exact_ps if 0.040 <= p.value < 0.050]
    just_above = [p for p in exact_ps if 0.050 < p.value <= 0.060]
    n_caliper = len(just_below) + len(just_above)
    caliper_p = binomial_two_tailed_p(len(just_below), n_caliper, 0.5) if n_caliper >= 6 else 1.0
    caliper_flag = (n_caliper >= 6 and len(just_below) > len(just_above) and caliper_p < 0.02)

    if invalid_ps:
        pv_status = "HIGH_ANOMALY"
        pv_en = f"Found {len(invalid_ps)} mathematically impossible p-value(s) outside [0, 1]."
        pv_zh = f"检出 {len(invalid_ps)} 个超出 [0, 1] 区间的非法 p 值。"
    elif caliper_flag:
        pv_status = "SUSPICIOUS"
        pv_en = (
            f"P-value caliper clustering just below 0.05: {len(just_below)} in [0.040,0.050) vs "
            f"{len(just_above)} in (0.050,0.060] (binomial p={caliper_p:.4g})."
        )
        pv_zh = (
            f"p 值卡尺检验显示 0.05 阈值下方显著聚集：[0.040, 0.050) 共 {len(just_below)} 个 vs "
            f"(0.050, 0.060] 仅 {len(just_above)} 个（二项检验 p={caliper_p:.4g}），建议核查统计检验报告完整性。"
        )
    elif len(exact_ps) >= 3:
        pv_status = "NORMAL"
        pv_en = f"Inspected {len(p_values)} reported p-values ({len(exact_ps)} exact); no caliper or range anomalies."
        pv_zh = f"共扫描 {len(p_values)} 个报告 p 值（其中精确值 {len(exact_ps)} 个），未发现卡尺聚集或越界异常。"
    else:
        pv_status = "INSUFFICIENT_DATA"
        pv_en = f"Only {len(exact_ps)} exact reported p-value(s) found."
        pv_zh = f"仅检出 {len(exact_ps)} 个精确报告 p 值。"

    # statcheck-style NHST recomputation audit
    nhst_inconsistent: list[dict[str, Any]] = []
    nhst_decision_errors: list[dict[str, Any]] = []
    for nr in nhst_stats:
        recomp = _recompute_nhst_p(nr)
        if recomp is None:
            continue
        rep = nr.reported_p
        cmp_op = nr.reported_cmp
        # Allow generous rounding tolerance (+/- 0.005 or half-ULP of reported statistic)
        inconsistent = False
        if cmp_op == "=" and abs(recomp - rep) > max(0.01, rep * 0.15):
            inconsistent = True
        elif cmp_op in ("<", "<=") and recomp > rep + 0.005:
            inconsistent = True
        elif cmp_op in (">", ">=") and recomp < rep - 0.005:
            inconsistent = True

        # Gross decision error across alpha = 0.05 boundary
        rep_sig = (cmp_op in ("<", "<=") and rep <= 0.05) or (cmp_op == "=" and rep < 0.05)
        recomp_sig = recomp < 0.05
        decision_err = inconsistent and (rep_sig != recomp_sig) and abs(recomp - 0.05) > 0.005
        if inconsistent:
            entry = {
                "raw": nr.raw,
                "stat_type": nr.stat_type,
                "reported_p": f"{cmp_op} {rep:g}",
                "recomputed_p": round(recomp, 5),
                "decision_error": decision_err,
                "page": nr.page,
                "context": nr.context[:140],
            }
            nhst_inconsistent.append(entry)
            if decision_err:
                nhst_decision_errors.append(entry)

    if nhst_decision_errors:
        nhst_status = "HIGH_ANOMALY"
        nhst_en = f"statcheck-style NHST audit found {len(nhst_decision_errors)} gross decision error(s) (recomputed p crosses 0.05) out of {len(nhst_stats)} test(s)."
        nhst_zh = f"类 statcheck 统计量回算检出 {len(nhst_decision_errors)} 处显著性方向翻转（重算 p 值跨越 0.05 阈值，共检 {len(nhst_stats)} 处）。"
    elif nhst_inconsistent:
        nhst_status = "SUSPICIOUS"
        nhst_en = f"statcheck-style NHST audit found {len(nhst_inconsistent)}/{len(nhst_stats)} reporting discrepancy(ies) between test statistic and p-value."
        nhst_zh = f"类 statcheck 统计量回算发现 {len(nhst_inconsistent)}/{len(nhst_stats)} 处检验统计量与报告 p 值不匹配，建议复核自由度与计算过程。"
    elif nhst_stats:
        nhst_status = "NORMAL"
        nhst_en = f"All {len(nhst_stats)} extracted NHST test statistic(s) match their reported p-values."
        nhst_zh = f"提取到的 {len(nhst_stats)} 处 NHST 检验统计量（t/F/χ²/r）与报告 p 值全部自洽。"
    else:
        nhst_status = "INSUFFICIENT_DATA"
        nhst_en = "No inline APA-style NHST statistics (e.g., t(df)=..., p=...) found."
        nhst_zh = "未检出标准行内统计量表达式（如 t(df)=..., p=...）。"

    # Combine module status
    rank = {"HIGH_ANOMALY": 3, "SUSPICIOUS": 2, "NORMAL": 1, "INSUFFICIENT_DATA": 0}
    combined = max([carlisle["status"], pv_status, nhst_status], key=lambda s: rank[s])

    return {
        "applicable": carlisle["applicable"] or len(exact_ps) >= 3 or bool(invalid_ps) or bool(nhst_stats),
        "carlisle": carlisle,
        "nhst_statcheck": {
            "total": len(nhst_stats),
            "inconsistent_count": len(nhst_inconsistent),
            "decision_error_count": len(nhst_decision_errors),
            "inconsistent": nhst_inconsistent[:20],
            "status": nhst_status,
            "note_en": nhst_en,
            "note_zh": nhst_zh,
        },
        "p_values": {
            "total": len(p_values),
            "exact_count": len(exact_ps),
            "just_below_005": len(just_below),
            "just_above_005": len(just_above),
            "caliper_p": round(caliper_p, 6),
            "caliper_flag": caliper_flag,
            "invalid": invalid_ps,
            "status": pv_status,
            "note_en": pv_en,
            "note_zh": pv_zh,
            "samples": [p.to_dict() for p in p_values[:30]],
        },
        "status": combined,
    }
