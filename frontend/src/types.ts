export type AgentMeta = { agent: string; name: string; role: string; desc: string };

export type MekoHealth = {
  connected: boolean;
  error: string | null;
  url: string;
  mode: string;
  datapacks: { name: string; id: string }[];
  llm: { provider: string; model: string };
};

export type ScenarioMeta = {
  seed: number;
  days: number;
  start: string;
  accounts: number;
  events: number;
  decisions: number;
  fraud_events: number;
  by_type?: Record<string, number>;
  campaigns: {
    campaign_id: string;
    type: string;
    day: number;
    victims: string[];
    prior_pattern: string | null;
  }[];
  holders?: Record<string, string>;
};

export type StateResp = {
  version: string;
  meko: MekoHealth;
  agents: AgentMeta[];
  scenario: ScenarioMeta;
  latest_run: { run_id: string; status: string; arm: string; created_at: string } | null;
  benchmark: { generated_at: string; seeds: number; context_token_reduction_pct: number | null } | null;
};

export type Factor = {
  name: string;
  label: string;
  weight: number;
  detail: string;
  source: string;
  evidence_ids: string[];
  evidence_agents: string[];
  evidence_scores: number[];
};

export type EvidencePreview = {
  id: string;
  source: string;
  datapack: string;
  agent: string | null;
  score: number;
  text: string;
  metadata: Record<string, unknown>;
};

export type MekoCall = {
  tool: string;
  datapack: string;
  query?: string;
  hits: number;
  top_score: number;
  tokens_saved?: number;
  tokens_sent?: number;
  ms: number;
  filtered?: boolean;
  error?: string;
};

export type Decision = {
  decision_id: string;
  event_id: string;
  ts: string;
  day: number;
  account: string;
  holder?: string;
  amount: number;
  merchant?: string;
  channel_type?: string;
  device_id?: string;
  beneficiary_id?: string;
  action: "allow" | "step_up" | "block";
  score: number;
  curation_comparison?: {
    without_action: string;
    without_score: number;
    with_action: string;
    with_score: number;
  } | null;
  signal_score: number;
  risk_band: string;
  summary: string;
  reasoning: string;
  factors: Factor[];
  policy_version: string;
  outcome: string;
  is_fraud: boolean;
  campaign_id?: string | null;
  stage?: string | null;
  step_index?: number | null;
  steps_total?: number | null;
  funds_saved: number;
  loss: number;
  tokens_context: number;
  meko_calls: MekoCall[];
  meko_token_savings?: { saved: number; sent: number; baseline: number } | null;
  evidence: EvidencePreview[];
  evidence_all?: { id: string; source: string; datapack: string; account?: string | null; types?: unknown; score: number }[];
  artifact?: { filename: string; content_hash: string; size_bytes: number; case_id: string } | null;
  conversation_id?: string | null;
  run_id: string;
  case_id?: string;
};

export type Signal = {
  signal_id: string;
  memory_id: string | null;
  agent: string;
  event_id: string;
  ts: string;
  account: string;
  types: string[];
  severity: string;
  text: string;
  evidence_ids: string[];
};

export type PatternRec = {
  pattern: string;
  case_id: string;
  decision_id: string;
  account: string;
  memory_id: string | null;
  promoted: boolean;
  promoted_memory_id?: string | null;
  text: string;
  entities: string[];
  signals: string[];
  created_at: string;
  new: boolean;
};

export type ArtifactRec = {
  filename: string;
  content_hash: string;
  size_bytes: number;
  case_id: string;
  decision_id: string;
  account: string;
  action: string;
  created_at: string;
};

export type AgentStat = {
  agent: string;
  actions: number;
  signals: number;
  searches: number;
  decisions: number;
  patterns: number;
  tokens_context: number;
  last_at: string | null;
};

export type VictimResult = {
  account: string;
  holder?: string;
  attack_type?: string;
  caught_before_drain: boolean;
  first_flag_stage?: string | null;
  first_flag_action?: string | null;
  steps_early: number;
  loss: number;
  saved: number;
};

export type RunMetrics = {
  decisions?: number;
  attacks_total?: number;
  attacks_caught?: number;
  attack_catch_rate?: number;
  early_detections?: number;
  mean_steps_early?: number;
  fraud_f1?: number;
  precision?: number;
  recall?: number;
  false_positives?: number;
  false_negative?: number;
  false_positive_rate?: number;
  fraud_amount_total?: number;
  fraud_saved?: number;
  fraud_loss?: number;
  fraud_saved_pct?: number;
  tokens_total?: number;
  tokens_per_decision?: number;
  meko_tokens_saved?: number;
  meko_tool_calls?: number;
  patterns_learned?: number;
  per_victim?: VictimResult[];
  [k: string]: unknown;
};

export type RunEvent = {
  kind: string;
  seq?: number;
  at?: string;
  [k: string]: unknown;
};

export type MekoTotals = {
  url: string;
  mode: string;
  workspace: { signals_id: string; intel_id: string; signals_name: string; intel_name: string } | null;
  tool_calls: number;
  context_searches: number;
  memory_adds: number;
  conversation_turns: number;
  artifacts_put: number;
  tokens_saved: number;
  tokens_sent: number;
  baseline_tokens: number;
};

export type Run = {
  run_id: string;
  created_at: string;
  finished_at?: string;
  mode: string;
  arm: "meko" | "baseline" | string;
  seed: number;
  status: "running" | "complete" | "error";
  error?: string | null;
  scenario?: ScenarioMeta;
  events?: RunEvent[];
  events_total?: number;
  last_seq?: number;
  decisions: Decision[];
  signals: Signal[];
  patterns: PatternRec[];
  artifacts: ArtifactRec[];
  agent_stats: Record<string, AgentStat>;
  meko: MekoTotals;
  metrics: RunMetrics;
  config?: Record<string, unknown>;
};

export type RunSummary = {
  run_id: string;
  created_at: string;
  finished_at?: string;
  mode: string;
  arm: string;
  seed: number;
  status: string;
  metrics: RunMetrics;
  scenario: Partial<ScenarioMeta>;
};

export type OverviewMemory = {
  id: string;
  text: string;
  agent: string;
  conversation_id?: string;
  created_at: string;
  metadata: Record<string, unknown>;
};

export type OverviewPromoted = {
  id: string;
  text: string;
  agent: string;
  created_at: string;
  promoted_at?: string;
  conversation_id?: string;
};

export type OverviewDatapack = {
  datapack_id: string;
  name: string;
  metrics: {
    searches?: number;
    context_size?: { tokens: number; memories: { count: number }; knowledge: { count: number; tokens: number }; conversations: { count: number; tokens: number } };
    context_efficiency?: { saved_pct: number; tokens_saved: number; tokens_sent: number };
    context_relevance?: { relevant_pct: number | null; high: number; mid: number; low: number };
  } | null;
  describe: Record<string, unknown> | null;
  memories: OverviewMemory[];
  promoted: OverviewPromoted[];
  error?: string;
};

export type Overview = {
  workspace: { signals_id: string; intel_id: string; signals_name: string; intel_name: string };
  meko: { url: string; mode: string };
  datapacks: { signals: OverviewDatapack; intel: OverviewDatapack };
};

export type SearchHit = {
  id: string;
  source: string;
  datapack: string;
  agent: string | null;
  score: number;
  text: string;
  metadata: Record<string, unknown>;
};

export type SearchResp = {
  query: string;
  results: SearchHit[];
  total: number;
  calls: MekoCall[];
  token_savings: { saved: number; sent: number; baseline: number };
};

export type Citation = {
  n: number;
  id: string;
  source: string;
  datapack: string;
  agent: string | null;
  score: number;
  text: string;
  metadata: Record<string, unknown>;
};

export type AskResp = {
  question?: string;
  answer: string;
  citations: Citation[];
  provider?: string;
  model?: string;
  usage?: { input_tokens: number; output_tokens: number };
  llm_error?: string | null;
  calls?: MekoCall[];
  tokens_saved?: number;
  tokens_sent?: number;
  baseline_tokens?: number;
};

export type BenchArmMetrics = {
  runs: number;
  metrics: Record<string, { mean: number; std: number; min: number; max: number }>;
  totals: Record<string, number>;
};

export type BenchRun = {
  seed: number;
  arm: string;
  run_id: string;
  status: string;
  seconds: number;
  attacks_caught?: number;
  attacks_total?: number;
  fraud_f1?: number;
  tokens_per_decision?: number;
  [k: string]: unknown;
};

export type BenchmarkResp = {
  generated_at: string;
  started_at?: string;
  duration_s: number;
  seeds: number[];
  arms: string[];
  meko: { url: string; mode: string; engine: string };
  summary: {
    arms: Record<string, BenchArmMetrics>;
    seeds: number;
    context_token_reduction_pct?: number;
    fraud_f1_gain?: number;
  };
  runs: BenchRun[];
  strong_baseline?: { summary: { arms: { baseline_raw?: BenchArmMetrics } } };
};

export type BenchStatus = {
  running: boolean;
  done: number;
  total: number;
  current: { seed: number; arm: string; seconds?: number } | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  has_result: boolean;
  generated_at?: string;
};
