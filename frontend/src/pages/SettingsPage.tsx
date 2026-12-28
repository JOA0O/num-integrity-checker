import React, { useState } from 'react';
import { FolderOpen, Save, Settings as SettingsIcon } from 'lucide-react';
import type { AppSettings, Lang } from '../types/audit';

interface SettingsPageProps {
  settings: AppSettings;
  lang: Lang;
  onSave: (next: AppSettings) => void;
  onPickOutputDir: () => Promise<string>;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({ settings, lang, onSave, onPickOutputDir }) => {
  const [draft, setDraft] = useState<AppSettings>(settings);
  const [savedToast, setSavedToast] = useState(false);

  const handleSave = () => {
    onSave(draft);
    setSavedToast(true);
    setTimeout(() => setSavedToast(false), 1800);
  };

  return (
    <div className="flex-1 overflow-y-auto p-5">
      <div className="max-w-2xl mx-auto space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <SettingsIcon className="w-4 h-4 text-[#0F2942] dark:text-sky-400" />
            {lang === 'zh' ? '检测引擎与导出设置' : 'Engine & Deliverable Settings'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {lang === 'zh' ? '设置将保存在本地用户配置目录，下次打开自动生效。' : 'Settings persist locally in your AppData folder.'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-4 shadow-sm text-xs">
          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-200 mb-1.5">
              {lang === 'zh' ? '异常灵敏度 (Sensitivity)' : 'Detection Sensitivity'}
            </label>
            <div className="grid grid-cols-3 gap-2">
              {(['relaxed', 'standard', 'strict'] as const).map((lvl) => (
                <button
                  key={lvl}
                  onClick={() => setDraft({ ...draft, sensitivity: lvl })}
                  className={`py-2 px-3 rounded-lg border font-semibold capitalize transition-colors ${
                    draft.sensitivity === lvl
                      ? 'bg-[#0F2942] text-white border-[#0F2942]'
                      : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800'
                  }`}
                >
                  {lvl === 'relaxed'
                    ? lang === 'zh' ? '宽松 (低误报)' : 'Relaxed'
                    : lvl === 'standard'
                      ? lang === 'zh' ? '标准 (推荐)' : 'Standard'
                      : lang === 'zh' ? '严格 (初筛)' : 'Strict'}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-200 mb-1">
              {lang === 'zh' ? '蒙特卡洛精确 p 值模拟次数' : 'Monte Carlo Simulation Draws'}
            </label>
            <input
              type="number"
              min={500}
              max={20000}
              step={500}
              value={draft.n_sim}
              onChange={(e) => setDraft({ ...draft, n_sim: Number(e.target.value) || 4000 })}
              className="w-40 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono-code"
            />
          </div>

          <div className="space-y-2">
            {(
              [
                ['strict_filter', lang === 'zh' ? '严格科研正文去噪（剔除年份、引文、化学式、37°C/24h 等实验常规条件）' : 'Strict scientific prose noise filter (years, citations, chemical formulas, protocol constants)'],
                ['recursive', lang === 'zh' ? '批检文件夹时递归扫描子目录' : 'Recursively scan subfolders during batch audit'],
                ['export_charts', lang === 'zh' ? '除 Word 内嵌图外，额外在 charts/ 目录保存独立高清 PNG 分布图' : 'Also save standalone high-DPI PNG charts alongside Excel & Word reports'],
              ] as const
            ).map(([k, lbl]) => (
              <label key={k} className="flex items-center gap-2 cursor-pointer text-slate-700 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={draft[k]}
                  onChange={(e) => setDraft({ ...draft, [k]: e.target.checked })}
                  className="rounded accent-[#0F2942]"
                />
                <span>{lbl}</span>
              </label>
            ))}
          </div>

          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-200 mb-1">
              {lang === 'zh' ? '默认报告输出目录（留空则自动输出在输入文件旁）' : 'Default Report Output Directory (leave blank to save beside input)'}
            </label>
            <div className="flex gap-2">
              <input
                value={draft.default_output_dir}
                onChange={(e) => setDraft({ ...draft, default_output_dir: e.target.value })}
                placeholder={lang === 'zh' ? '自动在输入目录旁创建 num_audit_YYYYMMDD_HHMMSS' : 'Auto-create beside input file'}
                className="flex-1 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono-code"
              />
              <button
                onClick={async () => {
                  const p = await onPickOutputDir();
                  if (p) setDraft({ ...draft, default_output_dir: p });
                }}
                className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 flex items-center gap-1 font-semibold"
              >
                <FolderOpen className="w-3.5 h-3.5" />
                {lang === 'zh' ? '浏览' : 'Browse'}
              </button>
            </div>
          </div>

          <div className="pt-2 flex items-center justify-between">
            <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
              {savedToast ? (lang === 'zh' ? '✓ 设置已保存' : '✓ Settings saved') : ''}
            </span>
            <button
              onClick={handleSave}
              className="px-4 py-2 rounded-lg bg-[#0F2942] hover:bg-[#001428] text-white font-semibold flex items-center gap-1.5 shadow-sm"
            >
              <Save className="w-3.5 h-3.5" />
              {lang === 'zh' ? '保存设置' : 'Save Settings'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
