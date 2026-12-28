"""Generate 5-sheet color-coded Excel (.xlsx) and illustrated Word (.docx) forensic audit reports."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import tempfile
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .charts import render_unit_distribution_chart

ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

VERDICT_STYLE = {
    "HIGH_ANOMALY": ("FFC7CE", "9C0006"),
    "SUSPICIOUS": ("FFE699", "806000"),
    "ROUNDING_BIAS": ("D9E1F2", "1F4E79"),
    "NORMAL": ("E2EFDA", "375623"),
    "INSUFFICIENT_DATA": ("EDEDED", "595959"),
}

VERDICT_LABEL_ZH = {
    "HIGH_ANOMALY": "高危统计异常 (HIGH_ANOMALY)",
    "SUSPICIOUS": "疑似分布异常 (SUSPICIOUS)",
    "ROUNDING_BIAS": "0/5 修约聚集 (ROUNDING_BIAS)",
    "NORMAL": "分布正常 (NORMAL)",
    "INSUFFICIENT_DATA": "样本量不足 (INSUFFICIENT_DATA)",
}

HEADER_FILL = PatternFill("solid", fgColor="0F2942")
HEADER_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Microsoft YaHei", size=9.5, color="1F1F1F")
BOLD_FONT = Font(name="Microsoft YaHei", size=9.5, bold=True, color="1F1F1F")
THIN_SIDE = Side(style="thin", color="D9D9D9")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _clean_cell(val: Any) -> Any:
    if isinstance(val, str):
        return ILLEGAL_XML_RE.sub("", val)
    return val


def _append_safe(ws: Any, values: list[Any]) -> None:
    ws.append([_clean_cell(v) for v in values])


def _style_sheet(ws: Any, col_widths: list[int]) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for idx, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = w
    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=ws.max_row), 1):
        if row_idx == 1:
            ws.row_dimensions[row_idx].height = 26
            for cell in row:
                cell.fill = HEADER_FILL
                cell.font = HEADER_FONT
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = CELL_BORDER
        else:
            for cell in row:
                cell.font = BODY_FONT
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = CELL_BORDER


def _apply_verdict_fill(cell: Any, verdict: str) -> None:
    bg, fg = VERDICT_STYLE.get(verdict, ("FFFFFF", "1F1F1F"))
    cell.fill = PatternFill("solid", fgColor=bg)
    cell.font = Font(name="Microsoft YaHei", size=9.5, bold=True, color=fg)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def build_excel_report(result: dict[str, Any], out_path: Path) -> Path:
    """Create a 5-sheet color-coded forensic audit Excel workbook."""
    wb = openpyxl.Workbook()
    summary = result.get("summary") or {}
    docs = result.get("documents") or []
    units = result.get("units") or []
    excluded = result.get("excluded_sample") or []

    # ------------------------------------------------------------------
    # Sheet 1: 检测总览
    # ------------------------------------------------------------------
    ws_sum = wb.active
    ws_sum.title = "检测总览"
    _append_safe(ws_sum, ["检测指标", "数值", "说明"])
    _append_safe(ws_sum, ["检测时间", summary.get("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")), "六引擎联合统计取证（末位数字 / 本福特1-2位 / 序列随机性 / 列克隆重复 / Mean±SD与GRIM / Carlisle基线与P值）"])
    _append_safe(ws_sum, ["检测文档数", summary.get("total_docs", 0), "支持 PDF / DOCX / XLSX / CSV / TSV / TXT / MD"])
    _append_safe(ws_sum, ["分析单元总数", summary.get("total_units", 0), "含全篇汇总、各独立表格/工作表及正文"])
    _append_safe(ws_sum, ["提取有效数值总数", summary.get("total_numbers", 0), "已自动剔除参考文献、年份、引文标号、DOI 与化学式"])
    _append_safe(ws_sum, ["自动过滤噪声项", summary.get("total_excluded", 0), "可在「噪声过滤审计台账」逐条复核"])
    _append_safe(ws_sum, ["高危统计异常 (HIGH_ANOMALY)", summary.get("HIGH_ANOMALY", 0), "建议优先核对原始实验记录与表格计算链路"])
    _append_safe(ws_sum, ["疑似分布异常 (SUSPICIOUS)", summary.get("SUSPICIOUS", 0), "单项明显偏离随机预期，建议复核原始数据"])
    _append_safe(ws_sum, ["0/5 修约聚集 (ROUNDING_BIAS)", summary.get("ROUNDING_BIAS", 0), "多为仪器分辨率或四舍五入修约习惯所致（非造假判定）"])
    _append_safe(ws_sum, ["分布正常 (NORMAL)", summary.get("NORMAL", 0), "所有适用统计检验均在正常随机范围内"])
    _append_safe(ws_sum, ["样本量不足 (INSUFFICIENT_DATA)", summary.get("INSUFFICIENT_DATA", 0), "有效数值 < 15，不强行做统计推断"])
    _append_safe(ws_sum, ["耗时 (秒)", summary.get("elapsed_sec", 0), f"灵敏度模式：{summary.get('sensitivity', 'standard')}"])

    ws_sum.append([])
    _append_safe(ws_sum, ["文档编号", "文档标题", "格式", "表格数", "分析单元数", "有效数值数", "过滤噪声数", "最高风险分", "综合结论"])
    doc_hdr_row = ws_sum.max_row
    for d in docs:
        _append_safe(ws_sum, [
            d.get("doc_id", ""),
            d.get("title", ""),
            d.get("file_type", ""),
            d.get("n_tables", 0),
            d.get("n_units", 0),
            d.get("n_numbers", 0),
            d.get("n_excluded", 0),
            d.get("max_risk_score", 0),
            d.get("worst_verdict", ""),
        ])
        _apply_verdict_fill(ws_sum.cell(row=ws_sum.max_row, column=9), d.get("worst_verdict", "NORMAL"))

    _style_sheet(ws_sum, [30, 44, 52, 12, 12, 14, 14, 14, 24])
    for cell in ws_sum[doc_hdr_row]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # ------------------------------------------------------------------
    # Sheet 2: 单元评估明细
    # ------------------------------------------------------------------
    ws_units = wb.create_sheet("单元评估明细")
    _append_safe(ws_units, [
        "文档编号", "分析单元", "来源类型", "页码", "有效数值", "小数个数", "Mean±SD", "风险分", "综合结论",
        "末位检验(MC p)", "0/5占比", "本福特首位MAD", "本福特适用性", "游程Z", "相邻重复率",
        "列克隆数", "CV恒定", "GRIM异常", "Carlisle同质p", "核心发现（中文）", "排查建议"
    ])
    for u in units:
        eng = u["engines"]
        td = eng["terminal_digit"]
        bf = eng["benford"]
        seq = eng["sequence"]
        dup = eng["duplicates"]
        msd = eng["mean_sd"]
        car = eng["carlisle_pvalues"]["carlisle"]
        _append_safe(ws_units, [
            u["doc_id"],
            u["unit_id"],
            u["unit_kind"],
            u.get("page") or "",
            u["n_numbers"],
            u["n_decimals"],
            u["n_mean_sd"],
            u["risk_score"],
            u["verdict"],
            td.get("mc_p", "N/A") if td.get("applicable") else "N/A",
            f"{td['ratio_05'] * 100:.1f}%" if td.get("applicable") else "N/A",
            bf["first"].get("mad", "N/A") if bf.get("applicable_first") else "N/A",
            "适用" if bf.get("applicable_first") else f"跳过({bf.get('span_full_decades', 0):.1f}dec)",
            seq.get("runs_z", "N/A") if seq.get("applicable") else "N/A",
            f"{seq['adj_repeat_rate'] * 100:.1f}%" if seq.get("applicable") else "N/A",
            len(dup.get("clone_alerts") or []),
            "是" if msd.get("cv_uniform_flag") else "否",
            len(msd.get("grim_failed") or []),
            car.get("p_similar", "N/A") if car.get("applicable") else "N/A",
            u.get("summary_zh", ""),
            "；".join(u.get("benign_guidance_zh") or []),
        ])
        _apply_verdict_fill(ws_units.cell(row=ws_units.max_row, column=9), u["verdict"])
    _style_sheet(ws_units, [18, 22, 14, 7, 10, 10, 10, 9, 18, 13, 10, 13, 16, 10, 11, 10, 9, 10, 13, 46, 42])

    # ------------------------------------------------------------------
    # Sheet 3: 数字分布频率表
    # ------------------------------------------------------------------
    ws_dist = wb.create_sheet("数字分布频率表")
    _append_safe(ws_dist, [
        "文档编号", "分析单元", "检验维度", "适用性", "样本量",
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "关键指标"
    ])
    for u in units:
        td = u["engines"]["terminal_digit"]
        bf = u["engines"]["benford"]
        td_probs = [f"{p * 100:.1f}%" for p in (td.get("observed_probs") or [0] * 10)]
        _append_safe(ws_dist, [
            u["doc_id"], u["unit_id"], "末位数字 (0-9)", "适用" if td.get("applicable") else "样本不足", td.get("n", 0),
            *td_probs, f"χ²={td.get('chi2', '-')}, MC p={td.get('mc_p', '-')}, H={td.get('entropy_norm', '-')}"
        ])
        bf1 = bf.get("first") or {}
        bf1_probs = ["-"] + [f"{p * 100:.1f}%" for p in (bf1.get("observed_probs") or [0] * 9)]
        _append_safe(ws_dist, [
            u["doc_id"], u["unit_id"], "本福特首位 (1-9)", "适用" if bf.get("applicable_first") else "跨度跳过", bf.get("n_first", 0),
            *bf1_probs, f"MAD={bf1.get('mad', '-')}, 跨度={bf.get('span_full_decades', 0):.2f}dec"
        ])
        bf2 = bf.get("second") or {}
        bf2_probs = [f"{p * 100:.1f}%" for p in (bf2.get("observed_probs") or [0] * 10)]
        _append_safe(ws_dist, [
            u["doc_id"], u["unit_id"], "本福特次位 (0-9)", "适用" if bf.get("applicable_second") else "跨度跳过", bf.get("n_second", 0),
            *bf2_probs, f"MAD={bf2.get('mad', '-')}"
        ])
    _style_sheet(ws_dist, [18, 22, 18, 12, 9, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 34])

    # ------------------------------------------------------------------
    # Sheet 4: 异常证据与统计自洽
    # ------------------------------------------------------------------
    ws_ev = wb.create_sheet("异常证据与统计自洽")
    _append_safe(ws_ev, ["文档编号", "分析单元", "证据类别", "严重程度", "具体细节（中文）", "英文摘要"])
    for u in units:
        eng = u["engines"]
        for ca in eng["duplicates"].get("clone_alerts") or []:
            _append_safe(ws_ev, [u["doc_id"], u["unit_id"], ca["kind"], "HIGH_ANOMALY", ca["detail_zh"], ca["detail_en"]])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), "HIGH_ANOMALY")
        for rv in eng["duplicates"].get("repeated_values") or []:
            if rv["count"] >= 3 or eng["duplicates"]["status"] != "NORMAL":
                _append_safe(ws_ev, [
                    u["doc_id"], u["unit_id"], "REPEATED_DECIMAL", "SUSPICIOUS",
                    f"高精度数值 {rv['value_str']} 重复出现 {rv['count']} 次（位置：{', '.join(rv['locations'])}）",
                    f"Value {rv['value_str']} repeated {rv['count']} times at {', '.join(rv['locations'])}",
                ])
                _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), "SUSPICIOUS")
        for gf in eng["mean_sd"].get("grim_failed") or []:
            _append_safe(ws_ev, [
                u["doc_id"], u["unit_id"], "GRIM_INCONSISTENT", "SUSPICIOUS",
                f"均值 {gf['mean_raw']} 在 n={gf['n']} 下无法由整数评分算得（{gf['row_label']} / {gf['col_name']}）",
                f"Mean {gf['mean_raw']} impossible for integer scale at n={gf['n']} ({gf['row_label']} / {gf['col_name']})",
            ])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), "SUSPICIOUS")
        for gmf in eng["mean_sd"].get("grimmer_failed") or []:
            _append_safe(ws_ev, [
                u["doc_id"], u["unit_id"], "GRIMMER_SD_INCONSISTENT", "SUSPICIOUS",
                f"Mean={gmf['mean_raw']} ± SD={gmf['sd_raw']} 在 n={gmf['n']} 下违反整数方差奇偶/粒度约束（{gmf['row_label']} / {gmf['col_name']}）",
                f"SD {gmf['sd_raw']} inconsistent with GRIMMER integer variance at mean={gmf['mean_raw']}, n={gmf['n']}",
            ])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), "SUSPICIOUS")
        nhst = eng["carlisle_pvalues"].get("nhst_statcheck") or {}
        for ni in nhst.get("inconsistent") or []:
            sev = "HIGH_ANOMALY" if ni.get("decision_error") else "SUSPICIOUS"
            _append_safe(ws_ev, [
                u["doc_id"], u["unit_id"], "STATCHECK_DECISION_ERROR" if ni.get("decision_error") else "STATCHECK_MISMATCH", sev,
                f"统计量 {ni['raw']} 报告 p {ni['reported_p']}，重算精确 p={ni['recomputed_p']}" + ("（跨越 0.05 显著性阈值）" if ni.get("decision_error") else ""),
                f"Statistic {ni['raw']} reported p {ni['reported_p']} vs recomputed p={ni['recomputed_p']}",
            ])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), sev)
        if eng["mean_sd"].get("cv_uniform_flag"):
            _append_safe(ws_ev, [u["doc_id"], u["unit_id"], "UNIFORM_CV", eng["mean_sd"]["status"], eng["mean_sd"]["note_zh"], eng["mean_sd"]["note_en"]])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), eng["mean_sd"]["status"])
        car = eng["carlisle_pvalues"]["carlisle"]
        if car.get("applicable") and car.get("status") != "NORMAL":
            _append_safe(ws_ev, [u["doc_id"], u["unit_id"], f"CARLISLE_{car.get('direction', '')}", car["status"], car["note_zh"], car["note_en"]])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), car["status"])
        pva = eng["carlisle_pvalues"]["p_values"]
        if pva.get("status") in ("HIGH_ANOMALY", "SUSPICIOUS"):
            _append_safe(ws_ev, [u["doc_id"], u["unit_id"], "PVALUE_AUDIT", pva["status"], pva["note_zh"], pva["note_en"]])
            _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), pva["status"])
    if ws_ev.max_row == 1:
        _append_safe(ws_ev, ["—", "—", "ALL_CLEAR", "NORMAL", "未检出列克隆、GRIM 矛盾、恒定 CV、Carlisle 基线过度相似或异常 P 值。", "No structural or consistency anomalies detected."])
        _apply_verdict_fill(ws_ev.cell(row=ws_ev.max_row, column=4), "NORMAL")
    _style_sheet(ws_ev, [18, 22, 22, 16, 54, 54])

    # ------------------------------------------------------------------
    # Sheet 5: 噪声过滤审计台账
    # ------------------------------------------------------------------
    ws_ex = wb.create_sheet("噪声过滤审计台账")
    _append_safe(ws_ex, ["文档编号", "来源单元", "页码", "原始字段", "过滤原因", "上下文片段"])
    for ex in excluded[:500]:
        _append_safe(ws_ex, [
            ex.get("doc_id", ""),
            ex.get("unit_id", ""),
            ex.get("page") or "",
            ex.get("raw", ""),
            ex.get("reason", ""),
            ex.get("context", ""),
        ])
    if ws_ex.max_row == 1:
        _append_safe(ws_ex, ["—", "—", "", "（无噪声被过滤）", "NONE", "纯表格或纯数值输入无需剔除文本噪声。"])
    _style_sheet(ws_ex, [18, 22, 8, 24, 24, 60])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))
    return out_path


def _set_cell_shading(cell: Any, fill_hex: str) -> None:
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shd)


def _set_table_borders(table: Any) -> None:
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "CBD5E1")
        borders.append(el)
    tblPr.append(borders)


def build_word_report(result: dict[str, Any], out_path: Path) -> Path:
    """Generate a structured, illustrated Word (.docx) forensic audit report."""
    doc = docx.Document()
    summary = result.get("summary") or {}
    units = result.get("units") or []

    # Page setup & default fonts
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(2.2)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    # Title banner
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_t = p_title.add_run("学术文献数字分布与随机数统计取证自检报告")
    r_t.bold = True
    r_t.font.size = Pt(17)
    r_t.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_s = p_sub.add_run(
        f"NumIntegrity Checker v{summary.get('version', '1.0.0')}  |  生成时间：{summary.get('generated_at', '')}  |  六引擎联合筛查"
    )
    r_s.font.size = Pt(9.5)
    r_s.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    # Non-accusatory disclaimer
    p_note = doc.add_paragraph()
    r_n = p_note.add_run(
        "【学术合规声明】本报告基于统计学分布规律（末位数字均匀性、本福特定律、序列随机性、列克隆检测、Mean±SD/GRIM 与 Carlisle–Stouffer 基线检验）"
        "提供辅助风险信号，用于作者投稿前自检与编辑部初筛。统计偏离不等同于学术不端，任何异常提示均须对照原始仪器记录与实验台账进行人工复核。"
    )
    r_n.font.size = Pt(9)
    r_n.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # 1. Executive Summary Table
    h1 = doc.add_paragraph()
    r_h1 = h1.add_run("一、检测概览")
    r_h1.bold = True
    r_h1.font.size = Pt(13)
    r_h1.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)

    tbl_sum = doc.add_table(rows=1, cols=4)
    tbl_sum.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_sum)
    hdrs = ["检测维度", "统计结果", "风险分级", "单元数"]
    for i, htxt in enumerate(hdrs):
        c = tbl_sum.rows[0].cells[i]
        _set_cell_shading(c, "0F2942")
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(htxt)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    sum_rows = [
        ("核查文档数", str(summary.get("total_docs", 0)), "高危统计异常 (HIGH_ANOMALY)", str(summary.get("HIGH_ANOMALY", 0))),
        ("分析单元总数", str(summary.get("total_units", 0)), "疑似分布异常 (SUSPICIOUS)", str(summary.get("SUSPICIOUS", 0))),
        ("有效数值总数", str(summary.get("total_numbers", 0)), "0/5 修约聚集 (ROUNDING_BIAS)", str(summary.get("ROUNDING_BIAS", 0))),
        ("自动过滤噪声数", str(summary.get("total_excluded", 0)), "分布正常 (NORMAL)", str(summary.get("NORMAL", 0))),
        ("总耗时 (秒)", f"{summary.get('elapsed_sec', 0):.2f} s", "样本量不足 (INSUFFICIENT_DATA)", str(summary.get("INSUFFICIENT_DATA", 0))),
    ]
    for r_vals in sum_rows:
        row_cells = tbl_sum.add_row().cells
        for i, val in enumerate(r_vals):
            p = row_cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in (1, 3) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(val)
            r.font.size = Pt(9.5)
            if i == 3 and val != "0" and "高危" in r_vals[2]:
                r.bold = True
                r.font.color.rgb = RGBColor(0xDC, 0x26, 0x26)

    # 2. Unit-by-Unit Summary Table
    h2 = doc.add_paragraph()
    h2.paragraph_format.space_before = Pt(10)
    r_h2 = h2.add_run("二、各表格与分析单元综合结论")
    r_h2.bold = True
    r_h2.font.size = Pt(13)
    r_h2.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)

    tbl_u = doc.add_table(rows=1, cols=6)
    tbl_u.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl_u)
    for i, htxt in enumerate(["文档 / 单元", "有效数值", "风险分", "综合判定", "末位 MC p", "核心发现"]):
        c = tbl_u.rows[0].cells[i]
        _set_cell_shading(c, "0F2942")
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(htxt)
        r.bold = True
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for u in units:
        rc = tbl_u.add_row().cells
        td = u["engines"]["terminal_digit"]
        vals = [
            f"{u['doc_id']}\n{u['unit_id']}",
            str(u["n_numbers"]),
            f"{u['risk_score']}/100",
            u["verdict"],
            f"{td['mc_p']:.4g}" if td.get("applicable") else "N/A",
            u.get("summary_zh", "")[:160],
        ]
        bg, fg = VERDICT_STYLE.get(u["verdict"], ("FFFFFF", "1F1F1F"))
        for i, v in enumerate(vals):
            p = rc[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in (1, 2, 3, 4) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(v)
            r.font.size = Pt(8.8)
            if i == 3:
                _set_cell_shading(rc[i], bg)
                r.bold = True
                r.font.color.rgb = RGBColor.from_string(fg)

    # 3. Visual Charts & Detailed Evidence for Top Flagged (or Top 6) Units
    h3 = doc.add_paragraph()
    h3.paragraph_format.space_before = Pt(12)
    r_h3 = h3.add_run("三、重点单元数字分布可视化与逐项排查建议")
    r_h3.bold = True
    r_h3.font.size = Pt(13)
    r_h3.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)

    # Prioritize flagged units first, then up to 6 units total so Word stays crisp and focused
    sorted_units = sorted(units, key=lambda x: (-x["risk_score"], -x["n_numbers"]))
    chart_units = [u for u in sorted_units if u["n_numbers"] >= 10][:6]
    if not chart_units:
        chart_units = sorted_units[:3]

    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, u in enumerate(chart_units):
            p_uh = doc.add_paragraph()
            p_uh.paragraph_format.space_before = Pt(8)
            r_uh = p_uh.add_run(f"3.{idx + 1} {u['doc_id']} — {u['unit_id']}  [{VERDICT_LABEL_ZH.get(u['verdict'], u['verdict'])}]")
            r_uh.bold = True
            r_uh.font.size = Pt(11)
            r_uh.font.color.rgb = RGBColor(0x0F, 0x29, 0x42)

            p_desc = doc.add_paragraph()
            p_desc.add_run(f"分析结论：{u.get('summary_zh', '')}").font.size = Pt(9.5)

            if u.get("benign_guidance_zh"):
                p_adv = doc.add_paragraph()
                r_adv = p_adv.add_run("自检与核查建议：" + " ".join(u["benign_guidance_zh"]))
                r_adv.font.size = Pt(9.2)
                r_adv.font.color.rgb = RGBColor(0x33, 0x41, 0x55)

            chart_path = Path(tmpdir) / f"chart_{idx}.png"
            render_unit_distribution_chart(u, chart_path)
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(str(chart_path), width=Cm(16.2))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path
