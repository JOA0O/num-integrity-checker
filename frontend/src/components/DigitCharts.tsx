import React, { useState } from 'react';
import type { BenfordResult, Lang, TerminalDigitResult } from '../types/audit';

export const TerminalDigitChart: React.FC<{ td: TerminalDigitResult; lang: Lang }> = ({ td, lang }) => {
  const obs = td.observed_probs || Array(10).fill(0);
  const counts = td.counts || Array(10).fill(0);
  const zScores = td.z_scores || Array(10).fill(0);
  const ymax = Math.max(0.24, ...obs.map((p) => p * 1.18));

  const W = 340;
  const H = 156;
  const padL = 28;
  const padR = 8;
  const padT = 16;
  const padB = 22;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const slotW = plotW / 10;
  const barW = slotW * 0.62;

  const yOf = (p: number) => padT + plotH - (Math.min(ymax, Math.max(0, p)) / ymax) * plotH;
  const yExp = yOf(0.1);
  const yCiHi = yOf(td.ci95_high ?? 0.15);
  const yCiLo = yOf(td.ci95_low ?? 0.05);

  return (
    <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-3">
      <div className="flex items-center justify-between mb-1">
        <span className="text-[11px] font-bold text-slate-800 dark:text-slate-100">
          {lang === 'zh' ? '末位数字分布 (0–9)' : 'Terminal Digit Distribution (0–9)'}
        </span>
        <span className="font-mono-code text-[10px] text-slate-500 dark:text-slate-400">
          n={td.n} {td.applicable ? `· MC p=${td.mc_p?.toFixed(4)}` : ''}
        </span>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto overflow-visible">
        {/* 95% CI band */}
        {td.applicable && (
          <rect
            x={padL}
            y={yCiHi}
            width={plotW}
            height={Math.max(1, yCiLo - yCiHi)}
            className="fill-sky-100/75 dark:fill-sky-900/30"
          />
        )}

        {/* Horizontal ticks */}
        {[0, 0.1, 0.2].filter((t) => t <= ymax + 0.01).map((tick) => (
          <g key={tick}>
            <line
              x1={padL}
              y1={yOf(tick)}
              x2={W - padR}
              y2={yOf(tick)}
              className="stroke-slate-200 dark:stroke-slate-800"
              strokeWidth={1}
            />
            <text
              x={padL - 4}
              y={yOf(tick) + 3}
              textAnchor="end"
              className="fill-slate-400 text-[9px] font-mono-code"
            >
              {Math.round(tick * 100)}%
            </text>
          </g>
        ))}

        {/* Expected 10% dashed line */}
        <line
          x1={padL}
          y1={yExp}
          x2={W - padR}
          y2={yExp}
          stroke="#059669"
          strokeWidth={1.4}
          strokeDasharray="4 3"
        />

        {/* Bars */}
        {obs.map((p, d) => {
          const x = padL + d * slotW + (slotW - barW) / 2;
          const y = yOf(p);
          const bh = Math.max(0, padT + plotH - y);
          const z = zScores[d] ?? 0;
          let fill = '#1E3A5F';
          if (td.status === 'ROUNDING_BIAS' && (d === 0 || d === 5)) {
            fill = '#2563EB';
          } else if (Math.abs(z) >= 2.58) {
            fill = '#DC2626';
          } else if (Math.abs(z) >= 1.96) {
            fill = '#D97706';
          }
          return (
            <g key={d}>
              <title>{`Digit ${d}: ${counts[d]} (${(p * 100).toFixed(1)}%), Z=${z}`}</title>
              <rect x={x} y={y} width={barW} height={bh} rx={2.5} fill={fill} opacity={0.92} />
              <text
                x={x + barW / 2}
                y={H - 6}
                textAnchor="middle"
                className="fill-slate-600 dark:fill-slate-300 text-[10px] font-mono-code font-semibold"
              >
                {d}
              </text>
              {p > 0.01 && (
                <text
                  x={x + barW / 2}
                  y={Math.max(10, y - 3)}
                  textAnchor="middle"
                  className="fill-slate-500 dark:fill-slate-400 text-[8px] font-mono-code"
                >
                  {Math.round(p * 100)}
                </text>
              )}
            </g>
          );
        })}

        <line x1={padL} y1={padT + plotH} x2={W - padR} y2={padT + plotH} className="stroke-slate-400 dark:stroke-slate-600" strokeWidth={1} />
      </svg>

      {td.applicable && (
        <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] font-mono-code text-slate-500 dark:text-slate-400">
          <span>χ²={td.chi2?.toFixed(2)}</span>
          <span>0/5={((td.ratio_05 ?? 0) * 100).toFixed(1)}%</span>
          <span>{'{2,3,7,8}'}={((td.ratio_2378 ?? 0) * 100).toFixed(1)}%</span>
          <span>H={td.entropy_norm?.toFixed(3)}</span>
        </div>
      )}
    </div>
  );
};

export const BenfordChart: React.FC<{ bf: BenfordResult; lang: Lang }> = ({ bf, lang }) => {
  const [mode, setMode] = useState<'first' | 'second'>('first');
  const sub = mode === 'first' ? bf.first : bf.second;
  const applicable = mode === 'first' ? bf.applicable_first : bf.applicable_second;
  const obs = sub?.observed_probs || [];
  const exp = sub?.expected_probs || [];
  const counts = sub?.counts || [];
  const zScores = sub?.z_scores || [];
  const labels = mode === 'first' ? [1, 2, 3, 4, 5, 6, 7, 8, 9] : [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
  const ymax = Math.max(mode === 'first' ? 0.36 : 0.22, ...obs.map((p) => p * 1.15), ...exp.map((p) => p * 1.1));

  const W = 340;
  const H = 156;
  const padL = 28;
  const padR = 8;
  const padT = 16;
  const padB = 22;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const slotW = plotW / labels.length;
  const barW = slotW * 0.58;
  const yOf = (p: number) => padT + plotH - (Math.min(ymax, Math.max(0, p)) / ymax) * plotH;

  const polylinePts = exp
    .map((ep, i) => `${padL + i * slotW + slotW / 2},${yOf(ep)}`)
    .join(' ');

  return (
    <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-3">
      <div className="flex items-center justify-between gap-2 mb-1">
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] font-bold text-slate-800 dark:text-slate-100">
            {lang === 'zh' ? '本福特定律' : "Benford's Law"}
          </span>
          <div className="inline-flex rounded bg-slate-100 dark:bg-slate-800 p-0.5 text-[10px]">
            <button
              onClick={() => setMode('first')}
              className={`px-1.5 py-0.5 rounded font-semibold ${
                mode === 'first'
                  ? 'bg-white dark:bg-slate-700 text-[#0F2942] dark:text-sky-300 shadow-sm'
                  : 'text-slate-500'
              }`}
            >
              {lang === 'zh' ? '首位' : '1st'}
            </button>
            <button
              onClick={() => setMode('second')}
              className={`px-1.5 py-0.5 rounded font-semibold ${
                mode === 'second'
                  ? 'bg-white dark:bg-slate-700 text-[#0F2942] dark:text-sky-300 shadow-sm'
                  : 'text-slate-500'
              }`}
            >
              {lang === 'zh' ? '次位' : '2nd'}
            </button>
          </div>
        </div>
        <span
          className={`font-mono-code text-[10px] px-1.5 py-0.5 rounded ${
            applicable
              ? 'bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300'
              : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
          }`}
        >
          {applicable
            ? `MAD=${sub.mad?.toFixed(4)}`
            : lang === 'zh'
              ? `门控跳过 (${bf.span_full_decades.toFixed(1)} dec)`
              : `Gate Skipped (${bf.span_full_decades.toFixed(1)} dec)`}
        </span>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto overflow-visible">
        {[0, 0.1, 0.2, 0.3].filter((t) => t <= ymax + 0.01).map((tick) => (
          <g key={tick}>
            <line x1={padL} y1={yOf(tick)} x2={W - padR} y2={yOf(tick)} className="stroke-slate-200 dark:stroke-slate-800" strokeWidth={1} />
            <text x={padL - 4} y={yOf(tick) + 3} textAnchor="end" className="fill-slate-400 text-[9px] font-mono-code">
              {Math.round(tick * 100)}%
            </text>
          </g>
        ))}

        {labels.map((lbl, i) => {
          const p = obs[i] ?? 0;
          const z = zScores[i] ?? 0;
          const x = padL + i * slotW + (slotW - barW) / 2;
          const y = yOf(p);
          const bh = Math.max(0, padT + plotH - y);
          let fill = applicable ? '#1E3A5F' : '#94A3B8';
          if (applicable && Math.abs(z) >= 2.58) fill = '#DC2626';
          else if (applicable && Math.abs(z) >= 1.96) fill = '#D97706';

          return (
            <g key={lbl}>
              <title>{`Digit ${lbl}: ${counts[i] ?? 0} (${(p * 100).toFixed(1)}%), Exp=${((exp[i] ?? 0) * 100).toFixed(1)}%, Z=${z}`}</title>
              <rect x={x} y={y} width={barW} height={bh} rx={2.5} fill={fill} opacity={applicable ? 0.9 : 0.55} />
              <text
                x={x + barW / 2}
                y={H - 6}
                textAnchor="middle"
                className="fill-slate-600 dark:fill-slate-300 text-[10px] font-mono-code font-semibold"
              >
                {lbl}
              </text>
            </g>
          );
        })}

        {polylinePts && (
          <>
            <polyline fill="none" stroke="#059669" strokeWidth={2} points={polylinePts} />
            {exp.map((ep, i) => (
              <circle
                key={i}
                cx={padL + i * slotW + slotW / 2}
                cy={yOf(ep)}
                r={2.8}
                fill="#FFFFFF"
                stroke="#059669"
                strokeWidth={1.6}
              />
            ))}
          </>
        )}

        <line x1={padL} y1={padT + plotH} x2={W - padR} y2={padT + plotH} className="stroke-slate-400 dark:stroke-slate-600" strokeWidth={1} />
      </svg>

      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] font-mono-code text-slate-500 dark:text-slate-400">
        <span>Span={bf.span_full_decades.toFixed(2)} dec</span>
        {bf.mantissa_arc && (
          <span>
            Arc L²={bf.mantissa_arc.l2.toFixed(4)} (p={bf.mantissa_arc.p_value.toFixed(4)})
          </span>
        )}
        {applicable && <span>Kuiper p={sub.kuiper_p?.toFixed(4)}</span>}
      </div>
    </div>
  );
};
