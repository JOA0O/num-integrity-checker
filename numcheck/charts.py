"""Publication-grade high-DPI distribution chart renderer using Pillow (zero Matplotlib bloat).

Renders crisp side-by-side dual-panel forensic charts (Terminal Digit 0-9 + Benford 1st Digit 1-9)
for embedding into Word (.docx) audit reports and optional standalone PNG exports.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    fill: tuple[int, int, int],
    width: int = 2,
    dash: int = 8,
    gap: int = 6,
) -> None:
    dx = x1 - x0
    dy = y1 - y0
    length = (dx * dx + dy * dy) ** 0.5
    if length <= 0:
        return
    ux, uy = dx / length, dy / length
    dist = 0.0
    while dist < length:
        seg_end = min(length, dist + dash)
        draw.line(
            [(x0 + ux * dist, y0 + uy * dist), (x0 + ux * seg_end, y0 + uy * seg_end)],
            fill=fill,
            width=width,
        )
        dist += dash + gap


def render_unit_distribution_chart(unit: dict[str, Any], out_path: Path) -> Path:
    """Render a 1400x540 dual-panel PNG chart for one analysis unit (Terminal Digit + Benford 1st)."""
    w, h = 1400, 540
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(15, bold=False)
    f_axis = _load_font(14, bold=False)
    f_val = _load_font(13, bold=True)
    f_badge = _load_font(14, bold=True)

    navy = (15, 41, 66)
    slate = (100, 116, 139)
    grid = (226, 232, 240)
    border = (203, 213, 225)
    emerald = (5, 150, 105)
    crimson = (220, 38, 38)
    amber = (217, 119, 6)
    blue = (37, 99, 235)
    ci_fill = (239, 246, 255)

    # Outer header strip
    verdict = unit.get("verdict", "NORMAL")
    verdict_colors = {
        "HIGH_ANOMALY": (crimson, (254, 242, 242)),
        "SUSPICIOUS": (amber, (255, 251, 235)),
        "ROUNDING_BIAS": (blue, (239, 246, 255)),
        "NORMAL": (emerald, (236, 253, 245)),
        "INSUFFICIENT_DATA": (slate, (241, 245, 249)),
    }
    vc_fg, vc_bg = verdict_colors.get(verdict, (navy, (241, 245, 249)))

    header_title = f"{unit.get('doc_id', '')} — {unit.get('unit_id', '')} (n={unit.get('n_numbers', 0)})"
    if len(header_title) > 78:
        header_title = header_title[:75] + "..."
    draw.text((28, 18), header_title, fill=navy, font=f_title)

    badge_txt = f" {verdict}  |  Risk {unit.get('risk_score', 0)}/100 "
    bx1 = w - 28
    bx0 = bx1 - max(220, len(badge_txt) * 9)
    draw.rounded_rectangle([bx0, 16, bx1, 48], radius=14, fill=vc_bg, outline=vc_fg, width=2)
    draw.text((bx0 + 14, 22), badge_txt, fill=vc_fg, font=f_badge)

    draw.line([(28, 60), (w - 28, 60)], fill=grid, width=2)

    # ------------------------------------------------------------------
    # Left Panel: Terminal Digit Uniformity (0–9)
    # ------------------------------------------------------------------
    td = unit["engines"]["terminal_digit"]
    lp_x0, lp_y0, lp_x1, lp_y1 = 36, 78, 680, 506
    draw.rounded_rectangle([lp_x0, lp_y0, lp_x1, lp_y1], radius=10, fill=(252, 253, 255), outline=border, width=1)
    draw.text((lp_x0 + 18, lp_y0 + 14), "Terminal Digit Distribution (0–9)", fill=navy, font=_load_font(18, bold=True))
    if td.get("applicable"):
        td_sub = f"n={td['n']} ({td['scope']})  |  chi2={td['chi2']:.2f}  |  MC p={td['mc_p']:.4g}  |  0/5={td['ratio_05']*100:.1f}%"
    else:
        td_sub = f"Insufficient decimal samples (n={td.get('n', 0)})"
    draw.text((lp_x0 + 18, lp_y0 + 40), td_sub, fill=slate, font=f_sub)

    plot_x0, plot_y0, plot_x1, plot_y1 = lp_x0 + 62, lp_y0 + 82, lp_x1 - 24, lp_y1 - 48
    obs_td = td.get("observed_probs") or [0.0] * 10
    ymax_td = max(0.25, max(obs_td) * 1.22 if obs_td else 0.25)

    # 95% CI band around 0.10
    if td.get("applicable"):
        ci_hi = min(ymax_td, float(td.get("ci95_high", 0.15)))
        ci_lo = max(0.0, float(td.get("ci95_low", 0.05)))
        y_ci_hi = plot_y1 - (ci_hi / ymax_td) * (plot_y1 - plot_y0)
        y_ci_lo = plot_y1 - (ci_lo / ymax_td) * (plot_y1 - plot_y0)
        draw.rectangle([plot_x0, y_ci_hi, plot_x1, y_ci_lo], fill=ci_fill)

    # Horizontal grid ticks
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        val = ymax_td * frac
        yy = plot_y1 - frac * (plot_y1 - plot_y0)
        draw.line([(plot_x0, yy), (plot_x1, yy)], fill=grid, width=1)
        draw.text((lp_x0 + 12, yy - 8), f"{val * 100:4.0f}%", fill=slate, font=f_axis)

    # Bars
    z_td = td.get("z_scores") or [0.0] * 10
    slot_w = (plot_x1 - plot_x0) / 10.0
    bar_w = slot_w * 0.62
    for d in range(10):
        p = float(obs_td[d]) if d < len(obs_td) else 0.0
        bx = plot_x0 + d * slot_w + (slot_w - bar_w) * 0.5
        bh = (p / ymax_td) * (plot_y1 - plot_y0)
        by = plot_y1 - bh
        z = float(z_td[d]) if d < len(z_td) else 0.0
        if td.get("status") == "ROUNDING_BIAS" and d in (0, 5):
            col = blue
        elif abs(z) >= 2.58:
            col = crimson
        elif abs(z) >= 1.96:
            col = amber
        else:
            col = (30, 64, 108)
        if bh > 1:
            draw.rounded_rectangle([bx, by, bx + bar_w, plot_y1], radius=4, fill=col)
        draw.text((bx + bar_w * 0.32, plot_y1 + 8), str(d), fill=navy, font=_load_font(15, bold=True))
        if p > 0:
            draw.text((bx + 2, max(plot_y0 - 2, by - 17)), f"{p * 100:.0f}%", fill=navy, font=f_val)

    # Expected 10% dashed line
    y_exp = plot_y1 - (0.10 / ymax_td) * (plot_y1 - plot_y0)
    _draw_dashed_line(draw, plot_x0, y_exp, plot_x1, y_exp, fill=emerald, width=2)
    draw.text((plot_x1 - 110, y_exp - 18), "Exp 10.0%", fill=emerald, font=f_val)
    draw.line([(plot_x0, plot_y1), (plot_x1, plot_y1)], fill=navy, width=2)
    draw.line([(plot_x0, plot_y0), (plot_x0, plot_y1)], fill=navy, width=2)

    # ------------------------------------------------------------------
    # Right Panel: Benford's Law First Digit (1–9)
    # ------------------------------------------------------------------
    bf = unit["engines"]["benford"]
    bf1 = bf.get("first") or {}
    rp_x0, rp_y0, rp_x1, rp_y1 = 716, 78, 1364, 506
    draw.rounded_rectangle([rp_x0, rp_y0, rp_x1, rp_y1], radius=10, fill=(252, 253, 255), outline=border, width=1)
    draw.text((rp_x0 + 18, rp_y0 + 14), "Benford's Law — First Significant Digit (1–9)", fill=navy, font=_load_font(18, bold=True))
    if bf.get("applicable_first"):
        bf_sub = (
            f"n={bf['n_first']}  |  span={bf['span_full_decades']:.2f} dec  |  "
            f"MAD={bf1.get('mad', 0):.4f} ({bf1.get('mad_band', '')})  |  MC p={bf1.get('mc_p', 1):.4g}"
        )
    else:
        bf_sub = f"Scale Gate: NOT APPLICABLE (n={bf.get('n_first', 0)}, span={bf.get('span_full_decades', 0):.2f} dec — shown for reference)"
    draw.text((rp_x0 + 18, rp_y0 + 40), bf_sub[:88], fill=slate, font=f_sub)

    rplot_x0, rplot_y0, rplot_x1, rplot_y1 = rp_x0 + 62, rp_y0 + 82, rp_x1 - 24, rp_y1 - 48
    obs_bf = bf1.get("observed_probs") or [0.0] * 9
    exp_bf = bf1.get("expected_probs") or [0.301, 0.176, 0.125, 0.097, 0.079, 0.067, 0.058, 0.051, 0.046]
    ymax_bf = max(0.36, max(obs_bf + exp_bf) * 1.15)

    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        val = ymax_bf * frac
        yy = rplot_y1 - frac * (rplot_y1 - rplot_y0)
        draw.line([(rplot_x0, yy), (rplot_x1, yy)], fill=grid, width=1)
        draw.text((rp_x0 + 12, yy - 8), f"{val * 100:4.0f}%", fill=slate, font=f_axis)

    slot_w2 = (rplot_x1 - rplot_x0) / 9.0
    bar_w2 = slot_w2 * 0.58
    curve_pts: list[tuple[float, float]] = []
    z_bf = bf1.get("z_scores") or [0.0] * 9

    for i in range(9):
        d = i + 1
        p = float(obs_bf[i]) if i < len(obs_bf) else 0.0
        ep = float(exp_bf[i]) if i < len(exp_bf) else 0.1
        bx = rplot_x0 + i * slot_w2 + (slot_w2 - bar_w2) * 0.5
        bh = (p / ymax_bf) * (rplot_y1 - rplot_y0)
        by = rplot_y1 - bh
        z = float(z_bf[i]) if i < len(z_bf) else 0.0

        if not bf.get("applicable_first"):
            col = (148, 163, 184)
        elif abs(z) >= 2.58:
            col = crimson
        elif abs(z) >= 1.96:
            col = amber
        else:
            col = (30, 64, 108)

        if bh > 1:
            draw.rounded_rectangle([bx, by, bx + bar_w2, rplot_y1], radius=4, fill=col)
        draw.text((bx + bar_w2 * 0.34, rplot_y1 + 8), str(d), fill=navy, font=_load_font(15, bold=True))
        if p > 0:
            draw.text((bx + 1, max(rplot_y0 - 2, by - 17)), f"{p * 100:.0f}%", fill=navy, font=f_val)

        cx = bx + bar_w2 * 0.5
        cy = rplot_y1 - (ep / ymax_bf) * (rplot_y1 - rplot_y0)
        curve_pts.append((cx, cy))

    # Theoretical Benford polyline + markers
    if len(curve_pts) >= 2:
        draw.line(curve_pts, fill=emerald, width=3)
        for cx, cy in curve_pts:
            draw.ellipse([cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5], fill=(255, 255, 255), outline=emerald, width=2)
    draw.text((rplot_x1 - 165, rplot_y0 + 4), "— Benford Theoretical", fill=emerald, font=f_val)

    draw.line([(rplot_x0, rplot_y1), (rplot_x1, rplot_y1)], fill=navy, width=2)
    draw.line([(rplot_x0, rplot_y0), (rplot_x0, rplot_y1)], fill=navy, width=2)

    # Footer attribution
    draw.text(
        (36, h - 24),
        "NumIntegrity Checker — Statistical Screening Signal (Verify against raw acquisition records before drawing conclusions)",
        fill=slate,
        font=_load_font(12, bold=False),
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path), format="PNG", dpi=(150, 150))
    return out_path
