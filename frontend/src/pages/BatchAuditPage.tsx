import React, { useMemo, useState } from 'react';
import {
  FileSpreadsheet,
  FileText,
  FolderOpen,
  Play,
  Search,
  Upload,
} from 'lucide-react';
import { ForensicInspector } from '../components/ForensicInspector';
import { VerdictBadge } from '../components/VerdictBadge';
import type { AppSettings, AuditResult, Lang, UnitAuditRow } from '../types/audit';

interface BatchAuditPageProps {
  isDemoData: boolean;
  inputPath: string;
  settings: AppSettings;
  isRunning: boolean;
  auditResult: AuditResult | null;
  selectedRowId: string | null;
  lang: Lang;
  onChangeInputPath: (v: string) => void;
  onToggleSetting: (key: 'recursive' | 'strict_filter' | 'export_charts') => void;
  onPickFile: () => void;
  onPickFolder: () => void;
  onDropFiles: (files: File[]) => void;
  onRunAudit: (nHint: number | null) => void;
  onSelectRow: (rowId: string) => void;
  onOpenPath: (path: string) => void;
}

export const BatchAuditPage: React.FC<BatchAuditPageProps> = ({
  isDemoData,
  inputPath,
  settings,
  isRunning,
  auditResult,
  selectedRowId,
  lang,
  onChangeInputPath,
  onToggleSetting,
  onPickFile,
  onPickFolder,
  onDropFiles,
  onRunAudit,
  onSelectRow,
  onOpenPath,
}) => {
  const [dragOver, setDragOver] = useState(false);
  const [filterVerdict, setFilterVerdict] = useState<string>('ALL');
  const [searchText, setSearchText] = useState('');
  const [nHintInput, setNHintInput] = useState('');

  const units = auditResult?.units || [];
  const summary = auditResult?.summary;
  const outputs = auditResult?.outputs;

  const filteredUnits = useMemo(() => {
    return units.filter((u) => {
      if (filterVerdict !== 'ALL' && u.verdict !== filterVerdict) return false;
      if (searchText.trim()) {
        const q = searchText.toLowerCase();
        const hay = `${u.doc_id} ${u.unit_id} ${u.unit_title} ${u.summary_zh} ${u.summary_en}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [units, filterVerdict, searchText]);

  const selectedUnit: UnitAuditRow | null = useMemo(() => {
    if (!units.length) return null;
    return units.find((u) => u.row_id === selectedRowId) || filteredUnits[0] || units[0];
  }, [units, filteredUnits, selectedRowId]);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const files = Array.from(e.dataTransfer.files || []);
    if (files.length > 0) onDropFiles(files);
  };

  const kpis = [
    {
      label: lang === 'zh' ? '分析单元 / 数值' : 'Units / Numbers',
      value: `${summary?.total_units ?? 0}`,
      sub: `${(summary?.total_numbers ?? 0).toLocaleString()} ${lang === 'zh' ? '有效值' : 'nums'} · ${(summary?.total_excluded ?? 0).toLocaleString()} ${lang === 'zh' ? '去噪' : 'filtered'}`,
      accent: 'text-[#0F2942] dark:text-sky-300',
      filter: 'ALL',
    },
    {
      label: lang === 'zh' ? '高危统计异常' : 'High Anomaly',
      value: `${summary?.HIGH_ANOMALY ?? 0}`,
      sub: lang === 'zh' ? '强偏离/克隆/Carlisle/statcheck' : 'Severe bias / clones / Carlisle',
      accent: 'text-red-600 dark:text-red-400',
      filter: 'HIGH_ANOMALY',
    },
    {
      label: lang === 'zh' ? '疑似异常 / 0-5修约' : 'Suspicious / Rounding',
      value: `${(summary?.SUSPICIOUS ?? 0) + (summary?.ROUNDING_BIAS ?? 0)}`,
      sub: `${summary?.SUSPICIOUS ?? 0} ${lang === 'zh' ? '疑似' : 'Susp'} · ${summary?.ROUNDING_BIAS ?? 0} ${lang === 'zh' ? '修约' : 'Round'}`,
      accent: 'text-amber-600 dark:text-amber-400',
      filter: 'SUSPICIOUS',
    },
    {
      label: lang === 'zh' ? '分布正常' : 'Normal',
      value: `${summary?.NORMAL ?? 0}`,
      sub: lang === 'zh' ? '通过全部适用检验' : 'Passed all applicable tests',
      accent: 'text-emerald-600 dark:text-emerald-400',
      filter: 'NORMAL',
    },
  ];

  return (
    <div className="flex-1 flex min-h-0 overflow-hidden">
      {/* Main Fluid Workspace */}
      <div className="flex-1 flex flex-col min-w-0 p-3.5 gap-3 overflow-hidden">
        {/* Dropzone & Action Bar */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          className={`rounded-lg border p-3 bg-white dark:bg-slate-900 transition-all shrink-0 ${
            dragOver
              ? 'border-[#0F2942] dark:border-sky-400 bg-sky-50/70 dark:bg-sky-950/40 ring-2 ring-sky-200 dark:ring-sky-900'
              : 'border-slate-200/80 dark:border-slate-800 shadow-sm'
          }`}
        >
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex-1 min-w-[260px] flex items-center gap-2 px-2.5 h-9 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/60">
              <Upload className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                value={inputPath}
                onChange={(e) => onChangeInputPath(e.target.value)}
                placeholder={
                  lang === 'zh'
                    ? '拖拽或选择 PDF / DOCX / XLSX / CSV / TXT 论文或文件夹…'
                    : 'Drop or choose PDF / DOCX / XLSX / CSV / TXT manuscript or folder...'
                }
                className="w-full bg-transparent text-xs text-slate-800 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none font-mono-code"
              />
            </div>

            <button
              onClick={onPickFile}
              className="h-9 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-[#E5EEFF]/70 dark:bg-slate-800 hover:bg-[#D1E4FF] dark:hover:bg-slate-700 text-[#0F2942] dark:text-slate-100 text-xs font-semibold transition-colors"
            >
              {lang === 'zh' ? '选文件' : 'File'}
            </button>
            <button
              onClick={onPickFolder}
              className="h-9 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-[#E5EEFF]/70 dark:bg-slate-800 hover:bg-[#D1E4FF] dark:hover:bg-slate-700 text-[#0F2942] dark:text-slate-100 text-xs font-semibold transition-colors"
            >
              {lang === 'zh' ? '选目录' : 'Folder'}
            </button>

            <input
              value={nHintInput}
              onChange={(e) => setNHintInput(e.target.value.replace(/[^\d]/g, ''))}
              placeholder="n=?"
              title={lang === 'zh' ? '可选：每组样本量 N（用于 Carlisle/GRIM）' : 'Optional group sample size N'}
              className="w-16 h-9 px-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-xs font-mono-code text-center focus:outline-none focus:border-[#0F2942]"
            />

            <button
              disabled={isRunning || !inputPath.trim()}
              onClick={() => onRunAudit(nHintInput ? Number(nHintInput) : null)}
              className="h-9 px-4 rounded-lg bg-[#0F2942] hover:bg-[#001428] disabled:opacity-45 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm active:scale-[0.98] transition-all"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              {isRunning
                ? lang === 'zh'
                  ? '检测中…'
                  : 'Running...'
                : lang === 'zh'
                  ? '运行六引擎检测'
                  : 'Run 6-Engine Audit'}
            </button>
          </div>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  ['strict_filter', lang === 'zh' ? '严格科研去噪' : 'Strict Noise Filter'],
                  ['recursive', lang === 'zh' ? '递归子目录' : 'Recursive'],
                  ['export_charts', lang === 'zh' ? '另存高清PNG图' : 'Export PNG Charts'],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => onToggleSetting(key)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                    settings[key]
                      ? 'bg-[#E5EEFF] dark:bg-sky-950/60 border-[#0F2942]/25 dark:border-sky-700 text-[#0F2942] dark:text-sky-200'
                      : 'bg-slate-50 dark:bg-slate-800/60 border-slate-200 dark:border-slate-700 text-slate-500'
                  }`}
                >
                  {settings[key] ? '✓ ' : ''}
                  {label}
                </button>
              ))}
              {isDemoData && (
                <span className="ml-1 text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900 px-2 py-0.5 rounded-full">
                  {lang === 'zh' ? '当前为内置演示样例 · 拖入文件即可实测' : 'Interactive Demo Data · Drop a file to audit'}
                </span>
              )}
            </div>

            {outputs?.output_dir && (
              <div className="flex items-center gap-1.5">
                {outputs.excel_path && (
                  <button
                    onClick={() => onOpenPath(outputs.excel_path!)}
                    className="px-2.5 py-1 rounded-md border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-800 dark:text-emerald-300 text-[11px] font-semibold flex items-center gap-1 hover:opacity-90"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5" />
                    Excel
                  </button>
                )}
                {outputs.word_path && (
                  <button
                    onClick={() => onOpenPath(outputs.word_path!)}
                    className="px-2.5 py-1 rounded-md border border-sky-200 dark:border-sky-900 bg-sky-50 dark:bg-sky-950/50 text-sky-800 dark:text-sky-300 text-[11px] font-semibold flex items-center gap-1 hover:opacity-90"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    Word
                  </button>
                )}
                <button
                  onClick={() => onOpenPath(outputs.output_dir!)}
                  className="px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 text-[11px] font-semibold flex items-center gap-1 hover:bg-slate-50"
                >
                  <FolderOpen className="w-3.5 h-3.5" />
                  {lang === 'zh' ? '报告目录' : 'Folder'}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* 4 Semantic KPI Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 shrink-0">
          {kpis.map((k) => (
            <button
              key={k.label}
              onClick={() => setFilterVerdict(filterVerdict === k.filter ? 'ALL' : k.filter)}
              className={`text-left rounded-lg border p-3 bg-white dark:bg-slate-900 transition-all hover:shadow-sm ${
                filterVerdict === k.filter && k.filter !== 'ALL'
                  ? 'border-[#0F2942] dark:border-sky-400 ring-1 ring-[#0F2942]/20'
                  : 'border-slate-200/80 dark:border-slate-800'
              }`}
            >
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{k.label}</div>
              <div className={`mt-1 text-2xl font-bold font-mono-code ${k.accent}`}>{k.value}</div>
              <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400 truncate">{k.sub}</div>
            </button>
          ))}
        </div>

        {/* Filter Bar + Dense Analysis Units Table */}
        <div className="flex-1 min-h-0 rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 flex flex-col overflow-hidden shadow-sm">
          <div className="px-3 py-2 border-b border-slate-200/80 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              {(
                [
                  ['ALL', lang === 'zh' ? '全部' : 'All'],
                  ['HIGH_ANOMALY', lang === 'zh' ? '高危' : 'High'],
                  ['SUSPICIOUS', lang === 'zh' ? '疑似' : 'Suspicious'],
                  ['ROUNDING_BIAS', lang === 'zh' ? '修约' : 'Rounding'],
                  ['NORMAL', lang === 'zh' ? '正常' : 'Normal'],
                ] as const
              ).map(([code, lbl]) => (
                <button
                  key={code}
                  onClick={() => setFilterVerdict(code)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors ${
                    filterVerdict === code
                      ? 'bg-[#0F2942] dark:bg-sky-600 text-white'
                      : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1.5 px-2.5 h-7 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950">
              <Search className="w-3.5 h-3.5 text-slate-400" />
              <input
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder={lang === 'zh' ? '筛选文档 / 表名 / 结论…' : 'Filter table or finding...'}
                className="bg-transparent text-xs w-40 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex-1 overflow-auto">
            <table className="w-full text-left border-collapse">
              <thead className="sticky top-0 z-10 bg-slate-50/95 dark:bg-slate-800/95 backdrop-blur border-b border-slate-200 dark:border-slate-700 text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="py-2 px-3">{lang === 'zh' ? '文档 / 分析单元' : 'Document / Unit'}</th>
                  <th className="py-2 px-2 text-right">{lang === 'zh' ? '数值' : 'N'}</th>
                  <th className="py-2 px-2 text-right">{lang === 'zh' ? '末位 p' : 'TD p'}</th>
                  <th className="py-2 px-2 text-right">{lang === 'zh' ? '本福特 MAD' : 'Benford'}</th>
                  <th className="py-2 px-2 text-right">{lang === 'zh' ? '风险分' : 'Risk'}</th>
                  <th className="py-2 px-3">{lang === 'zh' ? '综合结论' : 'Verdict'}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80 text-xs">
                {filteredUnits.map((u) => {
                  const active = selectedUnit?.row_id === u.row_id;
                  const td = u.engines.terminal_digit;
                  const bf = u.engines.benford;
                  return (
                    <tr
                      key={u.row_id}
                      onClick={() => onSelectRow(u.row_id)}
                      className={`cursor-pointer transition-colors ${
                        active
                          ? 'bg-[#D1E4FF]/45 dark:bg-sky-950/50 border-l-2 border-l-[#0F2942] dark:border-l-sky-400'
                          : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                      }`}
                    >
                      <td className="py-2.5 px-3 max-w-[260px]">
                        <div className="font-semibold text-slate-900 dark:text-slate-100 truncate">{u.unit_id}</div>
                        <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                          {u.doc_id} · {lang === 'zh' ? u.summary_zh : u.summary_en}
                        </div>
                      </td>
                      <td className="py-2.5 px-2 text-right font-mono-code text-slate-700 dark:text-slate-300">
                        {u.n_numbers}
                      </td>
                      <td className="py-2.5 px-2 text-right font-mono-code text-slate-700 dark:text-slate-300">
                        {td.applicable ? td.mc_p?.toFixed(4) : '—'}
                      </td>
                      <td className="py-2.5 px-2 text-right font-mono-code text-slate-700 dark:text-slate-300">
                        {bf.applicable_first ? bf.first.mad?.toFixed(4) : <span className="text-slate-400">skip</span>}
                      </td>
                      <td className="py-2.5 px-2 text-right font-mono-code font-bold text-slate-800 dark:text-slate-200">
                        {u.risk_score}
                      </td>
                      <td className="py-2.5 px-3">
                        <VerdictBadge verdict={u.verdict} lang={lang} compact />
                      </td>
                    </tr>
                  );
                })}
                {filteredUnits.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-10 text-center text-xs text-slate-400">
                      {lang === 'zh' ? '当前筛选条件下无匹配单元。' : 'No matching units for current filter.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Docked Forensic Inspector */}
      <ForensicInspector unit={selectedUnit} lang={lang} />
    </div>
  );
};
