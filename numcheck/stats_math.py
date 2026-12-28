"""Pure Python + NumPy high-precision statistical math (zero SciPy dependency).

Implements exact / double-precision survival functions and distribution tests:
- Standard normal CDF / two-tailed p-value
- Regularized upper incomplete gamma Q(a, x) -> Chi-Square survival function
- Regularized incomplete beta I_x(a, b) -> Student-t / Welch-t / F-test / Binomial p-values
- Exact / Monte Carlo multinomial chi-square goodness-of-fit p-value
- Asymptotic Kolmogorov-Smirnov & Kuiper V test p-values
- Benjamini-Hochberg FDR p-value adjustment
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np

SQRT2 = math.sqrt(2.0)


def normal_cdf(z: float) -> float:
    """Standard normal cumulative distribution function Phi(z)."""
    return 0.5 * math.erfc(-z / SQRT2)


def normal_sf(z: float) -> float:
    """Standard normal survival function 1 - Phi(z)."""
    return 0.5 * math.erfc(z / SQRT2)


def normal_two_tailed_p(z: float) -> float:
    """Two-tailed p-value for a standard normal Z statistic."""
    if not math.isfinite(z):
        return 1.0
    return min(1.0, max(0.0, math.erfc(abs(z) / SQRT2)))


def normal_ppf(p: float) -> float:
    """Acklam's rational approximation to the standard normal inverse CDF (precision < 1.15e-9)."""
    if p <= 0.0:
        return -38.0
    if p >= 1.0:
        return 38.0
    if p == 0.5:
        return 0.0

    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )

    p_low = 0.02425
    p_high = 1.0 - p_low

    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
        )
    if p <= p_high:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (
            ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q) + 1.0
    )


def _gamma_p_series(a: float, x: float, eps: float = 1e-13, max_iter: int = 500) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion (best for x < a + 1)."""
    if x <= 0.0:
        return 0.0
    gln = math.lgamma(a)
    ap = a
    term = 1.0 / a
    total = term
    for _ in range(max_iter):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * eps:
            break
    val = total * math.exp(-x + a * math.log(x) - gln)
    return min(1.0, max(0.0, val))


def _gamma_q_cf(a: float, x: float, eps: float = 1e-13, max_iter: int = 500) -> float:
    """Regularized upper incomplete gamma Q(a, x) via Lentz's continued fraction (best for x >= a + 1)."""
    gln = math.lgamma(a)
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b if abs(b) > fpmin else 1.0 / fpmin
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    val = math.exp(-x + a * math.log(x) - gln) * h
    return min(1.0, max(0.0, val))


def gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0.0:
        return 0.0
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_p_series(a, x)))
    return _gamma_q_cf(a, x)


def chi2_sf(x: float, df: int | float) -> float:
    """Chi-square survival function P(X >= x) with df degrees of freedom."""
    if df <= 0:
        return 1.0
    if x <= 0.0:
        return 1.0
    if not math.isfinite(x):
        return 0.0
    return gamma_q(0.5 * float(df), 0.5 * float(x))


def _betacf(a: float, b: float, x: float, eps: float = 1e-13, max_iter: int = 400) -> float:
    """Continued fraction for incomplete beta function I_x(a, b) via Modified Lentz's method."""
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return min(1.0, max(0.0, bt * _betacf(a, b, x) / a))
    return min(1.0, max(0.0, 1.0 - bt * _betacf(b, a, 1.0 - x) / b))


def student_t_two_tailed_p(t_stat: float, df: float) -> float:
    """Two-tailed p-value for Student's t-distribution."""
    if df <= 0.0 or not math.isfinite(t_stat):
        return 1.0
    if t_stat == 0.0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return min(1.0, max(0.0, betainc(0.5 * df, 0.5, x)))


def f_sf(f_stat: float, df1: float, df2: float) -> float:
    """Survival function P(F >= f_stat) for the F-distribution."""
    if df1 <= 0.0 or df2 <= 0.0 or not math.isfinite(f_stat):
        return 1.0
    if f_stat <= 0.0:
        return 1.0
    x = df2 / (df2 + df1 * f_stat)
    return min(1.0, max(0.0, betainc(0.5 * df2, 0.5 * df1, x)))


def welch_t_test_from_summary(
    mean1: float, sd1: float, n1: int, mean2: float, sd2: float, n2: int
) -> tuple[float, float, float]:
    """Two-sample Welch's t-test from summary statistics -> (t_stat, df, two_tailed_p)."""
    if n1 < 2 or n2 < 2 or sd1 < 0.0 or sd2 < 0.0:
        return 0.0, 0.0, 1.0
    v1 = (sd1 * sd1) / n1
    v2 = (sd2 * sd2) / n2
    se2 = v1 + v2
    if se2 <= 0.0:
        return (0.0, float(n1 + n2 - 2), 1.0 if mean1 == mean2 else 0.0)
    t_stat = (mean1 - mean2) / math.sqrt(se2)
    denom = (v1 * v1) / (n1 - 1) + (v2 * v2) / (n2 - 1)
    df = (se2 * se2) / denom if denom > 0.0 else float(n1 + n2 - 2)
    return t_stat, df, student_t_two_tailed_p(t_stat, df)


def anova_from_summary(groups: Sequence[tuple[float, float, int]]) -> tuple[float, float, float, float]:
    """One-way ANOVA from (mean, sd, n) tuples -> (F_stat, df1, df2, p_value)."""
    valid = [(m, s, n) for m, s, n in groups if n >= 2 and s >= 0.0]
    k = len(valid)
    if k < 2:
        return 0.0, 0.0, 0.0, 1.0
    if k == 2:
        t_stat, df, p_val = welch_t_test_from_summary(
            valid[0][0], valid[0][1], valid[0][2], valid[1][0], valid[1][1], valid[1][2]
        )
        return t_stat * t_stat, 1.0, df, p_val

    n_total = sum(n for _, _, n in valid)
    if n_total <= k:
        return 0.0, float(k - 1), 0.0, 1.0
    grand_mean = sum(m * n for m, _, n in valid) / n_total
    ss_between = sum(n * (m - grand_mean) ** 2 for m, _, n in valid)
    ss_within = sum((n - 1) * (s * s) for _, s, n in valid)
    df1 = float(k - 1)
    df2 = float(n_total - k)
    if ss_within <= 0.0:
        return (0.0, df1, df2, 1.0 if ss_between == 0.0 else 0.0)
    ms_between = ss_between / df1
    ms_within = ss_within / df2
    f_stat = ms_between / ms_within
    return f_stat, df1, df2, f_sf(f_stat, df1, df2)


def binomial_two_tailed_p(k: int, n: int, p0: float) -> float:
    """Exact two-tailed binomial test p-value (sum of outcomes with prob <= P(X=k))."""
    if n <= 0:
        return 1.0
    if not (0.0 < p0 < 1.0):
        return 1.0
    if n > 2000:
        # Normal approximation with continuity correction for huge n
        mean = n * p0
        sd = math.sqrt(n * p0 * (1.0 - p0))
        if sd <= 0.0:
            return 1.0
        z = (abs(k - mean) - 0.5) / sd
        return normal_two_tailed_p(max(0.0, z))

    log_p = math.log(p0)
    log_q = math.log(1.0 - p0)
    lg_n1 = math.lgamma(n + 1)

    def _pmf(i: int) -> float:
        return math.exp(lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q)

    pk = _pmf(k)
    tol = pk * (1.0 + 1e-12)
    total = sum(_pmf(i) for i in range(n + 1) if _pmf(i) <= tol)
    return min(1.0, max(0.0, total))


def multinomial_chi2_mc(
    observed: Sequence[int],
    expected_probs: Sequence[float],
    n_sim: int = 5000,
    seed: int = 20261228,
) -> tuple[float, float, float]:
    """Compute Pearson chi2, asymptotic p-value, and Monte Carlo exact p-value.

    Returns (chi2_stat, asymp_p, mc_p).
    """
    obs = np.asarray(observed, dtype=np.float64)
    probs = np.asarray(expected_probs, dtype=np.float64)
    probs = probs / probs.sum()
    n = int(obs.sum())
    k = len(obs)
    if n <= 0 or k < 2:
        return 0.0, 1.0, 1.0

    exp = n * probs
    with np.errstate(divide="ignore", invalid="ignore"):
        chi2_obs = float(np.sum((obs - exp) ** 2 / exp))
    asymp_p = chi2_sf(chi2_obs, df=k - 1)

    if n_sim <= 0:
        return chi2_obs, asymp_p, asymp_p

    rng = np.random.default_rng(seed)
    sims = rng.multinomial(n, probs, size=n_sim).astype(np.float64)
    chi2_sims = np.sum((sims - exp) ** 2 / exp, axis=1)
    mc_p = float((np.sum(chi2_sims >= chi2_obs - 1e-12) + 1.0) / (n_sim + 1.0))
    return chi2_obs, asymp_p, mc_p


def ks_uniform_test(values: Sequence[float]) -> tuple[float, float]:
    """One-sample Kolmogorov-Smirnov test against Uniform(0, 1) -> (D_stat, p_value)."""
    arr = np.sort(np.asarray(values, dtype=np.float64))
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n == 0:
        return 0.0, 1.0
    arr = np.clip(arr, 0.0, 1.0)
    ecdf_hi = np.arange(1, n + 1, dtype=np.float64) / n
    ecdf_lo = np.arange(0, n, dtype=np.float64) / n
    d_plus = float(np.max(ecdf_hi - arr))
    d_minus = float(np.max(arr - ecdf_lo))
    d = max(d_plus, d_minus)
    # Stephens / Kolmogorov asymptotic series with finite-sample correction
    en = math.sqrt(n)
    lam = (en + 0.12 + 0.11 / en) * d
    if lam <= 0.0:
        return d, 1.0
    p_val = 0.0
    for j in range(1, 100):
        term = 2.0 * ((-1.0) ** (j - 1)) * math.exp(-2.0 * (j * j) * (lam * lam))
        p_val += term
        if abs(term) < 1e-12:
            break
    return d, min(1.0, max(0.0, p_val))


def kuiper_discrete_test(observed_probs: Sequence[float], expected_probs: Sequence[float], n: int) -> tuple[float, float]:
    """Kuiper V statistic for discrete CDF comparison (e.g., Benford's Law) -> (V_scaled, approx_p)."""
    if n <= 0:
        return 0.0, 1.0
    obs_cdf = np.cumsum(np.asarray(observed_probs, dtype=np.float64))
    exp_cdf = np.cumsum(np.asarray(expected_probs, dtype=np.float64))
    diff = obs_cdf - exp_cdf
    d_plus = float(max(0.0, np.max(diff)))
    d_minus = float(max(0.0, np.max(-diff)))
    v = d_plus + d_minus
    en = math.sqrt(n)
    v_scaled = v * (en + 0.155 + 0.24 / en)
    if v_scaled < 0.4:
        return v_scaled, 1.0
    p_val = 0.0
    for j in range(1, 100):
        a = 4.0 * (j * j) * (v_scaled * v_scaled)
        term = 2.0 * (a - 1.0) * math.exp(-0.5 * a)
        p_val += term
        if abs(term) < 1e-12:
            break
    return v_scaled, min(1.0, max(0.0, p_val))


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg FDR q-values preserving input order."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda kv: kv[1])
    q_vals = [1.0] * m
    running_min = 1.0
    for rank in range(m, 0, -1):
        orig_idx, p = indexed[rank - 1]
        val = min(running_min, (p * m) / rank)
        running_min = min(1.0, max(0.0, val))
        q_vals[orig_idx] = running_min
    return q_vals


def pearson_corr(x: Sequence[float], y: Sequence[float]) -> float:
    """Safe Pearson correlation coefficient between two equal-length sequences."""
    ax = np.asarray(x, dtype=np.float64)
    ay = np.asarray(y, dtype=np.float64)
    if len(ax) < 3 or len(ax) != len(ay):
        return 0.0
    sx = float(np.std(ax))
    sy = float(np.std(ay))
    if sx <= 1e-12 or sy <= 1e-12:
        return 0.0
    return float(np.corrcoef(ax, ay)[0, 1])


def shannon_entropy_normalized(counts: Iterable[int]) -> float:
    """Normalized Shannon entropy in [0, 1] over K bins."""
    arr = np.asarray(list(counts), dtype=np.float64)
    k = len(arr)
    total = float(arr.sum())
    if total <= 0.0 or k <= 1:
        return 0.0
    p = arr[arr > 0] / total
    h = float(-np.sum(p * np.log2(p)))
    return min(1.0, max(0.0, h / math.log2(k)))
