"""Multi-unit statistical forensics orchestrator and 5-level risk classifier.

Evaluates every extracted unit (each structured Table/Sheet + Manuscript Body + Whole-Document Pool)
across all 6 forensic engines, applies Benjamini-Hochberg FDR awareness across multiple tests,
computes a 0–100 anomaly risk score, and emits non-accusatory bilingual (EN/ZH) audit verdicts.
"""

from __future__ import annotations

from datetime import datetime
import time
from typing import Any, Callable, Sequence

from . import __version__
from .extractor import ExtractedDocument
from .forensics import (
    MeanSDPair,
    NHSTStatRecord,
    NumberRecord,
    PValueRecord,
    StructuredTableData,
    analyze_benford,
    analyze_carlisle_and_pvalues,
    analyze_duplicates_and_shifts,
    analyze_mean_sd_and_grim,
    analyze_sequence_randomness,
    analyze_terminal_digits,
)
from .stats_math import benjamini_hochberg

VERDICT_ORDER = {
    "HIGH_ANOMALY": 4,
    "SUSPICIOUS": 3,
    "ROUNDING_BIAS": 2,
    "NORMAL": 1,
    "INSUFFICIENT_DATA": 0,
}

# Benign-cause guidance mapped to each forensic signal
BENIGN_GUIDANCE = {
    "terminal_rounding": (
        "Often caused by coarse instrument resolution, standard clinical rounding (nearest 0.5/5/10), or reporting precision limits. Check raw instrument exports.",
        "常见于仪器分辨率限制、临床常规修约（凑整到 0 或 5）或保留小数位策略，建议对照原始仪器导出表确认。",
    ),
    "terminal_bias": (
        "Check whether values were manually transcribed, rounded selectively, or copied from derived formulas. Verify against original unrounded lab records.",
        "建议核查是否存在手工抄录偏差、选择性修约或公式推导值，并与仪器原始未修约记录逐项比对。",
    ),
    "benford": (
        "Verify whether physical lower/upper bounds, fixed dilution steps, or unit normalization restrict the range; if unconstrained, audit raw source tables.",
        "请确认数据是否受限于物理上下界、固定梯度稀释或归一化处理；若属自然跨数量级实测值，建议复查原始汇总表。",
    ),
    "sequence": (
        "Confirm whether table rows were intentionally sorted, interleaved, or manually typed; verify column ordering against raw acquisition timestamps.",
        "请核查表格行是否经过人工排序/交叉排列，并对照原始采集顺序排查手工录入或复制拖拉痕迹。",
    ),
    "duplicates": (
        "Check for accidental Excel drag-fill, copy-paste errors across treatment columns, or duplicated supplementary sheets before submission.",
        "请重点排查 Excel 误拖拉填充、跨组复制粘贴错位或附表粘贴重复等排版失误。",
    ),
    "mean_sd": (
        "Confirm whether SDs were calculated directly from raw replicates (not estimated as a fixed %), and verify whether GRIM-flagged rows represent integer scores vs continuous units.",
        "请确认标准差是否由原始重复值直接算得（非按固定比例估算），并核对 GRIM 提示项是否为整数评分量表。",
    ),
    "carlisle": (
        "Verify randomization tables against raw baseline spreadsheets (especially matching n, SD vs SEM mix-ups, and potential copy-paste between arms).",
        "请核对基线表原始数据，重点排查样本量 n 标注错误、SD 与 SEM 混用或分组均值误复制。",
    ),
    "pvalues": (
        "Double-check exact p-value calculations and confirm all borderline tests (0.04–0.06) match raw test statistics and degrees of freedom.",
        "请复核临界区间（0.04–0.06）内的精确 p 值及其对应的统计量与自由度。",
    ),
}


def _evaluate_unit(
    *,
    doc_id: str,
    doc_title: str,
    unit_id: str,
    unit_title: str,
    unit_kind: str,
    page: int | None,
    records: Sequence[NumberRecord],
    mean_sd_pairs: Sequence[MeanSDPair],
    p_values: Sequence[PValueRecord],
    nhst_stats: Sequence[NHSTStatRecord] = (),
    table: StructuredTableData | None = None,
    n_sim: int = 5000,
    seed: int = 20261228,
    force_grim_n: int | None = None,
    default_n: int | None = None,
    sensitivity: str = "standard",
) -> dict[str, Any]:
    """Run all 6 statistical engines on a single analysis unit and synthesize verdict + risk score."""
    msd = analyze_mean_sd_and_grim(mean_sd_pairs, force_grim_n=force_grim_n)
    # Anti-FP guard: small-N integer-scale means (e.g., k/12 only ends in {0,2,3,5,7,8}) are
    # mathematically quantized and tested by GRIM/GRIMMER instead of continuous terminal-digit uniformity.
    small_n_int_scale = msd.get("grim_checked", 0) >= 4 and any(
        (p.n_hint is not None and p.n_hint <= 25) for p in mean_sd_pairs
    )
    td = analyze_terminal_digits(records, n_sim=n_sim, seed=seed, exclude_small_n_int_means=small_n_int_scale)
    bf = analyze_benford(records, n_sim=n_sim, seed=seed + 100)
    seq = analyze_sequence_randomness(records)
    dup = analyze_duplicates_and_shifts(records, table=table)
    cpv = analyze_carlisle_and_pvalues(table=table, p_values=p_values, nhst_stats=nhst_stats, default_n=default_n)

    # Collect applicable primary p-values for Benjamini-Hochberg FDR awareness
    p_entries: list[tuple[str, float]] = []
    if td.get("applicable"):
        p_entries.append(("terminal_digit", float(td["mc_p"])))
    if bf.get("applicable_first"):
        p_entries.append(("benford_first", float(bf["first"]["mc_p"])))
    if bf.get("applicable_second"):
        p_entries.append(("benford_second", float(bf["second"]["mc_p"])))
    if seq.get("applicable"):
        p_entries.append(("sequence_runs", float(seq["runs_p"])))
        p_entries.append(("sequence_repeat", float(seq["p_adj_repeat"])))
    if cpv["carlisle"].get("applicable"):
        p_entries.append(("carlisle_similar", float(cpv["carlisle"]["p_similar"])))

    fdr_map: dict[str, float] = {}
    if p_entries:
        q_vals = benjamini_hochberg([p for _, p in p_entries])
        for (name, _), q in zip(p_entries, q_vals):
            fdr_map[name] = round(q, 6)

    # Risk score (0–100) & findings aggregation
    score = 0
    high_signals = 0
    suspicious_signals = 0
    rounding_only = False
    findings_en: list[str] = []
    findings_zh: list[str] = []
    guidance_keys: list[str] = []

    sens_mult = {"strict": 1.15, "standard": 1.0, "relaxed": 0.85}.get(sensitivity, 1.0)

    # 1. Terminal digit
    if td["status"] == "HIGH_ANOMALY":
        high_signals += 1
        score += int(42 * sens_mult)
        findings_en.append("[Terminal Digit] " + td["note_en"])
        findings_zh.append("【末位数字】" + td["note_zh"])
        guidance_keys.append("terminal_bias")
    elif td["status"] == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(24 * sens_mult)
        findings_en.append("[Terminal Digit] " + td["note_en"])
        findings_zh.append("【末位数字】" + td["note_zh"])
        guidance_keys.append("terminal_bias")
    elif td["status"] == "ROUNDING_BIAS":
        rounding_only = True
        score += int(15 * sens_mult)
        findings_en.append("[0/5 Rounding] " + td["note_en"])
        findings_zh.append("【0/5 修约聚集】" + td["note_zh"])
        guidance_keys.append("terminal_rounding")

    # 2. Benford
    if bf["status"] == "HIGH_ANOMALY":
        high_signals += 1
        score += int(38 * sens_mult)
        findings_en.append("[Benford's Law] " + bf["note_en"])
        findings_zh.append("【本福特定律】" + bf["note_zh"])
        guidance_keys.append("benford")
    elif bf["status"] == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(22 * sens_mult)
        findings_en.append("[Benford's Law] " + bf["note_en"])
        findings_zh.append("【本福特定律】" + bf["note_zh"])
        guidance_keys.append("benford")

    # 3. Sequence randomness
    if seq["status"] == "HIGH_ANOMALY":
        high_signals += 1
        score += int(36 * sens_mult)
        findings_en.append("[Sequence Randomness] " + seq["note_en"])
        findings_zh.append("【序列随机性】" + seq["note_zh"])
        guidance_keys.append("sequence")
    elif seq["status"] == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(20 * sens_mult)
        findings_en.append("[Sequence Randomness] " + seq["note_en"])
        findings_zh.append("【序列随机性】" + seq["note_zh"])
        guidance_keys.append("sequence")

    # 4. Duplicates & column clones
    if dup["status"] == "HIGH_ANOMALY":
        high_signals += 1
        score += int(48 * sens_mult)
        findings_en.append("[Duplicates/Clones] " + dup["note_en"])
        findings_zh.append("【重复与列克隆】" + dup["note_zh"])
        guidance_keys.append("duplicates")
    elif dup["status"] == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(22 * sens_mult)
        findings_en.append("[Duplicates] " + dup["note_en"])
        findings_zh.append("【多位小数重复】" + dup["note_zh"])
        guidance_keys.append("duplicates")

    # 5. Mean ± SD / CV / GRIM
    if msd["status"] == "HIGH_ANOMALY":
        high_signals += 1
        score += int(42 * sens_mult)
        findings_en.append("[Mean±SD / GRIM] " + msd["note_en"])
        findings_zh.append("【均值标准差/GRIM】" + msd["note_zh"])
        guidance_keys.append("mean_sd")
    elif msd["status"] == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(25 * sens_mult)
        findings_en.append("[Mean±SD / GRIM] " + msd["note_en"])
        findings_zh.append("【均值标准差/GRIM】" + msd["note_zh"])
        guidance_keys.append("mean_sd")

    # 6. Carlisle & P-values
    c_st = cpv["carlisle"]["status"]
    if c_st == "HIGH_ANOMALY":
        high_signals += 1
        score += int(50 * sens_mult)
        findings_en.append("[Carlisle Baseline] " + cpv["carlisle"]["note_en"])
        findings_zh.append("【Carlisle 基线】" + cpv["carlisle"]["note_zh"])
        guidance_keys.append("carlisle")
    elif c_st == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(28 * sens_mult)
        findings_en.append("[Carlisle Baseline] " + cpv["carlisle"]["note_en"])
        findings_zh.append("【Carlisle 基线】" + cpv["carlisle"]["note_zh"])
        guidance_keys.append("carlisle")

    pv_st = cpv["p_values"]["status"]
    if pv_st == "HIGH_ANOMALY":
        high_signals += 1
        score += int(35 * sens_mult)
        findings_en.append("[P-Value Audit] " + cpv["p_values"]["note_en"])
        findings_zh.append("【P值审计】" + cpv["p_values"]["note_zh"])
        guidance_keys.append("pvalues")
    elif pv_st == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(20 * sens_mult)
        findings_en.append("[P-Value Caliper] " + cpv["p_values"]["note_en"])
        findings_zh.append("【P值卡尺】" + cpv["p_values"]["note_zh"])
        guidance_keys.append("pvalues")

    nhst_st = cpv["nhst_statcheck"]["status"]
    if nhst_st == "HIGH_ANOMALY":
        high_signals += 1
        score += int(42 * sens_mult)
        findings_en.append("[statcheck NHST] " + cpv["nhst_statcheck"]["note_en"])
        findings_zh.append("【statcheck 统计量回算】" + cpv["nhst_statcheck"]["note_zh"])
        guidance_keys.append("pvalues")
    elif nhst_st == "SUSPICIOUS":
        suspicious_signals += 1
        score += int(22 * sens_mult)
        findings_en.append("[statcheck NHST] " + cpv["nhst_statcheck"]["note_en"])
        findings_zh.append("【statcheck 统计量回算】" + cpv["nhst_statcheck"]["note_zh"])
        guidance_keys.append("pvalues")

    score = min(100, score)

    any_applicable = any([
        td.get("applicable"),
        bf.get("applicable_first"),
        bf.get("applicable_second"),
        seq.get("applicable"),
        dup.get("applicable"),
        msd.get("applicable"),
        cpv.get("applicable"),
    ])

    if not any_applicable and len(records) < 15:
        verdict = "INSUFFICIENT_DATA"
        summary_en = f"Only {len(records)} eligible numbers extracted; insufficient for statistical inference."
        summary_zh = f"仅提取到 {len(records)} 个有效数值，样本量不足以开展可靠统计推断。"
    elif high_signals >= 1 or suspicious_signals >= 2 or score >= 55:
        verdict = "HIGH_ANOMALY"
        summary_en = " | ".join(findings_en[:3])
        summary_zh = "；".join(findings_zh[:3])
    elif suspicious_signals >= 1 or score >= 22:
        verdict = "SUSPICIOUS"
        summary_en = " | ".join(findings_en[:3])
        summary_zh = "；".join(findings_zh[:3])
    elif rounding_only:
        verdict = "ROUNDING_BIAS"
        summary_en = findings_en[0]
        summary_zh = findings_zh[0]
    else:
        verdict = "NORMAL"
        summary_en = f"All applicable statistical checks passed across {len(records)} numeric measurements."
        summary_zh = f"共检测 {len(records)} 个有效数值，所有适用的数字分布与随机性检验均处于正常随机波动范围内。"

    # Deduplicate benign guidance
    seen_gk: set[str] = set()
    advice_en: list[str] = []
    advice_zh: list[str] = []
    for gk in guidance_keys:
        if gk not in seen_gk and gk in BENIGN_GUIDANCE:
            seen_gk.add(gk)
            advice_en.append(BENIGN_GUIDANCE[gk][0])
            advice_zh.append(BENIGN_GUIDANCE[gk][1])

    # Compact sample preview for Inspector UI
    sample_preview = [r.to_dict() for r in records[:40]]

    return {
        "row_id": f"{doc_id}::{unit_id}",
        "doc_id": doc_id,
        "doc_title": doc_title,
        "unit_id": unit_id,
        "unit_title": unit_title,
        "unit_kind": unit_kind,
        "page": page,
        "n_numbers": len(records),
        "n_decimals": sum(1 for r in records if r.is_decimal),
        "n_mean_sd": len(mean_sd_pairs),
        "n_p_values": len(p_values),
        "verdict": verdict,
        "risk_score": score,
        "fdr_q_values": fdr_map,
        "summary_en": summary_en,
        "summary_zh": summary_zh,
        "findings_en": findings_en,
        "findings_zh": findings_zh,
        "benign_guidance_en": advice_en,
        "benign_guidance_zh": advice_zh,
        "engines": {
            "terminal_digit": td,
            "benford": bf,
            "sequence": seq,
            "duplicates": dup,
            "mean_sd": msd,
            "carlisle_pvalues": cpv,
        },
        "sample_preview": sample_preview,
    }


def run_pipeline(
    documents: Sequence[ExtractedDocument],
    *,
    n_sim: int = 5000,
    seed: int = 20261228,
    force_grim_n: int | None = None,
    default_n: int | None = None,
    sensitivity: str = "standard",
    progress_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run full forensic number distribution audit across one or more ExtractedDocuments."""
    t0 = time.time()
    unit_rows: list[dict[str, Any]] = []
    doc_summaries: list[dict[str, Any]] = []
    all_excluded: list[dict[str, Any]] = []

    for di, doc in enumerate(documents):
        if progress_cb:
            progress_cb(f"[{di + 1}/{len(documents)}] Analyzing {doc.doc_id} ({len(doc.tables)} table(s), {len(doc.body_records)} body numbers)...")

        doc_units: list[dict[str, Any]] = []
        unit_seed = seed + di * 1000

        # 1. Evaluate every structured table / worksheet individually
        for ti, tbl in enumerate(doc.tables):
            u = _evaluate_unit(
                doc_id=doc.doc_id,
                doc_title=doc.title,
                unit_id=tbl.unit_id,
                unit_title=tbl.title,
                unit_kind=tbl.source_kind,
                page=tbl.page,
                records=tbl.records,
                mean_sd_pairs=tbl.mean_sd_pairs,
                p_values=tbl.p_values,
                nhst_stats=tbl.nhst_stats,
                table=tbl,
                n_sim=n_sim,
                seed=unit_seed + (ti + 1) * 31,
                force_grim_n=force_grim_n,
                default_n=default_n,
                sensitivity=sensitivity,
            )
            doc_units.append(u)

        # 2. Evaluate manuscript body prose numbers (if present)
        if doc.body_records or doc.body_p_values or doc.body_nhst_stats:
            u_body = _evaluate_unit(
                doc_id=doc.doc_id,
                doc_title=doc.title,
                unit_id="Manuscript Body",
                unit_title=f"{doc.title} — Body Text",
                unit_kind="body_text",
                page=None,
                records=doc.body_records,
                mean_sd_pairs=doc.body_mean_sd,
                p_values=doc.body_p_values,
                nhst_stats=doc.body_nhst_stats,
                table=None,
                n_sim=n_sim,
                seed=unit_seed + 777,
                force_grim_n=force_grim_n,
                default_n=default_n,
                sensitivity=sensitivity,
            )
            doc_units.append(u_body)

        # 3. Evaluate whole-document pooled numbers (when multiple units exist)
        all_recs = [r for tbl in doc.tables for r in tbl.records] + list(doc.body_records)
        all_msd = [p for tbl in doc.tables for p in tbl.mean_sd_pairs] + list(doc.body_mean_sd)
        all_pvs = [p for tbl in doc.tables for p in tbl.p_values] + list(doc.body_p_values)
        all_nhst = [s for tbl in doc.tables for s in tbl.nhst_stats] + list(doc.body_nhst_stats)

        if len(doc_units) >= 2:
            u_all = _evaluate_unit(
                doc_id=doc.doc_id,
                doc_title=doc.title,
                unit_id="Document Pooled",
                unit_title=f"{doc.title} — All Tables & Body",
                unit_kind="document_pooled",
                page=None,
                records=all_recs,
                mean_sd_pairs=all_msd,
                p_values=all_pvs,
                nhst_stats=all_nhst,
                table=None,
                n_sim=n_sim,
                seed=unit_seed + 999,
                force_grim_n=force_grim_n,
                default_n=default_n,
                sensitivity=sensitivity,
            )
            # Put Document Pooled first for executive scanning
            doc_units.insert(0, u_all)
        elif len(doc_units) == 0:
            # Empty document placeholder
            doc_units.append(
                _evaluate_unit(
                    doc_id=doc.doc_id,
                    doc_title=doc.title,
                    unit_id="Document",
                    unit_title=doc.title,
                    unit_kind=doc.file_type,
                    page=None,
                    records=[],
                    mean_sd_pairs=[],
                    p_values=[],
                    table=None,
                    n_sim=n_sim,
                    seed=unit_seed,
                    sensitivity=sensitivity,
                )
            )

        unit_rows.extend(doc_units)

        worst_verdict = max(doc_units, key=lambda x: VERDICT_ORDER.get(x["verdict"], 0))["verdict"]
        max_risk = max(u["risk_score"] for u in doc_units)
        doc_summaries.append({
            "doc_id": doc.doc_id,
            "title": doc.title,
            "source_path": doc.source_path,
            "file_type": doc.file_type,
            "n_tables": len(doc.tables),
            "n_units": len(doc_units),
            "n_numbers": len(all_recs),
            "n_excluded": len(doc.excluded),
            "worst_verdict": worst_verdict,
            "max_risk_score": max_risk,
            "warnings": doc.warnings,
        })

        for ex in doc.excluded[:500]:
            d = ex.to_dict()
            d["doc_id"] = doc.doc_id
            all_excluded.append(d)

    elapsed = round(time.time() - t0, 3)

    # Sort units so highest-risk items surface cleanly while keeping doc grouping readable
    summary = {
        "version": __version__,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_docs": len(documents),
        "total_units": len(unit_rows),
        "total_numbers": sum(d["n_numbers"] for d in doc_summaries),
        "total_excluded": sum(d["n_excluded"] for d in doc_summaries),
        "HIGH_ANOMALY": sum(1 for u in unit_rows if u["verdict"] == "HIGH_ANOMALY"),
        "SUSPICIOUS": sum(1 for u in unit_rows if u["verdict"] == "SUSPICIOUS"),
        "ROUNDING_BIAS": sum(1 for u in unit_rows if u["verdict"] == "ROUNDING_BIAS"),
        "NORMAL": sum(1 for u in unit_rows if u["verdict"] == "NORMAL"),
        "INSUFFICIENT_DATA": sum(1 for u in unit_rows if u["verdict"] == "INSUFFICIENT_DATA"),
        "elapsed_sec": elapsed,
        "sensitivity": sensitivity,
    }

    if progress_cb:
        progress_cb(
            f"Completed: {summary['total_units']} unit(s), {summary['total_numbers']} numbers "
            f"(High={summary['HIGH_ANOMALY']}, Suspicious={summary['SUSPICIOUS']}, "
            f"Rounding={summary['ROUNDING_BIAS']}, Normal={summary['NORMAL']}) in {elapsed:.2f}s."
        )

    return {
        "summary": summary,
        "documents": doc_summaries,
        "units": unit_rows,
        "excluded_sample": all_excluded[:500],
    }
