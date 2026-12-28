import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronUp, Terminal } from 'lucide-react';
import { MicaSidebar } from './components/MicaSidebar';
import { TitleBar } from './components/TitleBar';
import { BatchAuditPage } from './pages/BatchAuditPage';
import { HistoryPage } from './pages/HistoryPage';
import { MethodsPage } from './pages/MethodsPage';
import { QuickSelfTestPage } from './pages/QuickSelfTestPage';
import { SettingsPage } from './pages/SettingsPage';
import { desktopApi } from './services/api';
import type { AppSettings, AuditResult, HistoryItem, Lang, NavTab, PresetItem } from './types/audit';

const DEFAULT_SETTINGS: AppSettings = {
  sensitivity: 'standard',
  strict_filter: true,
  n_sim: 4000,
  recursive: false,
  export_charts: false,
  default_output_dir: '',
};

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<NavTab>('batch');
  const [lang, setLang] = useState<Lang>('zh');
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [version, setVersion] = useState('1.0.0');
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [presets, setPresets] = useState<PresetItem[]>([]);

  const [inputPath, setInputPath] = useState('');
  const [isDemoData, setIsDemoData] = useState(true);
  const [auditResult, setAuditResult] = useState<AuditResult | null>(null);
  const [selectedRowId, setSelectedRowId] = useState<string | null>(null);
  const [quickResult, setQuickResult] = useState<AuditResult | null>(null);

  const [isRunning, setIsRunning] = useState(false);
  const [logs, setLogs] = useState<string[]>(['[Ready] NumIntegrity Checker 6-Engine Statistical Forensics initialized.']);
  const [logOpen, setLogOpen] = useState(false);
  const [statusMsg, setStatusMsg] = useState('就绪 · 拖入 PDF / DOCX / XLSX / CSV 即可开始自检');
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  useEffect(() => {
    desktopApi
      .bootstrap()
      .then((b) => {
        setVersion(b.version);
        setSettings(b.settings);
        setHistory(b.history);
        setPresets(b.presets);
        if (b.initial_path) setInputPath(b.initial_path);
        if (b.demo_result) {
          setAuditResult(b.demo_result);
          setSelectedRowId(b.demo_result.units[0]?.row_id || null);
          setIsDemoData(true);
        }
      })
      .catch((err) => {
        setLogs((prev) => [...prev, `[Bootstrap Error] ${String(err)}`]);
      });

    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, []);

  const appendLog = (line: string) => setLogs((prev) => [...prev.slice(-200), line]);

  const handleSaveSettings = async (next: AppSettings) => {
    setSettings(next);
    try {
      const saved = await desktopApi.saveSettings(next);
      setSettings(saved);
    } catch (err) {
      appendLog(`[Settings Error] ${String(err)}`);
    }
  };

  const handleToggleSetting = (key: 'recursive' | 'strict_filter' | 'export_charts') => {
    void handleSaveSettings({ ...settings, [key]: !settings[key] });
  };

  const handlePickFile = async () => {
    const p = await desktopApi.pickFile();
    if (p) setInputPath(p);
  };

  const handlePickFolder = async () => {
    const p = await desktopApi.pickFolder();
    if (p) setInputPath(p);
  };

  const handleDropFiles = async (files: File[]) => {
    try {
      setStatusMsg(lang === 'zh' ? '正在载入拖入文件…' : 'Uploading dropped file(s)...');
      const res = await desktopApi.uploadFiles(files);
      setInputPath(res.path);
      appendLog(`[Upload] Loaded ${files.length} file(s) -> ${res.path}`);
      setStatusMsg(lang === 'zh' ? `已载入 ${files.length} 个文件，点击「运行六引擎检测」开始分析` : `Loaded ${files.length} file(s). Click Run to start.`);
    } catch (err) {
      appendLog(`[Upload Error] ${String(err)}`);
    }
  };

  const handleRunAudit = async (nHint: number | null) => {
    if (!inputPath.trim() || isRunning) return;
    setIsRunning(true);
    setLogOpen(true);
    setStatusMsg(lang === 'zh' ? '正在执行六引擎数字分布取证…' : 'Running 6-engine statistical forensics...');
    try {
      const { job_id } = await desktopApi.runBatch({
        input_path: inputPath.trim(),
        recursive: settings.recursive,
        strict_filter: settings.strict_filter,
        sensitivity: settings.sensitivity,
        n_sim: settings.n_sim,
        export_charts: settings.export_charts,
        n_hint: nHint,
      });

      if (pollRef.current) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        try {
          const job = await desktopApi.getJob(job_id);
          if (job.logs?.length) setLogs(job.logs);
          if (job.status === 'done' && job.result) {
            if (pollRef.current) window.clearInterval(pollRef.current);
            setAuditResult(job.result);
            setIsDemoData(false);
            setSelectedRowId(job.result.units[0]?.row_id || null);
            setIsRunning(false);
            setStatusMsg(
              lang === 'zh'
                ? `完成：${job.result.summary.total_units} 个单元，${job.result.summary.total_numbers} 个数值（耗时 ${job.result.summary.elapsed_sec}s）`
                : `Completed: ${job.result.summary.total_units} units, ${job.result.summary.total_numbers} numbers (${job.result.summary.elapsed_sec}s)`,
            );
            const hist = await desktopApi.getHistory();
            setHistory(hist.items);
          } else if (job.status === 'error') {
            if (pollRef.current) window.clearInterval(pollRef.current);
            setIsRunning(false);
            setStatusMsg(`Error: ${job.error}`);
          }
        } catch (pollErr) {
          if (pollRef.current) window.clearInterval(pollRef.current);
          setIsRunning(false);
          appendLog(`[Poll Error] ${String(pollErr)}`);
        }
      }, 200);
    } catch (err) {
      setIsRunning(false);
      appendLog(`[Run Error] ${String(err)}`);
      setStatusMsg(String(err));
    }
  };

  const handleRunPaste = async (payload: {
    text: string;
    label: string;
    n_hint: number | null;
    force_grim_n: number | null;
    export_report: boolean;
  }) => {
    setIsRunning(true);
    try {
      const res = await desktopApi.runPaste({
        ...payload,
        strict_filter: settings.strict_filter,
        sensitivity: settings.sensitivity,
      });
      setQuickResult(res.result);
      const u = res.result.units[0];
      appendLog(`[Quick Self-Test] ${payload.label} -> ${u?.verdict} (Risk ${u?.risk_score}/100, n=${u?.n_numbers})`);
      setStatusMsg(
        lang === 'zh'
          ? `快速自测完成：${u?.verdict}（风险分 ${u?.risk_score}/100，n=${u?.n_numbers}）`
          : `Quick self-test: ${u?.verdict} (Risk ${u?.risk_score}/100, n=${u?.n_numbers})`,
      );
    } catch (err) {
      appendLog(`[Quick Error] ${String(err)}`);
      setStatusMsg(String(err));
    } finally {
      setIsRunning(false);
    }
  };

  const handleLoadHistory = async (item: HistoryItem) => {
    if (!item.outputs?.json_path) return;
    try {
      const res = await desktopApi.loadHistory(item.outputs.json_path);
      setAuditResult(res.result);
      setIsDemoData(false);
      setSelectedRowId(res.result.units[0]?.row_id || null);
      setActiveTab('batch');
    } catch (err) {
      appendLog(`[History Error] ${String(err)}`);
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-surface dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <TitleBar
        version={version}
        lang={lang}
        theme={theme}
        totalNumbers={auditResult?.summary.total_numbers ?? 0}
        onToggleLang={() => setLang((l) => (l === 'zh' ? 'en' : 'zh'))}
        onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
        onGoHome={() => setActiveTab('batch')}
        onMinimize={() => void desktopApi.windowMinimize()}
        onMaximize={() => void desktopApi.windowToggleMaximize()}
        onClose={() => void desktopApi.windowClose()}
      />

      <div className="flex flex-1 min-h-0 overflow-hidden">
        <MicaSidebar activeTab={activeTab} onSelectTab={setActiveTab} lang={lang} historyCount={history.length} />

        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          {activeTab === 'batch' && (
            <BatchAuditPage
              isDemoData={isDemoData}
              inputPath={inputPath}
              settings={settings}
              isRunning={isRunning}
              auditResult={auditResult}
              selectedRowId={selectedRowId}
              lang={lang}
              onChangeInputPath={setInputPath}
              onToggleSetting={handleToggleSetting}
              onPickFile={() => void handlePickFile()}
              onPickFolder={() => void handlePickFolder()}
              onDropFiles={(f) => void handleDropFiles(f)}
              onRunAudit={(nh) => void handleRunAudit(nh)}
              onSelectRow={setSelectedRowId}
              onOpenPath={(p) => void desktopApi.openPath(p)}
            />
          )}

          {activeTab === 'quick' && (
            <QuickSelfTestPage
              presets={presets}
              lang={lang}
              isRunning={isRunning}
              quickResult={quickResult}
              onRunPaste={(p) => void handleRunPaste(p)}
              onOpenPath={(p) => void desktopApi.openPath(p)}
            />
          )}

          {activeTab === 'history' && (
            <HistoryPage
              history={history}
              lang={lang}
              onLoadItem={(it) => void handleLoadHistory(it)}
              onOpenPath={(p) => void desktopApi.openPath(p)}
            />
          )}

          {activeTab === 'methods' && <MethodsPage lang={lang} />}

          {activeTab === 'settings' && (
            <SettingsPage
              settings={settings}
              lang={lang}
              onSave={(s) => void handleSaveSettings(s)}
              onPickOutputDir={() => desktopApi.pickFolder()}
            />
          )}

          {/* Collapsible Live Log Drawer */}
          {logOpen && (
            <div className="h-32 shrink-0 bg-slate-900 text-slate-200 border-t border-slate-700 flex flex-col">
              <div className="px-3 py-1 border-b border-slate-800 flex items-center justify-between text-[10px] font-mono-code text-slate-400">
                <span className="flex items-center gap-1.5">
                  <Terminal className="w-3 h-3" />
                  LIVE FORENSIC PIPELINE LOG
                </span>
                <button onClick={() => setLogOpen(false)} className="hover:text-white">
                  <ChevronDown className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto px-3 py-1.5 font-mono-code text-[11px] space-y-0.5">
                {logs.map((ln, idx) => (
                  <div key={idx} className="whitespace-pre-wrap break-all">
                    {ln}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Slim 28px Status Footer */}
          <footer className="h-7 shrink-0 px-3 border-t border-slate-200/80 dark:border-slate-800 bg-white/90 dark:bg-slate-900/95 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 select-none">
            <div className="flex items-center gap-2 truncate">
              <span className={`w-2 h-2 rounded-full ${isRunning ? 'bg-amber-500 animate-pulse' : 'bg-emerald-500'}`} />
              <span className="truncate">{statusMsg}</span>
            </div>
            <button
              onClick={() => setLogOpen((o) => !o)}
              className="flex items-center gap-1 font-mono-code text-[10px] hover:text-slate-900 dark:hover:text-white"
            >
              <Terminal className="w-3 h-3" />
              {lang === 'zh' ? '日志' : 'Log'}
              {logOpen ? <ChevronDown className="w-3 h-3" /> : <ChevronUp className="w-3 h-3" />}
            </button>
          </footer>
        </div>
      </div>
    </div>
  );
};

export default App;
