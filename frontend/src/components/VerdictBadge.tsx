import React from 'react';
import type { Lang, Verdict } from '../types/audit';

const STYLES: Record<string, { bg: string; text: string; dot: string; zh: string; en: string }> = {
  HIGH_ANOMALY: {
    bg: 'bg-red-50 dark:bg-red-950/60 border-red-200 dark:border-red-900',
    text: 'text-red-800 dark:text-red-300',
    dot: 'bg-red-600',
    zh: '高危统计异常',
    en: 'High Anomaly',
  },
  SUSPICIOUS: {
    bg: 'bg-amber-50 dark:bg-amber-950/60 border-amber-200 dark:border-amber-900',
    text: 'text-amber-800 dark:text-amber-300',
    dot: 'bg-amber-500',
    zh: '疑似分布异常',
    en: 'Suspicious',
  },
  ROUNDING_BIAS: {
    bg: 'bg-blue-50 dark:bg-blue-950/60 border-blue-200 dark:border-blue-900',
    text: 'text-blue-800 dark:text-blue-300',
    dot: 'bg-blue-600',
    zh: '0/5 修约聚集',
    en: '0/5 Rounding',
  },
  NORMAL: {
    bg: 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-200 dark:border-emerald-900',
    text: 'text-emerald-800 dark:text-emerald-300',
    dot: 'bg-emerald-600',
    zh: '分布正常',
    en: 'Normal',
  },
  NOT_APPLICABLE: {
    bg: 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700',
    text: 'text-slate-600 dark:text-slate-300',
    dot: 'bg-slate-400',
    zh: '跨度不适用',
    en: 'Skipped (Gate)',
  },
  INSUFFICIENT_DATA: {
    bg: 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700',
    text: 'text-slate-600 dark:text-slate-400',
    dot: 'bg-slate-400',
    zh: '样本不足',
    en: 'Low Sample',
  },
};

export const VerdictBadge: React.FC<{ verdict: Verdict | string; lang: Lang; compact?: boolean }> = ({
  verdict,
  lang,
  compact = false,
}) => {
  const s = STYLES[verdict] || STYLES.INSUFFICIENT_DATA;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold whitespace-nowrap ${s.bg} ${s.text} ${
        compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-[11px]'
      }`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${s.dot}`} />
      {lang === 'zh' ? s.zh : s.en}
    </span>
  );
};
