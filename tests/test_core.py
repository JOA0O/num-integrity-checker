"""Offline unit test suite for NumIntegrity Checker core math, forensics, extraction & reporting."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import tempfile
import unittest

import docx
import numpy as np
import openpyxl
import pymupdf

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from numcheck.charts import render_unit_distribution_chart
from numcheck.extractor import extract_document, extract_from_text
from numcheck.forensics import (
    analyze_benford,
    analyze_sequence_randomness,
    analyze_terminal_digits,
    grim_is_possible,
    grimmer_is_possible,
    parse_number_token,
)
from numcheck.pipeline import run_pipeline
from numcheck.reporter import build_excel_report, build_word_report
from numcheck.stats_math import (
    benjamini_hochberg,
    binomial_two_tailed_p,
    chi2_sf,
    f_sf,
    normal_cdf,
    normal_ppf,
    student_t_two_tailed_p,
    welch_t_test_from_summary,
)


class TestStatsMath(unittest.TestCase):
    def test_normal_cdf_and_ppf_roundtrip(self) -> None:
        self.assertAlmostEqual(normal_cdf(0.0), 0.5, places=10)
        self.assertAlmostEqual(normal_cdf(1.9599639845), 0.975, places=6)
        for p in (0.001, 0.025, 0.25, 0.5, 0.75, 0.975, 0.999):
            z = normal_ppf(p)
            self.assertAlmostEqual(normal_cdf(z), p, places=7)

    def test_chi2_sf_known_values(self) -> None:
        # chi2(df=1) at 3.8414588 -> p = 0.05; df=9 at 16.918978 -> p = 0.05
        self.assertAlmostEqual(chi2_sf(3.8414588, 1), 0.05, places=4)
        self.assertAlmostEqual(chi2_sf(16.918978, 9), 0.05, places=4)
        self.assertAlmostEqual(chi2_sf(27.877, 9), 0.001, places=4)

    def test_student_t_and_f_known_values(self) -> None:
        # t(df=10) at 2.228139 -> two-tailed p = 0.05
        self.assertAlmostEqual(student_t_two_tailed_p(2.228139, 10), 0.05, places=4)
        # F(df1=2, df2=20) at 3.4928 -> p = 0.05
        self.assertAlmostEqual(f_sf(3.4928, 2, 20), 0.05, places=4)
        t_stat, df, p_val = welch_t_test_from_summary(10.0, 2.0, 30, 10.0, 2.0, 30)
        self.assertAlmostEqual(t_stat, 0.0, places=6)
        self.assertAlmostEqual(p_val, 1.0, places=6)
        self.assertGreater(df, 50)

    def test_binomial_and_fdr(self) -> None:
        self.assertAlmostEqual(binomial_two_tailed_p(5, 10, 0.5), 1.0, places=6)
        self.assertLess(binomial_two_tailed_p(10, 10, 0.5), 0.0025)
        q = benjamini_hochberg([0.001, 0.04, 0.50])
        self.assertAlmostEqual(q[0], 0.003, places=6)
        self.assertAlmostEqual(q[1], 0.06, places=6)
        self.assertAlmostEqual(q[2], 0.50, places=6)


class TestForensicEngines(unittest.TestCase):
    def test_parse_preserves_trailing_zero(self) -> None:
        rec = parse_number_token("12.40")
        self.assertIsNotNone(rec)
        assert rec is not None
        self.assertEqual(rec.decimals, 2)
        self.assertEqual(rec.first_digit, 1)
        self.assertEqual(rec.second_digit, 2)
        self.assertEqual(rec.last_digit, 0)

    def test_terminal_digit_rounding_vs_human_bias(self) -> None:
        rng = np.random.default_rng(42)
        # 0/5 heaping (50% on 0/5, rest uniform across 1,2,3,4,6,7,8,9)
        digits_round = [0, 5] * 25 + [1, 2, 3, 4, 6, 7, 8, 9] * 6
        recs_round = [parse_number_token(f"{10 + i // 10}.{i % 10}{d}") for i, d in enumerate(digits_round)]
        res_r = analyze_terminal_digits([r for r in recs_round if r is not None], n_sim=1000, seed=1)
        self.assertEqual(res_r["status"], "ROUNDING_BIAS")

        # Human cognitive bias favoring 2,3,7,8 and avoiding 0,5,9
        bias_pool = [2, 3, 7, 8] * 18 + [1, 4, 6] * 6 + [0, 5, 9] * 2
        rng.shuffle(bias_pool)
        recs_bias = [parse_number_token(f"{20 + i // 10}.{i % 10}{d}") for i, d in enumerate(bias_pool)]
        res_b = analyze_terminal_digits([r for r in recs_bias if r is not None], n_sim=1000, seed=1)
        self.assertIn(res_b["status"], ("HIGH_ANOMALY", "SUSPICIOUS"))

    def test_benford_scale_gate_blocks_narrow_temp(self) -> None:
        rng = np.random.default_rng(7)
        temps = rng.uniform(36.1, 37.8, size=100)
        recs = [parse_number_token(f"{v:.2f}") for v in temps]
        bf = analyze_benford([r for r in recs if r is not None], n_sim=500)
        self.assertFalse(bf["applicable_first"])
        self.assertEqual(bf["status"], "NOT_APPLICABLE")

    def test_benford_lognormal_passes_and_uniform_fails(self) -> None:
        rng = np.random.default_rng(123)
        ln_vals = 10.0 ** rng.uniform(0.5, 4.0, size=200)
        recs_ok = [parse_number_token(f"{v:.2f}") for v in ln_vals]
        bf_ok = analyze_benford([r for r in recs_ok if r is not None], n_sim=1000)
        self.assertTrue(bf_ok["applicable_first"])
        self.assertEqual(bf_ok["status"], "NORMAL")

        # Uniform leading digits 1..9 across 3 decades (fake multi-scale)
        fake_vals = []
        for d in range(1, 10):
            for _ in range(20):
                scale = float(rng.choice([10.0, 100.0, 1000.0]))
                fake_vals.append((d + rng.uniform(0.05, 0.95)) * scale)
        recs_bad = [parse_number_token(f"{v:.2f}") for v in fake_vals]
        bf_bad = analyze_benford([r for r in recs_bad if r is not None], n_sim=1000)
        self.assertTrue(bf_bad["applicable_first"])
        self.assertEqual(bf_bad["status"], "HIGH_ANOMALY")
        self.assertLess(bf_bad["mantissa_arc"]["p_value"], 0.005)

    def test_grim_and_grimmer_exact(self) -> None:
        # N=7: 1/7=0.14, 2/7=0.29, 3/7=0.43 -> 0.20 is impossible!
        self.assertTrue(grim_is_possible(3.14, 2, 7))
        self.assertFalse(grim_is_possible(3.20, 2, 7))
        # Real integer vector [2, 3, 4, 4, 5, 5, 6, 7] (N=8): mean=4.50, sample SD=1.60
        arr = np.array([2, 3, 4, 4, 5, 5, 6, 7], dtype=float)
        self.assertTrue(grimmer_is_possible(round(float(arr.mean()), 2), 2, round(float(arr.std(ddof=1)), 2), 2, 8))
        # Parity-impossible SD for N=8, mean=4.50 (S=36 even -> Q must be even; check impossible tiny SD=0.05)
        self.assertFalse(grimmer_is_possible(4.50, 2, 0.05, 2, 8))

    def test_sequence_gambler_fallacy(self) -> None:
        # Strict high-low alternation avoiding all adjacent repeats
        pattern = [1, 7, 2, 8, 3, 6, 4, 9, 0, 5] * 8
        recs = [parse_number_token(f"{10 + i * 0.1:.1f}{d}") for i, d in enumerate(pattern)]
        seq = analyze_sequence_randomness([r for r in recs if r is not None])
        self.assertIn(seq["status"], ("HIGH_ANOMALY", "SUSPICIOUS"))
        self.assertGreater(seq["runs_z"], 3.0)


class TestExtractionAndDeliverables(unittest.TestCase):
    def test_noise_filter_and_statcheck_on_prose(self) -> None:
        txt = (
            "In 2024, Fe3O4 nanoparticles with IL-6 and CD8+ markers were incubated at 37 °C "
            "and pH 7.4 for 24 h [1, 2, 3-5] (Grant No. 12345678; DOI: 10.1000/j.example.2024.001). "
            "See Fig. 2 and Table 1. Group differences were reported as t(30) = 1.05, p = 0.012.\n"
            "References\n1. Author 2022, 123.45, 678.90.\n"
        )
        doc = extract_from_text(txt, label="ProseTest")
        res = run_pipeline([doc], n_sim=500)
        # 2024, [1,2,3-5], Fe3O4, IL-6, 37°C, 24 h, References 123.45 should all be filtered!
        all_raws = [r.raw for r in doc.body_records]
        self.assertNotIn("2024", all_raws)
        self.assertNotIn("123.45", all_raws)
        self.assertEqual(len(doc.body_nhst_stats), 1)
        u = res["units"][0]
        self.assertEqual(u["engines"]["carlisle_pvalues"]["nhst_statcheck"]["decision_error_count"], 1)
        self.assertEqual(u["verdict"], "HIGH_ANOMALY")

    def test_docx_xlsx_pdf_roundtrip_and_reports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            # 1. Create XLSX preserving 0.00 format
            xlsx_in = tdir / "sample.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Assay"
            ws.append(["Sample", "GroupA", "GroupB"])
            rng = np.random.default_rng(99)
            for i in range(25):
                a = round(float(rng.uniform(10.0, 50.0)), 2)
                b = round(a + 3.50, 2)  # Constant shift clone!
                ws.append([f"S{i + 1}", a, b])
                ws.cell(row=i + 2, column=2).number_format = "0.00"
                ws.cell(row=i + 2, column=3).number_format = "0.00"
            wb.save(xlsx_in)

            # 2. Create DOCX with 1 table
            docx_in = tdir / "manuscript.docx"
            d = docx.Document()
            d.add_paragraph("Table 1. Baseline characteristics (n = 30)")
            tbl = d.add_table(rows=1, cols=3)
            tbl.rows[0].cells[0].text = "Variable"
            tbl.rows[0].cells[1].text = "Control (n=30)"
            tbl.rows[0].cells[2].text = "Treatment (n=30)"
            for k in range(8):
                rc = tbl.add_row().cells
                rc[0].text = f"Marker {k + 1}"
                rc[1].text = f"{20.0 + k * 3.1:.2f} ± {2.4 + k * 0.1:.2f}"
                rc[2].text = f"{20.0 + k * 3.1 + 0.01:.2f} ± {2.4 + k * 0.1:.2f}"
            d.save(docx_in)

            # 3. Create minimal PDF
            pdf_in = tdir / "brief.pdf"
            pdoc = pymupdf.open()
            pg = pdoc.new_page()
            pg.insert_text((72, 72), "Results: t(24) = 2.85, p = 0.009. Measured 12.34 ± 1.45 mg/mL.")
            pdoc.save(pdf_in)
            pdoc.close()

            docs = [extract_document(xlsx_in), extract_document(docx_in), extract_document(pdf_in)]
            res = run_pipeline(docs, n_sim=1000)

            # Verify XLSX constant-shift clone detected and DOCX Carlisle excessive similarity detected
            by_doc = {u["doc_id"]: u for u in res["units"] if u["unit_kind"] != "document_pooled"}
            self.assertEqual(by_doc["sample"]["verdict"], "HIGH_ANOMALY")
            self.assertGreaterEqual(len(by_doc["sample"]["engines"]["duplicates"]["clone_alerts"]), 1)
            self.assertEqual(by_doc["manuscript"]["verdict"], "HIGH_ANOMALY")
            self.assertEqual(by_doc["manuscript"]["engines"]["carlisle_pvalues"]["carlisle"]["direction"], "EXCESSIVELY_SIMILAR")

            # Verify deliverables build cleanly
            out_xlsx = build_excel_report(res, tdir / "out.xlsx")
            out_docx = build_word_report(res, tdir / "out.docx")
            out_png = render_unit_distribution_chart(by_doc["sample"], tdir / "chart.png")
            self.assertTrue(out_xlsx.exists() and out_xlsx.stat().st_size > 5000)
            self.assertTrue(out_docx.exists() and out_docx.stat().st_size > 15000)
            self.assertTrue(out_png.exists() and out_png.stat().st_size > 5000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
