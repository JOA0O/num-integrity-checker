import React from 'react';
import { Clock, FolderOpen, RotateCcw } from 'lucide-react';
import type { HistoryItem, Lang } from '../types/audit';

interface HistoryPageProps {
  history: HistoryItem[];
  lang: Lang;
  onLoadItem: (item: HistoryItem) => void;
  onOpenPath: (path: string) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ history, lang, onLoadItem, onOpenPath }) => {
  return (
    <div className="flex-1 overflow-y-auto p-5">
      <div className="max-w-5xl mx-auto space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Clock className="w-4 h-4 text-[#0F2942] dark:text-sky-400" />
            {lang === 'zh' ? '本地历史检测记录' : 'Local Audit History'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {lang === 'zh'
              ? '记录自动持久化保存在本地应用目录，支持一键重新加载图表或打开 Excel/Word 报告。'
              : 'Persisted locally on disk. Reload any past audit into the inspector or open generated Excel/Word reports.'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-700 text-[10px] uppercase tracking-wider text-slate-500">
              <tr>
                <th className="py-2.5 px-3">{lang === 'zh' ? '时间' : 'Timestamp'}</th>
                <th className="py-2.5 px-3">{lang === 'zh' ? '输入文件/目录' : 'Input'}</th>
                <th className="py-2.5 px-2 text-right">{lang === 'zh' ? '单元/数值' : 'Units/N'}</th>
                <th className="py-2.5 px-2 text-right text-red-600">{lang === 'zh' ? '高危' : 'High'}</th>
                <th className="py-2.5 px-2 text-right text-amber-600">{lang === 'zh' ? '疑似' : 'Susp'}</th>
                <th className="py-2.5 px-2 text-right text-emerald-600">{lang === 'zh' ? '正常' : 'Norm'}</th>
                <th className="py-2.5 px-3 text-right">{lang === 'zh' ? '操作' : 'Actions'}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {history.map((h) => (
                <tr key={h.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="py-2.5 px-3 font-mono-code text-slate-500 whitespace-nowrap">{h.timestamp}</td>
                  <td className="py-2.5 px-3">
                    <div className="font-semibold text-slate-800 dark:text-slate-100">{h.input_name}</div>
                    <div className="text-[10px] font-mono-code text-slate-400 truncate max-w-xs">{h.input_path}</div>
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-code">
                    {h.total_units} / {h.total_numbers}
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-code font-bold text-red-600">{h.HIGH_ANOMALY}</td>
                  <td className="py-2.5 px-2 text-right font-mono-code font-bold text-amber-600">{h.SUSPICIOUS}</td>
                  <td className="py-2.5 px-2 text-right font-mono-code font-bold text-emerald-600">{h.NORMAL}</td>
                  <td className="py-2.5 px-3 text-right whitespace-nowrap space-x-1.5">
                    {h.outputs?.json_path && (
                      <button
                        onClick={() => onLoadItem(h)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#E5EEFF] dark:bg-sky-950/60 text-[#0F2942] dark:text-sky-300 font-semibold hover:opacity-90"
                      >
                        <RotateCcw className="w-3 h-3" />
                        {lang === 'zh' ? '载入' : 'Load'}
                      </button>
                    )}
                    {h.outputs?.output_dir && (
                      <button
                        onClick={() => onOpenPath(h.outputs!.output_dir!)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <FolderOpen className="w-3 h-3" />
                        {lang === 'zh' ? '目录' : 'Open'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {history.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-400">
                    {lang === 'zh' ? '暂无本地批量核查记录。运行一次文件或目录批检后将自动归档在此。' : 'No batch audit history yet.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
