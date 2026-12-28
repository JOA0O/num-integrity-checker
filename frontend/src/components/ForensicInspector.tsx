import React from 'react';
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from 'lucide-react';
import type { Lang, UnitAuditRow } from '../types/audit';
import { BenfordChart, TerminalDigitChart } from './DigitCharts';
import { VerdictBadge } from './VerdictBadge';

interface ForensicInspectorProps {
  unit: UnitAuditRow | null;
  lang: Lang;
}

export const ForensicInspector: React.FC<ForensicInspectorProps> = ({ unit, lang }) => {
  if (!unit) {
    return (
      <aside className="w-[390px] shrink-0 border-l border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 flex items-center justify-center p-6 text-center text-xs text-slate-400">
        {lang === 'zh' ? '点击左侧任意表格或分析单元查看详细分布图表与统计取证证据。' : 'Select any unit from the table to inspect distribution charts and statistical evidence.'}
      </aside>
    );
  }

  const { terminal_digit: td, benford: bf, sequence: seq, duplicates: dup, mean_sd: msd, carlisle_pvalues: cpv } = unit.engines;
  const findings = lang === 'zh' ? unit.findings_zh : unit.findings_en;
  const advice = lang === 'zh' ? unit.benign_guidance_zh : unit.benign_guidance_en;

  const engineCards = [
    {
      name: lang === 'zh' ? '1. 末位数字均匀性' : '1. Terminal Digit',
      status: td.status,
      detail: td.applicable
        ? `MC p=${td.mc_p?.toFixed(4)} · 0/5=${((td.ratio_05 ?? 0) * 100).toFixed(1)}% · H=${td.entropy_norm?.toFixed(3)}`
        : lang === 'zh' ? `样本量不足 (n=${td.n})` : `Insufficient (n=${td.n})`,
    },
    {
      name: lang === 'zh' ? '2. 本福特 + 尾数弧' : '2. Benford + Mantissa Arc',
      status: bf.status,
      detail: bf.applicable_first
        ? `1st MAD=${bf.first.mad?.toFixed(4)} · Arc p=${bf.mantissa_arc?.p_value.toFixed(4)}`
        : lang === 'zh' ? bf.gate_reason_zh : bf.gate_reason_en,
    },
    {
      name: lang === 'zh' ? '3. 序列随机性 (游程/扑克/间隔)' : '3. Sequence (Runs/Poker/Gap)',
      status: seq.status,
      detail: seq.applicable
        ? `Runs Z=${seq.runs_z?.toFixed(2)} · Rep=${((seq.adj_repeat_rate ?? 0) * 100).toFixed(1)}% · Poker p=${seq.poker_p?.toFixed(3)}`
        : lang === 'zh' ? `有序数值不足 (n=${seq.n})` : `Insufficient (n=${seq.n})`,
    },
    {
      name: lang === 'zh' ? '4. 多位重复与列克隆' : '4. Duplicates & Column Clones',
      status: dup.status,
      detail:
        dup.clone_alerts.length > 0
          ? lang === 'zh' ? `检出 ${dup.clone_alerts.length} 组列复制/平移/缩放` : `${dup.clone_alerts.length} clone/shift alert(s)`
          : `Dup rate=${(dup.duplicate_rate * 100).toFixed(1)}% (n=${dup.n_precise})`,
    },
    {
      name: lang === 'zh' ? '5. Mean±SD / CV / GRIM(MER)' : '5. Mean±SD / CV / GRIM(MER)',
      status: msd.status,
      detail: msd.applicable
        ? `Pairs=${msd.n_pairs} · GRIM fail=${msd.grim_failed.length}/${msd.grim_checked} · GRIMMER fail=${msd.grimmer_failed?.length ?? 0}/${msd.grimmer_checked ?? 0}`
        : lang === 'zh' ? '未检出 Mean±SD 对' : 'No Mean±SD pairs',
    },
    {
      name: lang === 'zh' ? '6. Carlisle 基线 + statcheck' : '6. Carlisle + statcheck NHST',
      status: cpv.status,
      detail: cpv.carlisle.applicable
        ? `Carlisle Z=${cpv.carlisle.stouffer_z} (p_sim=${cpv.carlisle.p_similar?.toFixed(4)}) · NHST err=${cpv.nhst_statcheck?.inconsistent_count ?? 0}`
        : cpv.nhst_statcheck && cpv.nhst_statcheck.total > 0
          ? `statcheck: ${cpv.nhst_statcheck.inconsistent_count}/${cpv.nhst_statcheck.total} mismatch (${cpv.nhst_statcheck.decision_error_count} decision err)`
          : `P-values=${cpv.p_values.total} (caliper p=${cpv.p_values.caliper_p.toFixed(3)})`,
    },
  ];

  return (
    <aside className="w-[395px] shrink-0 border-l border-slate-200/80 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-900/95 flex flex-col min-h-0">
      {/* Sticky Verdict Header */}
      <div className="p-3.5 border-b border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 shrink-0">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 truncate">
              {unit.doc_id} · {unit.unit_kind}
            </div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 truncate mt-0.5" title={unit.unit_title}>
              {unit.unit_id}
            </h3>
          </div>
          <VerdictBadge verdict={unit.verdict} lang={lang} />
        </div>

        <div className="mt-2.5 flex items-center gap-3 text-[11px] font-mono-code text-slate-600 dark:text-slate-300">
          <span>
            {lang === 'zh' ? '风险分' : 'Risk'}: <strong className="text-slate-900 dark:text-white">{unit.risk_score}/100</strong>
          </span>
          <span>n={unit.n_numbers}</span>
          <span>{lang === 'zh' ? '小数' : 'Dec'}={unit.n_decimals}</span>
          {unit.page && <span>P{unit.page}</span>}
        </div>
      </div>

      {/* Scrollable Evidence Body */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {/* Interactive Charts */}
        <TerminalDigitChart td={td} lang={lang} />
        <BenfordChart bf={bf} lang={lang} />

        {/* Key Findings / Alert Callout */}
        {findings.length > 0 ? (
          <div
            className={`rounded-lg border p-3 text-xs space-y-1.5 ${
              unit.verdict === 'HIGH_ANOMALY'
                ? 'bg-red-50/80 dark:bg-red-950/35 border-red-200 dark:border-red-900 text-red-900 dark:text-red-200'
                : unit.verdict === 'ROUNDING_BIAS'
                  ? 'bg-blue-50/80 dark:bg-blue-950/35 border-blue-200 dark:border-blue-900 text-blue-900 dark:text-blue-200'
                  : 'bg-amber-50/80 dark:bg-amber-950/35 border-amber-200 dark:border-amber-900 text-amber-900 dark:text-amber-200'
            }`}
          >
            <div className="flex items-center gap-1.5 font-bold">
              {unit.verdict === 'HIGH_ANOMALY' ? (
                <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
              ) : (
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              )}
              {lang === 'zh' ? '统计异常信号摘要' : 'Statistical Findings'}
            </div>
            <ul className="space-y-1 text-[11px] leading-relaxed list-disc pl-4">
              {findings.map((f, idx) => (
                <li key={idx}>{f}</li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50/70 dark:bg-emerald-950/30 p-3 text-xs text-emerald-900 dark:text-emerald-200 flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
            <span>{lang === 'zh' ? unit.summary_zh : unit.summary_en}</span>
          </div>
        )}

        {/* Specific Structural Evidence (Clones / GRIM / statcheck) */}
        {(dup.clone_alerts.length > 0 || msd.grim_failed.length > 0 || (msd.grimmer_failed?.length ?? 0) > 0 || (cpv.nhst_statcheck?.inconsistent.length ?? 0) > 0) && (
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2">
            <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100">
              {lang === 'zh' ? '关键定位证据' : 'Pinpointed Structural Evidence'}
            </div>
            {dup.clone_alerts.map((ca, i) => (
              <div key={`ca-${i}`} className="text-[11px] p-2 rounded bg-red-50/70 dark:bg-red-950/30 text-red-800 dark:text-red-200">
                <span className="font-mono-code font-bold mr-1">[{ca.kind}]</span>
                {lang === 'zh' ? ca.detail_zh : ca.detail_en}
              </div>
            ))}
            {msd.grim_failed.slice(0, 4).map((gf, i) => (
              <div key={`g-${i}`} className="text-[11px] p-2 rounded bg-amber-50/70 dark:bg-amber-950/30 text-amber-900 dark:text-amber-200 font-mono-code">
                [GRIM] {gf.row_label} ({gf.col_name}): Mean={gf.mean_raw} impossible at n={gf.n}
              </div>
            ))}
            {(msd.grimmer_failed || []).slice(0, 4).map((gm, i) => (
              <div key={`gm-${i}`} className="text-[11px] p-2 rounded bg-amber-50/70 dark:bg-amber-950/30 text-amber-900 dark:text-amber-200 font-mono-code">
                [GRIMMER] {gm.row_label}: Mean={gm.mean_raw} ± SD={gm.sd_raw} invalid parity at n={gm.n}
              </div>
            ))}
            {(cpv.nhst_statcheck?.inconsistent || []).slice(0, 4).map((ni, i) => (
              <div key={`nh-${i}`} className="text-[11px] p-2 rounded bg-red-50/70 dark:bg-red-950/30 text-red-800 dark:text-red-200 font-mono-code">
                [statcheck] {ni.raw} → recomputed p={ni.recomputed_p} {ni.decision_error ? '(CROSSES 0.05)' : ''}
              </div>
            ))}
          </div>
        )}

        {/* 6-Engine Status Matrix */}
        <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
          <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100 mb-2">
            {lang === 'zh' ? '六引擎逐项体检明细' : '6-Engine Diagnostic Matrix'}
          </div>
          <div className="space-y-2">
            {engineCards.map((c) => (
              <div key={c.name} className="pb-2 last:pb-0 border-b last:border-0 border-slate-100 dark:border-slate-800">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold text-slate-700 dark:text-slate-200">{c.name}</span>
                  <VerdictBadge verdict={c.status} lang={lang} compact />
                </div>
                <div className="text-[10px] font-mono-code text-slate-500 dark:text-slate-400 mt-0.5 leading-snug">
                  {c.detail}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Benign-Cause Guidance */}
        {advice.length > 0 && (
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-slate-800/60 p-3 text-[11px] text-slate-600 dark:text-slate-300 space-y-1">
            <div className="flex items-center gap-1.5 font-bold text-slate-700 dark:text-slate-200">
              <Info className="w-3.5 h-3.5 text-[#0F2942] dark:text-sky-400 shrink-0" />
              {lang === 'zh' ? '作者自检与良性成因排查建议' : 'Self-Check & Benign-Cause Guidance'}
            </div>
            {advice.map((a, i) => (
              <p key={i} className="leading-relaxed">
                • {a}
              </p>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
};
