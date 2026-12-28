import React from 'react';
import { BookOpen, Clock, FileSpreadsheet, Settings, Sparkles } from 'lucide-react';
import type { Lang, NavTab } from '../types/audit';

interface MicaSidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  lang: Lang;
  historyCount: number;
}

const ENGINES_LIST = [
  { key: 'td', en: 'Terminal Digit (0–9)', zh: '末位数字均匀性' },
  { key: 'bf', en: "Benford + Mantissa Arc", zh: '本福特 + 尾数弧' },
  { key: 'seq', en: 'Runs / Poker / Gap', zh: '游程 / 扑克 / 间隔' },
  { key: 'dup', en: 'Clone & Shift Scan', zh: '列克隆与平移检测' },
  { key: 'grim', en: 'CV / GRIM / GRIMMER', zh: 'CV / GRIM / GRIMMER' },
  { key: 'car', en: 'Carlisle + statcheck', zh: 'Carlisle + statcheck' },
];

export const MicaSidebar: React.FC<MicaSidebarProps> = ({
  activeTab,
  onSelectTab,
  lang,
  historyCount,
}) => {
  const navItems: Array<{ id: NavTab; icon: React.ReactNode; labelZh: string; labelEn: string; badge?: number }> = [
    { id: 'batch', icon: <FileSpreadsheet className="w-4 h-4" />, labelZh: '论文与表格批检', labelEn: 'Manuscript Audit' },
    { id: 'quick', icon: <Sparkles className="w-4 h-4" />, labelZh: '快速粘贴自测', labelEn: 'Quick Self-Test' },
    { id: 'history', icon: <Clock className="w-4 h-4" />, labelZh: '历史检测记录', labelEn: 'Audit History', badge: historyCount || undefined },
    { id: 'methods', icon: <BookOpen className="w-4 h-4" />, labelZh: '方法与开源参考', labelEn: 'Methods & Refs' },
    { id: 'settings', icon: <Settings className="w-4 h-4" />, labelZh: '检测参数设置', labelEn: 'Settings' },
  ];

  return (
    <aside className="w-[224px] shrink-0 mica-sidebar border-r border-slate-200/80 dark:border-slate-800 flex flex-col justify-between p-2.5 select-none">
      <div>
        <div className="px-2.5 pt-1 pb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
          {lang === 'zh' ? '取证工作区' : 'Forensic Workspace'}
        </div>
        <nav className="space-y-1">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onSelectTab(item.id)}
                className={`relative w-full flex items-center justify-between px-3 py-2 rounded-lg text-[13px] font-medium transition-all ${
                  active
                    ? 'bg-[#E5EEFF] dark:bg-sky-950/60 text-[#0F2942] dark:text-sky-200 font-semibold shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:bg-white/60 dark:hover:bg-slate-800/60'
                }`}
              >
                {active && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-[#0F2942] dark:bg-sky-400" />
                )}
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  <span>{lang === 'zh' ? item.labelZh : item.labelEn}</span>
                </span>
                {item.badge !== undefined && (
                  <span className="font-mono-code text-[10px] px-1.5 py-0.5 rounded-full bg-white/80 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="rounded-lg bg-white/80 dark:bg-slate-900/75 border border-slate-200/80 dark:border-slate-800 p-2.5 shadow-sm">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {lang === 'zh' ? '六大本地统计引擎' : '6 Forensic Engines'}
          </span>
          <span className="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
            {lang === 'zh' ? '离线就绪' : 'Offline'}
          </span>
        </div>
        <div className="space-y-1.5">
          {ENGINES_LIST.map((e) => (
            <div key={e.key} className="flex items-center gap-2 text-[11px] text-slate-600 dark:text-slate-300">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" />
              <span className="truncate">{lang === 'zh' ? e.zh : e.en}</span>
            </div>
          ))}
        </div>
        <div className="mt-2.5 pt-2 border-t border-slate-200/70 dark:border-slate-800 text-[10px] leading-snug text-slate-400 dark:text-slate-500">
          {lang === 'zh'
            ? '纯本地计算 · 论文数据绝不上传外网'
            : '100% local execution · zero manuscript upload'}
        </div>
      </div>
    </aside>
  );
};
