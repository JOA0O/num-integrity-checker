#!/usr/bin/env python3
"""
NumIntegrity Checker v1.0.0 — Modern Windows 11 Fluent Desktop Application
Powered by React + Vite + Tailwind CSS inside a frameless pywebview window,
backed by the 6-engine Python numcheck statistical forensics suite.

Modes:
  - Default        : Launch native frameless Windows 11 Fluent desktop window
  - <file/folder>  : Launch desktop window prefilled with dropped path
  - --cli ...      : Run headless CLI mode (delegates directly to check_digits.py)
  - --web          : Run local Flask UI server and open in default browser
"""

from __future__ import annotations

import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from typing import Any
import uuid

import numpy as np


def get_user_state_dir() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"]) / "NumIntegrityChecker"
    else:
        base = Path.home() / ".num-integrity-checker"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


class _SafeFileStream:
    """Fallback stdout/stderr writer when running as a console=False Windows EXE."""

    def __init__(self, log_file: Path) -> None:
        self._path = log_file
        self._lock = threading.Lock()
        self.encoding = "utf-8"

    def write(self, msg: str) -> int:
        if not msg:
            return 0
        try:
            with self._lock, open(self._path, "a", encoding="utf-8", errors="replace") as f:
                f.write(msg)
        except Exception:
            pass
        return len(msg)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def _ensure_safe_stdio() -> Path:
    log_path = get_user_state_dir() / "app.log"
    if "--cli" not in sys.argv:
        stream = _SafeFileStream(log_path)
        if sys.stdout is None:
            sys.stdout = stream  # type: ignore[assignment]
        if sys.stderr is None:
            sys.stderr = stream  # type: ignore[assignment]
    return log_path


APP_LOG_PATH = _ensure_safe_stdio()

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.serving import make_server

from check_digits import main as cli_main
from numcheck import __version__
from numcheck.charts import render_unit_distribution_chart
from numcheck.extractor import SUPPORTED_EXTS, collect_input_files, extract_document, extract_from_text
from numcheck.pipeline import run_pipeline
from numcheck.reporter import build_excel_report, build_word_report


def get_frontend_dist_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "frontend" / "dist"
    return Path(__file__).resolve().parent / "frontend" / "dist"


def get_app_icon_path() -> Path | None:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "assets" / "app-icon.ico")
    candidates.append(get_app_dir() / "assets" / "app-icon.ico")
    candidates.append(Path(__file__).resolve().parent / "assets" / "app-icon.ico")
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    return None


def _show_win_error(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
        except Exception:
            pass


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "JOA0O.NumIntegrityChecker.Desktop.1"
            )
        except Exception:
            pass


CONFIG_PATH = get_user_state_dir() / "settings.json"
HISTORY_PATH = get_user_state_dir() / "history.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "sensitivity": "standard",
    "strict_filter": True,
    "n_sim": 4000,
    "recursive": False,
    "export_charts": False,
    "default_output_dir": "",
}


def load_settings() -> dict[str, Any]:
    data = dict(DEFAULT_SETTINGS)
    if CONFIG_PATH.exists():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update({k: loaded[k] for k in DEFAULT_SETTINGS if k in loaded})
        except Exception:
            pass
    return data


def save_settings(payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_settings()
    for k in DEFAULT_SETTINGS:
        if k in payload:
            cur[k] = payload[k]
    if cur.get("sensitivity") not in ("relaxed", "standard", "strict"):
        cur["sensitivity"] = "standard"
    cur["n_sim"] = max(500, min(20000, int(cur.get("n_sim") or 4000)))
    CONFIG_PATH.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur


def load_history() -> list[dict[str, Any]]:
    if HISTORY_PATH.exists():
        try:
            items = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(items, list):
                return items[:50]
        except Exception:
            pass
    return []


def append_history(entry: dict[str, Any]) -> None:
    items = load_history()
    items.insert(0, entry)
    HISTORY_PATH.write_text(json.dumps(items[:50], ensure_ascii=False, indent=2), encoding="utf-8")


def _build_presets() -> list[dict[str, Any]]:
    """Built-in interactive presets for Quick Self-Test learning & demonstration."""
    rng = np.random.default_rng(20261228)

    # 1. Authentic natural multi-scale log-normal data
    nat = rng.lognormal(mean=3.8, sigma=1.8, size=120)
    p1_text = "\n".join(f"{v:.2f}" for v in nat)

    # 2. Human-fabricated terminal digits ({2,3,7,8} heavy, avoiding {0,5,9} & repeats)
    h_pool = [2, 3, 7, 8] * 18 + [1, 4, 6] * 5 + [0, 5, 9] * 1
    rng.shuffle(h_pool)
    p2_text = "\n".join(f"{rng.integers(12, 85)}.{rng.integers(0, 10)}{d}" for d in h_pool)

    # 3. Benign 0/5 clinical rounding
    r_pool = [0, 5] * 24 + [1, 2, 3, 4, 6, 7, 8, 9] * 7
    rng.shuffle(r_pool)
    p3_text = "\n".join(f"{rng.integers(15, 95)}.{rng.integers(0, 10)}{d}" for d in r_pool)

    # 4. Excel drag-fill constant-shift column clone
    rows4 = ["Sample,Control,Scaffold_A,Scaffold_B"]
    for i in range(14):
        a = round(float(rng.uniform(14.0, 66.0)), 2)
        c = round(float(rng.uniform(14.0, 66.0)), 2)
        rows4.append(f"S{i + 1},{a:.2f},{a + 3.25:.2f},{c:.2f}")
    p4_text = "\n".join(rows4)

    # 5. Carlisle excessively similar Table 1 baseline (n=35)
    rows5 = ["Variable,Control (n=35),Treatment (n=35)"]
    for k in range(10):
        mu = 24.0 + k * 5.8
        sd = 3.6 + k * 0.35
        rows5.append(f"ClinicalVar_{k + 1},{mu:.2f} ± {sd:.2f},{mu + 0.02:.2f} ± {sd + 0.01:.2f}")
    p5_text = "\n".join(rows5)

    return [
        {
            "id": "natural_lognormal",
            "label_en": "Authentic Natural Data",
            "label_zh": "真实自然实测（正常）",
            "desc_en": "120 genuine multi-scale log-normal values passing Benford, Terminal Digit & Sequence checks.",
            "desc_zh": "120 个真实跨数量级对数正态实测值，全部六引擎检验正常通过。",
            "text": p1_text,
            "n_hint": None,
        },
        {
            "id": "human_terminal_bias",
            "label_en": "Human-Fabricated Digits",
            "label_zh": "人工编造末位偏移（高危）",
            "desc_en": "Over-selects cognitive favorites {2,3,7,8} while avoiding {0,5,9}.",
            "desc_zh": "呈现典型人类心理偏置：过度偏好 {2,3,7,8}、刻意回避 {0,5,9}。",
            "text": p2_text,
            "n_hint": None,
        },
        {
            "id": "clinical_rounding",
            "label_en": "0/5 Rounding Bias",
            "label_zh": "0/5 临床修约聚集（良性提示）",
            "desc_en": "46% terminal digits heap on 0 and 5 while 1–4 & 6–9 remain uniform.",
            "desc_zh": "末位 0 与 5 显著聚集，其余 8 个数字均匀——智能区分于造假并标为修约提示。",
            "text": p3_text,
            "n_hint": None,
        },
        {
            "id": "shift_clone",
            "label_en": "Excel Drag-Fill Shift Clone",
            "label_zh": "Excel 恒定平移克隆（高危）",
            "desc_en": "Scaffold_A equals Control + 3.25 across 14 rows.",
            "desc_zh": "Scaffold_A 列等于 Control 列整体 +3.25，精准捕获拖拉平移异常。",
            "text": p4_text,
            "n_hint": None,
        },
        {
            "id": "carlisle_rct",
            "label_en": "Carlisle Too-Similar RCT",
            "label_zh": "Carlisle 过度相似基线（高危）",
            "desc_en": "Table 1 baseline across 10 variables with suspiciously identical group means (n=35).",
            "desc_zh": "模拟 10 项基线变量的 RCT 表，两组均值高度雷同触发 Carlisle–Stouffer 预警。",
            "text": p5_text,
            "n_hint": 35,
        },
    ]


def _build_demo_result() -> dict[str, Any]:
    """Build a crisp, instant 4-unit demonstration audit payload for first launch."""
    presets = _build_presets()
    docs = [
        extract_from_text(presets[0]["text"], label="Demo_Natural_Assay"),
        extract_from_text(presets[1]["text"], label="Demo_Human_Fabricated"),
        extract_from_text(presets[2]["text"], label="Demo_Clinical_Rounding"),
        extract_from_text(presets[4]["text"], label="Table 1 Baseline Demo_RCT", n_hint=35),
    ]
    return run_pipeline(docs, n_sim=1500, seed=20261228)


class BackendState:
    def __init__(self, initial_path: str = "") -> None:
        self.initial_path = initial_path
        self.jobs: dict[str, dict[str, Any]] = {}
        self.jobs_lock = threading.Lock()
        self.upload_dir = Path(tempfile.mkdtemp(prefix="numcheck_uploads_"))
        self._demo_cache: dict[str, Any] | None = None
        self._presets_cache: list[dict[str, Any]] | None = None

    def get_presets(self) -> list[dict[str, Any]]:
        if self._presets_cache is None:
            self._presets_cache = _build_presets()
        return self._presets_cache

    def get_demo(self) -> dict[str, Any]:
        if self._demo_cache is None:
            self._demo_cache = _build_demo_result()
        return self._demo_cache

    def create_job(self, kind: str) -> str:
        jid = uuid.uuid4().hex[:12]
        with self.jobs_lock:
            self.jobs[jid] = {
                "job_id": jid,
                "kind": kind,
                "status": "running",
                "logs": [],
                "result": None,
                "error": None,
                "outputs": {},
                "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        return jid

    def log_job(self, jid: str, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self.jobs_lock:
            if jid in self.jobs:
                self.jobs[jid]["logs"].append(f"[{ts}] {msg}")

    def finish_job(self, jid: str, result: dict[str, Any], outputs: dict[str, str]) -> None:
        with self.jobs_lock:
            if jid in self.jobs:
                self.jobs[jid]["status"] = "done"
                self.jobs[jid]["result"] = result
                self.jobs[jid]["outputs"] = outputs

    def fail_job(self, jid: str, error: str) -> None:
        with self.jobs_lock:
            if jid in self.jobs:
                self.jobs[jid]["status"] = "error"
                self.jobs[jid]["error"] = error
                self.jobs[jid]["logs"].append(f"[ERROR] {error}")

    def get_job(self, jid: str) -> dict[str, Any] | None:
        with self.jobs_lock:
            job = self.jobs.get(jid)
            return dict(job) if job else None


def _pick_via_tk(is_folder: bool) -> str:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if is_folder:
            return filedialog.askdirectory(title="Select Manuscript / Dataset Folder") or ""
        return (
            filedialog.askopenfilename(
                title="Select Manuscript or Table File",
                filetypes=[
                    ("Supported Files", "*.pdf *.docx *.xlsx *.csv *.tsv *.txt *.md"),
                    ("PDF Documents", "*.pdf"),
                    ("Word Documents", "*.docx"),
                    ("Excel / CSV / TSV", "*.xlsx *.csv *.tsv"),
                    ("All Files", "*.*"),
                ],
            )
            or ""
        )
    finally:
        root.destroy()


def create_app(state: BackendState) -> Flask:
    dist_dir = get_frontend_dist_dir()
    app = Flask(__name__, static_folder=str(dist_dir), static_url_path="")

    @app.route("/")
    def index() -> Any:
        if (dist_dir / "index.html").exists():
            return send_from_directory(str(dist_dir), "index.html")
        return jsonify({"error": "Frontend dist not built yet. Run npm run build inside frontend/."}), 500

    @app.route("/<path:asset_path>")
    def serve_assets(asset_path: str) -> Any:
        full = dist_dir / asset_path
        if full.exists() and full.is_file():
            return send_from_directory(str(dist_dir), asset_path)
        if (dist_dir / "index.html").exists():
            return send_from_directory(str(dist_dir), "index.html")
        return jsonify({"error": "Not found"}), 404

    @app.get("/api/bootstrap")
    def api_bootstrap() -> Any:
        return jsonify({
            "version": __version__,
            "initial_path": state.initial_path,
            "settings": load_settings(),
            "history": load_history(),
            "presets": state.get_presets(),
            "demo_result": state.get_demo(),
            "supported_exts": sorted(SUPPORTED_EXTS),
        })

    @app.get("/api/settings")
    def api_get_settings() -> Any:
        return jsonify(load_settings())

    @app.post("/api/settings")
    def api_save_settings() -> Any:
        payload = request.get_json(silent=True) or {}
        return jsonify(save_settings(payload))

    @app.get("/api/history")
    def api_history() -> Any:
        return jsonify({"items": load_history()})

    @app.post("/api/history/load")
    def api_history_load() -> Any:
        payload = request.get_json(silent=True) or {}
        jp = Path(str(payload.get("json_path") or ""))
        if not jp.exists():
            return jsonify({"error": f"Audit JSON not found: {jp}"}), 404
        try:
            data = json.loads(jp.read_text(encoding="utf-8"))
            return jsonify({"result": data})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.post("/api/upload")
    def api_upload() -> Any:
        files = request.files.getlist("files")
        if not files:
            return jsonify({"error": "No files uploaded"}), 400
        batch_dir = state.upload_dir / datetime.now().strftime("%H%M%S_%f")
        batch_dir.mkdir(parents=True, exist_ok=True)
        saved: list[str] = []
        for f in files:
            name = Path(f.filename or "uploaded.txt").name
            dest = batch_dir / name
            f.save(str(dest))
            saved.append(str(dest))
        return jsonify({"path": saved[0] if len(saved) == 1 else str(batch_dir), "files": saved})

    @app.post("/api/run/batch")
    def api_run_batch() -> Any:
        payload = request.get_json(silent=True) or {}
        input_path_str = str(payload.get("input_path") or "").strip()
        if not input_path_str:
            return jsonify({"error": "Please select or drop a file or folder first."}), 400

        target = Path(input_path_str)
        if not target.exists():
            return jsonify({"error": f"Path not found: {target}"}), 404

        settings = load_settings()
        recursive = bool(payload.get("recursive", settings["recursive"]))
        strict_filter = bool(payload.get("strict_filter", settings["strict_filter"]))
        sensitivity = str(payload.get("sensitivity") or settings["sensitivity"])
        n_sim = int(payload.get("n_sim") or settings["n_sim"])
        export_charts = bool(payload.get("export_charts", settings["export_charts"]))
        n_hint_raw = payload.get("n_hint")
        n_hint = int(n_hint_raw) if n_hint_raw not in (None, "", 0) else None
        force_grim_raw = payload.get("force_grim_n")
        force_grim_n = int(force_grim_raw) if force_grim_raw not in (None, "", 0) else None

        out_dir_str = str(payload.get("output_dir") or settings.get("default_output_dir") or "").strip()
        if out_dir_str:
            out_dir = Path(out_dir_str)
        else:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_parent = target.parent if target.is_file() else target
            # Never dump reports inside temporary upload folder; put in user desktop/documents or app_dir/outputs
            if str(state.upload_dir) in str(base_parent):
                out_dir = get_user_state_dir() / "reports" / f"audit_{stamp}"
            else:
                out_dir = base_parent / f"num_audit_{stamp}"

        jid = state.create_job("batch")

        def _worker() -> None:
            try:
                files = collect_input_files(target, recursive=recursive)
                if not files:
                    state.fail_job(jid, f"No supported files found in {target}")
                    return
                state.log_job(jid, f"Found {len(files)} file(s). Starting scientific extraction...")
                docs = []
                for idx, fp in enumerate(files, 1):
                    state.log_job(jid, f"[{idx}/{len(files)}] Extracting {fp.name} ...")
                    docs.append(extract_document(fp, strict_filter=strict_filter, n_hint=n_hint))

                result = run_pipeline(
                    docs,
                    n_sim=n_sim,
                    force_grim_n=force_grim_n,
                    default_n=n_hint,
                    sensitivity=sensitivity,
                    progress_cb=lambda m: state.log_job(jid, m),
                )

                out_dir.mkdir(parents=True, exist_ok=True)
                json_path = out_dir / "数字分布与随机数检测明细.json"
                xlsx_path = out_dir / "文献数字分布与随机数检测明细表.xlsx"
                docx_path = out_dir / "文献数字分布与随机数统计取证报告.docx"

                state.log_job(jid, "Generating color-coded 5-sheet Excel workbook & illustrated Word report...")
                json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                build_excel_report(result, xlsx_path)
                build_word_report(result, docx_path)

                if export_charts:
                    cdir = out_dir / "charts"
                    for ci, u in enumerate(result.get("units") or []):
                        if u["n_numbers"] >= 10:
                            safe = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in f"{u['doc_id']}_{u['unit_id']}")[:64]
                            render_unit_distribution_chart(u, cdir / f"{ci + 1:02d}_{safe}.png")

                outputs = {
                    "output_dir": str(out_dir),
                    "json_path": str(json_path),
                    "excel_path": str(xlsx_path),
                    "word_path": str(docx_path),
                }
                result["outputs"] = outputs
                s = result["summary"]
                append_history({
                    "id": jid,
                    "timestamp": s["generated_at"],
                    "input_name": target.name,
                    "input_path": str(target),
                    "total_docs": s["total_docs"],
                    "total_units": s["total_units"],
                    "total_numbers": s["total_numbers"],
                    "HIGH_ANOMALY": s["HIGH_ANOMALY"],
                    "SUSPICIOUS": s["SUSPICIOUS"],
                    "ROUNDING_BIAS": s["ROUNDING_BIAS"],
                    "NORMAL": s["NORMAL"],
                    "outputs": outputs,
                })
                state.log_job(jid, f"All deliverables saved to: {out_dir}")
                state.finish_job(jid, result, outputs)
            except Exception as exc:
                state.fail_job(jid, f"{exc}\n{traceback.format_exc()}")

        threading.Thread(target=_worker, daemon=True).start()
        return jsonify({"job_id": jid})

    @app.post("/api/run/paste")
    def api_run_paste() -> Any:
        payload = request.get_json(silent=True) or {}
        text = str(payload.get("text") or "").strip()
        label = str(payload.get("label") or "Quick_Self_Test").strip() or "Quick_Self_Test"
        if not text:
            return jsonify({"error": "Please paste numbers, a table, or manuscript text."}), 400
        settings = load_settings()
        strict_filter = bool(payload.get("strict_filter", settings["strict_filter"]))
        sensitivity = str(payload.get("sensitivity") or settings["sensitivity"])
        n_hint_raw = payload.get("n_hint")
        n_hint = int(n_hint_raw) if n_hint_raw not in (None, "", 0) else None
        force_grim_raw = payload.get("force_grim_n")
        force_grim_n = int(force_grim_raw) if force_grim_raw not in (None, "", 0) else None
        export_report = bool(payload.get("export_report", False))

        try:
            doc = extract_from_text(text, label=label, strict_filter=strict_filter, n_hint=n_hint)
            result = run_pipeline(
                [doc],
                n_sim=min(3000, int(settings["n_sim"])),
                force_grim_n=force_grim_n,
                default_n=n_hint,
                sensitivity=sensitivity,
            )
            outputs: dict[str, str] = {}
            if export_report:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_dir = get_user_state_dir() / "reports" / f"quick_{stamp}"
                out_dir.mkdir(parents=True, exist_ok=True)
                jp = out_dir / "数字分布与随机数检测明细.json"
                xp = out_dir / "文献数字分布与随机数检测明细表.xlsx"
                wp = out_dir / "文献数字分布与随机数统计取证报告.docx"
                jp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                build_excel_report(result, xp)
                build_word_report(result, wp)
                outputs = {
                    "output_dir": str(out_dir),
                    "json_path": str(jp),
                    "excel_path": str(xp),
                    "word_path": str(wp),
                }
                result["outputs"] = outputs
            return jsonify({"result": result, "outputs": outputs})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.get("/api/job/<jid>")
    def api_job_status(jid: str) -> Any:
        job = state.get_job(jid)
        if not job:
            return jsonify({"error": "Job not found"}), 404
        return jsonify(job)

    @app.post("/api/open-path")
    def api_open_path() -> Any:
        payload = request.get_json(silent=True) or {}
        target = Path(str(payload.get("path") or ""))
        if not target.exists():
            return jsonify({"error": f"Path does not exist: {target}"}), 404
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return jsonify({"ok": True})
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    return app


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(port: int, timeout_sec: float = 5.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.05)
    return False


_ACTIVE_WINDOW: Any = None
_WINDOW_MAXIMIZED: bool = False


class DesktopWindowBridge:
    """
    JS-to-Python bridge exposed as window.pywebview.api.
    ZERO non-callable instance attributes so pywebview never traverses .NET/WebView2 COM objects.
    """

    def minimize(self) -> None:
        if _ACTIVE_WINDOW is not None:
            _ACTIVE_WINDOW.minimize()

    def toggle_maximize(self) -> bool:
        global _WINDOW_MAXIMIZED
        if _ACTIVE_WINDOW is None:
            return False
        if _WINDOW_MAXIMIZED:
            _ACTIVE_WINDOW.restore()
            _WINDOW_MAXIMIZED = False
        else:
            _ACTIVE_WINDOW.maximize()
            _WINDOW_MAXIMIZED = True
        return _WINDOW_MAXIMIZED

    def close(self) -> None:
        if _ACTIVE_WINDOW is not None:
            _ACTIVE_WINDOW.destroy()

    def pick_file(self) -> str:
        if _ACTIVE_WINDOW is None:
            return _pick_via_tk(is_folder=False)
        import webview

        file_types = (
            "Supported Files (*.pdf;*.docx;*.xlsx;*.csv;*.tsv;*.txt;*.md)",
            "PDF Documents (*.pdf)",
            "Word Documents (*.docx)",
            "Excel / CSV / TSV (*.xlsx;*.csv;*.tsv)",
            "All Files (*.*)",
        )
        res = _ACTIVE_WINDOW.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
        return str(res[0]) if res and len(res) > 0 else ""

    def pick_folder(self) -> str:
        if _ACTIVE_WINDOW is None:
            return _pick_via_tk(is_folder=True)
        import webview

        res = _ACTIVE_WINDOW.create_file_dialog(webview.FOLDER_DIALOG)
        return str(res[0]) if res and len(res) > 0 else ""


def main() -> int:
    if "--cli" in sys.argv:
        sys.argv.remove("--cli")
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
        return cli_main()

    _set_windows_app_id()

    web_mode = "--web" in sys.argv
    if web_mode:
        sys.argv.remove("--web")

    initial = ""
    if len(sys.argv) >= 2 and Path(sys.argv[1]).exists():
        initial = str(Path(sys.argv[1]).resolve())

    state = BackendState(initial_path=initial)
    flask_app = create_app(state)
    port = _pick_free_port()
    url = f"http://127.0.0.1:{port}/"

    http_server = make_server("127.0.0.1", port, flask_app, threaded=True)
    threading.Thread(target=http_server.serve_forever, daemon=True).start()
    _wait_for_port(port, timeout_sec=5.0)

    if web_mode:
        import webbrowser

        print(f"NumIntegrity Checker Web UI running at {url}")
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            http_server.shutdown()
            return 0

    try:
        global _ACTIVE_WINDOW
        import webview

        icon_path = get_app_icon_path()
        wv_storage = get_user_state_dir() / "webview2_cache"
        wv_storage.mkdir(parents=True, exist_ok=True)

        bridge = DesktopWindowBridge()
        win = webview.create_window(
            title=f"NumIntegrity Checker v{__version__}",
            url=url,
            width=1380,
            height=850,
            min_size=(1060, 680),
            frameless=True,
            easy_drag=False,
            focus=True,
            js_api=bridge,
            background_color="#F8FAFC",
        )
        _ACTIVE_WINDOW = win
        webview.start(
            debug=False,
            private_mode=False,
            storage_path=str(wv_storage),
            icon=str(icon_path) if icon_path else None,
        )
        http_server.shutdown()
        return 0
    except Exception:
        err_trace = traceback.format_exc()
        crash_log = get_user_state_dir() / "crash.log"
        crash_log.write_text(
            f"[{datetime.now().isoformat()}] Modern WebView2 startup failed:\n{err_trace}\n",
            encoding="utf-8",
        )
        try:
            from gui_app import main as tk_main

            return tk_main()
        except Exception:
            _show_win_error(
                "NumIntegrity Checker Startup Error",
                f"Failed to launch desktop UI. Crash details saved to:\n{crash_log}",
            )
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
