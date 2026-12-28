export type Verdict =
  | 'HIGH_ANOMALY'
  | 'SUSPICIOUS'
  | 'ROUNDING_BIAS'
  | 'NORMAL'
  | 'INSUFFICIENT_DATA';

export type NavTab = 'batch' | 'quick' | 'history' | 'methods' | 'settings';
export type Lang = 'zh' | 'en';

export interface AppSettings {
  sensitivity: 'relaxed' | 'standard' | 'strict';
  strict_filter: boolean;
  n_sim: number;
  recursive: boolean;
  export_charts: boolean;
  default_output_dir: string;
}

export interface PresetItem {
  id: string;
  label_en: string;
  label_zh: string;
  desc_en: string;
  desc_zh: string;
  text: string;
  n_hint: number | null;
}

export interface TerminalDigitResult {
  applicable: boolean;
  scope: string;
  n: number;
  counts: number[];
  observed_probs: number[];
  expected_probs: number[];
  ci95_low?: number;
  ci95_high?: number;
  z_scores?: number[];
  chi2?: number;
  asymp_p?: number;
  mc_p?: number;
  entropy_norm?: number;
  ratio_05?: number;
  p_05?: number;
  p_non05?: number;
  ratio_2378?: number;
  p_2378?: number;
  ratio_059?: number;
  signal_kind?: string;
  status: string;
  note_en?: string;
  note_zh?: string;
  reason?: string;
}

export interface BenfordSubResult {
  counts: number[];
  observed_probs: number[];
  expected_probs: number[];
  z_scores?: number[];
  mad?: number;
  mad_band?: string;
  chi2?: number;
  mc_p?: number;
  kuiper_v?: number;
  kuiper_p?: number;
}

export interface BenfordResult {
  applicable_first: boolean;
  applicable_second: boolean;
  n_first: number;
  n_second: number;
  span_full_decades: number;
  span_robust_decades: number;
  gate_reason_en: string;
  gate_reason_zh: string;
  status: string;
  note_en?: string;
  note_zh?: string;
  mantissa_arc?: {
    l2: number;
    p_value: number;
    mean: number;
    variance: number;
  };
  summation_shares?: number[];
  max_summation_share?: number;
  first_two_digits?: {
    n: number;
    mad: number;
    mad_band: string;
  };
  first: BenfordSubResult;
  second: BenfordSubResult;
}

export interface SequenceResult {
  applicable: boolean;
  n: number;
  runs_observed?: number;
  runs_expected?: number;
  runs_z?: number;
  runs_p?: number;
  updown_z?: number;
  updown_p?: number;
  poker_hands?: number;
  poker_all_diff_rate?: number | null;
  poker_p?: number;
  gap_cv?: number | null;
  gap_underdispersed?: boolean;
  adj_repeat_rate?: number;
  expected_repeat_rate?: number;
  p_adj_repeat?: number;
  within_double_digit_rate?: number | null;
  lag1_r?: number;
  flags?: string[];
  status: string;
  note_en?: string;
  note_zh?: string;
}

export interface DuplicatesResult {
  applicable: boolean;
  n_precise: number;
  duplicate_rate: number;
  repeated_values: Array<{
    value_str: string;
    count: number;
    decimals: number;
    locations: string[];
  }>;
  clone_alerts: Array<{
    kind: string;
    col_a: string;
    col_b: string;
    shared_rows: number;
    pearson_r: number;
    detail_en: string;
    detail_zh: string;
  }>;
  status: string;
  note_en: string;
  note_zh: string;
}

export interface MeanSDResult {
  applicable: boolean;
  n_pairs: number;
  cv_summary?: {
    count: number;
    median_cv: number;
    rel_sd_of_cv: number;
    rel_iqr_of_cv: number;
  };
  cv_uniform_flag?: boolean;
  sd_dup_rate?: number;
  grim_checked: number;
  grim_failed: Array<{ mean_raw: string; n: number; row_label: string; col_name: string }>;
  grimmer_checked?: number;
  grimmer_failed?: Array<{ mean_raw: string; sd_raw: string; n: number; row_label: string; col_name: string }>;
  status: string;
  note_en: string;
  note_zh: string;
}

export interface CarlislePValResult {
  applicable: boolean;
  carlisle: {
    applicable: boolean;
    is_baseline_table?: boolean;
    n_variables?: number;
    stouffer_z?: number;
    p_similar?: number;
    p_different?: number;
    ks_p?: number;
    direction?: string;
    status: string;
    note_en?: string;
    note_zh?: string;
  };
  nhst_statcheck?: {
    total: number;
    inconsistent_count: number;
    decision_error_count: number;
    inconsistent: Array<{
      raw: string;
      reported_p: string;
      recomputed_p: number;
      decision_error: boolean;
      context: string;
    }>;
    status: string;
    note_en: string;
    note_zh: string;
  };
  p_values: {
    total: number;
    exact_count: number;
    just_below_005: number;
    just_above_005: number;
    caliper_p: number;
    caliper_flag: boolean;
    status: string;
    note_en: string;
    note_zh: string;
  };
  status: string;
}

export interface UnitAuditRow {
  row_id: string;
  doc_id: string;
  doc_title: string;
  unit_id: string;
  unit_title: string;
  unit_kind: string;
  page: number | null;
  n_numbers: number;
  n_decimals: number;
  n_mean_sd: number;
  n_p_values: number;
  verdict: Verdict;
  risk_score: number;
  fdr_q_values: Record<string, number>;
  summary_en: string;
  summary_zh: string;
  findings_en: string[];
  findings_zh: string[];
  benign_guidance_en: string[];
  benign_guidance_zh: string[];
  engines: {
    terminal_digit: TerminalDigitResult;
    benford: BenfordResult;
    sequence: SequenceResult;
    duplicates: DuplicatesResult;
    mean_sd: MeanSDResult;
    carlisle_pvalues: CarlislePValResult;
  };
  sample_preview: Array<{
    raw: string;
    value: number;
    source_type: string;
    col_name: string;
    context: string;
  }>;
}

export interface AuditResult {
  summary: {
    version: string;
    generated_at: string;
    total_docs: number;
    total_units: number;
    total_numbers: number;
    total_excluded: number;
    HIGH_ANOMALY: number;
    SUSPICIOUS: number;
    ROUNDING_BIAS: number;
    NORMAL: number;
    INSUFFICIENT_DATA: number;
    elapsed_sec: number;
    sensitivity: string;
  };
  documents: Array<{
    doc_id: string;
    title: string;
    file_type: string;
    n_tables: number;
    n_units: number;
    n_numbers: number;
    n_excluded: number;
    worst_verdict: Verdict;
    max_risk_score: number;
  }>;
  units: UnitAuditRow[];
  excluded_sample: Array<{
    doc_id?: string;
    raw: string;
    reason: string;
    unit_id: string;
    page: number | null;
    context: string;
  }>;
  outputs?: {
    output_dir?: string;
    json_path?: string;
    excel_path?: string;
    word_path?: string;
  };
}

export interface HistoryItem {
  id: string;
  timestamp: string;
  input_name: string;
  input_path: string;
  total_docs: number;
  total_units: number;
  total_numbers: number;
  HIGH_ANOMALY: number;
  SUSPICIOUS: number;
  ROUNDING_BIAS: number;
  NORMAL: number;
  outputs?: {
    output_dir?: string;
    json_path?: string;
    excel_path?: string;
    word_path?: string;
  };
}
