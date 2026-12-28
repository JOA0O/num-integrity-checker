import React, { useState } from 'react';
import { Download, Play, Sparkles, Trash2 } from 'lucide-react';
import { ForensicInspector } from '../components/ForensicInspector';
import type { AuditResult, Lang, PresetItem } from '../types/audit';

interface QuickSelfTestPageProps {
  presets: PresetItem[];
  lang: Lang;
  isRunning: boolean;
  quickResult: AuditResult | null;
  onRunPaste: (payload: {
    text: string;
    label: string;
    n_hint: number | null;
    force_grim_n: number | null;
    export_report: boolean;
  }) => void;
  onOpenPath: (path: string) => void;
}

export const QuickSelfTestPage: React.FC<QuickSelfTestPageProps> = ({
  presets,
  lang,
  isRunning,
  quickResult,
  onRunPaste,
  onOpenPath,
}) => {
  const [text, setText] = useState(presets[0]?.text || '');
  const [label, setLabel] = useState(presets[0]?.label_zh || 'Quick_Self_Test');
  const [nHint, setNHint] = useState('');
  const [forceGrim, setForceGrim] = useState('');

  const unit = quickResult?.units?.[0] || null;
  const outputs = quickResult?.outputs;

  const applyPreset = (p: PresetItem) => {
    setText(p.text);
    setLabel(lang === 'zh' ? p.label_zh : p.label_en);
    setNHint(p.n_hint ? String(p.n_hint) : '');
    setForceGrim('');
    onRunPaste({
      text: p.text,
      label: p.id,
      n_hint: p.n_hint,
      force_grim_n: null,
      export_report: false,
    });
  };

  return (
    <div className="flex-1 flex min-h-0 overflow-hidden">
      <div className="flex-1 flex flex-col min-w-0 p-4 gap-3 overflow-y-auto">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#0F2942] dark:text-sky-400" />
            {lang === 'zh' ? '快速粘贴自测沙盒（毫秒级反馈）' : 'Quick Self-Test Sandbox (<100ms)'}
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            {lang === 'zh'
              ? '直接从 Excel / Word / PDF 复制一列实验数字、CSV/Markdown 表格、Mean ± SD 或正文结果段落，即时检测数字分布与统计自洽性。'
              : 'Paste a column of measurements, CSV/TSV/Markdown table, Mean ± SD pairs, or Results prose for instant forensic self-checking.'}
          </p>
        </div>

        {/* Built-in Presets */}
        <div className="flex flex-wrap gap-1.5">
          {presets.map((p) => (
            <button
              key={p.id}
              onClick={() => applyPreset(p)}
              title={lang === 'zh' ? p.desc_zh : p.desc_en}
              className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-[#E5EEFF] dark:hover:bg-sky-950/60 text-xs font-medium text-slate-700 dark:text-slate-200 transition-colors shadow-sm"
            >
              {lang === 'zh' ? p.label_zh : p.label_en}
            </button>
          ))}
        </div>

        {/* Input Editor */}
        <div className="flex-1 min-h-[260px] flex flex-col rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
          <div className="px-3 py-2 border-b border-slate-200/80 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 bg-slate-50/70 dark:bg-slate-800/40">
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              className="text-xs font-semibold bg-transparent text-slate-800 dark:text-slate-100 focus:outline-none w-52"
              placeholder="Dataset label"
            />
            <div className="flex items-center gap-2">
              <label className="text-[11px] text-slate-500 flex items-center gap-1">
                <span>n=</span>
                <input
                  value={nHint}
                  onChange={(e) => setNHint(e.target.value.replace(/[^\d]/g, ''))}
                  placeholder="auto"
                  className="w-12 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 font-mono-code text-[11px] text-center"
                />
              </label>
              <label className="text-[11px] text-slate-500 flex items-center gap-1" title="Force GRIM/GRIMMER at integer sample size N">
                <span>GRIM N=</span>
                <input
                  value={forceGrim}
                  onChange={(e) => setForceGrim(e.target.value.replace(/[^\d]/g, ''))}
                  placeholder="off"
                  className="w-12 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 font-mono-code text-[11px] text-center"
                />
              </label>
              <button
                onClick={() => setText('')}
                className="p-1.5 rounded text-slate-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-950/40"
                title={lang === 'zh' ? '清空' : 'Clear'}
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            spellCheck={false}
            placeholder={
              lang === 'zh'
                ? '在此粘贴数字列、CSV/TSV 表格、Mean ± SD（如 12.45 ± 1.23）或统计表达（如 t(28)=2.45, p=0.021）…'
                : 'Paste numbers, CSV/TSV/Markdown table, Mean ± SD pairs, or NHST text...'
            }
            className="flex-1 w-full p-3 bg-transparent text-xs font-mono-code text-slate-800 dark:text-slate-200 focus:outline-none resize-none leading-relaxed"
          />

          <div className="px-3 py-2.5 border-t border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-2 bg-slate-50/70 dark:bg-slate-800/40">
            <div className="text-[11px] text-slate-500">
              {outputs?.output_dir ? (
                <button
                  onClick={() => onOpenPath(outputs.output_dir!)}
                  className="text-[#0F2942] dark:text-sky-400 underline font-medium"
                >
                  {lang === 'zh' ? '已导出 Excel + Word 报告（点击打开目录）' : 'Exported Excel & Word (Open Folder)'}
                </button>
              ) : (
                <span>{lang === 'zh' ? '提示：点击上方预设样例可快速对比正常与异常分布图形' : 'Tip: Click presets above to compare authentic vs anomalous patterns'}</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                disabled={isRunning || !text.trim()}
                onClick={() =>
                  onRunPaste({
                    text,
                    label: label || 'Quick_Self_Test',
                    n_hint: nHint ? Number(nHint) : null,
                    force_grim_n: forceGrim ? Number(forceGrim) : null,
                    export_report: true,
                  })
                }
                className="h-8 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 text-xs font-semibold text-slate-700 dark:text-slate-200 flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                {lang === 'zh' ? '检测并导出报告' : 'Run & Export'}
              </button>
              <button
                disabled={isRunning || !text.trim()}
                onClick={() =>
                  onRunPaste({
                    text,
                    label: label || 'Quick_Self_Test',
                    n_hint: nHint ? Number(nHint) : null,
                    force_grim_n: forceGrim ? Number(forceGrim) : null,
                    export_report: false,
                  })
                }
                className="h-8 px-4 rounded-lg bg-[#0F2942] hover:bg-[#001428] disabled:opacity-45 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                {lang === 'zh' ? '立即自测' : 'Analyze Now'}
              </button>
            </div>
          </div>
        </div>
      </div>

      <ForensicInspector unit={unit} lang={lang} />
    </div>
  );
};
