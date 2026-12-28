"""Context-aware scientific document & table numeric extractor.

Supports:
  - PDF (.pdf): structured table detection (PyMuPDF find_tables) + reading-order body text
  - Word (.docx): document-order tables with preceding caption matching + body paragraphs
  - Excel (.xlsx): worksheet extraction preserving displayed decimal precision via number_format
  - CSV / TSV (.csv, .tsv): lossless raw string extraction preserving trailing zeros
  - Text / Markdown (.txt, .md) & direct pasted snippets: tables, Mean±SD pairs, raw lists

Built-in anti-false-positive scientific noise filter strips References/Bibliography, DOIs,
grant IDs, citation brackets, years, structural labels (Fig. 2 / Table 1), chemical/bio
formulas (Fe3O4 / IL-6 / CD8), and (optionally) fixed lab protocol constants in prose—logging
every excluded token for full auditability.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
from typing import Any

from .forensics import (
    MeanSDPair,
    NHSTStatRecord,
    NumberRecord,
    PValueRecord,
    StructuredTableData,
    parse_number_token,
)

SUPPORTED_EXTS = {".pdf", ".docx", ".xlsx", ".csv", ".tsv", ".txt", ".md"}

# Reference section heading stop markers
REF_HEADING_RE = re.compile(
    r"^\s*(?:\d+\.?\s*)?(?:references|bibliography|literature\s+cited|works\s+cited|参考文献)\s*$",
    re.IGNORECASE,
)

# Baseline / Table 1 hint regex
BASELINE_HINT_RE = re.compile(
    r"(?:\btable\s*1\b|\bbaseline\b|\bdemographic|\bclinical\s+characteristic|\bpatient\s+characteristic|"
    r"\bpre[- ]?treatment\b|表\s*1\b|基线|一般资料|临床特征)",
    re.IGNORECASE,
)

# Sample size in header/caption: (n = 30), n=12, N = 8
SAMPLE_SIZE_RE = re.compile(r"(?:\b[nN]\s*=\s*(\d{1,5})\b|例数\s*[=：:]\s*(\d{1,5}))")

# Table caption detection
TABLE_CAPTION_RE = re.compile(r"^\s*(?:Table|Tab\.|表)\s*[S]?\d+[A-Za-z]?(?:[\.\:\s\-].*)?$", re.IGNORECASE)

# Non-numeric metadata column headers (skip from measurement pool)
META_COL_HEADER_RE = re.compile(
    r"^(?:id|no\.?|#|index|rank|year|date|age\s*group|sample\s*id|patient\s*id|subject|case|"
    r"序号|编号|年份|日期|组别|分组|项目|指标|变量|参数|parameter|variable|characteristic|item|group|day|week|time)$",
    re.IGNORECASE,
)

# Scientific noise masks for prose extraction
DOI_URL_RE = re.compile(r"(?:https?://\S+|10\.\d{4,9}/[^\s,;]+|\b(?:PMID|PMCID|ISBN|ISSN|NCT|DOI)\s*[:#]?\s*[A-Za-z0-9./-]+)", re.IGNORECASE)
CITATION_BRACKET_RE = re.compile(r"\[\s*\d+(?:\s*[-–—,]\s*\d+)*\s*\]")
GRANT_RE = re.compile(
    r"\b(?:Grant|No\.?|NSFC|NIH|R01|U01|Project|Contract|Funding|基金|项目编号)\s*[:#]?\s*[A-Za-z0-9-]{4,20}\b",
    re.IGNORECASE,
)
STRUCTURAL_LABEL_RE = re.compile(
    r"\b(?:Fig(?:ure)?s?\.?|Tables?|Tab\.?|Schemes?|Eq(?:uation)?\.?|Sec(?:tion)?\.?|Panel|Step|Group|Phase|Stage|Page|Line|Ref\.?|Supplementary\s+(?:Fig|Table)\.?)\s*[S]?\d+(?:\.\d+)*[a-zA-Z]?\b",
    re.IGNORECASE,
)
CHEM_BIO_RE = re.compile(
    r"\b(?:(?:[A-Z][a-z]?\d+){2,}|[A-Z][a-z]?\d+(?=[+-]|\b)|"
    r"IL-\d+[a-zA-Zαβγ]?|TNF-[αβa-zA-Z]?\d*|IFN-[αβγ]|TGF-[βb]\d*|CD\d+[+-]?|"
    r"PEG\d+|PCL\d+|PLGA\d*|H2O2?|CO2|O2|N2|NO2|Fe3O4|Fe2O3|TiO2|SiO2|ZnO|CaCl2|NaCl|KCl|MgCl2|NaOH|"
    r"T1|T2|T2\*|p53|p21|p16|miR-\d+[a-z]?|mRNA|rRNA|2D|3D|4D|96-well|24-well|6-well|12-well)\b"
)
# Protocol constants in prose (e.g., 37 °C, 5% CO2, pH 7.4, 24 h)
PROTOCOL_CONST_RE = re.compile(
    r"(?:(?:-?\d+(?:\.\d+)?)\s*(?:°C|℃)\b|"
    r"\b5\s*%\s*CO\s*2\b|"
    r"\bpH\s*\d+(?:\.\d+)?\b|"
    r"\b(?:1|2|3|4|6|8|12|24|48|72|96)\s*(?:h|hr|hrs|hours?|min|mins|minutes?|days?|d|weeks?|wk)\b|"
    r"\b\d{3,5}\s*rpm\b)",
    re.IGNORECASE,
)

# Mean ± SD / Mean (SD) / Mean ± SEM extraction
NUM_PAT = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
MEAN_PM_SD_RE = re.compile(
    rf"(?P<mean>{NUM_PAT})\s*(?:±|\+/-|\+-)\s*(?P<sd>{NUM_PAT})(?:\s*(?P<unit>%|mg/mL|μg/mL|ug/mL|ng/mL|pg/mL|mmHg|kPa|MPa|mm|cm|nm|μm|um|mL|μL|g/L|mg/dL|mmol/L|U/L|°C|℃|mV|s|min|h))?"
)
MEAN_PAREN_SD_RE = re.compile(
    rf"(?P<mean>{NUM_PAT})\s*\(\s*(?P<sd>\d+(?:\.\d+)?)\s*\)"
)
PVAL_RE = re.compile(
    r"\b[pP]\s*(?P<cmp><=|>=|=|<|>)\s*(?P<val>(?:0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|1(?:\.0+)?))\b"
)
# statcheck-style inline NHST regexes: t(28)=2.45, p=0.021; F(2, 45)=4.12, p<0.05; chi2(3)=9.21, p=0.027; r(30)=0.45, p=0.01
NHST_T_RE = re.compile(
    r"\bt\s*\(\s*(?P<df>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<val>[+-]?\d+(?:\.\d+)?)\s*[,;]\s*[pP]\s*(?P<cmp><=|>=|=|<|>)\s*(?P<p>0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
)
NHST_F_RE = re.compile(
    r"\bF\s*\(\s*(?P<df1>\d+(?:\.\d+)?)\s*[,;]\s*(?P<df2>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<val>\d+(?:\.\d+)?)\s*[,;]\s*[pP]\s*(?P<cmp><=|>=|=|<|>)\s*(?P<p>0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
)
NHST_CHI2_RE = re.compile(
    r"(?:χ2|χ²|chi2|chi-square)\s*\(\s*(?:df\s*=\s*)?(?P<df>\d+(?:\.\d+)?)(?:\s*,\s*[nN]\s*=\s*\d+)?\s*\)\s*=\s*(?P<val>\d+(?:\.\d+)?)\s*[,;]\s*[pP]\s*(?P<cmp><=|>=|=|<|>)\s*(?P<p>0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)",
    re.IGNORECASE,
)
NHST_R_RE = re.compile(
    r"\br\s*\(\s*(?P<df>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<val>[+-]?0?\.\d+)\s*[,;]\s*[pP]\s*(?P<cmp><=|>=|=|<|>)\s*(?P<p>0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
)
GENERIC_NUM_RE = re.compile(
    rf"(?<![A-Za-z0-9_./-])(?P<num>{NUM_PAT}(?:[eE][+-]?\d+)?)(?:\s*(?P<unit>%|mg/mL|μg/mL|ug/mL|ng/mL|pg/mL|mmHg|kPa|MPa|mm|cm|nm|μm|um|mL|μL|g/L|mg/dL|mmol/L|U/L|°C|℃|mV|s|min|h))?(?![A-Za-z0-9_])"
)
SEM_HINT_RE = re.compile(r"\b(?:SEM|S\.E\.M\.|SE)\b", re.IGNORECASE)


@dataclass
class ExcludedToken:
    """Audit record of a number filtered out by the scientific noise filter."""

    raw: str
    reason: str
    unit_id: str
    page: int | None = None
    context: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "reason": self.reason,
            "unit_id": self.unit_id,
            "page": self.page,
            "context": self.context,
        }


@dataclass
class ExtractedDocument:
    """All structured tables, body numbers, pairs, p-values, and audit logs from one input."""

    doc_id: str
    source_path: str
    file_type: str
    title: str
    tables: list[StructuredTableData] = field(default_factory=list)
    body_records: list[NumberRecord] = field(default_factory=list)
    body_mean_sd: list[MeanSDPair] = field(default_factory=list)
    body_p_values: list[PValueRecord] = field(default_factory=list)
    body_nhst_stats: list[NHSTStatRecord] = field(default_factory=list)
    excluded: list[ExcludedToken] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _snippet(text: str, start: int, end: int, radius: int = 45) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return re.sub(r"\s+", " ", text[lo:hi]).strip()


def _detect_sample_size(text: str) -> int | None:
    m = SAMPLE_SIZE_RE.search(text or "")
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    try:
        val = int(raw)
        return val if val >= 2 else None
    except ValueError:
        return None


def _is_year_value(raw: str, val: float, decimals: int) -> bool:
    if decimals != 0:
        return False
    clean = raw.strip().replace(",", "")
    if len(clean) == 4 and clean.isdigit() and 1900 <= int(clean) <= 2035:
        return True
    return False


def _format_excel_cell(cell: Any) -> str:
    """Convert an openpyxl cell to a raw string preserving displayed trailing zeros."""
    val = cell.value
    if val is None:
        return ""
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, (int, float)):
        if isinstance(val, float) and (val != val):  # NaN
            return ""
        nf = str(getattr(cell, "number_format", "") or "")
        # Inspect fixed-decimal Excel formats like "0.00", "#,##0.000", "0.0%"
        if "%" in nf:
            m = re.search(r"\.(0+)", nf)
            dec = len(m.group(1)) if m else 1
            return f"{val * 100:.{dec}f}%"
        m = re.search(r"\.(0+)", nf)
        if m:
            dec = len(m.group(1))
            return f"{val:.{dec}f}"
        if isinstance(val, int):
            return str(val)
        # Fallback: avoid float repr artifacts like 1.2000000000000002
        return f"{val:.10g}"
    return str(val).strip()


def _extract_prose_block(
    text: str,
    *,
    unit_id: str,
    page: int | None,
    strict_filter: bool,
    records_out: list[NumberRecord],
    pairs_out: list[MeanSDPair],
    pvals_out: list[PValueRecord],
    excluded_out: list[ExcludedToken],
    nhst_out: list[NHSTStatRecord] | None = None,
) -> None:
    """Extract Mean±SD pairs, p-values, and clean experimental measurements from prose."""
    if not text or not text.strip():
        return

    # Track masked spans so noise & already-parsed constructs are never double-counted
    masked: list[tuple[int, int]] = []

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= ms or s >= me) for ms, me in masked)

    def _mask_regex(pattern: re.Pattern[str], reason: str) -> None:
        for m in pattern.finditer(text):
            if not _overlaps(m.start(), m.end()):
                masked.append((m.start(), m.end()))
                if re.search(r"\d", m.group(0)):
                    excluded_out.append(
                        ExcludedToken(
                            raw=m.group(0)[:40],
                            reason=reason,
                            unit_id=unit_id,
                            page=page,
                            context=_snippet(text, m.start(), m.end()),
                        )
                    )

    # Step 1: Mask non-data scientific tokens
    _mask_regex(DOI_URL_RE, "DOI_OR_URL")
    _mask_regex(CITATION_BRACKET_RE, "CITATION_BRACKET")
    _mask_regex(GRANT_RE, "GRANT_OR_ID")
    _mask_regex(STRUCTURAL_LABEL_RE, "STRUCTURAL_LABEL")
    _mask_regex(CHEM_BIO_RE, "CHEMICAL_OR_BIO_TOKEN")
    if strict_filter:
        _mask_regex(PROTOCOL_CONST_RE, "PROTOCOL_CONSTANT")

    # Step 1.5: Extract statcheck-style inline NHST expressions (t, F, chi2, r)
    if nhst_out is not None:
        for stype, pat in (("t", NHST_T_RE), ("F", NHST_F_RE), ("chi2", NHST_CHI2_RE), ("r", NHST_R_RE)):
            for m in pat.finditer(text):
                if _overlaps(m.start(), m.end()):
                    continue
                masked.append((m.start(), m.end()))
                try:
                    val = float(m.group("val"))
                    pval = float(m.group("p"))
                    df1 = float(m.group("df1") if stype == "F" else m.group("df"))
                    df2 = float(m.group("df2")) if stype == "F" else None
                except (ValueError, IndexError):
                    continue
                ctx = _snippet(text, m.start(), m.end())
                nhst_out.append(
                    NHSTStatRecord(
                        raw=m.group(0),
                        stat_type=stype,
                        stat_val=val,
                        df1=df1,
                        df2=df2,
                        reported_cmp=m.group("cmp"),
                        reported_p=pval,
                        unit_id=unit_id,
                        page=page,
                        context=ctx,
                    )
                )
                pvals_out.append(
                    PValueRecord(
                        raw=f"p {m.group('cmp')} {m.group('p')}",
                        comparator=m.group("cmp"),
                        value=pval,
                        unit_id=unit_id,
                        page=page,
                        context=ctx,
                    )
                )

    # Step 2: Extract p-values
    for m in PVAL_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        masked.append((m.start(), m.end()))
        try:
            pval = float(m.group("val"))
        except ValueError:
            continue
        pvals_out.append(
            PValueRecord(
                raw=m.group(0),
                comparator=m.group("cmp"),
                value=pval,
                unit_id=unit_id,
                page=page,
                context=_snippet(text, m.start(), m.end()),
            )
        )

    # Step 3: Extract Mean ± SD / Mean ± SEM
    is_sem_ctx = bool(SEM_HINT_RE.search(text))
    for m in MEAN_PM_SD_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        masked.append((m.start(), m.end()))
        ctx = _snippet(text, m.start(), m.end())
        unit = m.group("unit") or ""
        rec_m = parse_number_token(
            m.group("mean"), source_type="mean_sd_mean", unit_id=unit_id, page=page, context=ctx, measurement_unit=unit
        )
        rec_s = parse_number_token(
            m.group("sd"), source_type="mean_sd_sd", unit_id=unit_id, page=page, context=ctx, measurement_unit=unit
        )
        if rec_m and rec_s:
            records_out.append(rec_m)
            records_out.append(rec_s)
            pairs_out.append(
                MeanSDPair(
                    mean_raw=rec_m.raw,
                    sd_raw=rec_s.raw,
                    mean=rec_m.value,
                    sd=rec_s.value,
                    mean_decimals=rec_m.decimals,
                    sd_decimals=rec_s.decimals,
                    is_sem=is_sem_ctx,
                    n_hint=_detect_sample_size(ctx),
                    unit_id=unit_id,
                    page=page,
                    measurement_unit=unit,
                    context=ctx,
                )
            )

    # Step 4: Remaining generic numbers in prose
    for m in GENERIC_NUM_RE.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        raw_num = m.group("num")
        unit = m.group("unit") or ""
        ctx = _snippet(text, m.start(), m.end())
        rec = parse_number_token(
            raw_num, source_type="body_measurement", unit_id=unit_id, page=page, context=ctx, measurement_unit=unit
        )
        if rec is None:
            continue
        if _is_year_value(rec.raw, rec.value, rec.decimals):
            excluded_out.append(ExcludedToken(raw=rec.raw, reason="YEAR", unit_id=unit_id, page=page, context=ctx))
            continue
        # In prose strict mode, exclude isolated single-digit integers without decimals (e.g. "three groups -> 3")
        if strict_filter and not rec.is_decimal and abs(rec.value) < 10.0 and not unit:
            excluded_out.append(
                ExcludedToken(raw=rec.raw, reason="SMALL_PROSE_INTEGER", unit_id=unit_id, page=page, context=ctx)
            )
            continue
        records_out.append(rec)


def _populate_table_records(
    table: StructuredTableData,
    *,
    excluded_out: list[ExcludedToken],
    global_n_hint: int | None = None,
) -> None:
    """Parse numeric cells, Mean±SD pairs, and p-values from a StructuredTableData grid."""
    headers = table.headers
    caption_n = _detect_sample_size(table.title) or global_n_hint
    table_is_sem = bool(SEM_HINT_RE.search(table.title + " " + " ".join(headers)))

    # Parse column-specific sample sizes from headers
    for ci, h in enumerate(headers):
        cn = _detect_sample_size(h)
        if cn is not None:
            table.col_sample_sizes[ci] = cn

    # Determine if column is a p-value column or metadata column
    col_is_meta: dict[int, bool] = {}
    col_is_pval: dict[int, bool] = {}
    for ci, h in enumerate(headers):
        h_clean = h.strip()
        col_is_meta[ci] = bool(META_COL_HEADER_RE.match(h_clean))
        col_is_pval[ci] = bool(re.match(r"^(?:p|p[- ]?value|sig\.?|p值)$", h_clean, re.IGNORECASE))

    for ri, row in enumerate(table.rows):
        if not row:
            continue
        row_label = str(row[0]).strip() if row else f"Row {ri + 1}"
        # Check if row itself specifies n = ...
        row_n = _detect_sample_size(row_label)

        for ci, cell_raw in enumerate(row):
            cell = str(cell_raw or "").strip()
            if not cell:
                continue
            col_name = headers[ci] if ci < len(headers) else f"Col {ci + 1}"
            if col_is_meta.get(ci, False):
                if re.search(r"\d", cell):
                    excluded_out.append(
                        ExcludedToken(raw=cell[:30], reason="META_COLUMN", unit_id=table.unit_id, page=table.page, context=f"{col_name}: {cell}")
                    )
                continue

            # Explicit p-value column
            if col_is_pval.get(ci, False):
                m_cmp = re.match(r"^(<=|>=|<|>|=)?\s*(0?\.\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)$", cell)
                if m_cmp:
                    try:
                        pv = float(m_cmp.group(2))
                        table.p_values.append(
                            PValueRecord(
                                raw=cell,
                                comparator=m_cmp.group(1) or "=",
                                value=pv,
                                unit_id=table.unit_id,
                                page=table.page,
                                context=f"{row_label} | {col_name}: {cell}",
                            )
                        )
                    except ValueError:
                        pass
                continue

            # Skip pure text label column (col 0) if it contains mostly words and no Mean±SD
            if ci == 0 and re.search(r"[A-Za-z\u4e00-\u9fff]{2,}", cell) and "±" not in cell and "+/-" not in cell:
                continue

            # Check Mean ± SD in cell
            m_pm = MEAN_PM_SD_RE.search(cell)
            if m_pm:
                unit = m_pm.group("unit") or ""
                ctx = f"{row_label} | {col_name}: {cell}"
                rm = parse_number_token(
                    m_pm.group("mean"),
                    source_type="mean_sd_mean",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=ctx,
                    measurement_unit=unit,
                )
                rs = parse_number_token(
                    m_pm.group("sd"),
                    source_type="mean_sd_sd",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=ctx,
                    measurement_unit=unit,
                )
                if rm and rs:
                    table.records.append(rm)
                    table.records.append(rs)
                    n_eff = table.col_sample_sizes.get(ci) or row_n or caption_n
                    table.mean_sd_pairs.append(
                        MeanSDPair(
                            mean_raw=rm.raw,
                            sd_raw=rs.raw,
                            mean=rm.value,
                            sd=rs.value,
                            mean_decimals=rm.decimals,
                            sd_decimals=rs.decimals,
                            is_sem=table_is_sem,
                            n_hint=n_eff,
                            unit_id=table.unit_id,
                            row_label=row_label,
                            col_name=col_name,
                            page=table.page,
                            measurement_unit=unit,
                            context=ctx,
                        )
                    )
                continue

            # Check Mean (SD) in cell (only when cell is purely "num (num)" and NOT a count (%) like "12 (40.0%)")
            m_par = re.fullmatch(rf"\s*({NUM_PAT})\s*\(\s*(\d+(?:\.\d+)?)\s*\)\s*", cell)
            if m_par and "%" not in col_name:
                ctx = f"{row_label} | {col_name}: {cell}"
                rm = parse_number_token(
                    m_par.group(1),
                    source_type="mean_sd_mean",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=ctx,
                )
                rs = parse_number_token(
                    m_par.group(2),
                    source_type="mean_sd_sd",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=ctx,
                )
                if rm and rs and (rm.is_decimal or rs.is_decimal):
                    table.records.append(rm)
                    table.records.append(rs)
                    n_eff = table.col_sample_sizes.get(ci) or row_n or caption_n
                    table.mean_sd_pairs.append(
                        MeanSDPair(
                            mean_raw=rm.raw,
                            sd_raw=rs.raw,
                            mean=rm.value,
                            sd=rs.value,
                            mean_decimals=rm.decimals,
                            sd_decimals=rs.decimals,
                            is_sem=table_is_sem,
                            n_hint=n_eff,
                            unit_id=table.unit_id,
                            row_label=row_label,
                            col_name=col_name,
                            page=table.page,
                            context=ctx,
                        )
                    )
                    continue

            # Check embedded p-value in cell
            m_pv = PVAL_RE.search(cell)
            if m_pv:
                try:
                    table.p_values.append(
                        PValueRecord(
                            raw=m_pv.group(0),
                            comparator=m_pv.group("cmp"),
                            value=float(m_pv.group("val")),
                            unit_id=table.unit_id,
                            page=table.page,
                            context=f"{row_label} | {col_name}: {cell}",
                        )
                    )
                except ValueError:
                    pass
                continue

            # Check direct single numeric cell (with optional trailing % or unit)
            m_single = re.fullmatch(rf"\s*({NUM_PAT}(?:[eE][+-]?\d+)?)\s*(%)?\s*", cell)
            if m_single:
                rec = parse_number_token(
                    m_single.group(1),
                    source_type="table_cell",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=f"{row_label} | {col_name}: {cell}",
                    measurement_unit=m_single.group(2) or "",
                )
                if rec is not None:
                    if _is_year_value(rec.raw, rec.value, rec.decimals):
                        excluded_out.append(
                            ExcludedToken(raw=rec.raw, reason="YEAR", unit_id=table.unit_id, page=table.page, context=f"{col_name}: {cell}")
                        )
                    else:
                        table.records.append(rec)
                continue

            # Fallback: extract clean numeric tokens inside a compound cell (e.g., "14.2 (11.5-17.8)")
            cleaned_cell = CHEM_BIO_RE.sub(" ", cell)
            for m_num in GENERIC_NUM_RE.finditer(cleaned_cell):
                rec = parse_number_token(
                    m_num.group("num"),
                    source_type="table_cell",
                    unit_id=table.unit_id,
                    col_name=col_name,
                    row_idx=ri + 1,
                    col_idx=ci,
                    page=table.page,
                    context=f"{row_label} | {col_name}: {cell}",
                    measurement_unit=m_num.group("unit") or "",
                )
                if rec is not None and not _is_year_value(rec.raw, rec.value, rec.decimals):
                    table.records.append(rec)


# ---------------------------------------------------------------------------
# Format-Specific Extractors
# ---------------------------------------------------------------------------

def _extract_pdf(path: Path, *, strict_filter: bool, n_hint: int | None) -> ExtractedDocument:
    import pymupdf

    doc = pymupdf.open(str(path))
    title = path.stem
    result = ExtractedDocument(doc_id=path.stem, source_path=str(path), file_type="pdf", title=title)
    reached_refs = False
    table_counter = 0

    try:
        # Grab first-page title heuristic
        if len(doc) > 0:
            first_lines = [ln.strip() for ln in doc[0].get_text("text").splitlines() if len(ln.strip()) > 12]
            if first_lines:
                result.title = first_lines[0][:140]

        for pno in range(len(doc)):
            if reached_refs:
                break
            page = doc[pno]
            page_num = pno + 1
            page_h = page.rect.height
            table_bboxes: list[tuple[float, float, float, float]] = []

            # 1. Extract structured tables on page
            try:
                tf = page.find_tables()
                tables_on_page = tf.tables if tf else []
            except Exception:
                tables_on_page = []

            for tbl in tables_on_page:
                raw_rows = tbl.extract() or []
                clean_rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in raw_rows if any((c or "").strip() for c in r)]
                if len(clean_rows) < 2 or max(len(r) for r in clean_rows) < 2:
                    continue
                bbox = tuple(tbl.bbox)
                table_bboxes.append(bbox)
                table_counter += 1

                # Look right above table bbox for caption
                cap_rect = pymupdf.Rect(0, max(0, bbox[1] - 55), page.rect.width, bbox[1] + 2)
                cap_text = " ".join(ln.strip() for ln in page.get_text("text", clip=cap_rect).splitlines() if ln.strip())
                cap_title = cap_text[-140:] if cap_text else f"Table {table_counter} (Page {page_num})"
                unit_id = f"Table {table_counter} (P{page_num})"

                t_data = StructuredTableData(
                    unit_id=unit_id,
                    title=cap_title,
                    source_kind="pdf_table",
                    headers=clean_rows[0],
                    rows=clean_rows[1:],
                    page=page_num,
                    is_baseline_hint=bool(BASELINE_HINT_RE.search(cap_title + " " + " ".join(clean_rows[0]))),
                )
                _populate_table_records(t_data, excluded_out=result.excluded, global_n_hint=n_hint)
                if t_data.records or t_data.p_values:
                    result.tables.append(t_data)

            # 2. Extract body text excluding headers/footers and table bboxes
            blocks = page.get_text("blocks") or []
            # Sort in reading order (detect simple 2-column vs 1-column)
            page_w = page.rect.width
            mid_x = page_w * 0.5
            narrow_blocks = [b for b in blocks if b[6] == 0 and (b[2] - b[0]) < page_w * 0.48]
            is_two_col = len(narrow_blocks) >= 6
            if is_two_col:
                blocks.sort(key=lambda b: (0 if (b[0] + b[2]) * 0.5 < mid_x else 1, b[1]))
            else:
                blocks.sort(key=lambda b: (b[1], b[0]))

            page_lines: list[str] = []
            for b in blocks:
                if b[6] != 0:
                    continue
                x0, y0, x1, y1, txt = b[0], b[1], b[2], b[3], b[4]
                # Skip running header/footer bands
                if y1 < page_h * 0.055 or y0 > page_h * 0.945:
                    continue
                # Skip text inside already-parsed tables
                in_table = any(
                    not (x1 < tb[0] or x0 > tb[2] or y1 < tb[1] or y0 > tb[3])
                    for tb in table_bboxes
                )
                if in_table:
                    continue
                for ln in txt.splitlines():
                    s = ln.strip()
                    if not s:
                        continue
                    if REF_HEADING_RE.match(s):
                        reached_refs = True
                        break
                    # Skip isolated margin line numbers
                    if re.fullmatch(r"\d{1,4}", s):
                        continue
                    page_lines.append(s)
                if reached_refs:
                    break

            body_chunk = " ".join(page_lines)
            _extract_prose_block(
                body_chunk,
                unit_id=f"Body (P{page_num})",
                page=page_num,
                strict_filter=strict_filter,
                records_out=result.body_records,
                pairs_out=result.body_mean_sd,
                pvals_out=result.body_p_values,
                excluded_out=result.excluded,
                nhst_out=result.body_nhst_stats,
            )
    finally:
        doc.close()

    return result


def _extract_docx(path: Path, *, strict_filter: bool, n_hint: int | None) -> ExtractedDocument:
    import docx as py_docx
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = py_docx.Document(str(path))
    result = ExtractedDocument(doc_id=path.stem, source_path=str(path), file_type="docx", title=path.stem)

    # First substantive paragraph as title
    for p in doc.paragraphs:
        t = p.text.strip()
        if len(t) >= 8:
            result.title = t[:140]
            break

    reached_refs = False
    last_caption = ""
    table_counter = 0

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            p = Paragraph(child, doc)
            txt = p.text.strip()
            if not txt:
                continue
            if REF_HEADING_RE.match(txt):
                reached_refs = True
                break
            if TABLE_CAPTION_RE.match(txt):
                last_caption = txt[:160]
                continue
            _extract_prose_block(
                txt,
                unit_id="Manuscript Body",
                page=None,
                strict_filter=strict_filter,
                records_out=result.body_records,
                pairs_out=result.body_mean_sd,
                pvals_out=result.body_p_values,
                excluded_out=result.excluded,
                nhst_out=result.body_nhst_stats,
            )
        elif isinstance(child, CT_Tbl) and not reached_refs:
            tbl = Table(child, doc)
            grid: list[list[str]] = []
            for row in tbl.rows:
                vals = [re.sub(r"\s+", " ", c.text).strip() for c in row.cells]
                if any(vals):
                    grid.append(vals)
            if len(grid) < 2:
                continue
            table_counter += 1
            title = last_caption or f"Table {table_counter}"
            last_caption = ""
            unit_id = f"Table {table_counter}"
            t_data = StructuredTableData(
                unit_id=unit_id,
                title=title,
                source_kind="docx_table",
                headers=grid[0],
                rows=grid[1:],
                is_baseline_hint=bool(BASELINE_HINT_RE.search(title + " " + " ".join(grid[0]))),
            )
            _populate_table_records(t_data, excluded_out=result.excluded, global_n_hint=n_hint)
            if t_data.records or t_data.p_values:
                result.tables.append(t_data)

    return result


def _extract_xlsx(path: Path, *, n_hint: int | None) -> ExtractedDocument:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=False)
    result = ExtractedDocument(doc_id=path.stem, source_path=str(path), file_type="xlsx", title=path.stem)

    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            grid: list[list[str]] = []
            for row in ws.iter_rows():
                vals = [_format_excel_cell(c) for c in row]
                if any(v.strip() for v in vals):
                    grid.append(vals)
            if not grid:
                continue

            # Detect whether row 0 is a header row (contains non-numeric labels) or pure data
            first_row = grid[0]
            first_is_header = any(
                v and parse_number_token(v.rstrip("%")) is None and "±" not in v for v in first_row
            )
            if first_is_header and len(grid) >= 2:
                headers = first_row
                data_rows = grid[1:]
            else:
                headers = [f"Col {i + 1}" for i in range(max(len(r) for r in grid))]
                data_rows = grid

            t_data = StructuredTableData(
                unit_id=f"Sheet: {sheet_name}",
                title=f"{path.stem} — {sheet_name}",
                source_kind="excel_sheet",
                headers=headers,
                rows=data_rows,
                is_baseline_hint=bool(BASELINE_HINT_RE.search(sheet_name + " " + " ".join(headers))),
            )
            _populate_table_records(t_data, excluded_out=result.excluded, global_n_hint=n_hint)
            if t_data.records or t_data.p_values:
                result.tables.append(t_data)
    finally:
        wb.close()

    return result


def _extract_delimited_text(
    text: str,
    *,
    doc_id: str,
    source_path: str,
    file_type: str,
    strict_filter: bool,
    n_hint: int | None,
) -> ExtractedDocument:
    result = ExtractedDocument(doc_id=doc_id, source_path=source_path, file_type=file_type, title=doc_id)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return result

    # 1. Explicit CSV / TSV file or clearly delimited pasted table
    delimiter: str | None = None
    if file_type == "csv":
        delimiter = ","
    elif file_type == "tsv":
        delimiter = "\t"
    else:
        # Auto-detect Markdown table or TSV/CSV snippet in pasted/text input
        pipe_lines = [ln for ln in lines if ln.count("|") >= 2]
        tab_lines = [ln for ln in lines if "\t" in ln]
        comma_counts = [ln.count(",") for ln in lines]
        uniform_csv = (
            len(lines) >= 3
            and comma_counts[0] >= 1
            and sum(1 for c in comma_counts if c == comma_counts[0]) >= len(lines) * 0.8
            and all(len(ln) < 160 for ln in lines[:10])
        )
        if len(pipe_lines) >= 3:
            grid = []
            for ln in pipe_lines:
                if re.fullmatch(r"[\s|:\-]+", ln):
                    continue
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                grid.append(cells)
            if len(grid) >= 2:
                t_data = StructuredTableData(
                    unit_id="Table 1",
                    title=f"{doc_id} (Markdown Table)",
                    source_kind="md_table",
                    headers=grid[0],
                    rows=grid[1:],
                    is_baseline_hint=bool(BASELINE_HINT_RE.search(text[:200])),
                )
                _populate_table_records(t_data, excluded_out=result.excluded, global_n_hint=n_hint)
                if t_data.records or t_data.p_values:
                    result.tables.append(t_data)
                return result
        elif len(tab_lines) >= 3 and len(tab_lines) >= len(lines) * 0.6:
            delimiter = "\t"
        elif uniform_csv:
            delimiter = ","

    if delimiter is not None:
        reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
        grid = [[c.strip() for c in r] for r in reader if any(c.strip() for c in r)]
        if grid:
            first_row = grid[0]
            first_is_header = any(
                v and parse_number_token(v.rstrip("%")) is None and "±" not in v for v in first_row
            )
            if first_is_header and len(grid) >= 2:
                headers = first_row
                data_rows = grid[1:]
            else:
                headers = [f"Col {i + 1}" for i in range(max(len(r) for r in grid))]
                data_rows = grid

            t_data = StructuredTableData(
                unit_id="Data Table",
                title=doc_id,
                source_kind="csv_table" if file_type in ("csv", "tsv") else "pasted",
                headers=headers,
                rows=data_rows,
                is_baseline_hint=bool(BASELINE_HINT_RE.search(doc_id + " " + " ".join(headers))),
            )
            _populate_table_records(t_data, excluded_out=result.excluded, global_n_hint=n_hint)
            if t_data.records or t_data.p_values:
                result.tables.append(t_data)
            return result

    # 2. Check if pasted text is a clean raw list of numbers (e.g. copied single Excel column)
    raw_tokens = re.split(r"[\s,;]+", text.strip())
    parsed_raw = [parse_number_token(tok, source_type="raw_value", unit_id="Pasted Series") for tok in raw_tokens if tok]
    valid_raw = [r for r in parsed_raw if r is not None]
    if len(valid_raw) >= 5 and len(valid_raw) >= len(raw_tokens) * 0.75:
        t_data = StructuredTableData(
            unit_id="Pasted Series",
            title=doc_id,
            source_kind="pasted",
            headers=["Value"],
            rows=[[r.raw] for r in valid_raw],
        )
        for idx, rec in enumerate(valid_raw):
            rec.row_idx = idx + 1
            rec.col_idx = 0
            rec.col_name = "Value"
        t_data.records = valid_raw
        result.tables.append(t_data)
        return result

    # 3. General prose / mixed text extraction (stop at References)
    prose_lines: list[str] = []
    for ln in lines:
        if REF_HEADING_RE.match(ln.strip()):
            break
        prose_lines.append(ln)
    _extract_prose_block(
        "\n".join(prose_lines),
        unit_id="Text Body",
        page=None,
        strict_filter=strict_filter,
        records_out=result.body_records,
        pairs_out=result.body_mean_sd,
        pvals_out=result.body_p_values,
        excluded_out=result.excluded,
        nhst_out=result.body_nhst_stats,
    )
    return result


def extract_document(
    path: Path | str,
    *,
    strict_filter: bool = True,
    n_hint: int | None = None,
) -> ExtractedDocument:
    """Extract numeric observations and structured tables from any supported file."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(p, strict_filter=strict_filter, n_hint=n_hint)
    if ext == ".docx":
        return _extract_docx(p, strict_filter=strict_filter, n_hint=n_hint)
    if ext == ".xlsx":
        return _extract_xlsx(p, n_hint=n_hint)
    if ext in (".csv", ".tsv", ".txt", ".md"):
        text = p.read_text(encoding="utf-8", errors="replace")
        return _extract_delimited_text(
            text,
            doc_id=p.stem,
            source_path=str(p),
            file_type=ext.lstrip("."),
            strict_filter=strict_filter,
            n_hint=n_hint,
        )
    raise ValueError(f"Unsupported file format: {ext}")


def extract_from_text(
    text: str,
    *,
    label: str = "Quick Self-Test",
    strict_filter: bool = True,
    n_hint: int | None = None,
) -> ExtractedDocument:
    """Extract numeric observations from raw pasted text, numbers, or tables."""
    return _extract_delimited_text(
        text,
        doc_id=label,
        source_path="<pasted>",
        file_type="paste",
        strict_filter=strict_filter,
        n_hint=n_hint,
    )


def collect_input_files(target: Path, recursive: bool = False) -> list[Path]:
    """Collect all supported manuscript / spreadsheet files from a file or folder."""
    if target.is_file():
        return [target] if target.suffix.lower() in SUPPORTED_EXTS else []
    if target.is_dir():
        pattern = "**/*" if recursive else "*"
        return sorted(
            p for p in target.glob(pattern)
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS and not p.name.startswith("~$")
        )
    return []
