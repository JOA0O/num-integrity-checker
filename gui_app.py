#!/usr/bin/env python3
"""Lightweight Tkinter fallback GUI for NumIntegrity Checker (requires zero Node.js/WebView2)."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from numcheck import __version__
from numcheck.extractor import collect_input_files, extract_document, extract_from_text
from numcheck.pipeline import run_pipeline
from numcheck.reporter import build_excel_report, build_word_report


class NumIntegrityTkApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"NumIntegrity Checker v{__version__} — 文献数字分布与随机数自检工具")
        self.root.geometry("860x600")
        self.root.minsize(720, 500)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.sens_var = tk.StringVar(value="standard")
        self.strict_var = tk.BooleanVar(value=True)
        self.last_out_dir: Path | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        frm_top = ttk.LabelFrame(self.root, text="1. 选择论文或数据表 (PDF / DOCX / XLSX / CSV / TXT)")
        frm_top.pack(fill="x", **pad)

        row1 = ttk.Frame(frm_top)
        row1.pack(fill="x", padx=8, pady=6)
        ttk.Entry(row1, textvariable=self.input_var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(row1, text="选择文件", command=self._pick_file).pack(side="left", padx=2)
        ttk.Button(row1, text="选择文件夹", command=self._pick_folder).pack(side="left", padx=2)

        row2 = ttk.Frame(frm_top)
        row2.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Label(row2, text="灵敏度:").pack(side="left")
        ttk.Combobox(row2, textvariable=self.sens_var, values=["relaxed", "standard", "strict"], width=10, state="readonly").pack(side="left", padx=6)
        ttk.Checkbutton(row2, text="严格过滤论文非数据噪声（年份/引文/化学式/常规条件）", variable=self.strict_var).pack(side="left", padx=8)
        self.btn_run = ttk.Button(row2, text="开始六引擎检测", command=self._run_audit)
        self.btn_run.pack(side="right")

        frm_paste = ttk.LabelFrame(self.root, text="2. 或直接粘贴数字/表格进行快速自测")
        frm_paste.pack(fill="both", expand=False, **pad)
        self.txt_paste = scrolledtext.ScrolledText(frm_paste, height=6, font=("Consolas", 9))
        self.txt_paste.pack(fill="x", padx=8, pady=6)

        frm_log = ttk.LabelFrame(self.root, text="3. 实时检测日志与结论")
        frm_log.pack(fill="both", expand=True, **pad)
        self.txt_log = scrolledtext.ScrolledText(frm_log, height=12, font=("Consolas", 9), state="disabled")
        self.txt_log.pack(fill="both", expand=True, padx=8, pady=6)

        frm_bot = ttk.Frame(self.root)
        frm_bot.pack(fill="x", padx=10, pady=(0, 8))
        self.btn_open = ttk.Button(frm_bot, text="打开报告目录", command=self._open_out, state="disabled")
        self.btn_open.pack(side="right")

    def _log(self, msg: str) -> None:
        self.root.after(0, self._append_log, msg)

    def _append_log(self, msg: str) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _pick_file(self) -> None:
        p = filedialog.askopenfilename(filetypes=[("Supported", "*.pdf *.docx *.xlsx *.csv *.tsv *.txt *.md"), ("All", "*.*")])
        if p:
            self.input_var.set(p)

    def _pick_folder(self) -> None:
        p = filedialog.askdirectory()
        if p:
            self.input_var.set(p)

    def _open_out(self) -> None:
        if self.last_out_dir and self.last_out_dir.exists():
            os.startfile(str(self.last_out_dir))  # type: ignore[attr-defined]

    def _run_audit(self) -> None:
        in_path = self.input_var.get().strip()
        pasted = self.txt_paste.get("1.0", "end").strip()
        if not in_path and not pasted:
            messagebox.showwarning("提示", "请先选择论文/数据文件，或在下方粘贴数字。")
            return
        self.btn_run.configure(state="disabled")
        self._log("=== 开始执行六引擎数字分布检测 ===")

        def _worker() -> None:
            try:
                strict = bool(self.strict_var.get())
                if in_path:
                    target = Path(in_path)
                    files = collect_input_files(target)
                    docs = [extract_document(f, strict_filter=strict) for f in files]
                    out_dir = (target.parent if target.is_file() else target) / f"num_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                else:
                    docs = [extract_from_text(pasted, label="Quick_Self_Test", strict_filter=strict)]
                    out_dir = Path.cwd() / f"num_audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

                res = run_pipeline(docs, sensitivity=self.sens_var.get(), progress_cb=self._log)
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / "数字分布与随机数检测明细.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
                build_excel_report(res, out_dir / "文献数字分布与随机数检测明细表.xlsx")
                build_word_report(res, out_dir / "文献数字分布与随机数统计取证报告.docx")
                self.last_out_dir = out_dir
                for u in res["units"]:
                    self._log(f"  [{u['verdict']}] {u['doc_id']} / {u['unit_id']} (Risk {u['risk_score']}/100): {u['summary_zh']}")
                self._log(f"报告已生成：{out_dir}")
                self.root.after(0, lambda: self.btn_open.configure(state="normal"))
            except Exception as exc:
                self._log(f"[ERROR] {exc}")
            finally:
                self.root.after(0, lambda: self.btn_run.configure(state="normal"))

        threading.Thread(target=_worker, daemon=True).start()


def main() -> int:
    root = tk.Tk()
    NumIntegrityTkApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
