export type FreshnessSource = {
  name: string;
  as_of: string | null;
  status: "OK" | "STALE" | "MISSING" | string;
  age_days: number | null;
  budget_days: number;
};

export type Freshness = {
  status: "OK" | "STALE" | string;
  as_of: string;
  sources: FreshnessSource[];
};

export type RateGapRow = {
  symbol: string;
  pair: string;
  base: string;
  quote: string;
  base_yield: number | null;
  quote_yield: number | null;
  base_series: string;
  quote_series: string;
  base_source: string | null;
  quote_source: string | null;
  spread: number | null;
  spread_5d_ago: number | null;
  change_bps_5d: number | null;
  favor: string;
  favor_side: string;
  signal: string;
  score: number;
  spot_change_pct: number | null;
  divergence: boolean;
};

export type MacroDriverRow = {
  symbol: string;
  pair: string;
  driver: string;
  value: number | null;
  change_bps_5d: number | null;
  signal: string;
  score: number;
};

export type PositioningRow = {
  symbol: string;
  pair: string;
  market: string;
  label: string;
  contract_name?: string | null;
  group?: string | null;
  long_pct: number | null;
  short_pct: number | null;
  net: number | null;
  net_change_wow: number | null;
  cot_index: number | null;
  index_raw: number | null;
  window_weeks: number;
  window_label: string;
  inverted: boolean;
  status: string;
  tag: string;
  score: number;
  warning: string | null;
  report_date: string | null;
};

export type FlowRow = {
  symbol: string;
  pair: string;
  label: string;
  futures: string;
  price: number | null;
  price_chg_pct: number | null;
  price_dir: "up" | "down" | "flat";
  volume: number | null;
  avg_volume_20d: number | null;
  volume_ratio: number | null;
  high_volume: boolean;
  open_interest: number | null;
  oi_change: number | null;
  oi_change_pct: number | null;
  oi_dir: "up" | "down" | "flat";
  oi_basis: "1d" | "wk" | null;
  deferred_oi_change: number | null;
  quadrant: string;
  verdict: "REAL" | "FAKE" | "—";
  score: number;
  as_of: string | null;
};

export type StrikeRow = {
  strike: number;
  notional_b: number | null;
  contracts?: number | null;
  distance_pips: number | null;
  size_ok?: boolean;
  distance_ok?: boolean;
  qualified?: boolean;
  tag?: string;
  unit?: "pips" | "pts";
};

export type OptionRow = {
  symbol: string;
  pair: string;
  spot: number | null;
  decimals: number;
  pip_size: number;
  unit: "pips" | "pts";
  strikes: StrikeRow[];
  magnets: StrikeRow[];
  magnet_count: number;
  iv_pct: number | null;
  max_distance: number;
};

export type RangeRow = {
  symbol: string;
  pair: string;
  spot: number | null;
  decimals: number;
  pip_size: number;
  unit: "pips" | "pts";
  iv_pct: number | null;
  iv_source: "IV" | "Est" | null;
  move_pct: number | null;
  move: number | null;
  move_units: number | null;
  low: number | null;
  high: number | null;
  intraday_units: number | null;
  range_basis: string | null;
  range_used_pct: number | null;
  guard: string;
  guard_tone: "exhausted" | "room" | "normal" | "none" | string;
  score: number;
  verdict: string;
  reason: string;
  components: ScoreComponents;
};

export type ScoreComponents = {
  rate_gap?: number;
  positioning?: number;
  money_flow?: number;
  magnets?: number;
};

export type Verdict = {
  symbol: string;
  pair: string;
  score: number;
  verdict: string;
  reason: string;
  guard: string | null;
  quadrant: string;
  components: ScoreComponents;
};

export type Box<T> = {
  key: string;
  index: number;
  title: string;
  subtitle: string;
  rows: T[];
  as_of?: string | null;
  expiry_label?: string;
};

export type RateGapBox = Box<RateGapRow> & { macro_rows: MacroDriverRow[] };
export type OptionBox = Box<OptionRow> & {
  cut_at_utc: string;
  cut_status: "OPEN" | "EXPIRED";
  minutes_to_cut: number;
};
export type RangeBox = Box<RangeRow> & { verdicts: Verdict[] };

export type Boxes = {
  rate_gap: RateGapBox;
  positioning: Box<PositioningRow>;
  money_flow: Box<FlowRow>;
  option_magnets: OptionBox;
  expected_range: RangeBox;
};

export type MarketRow = {
  symbol: string;
  name: string;
  class: string;
  price: number | null;
  change_pct_1d: number | null;
  change_pct_20d: number | null;
  price_as_of: string | null;
};

export type Mood = {
  label: "USD STRONG" | "USD WEAK" | "MIXED" | string;
  usd_score: number;
  samples: number;
};

export type OptionCut = {
  at_utc: string;
  status: "OPEN" | "EXPIRED" | string;
  minutes: number;
  label: string;
};

export type Latest = {
  schema_version: number;
  generated_at_utc: string;
  generated_at_pkt: string;
  session_date: string;
  session_label: string;
  server_clock_pkt: string;
  freshness: Freshness;
  pairs: string[];
  markets: MarketRow[];
  boxes: Boxes;
  verdicts: Verdict[];
  mood: Mood;
  option_cut: OptionCut;
  data_status: Record<string, string>;
};

export type FollowThrough = {
  next_session_date: string;
  next_generated_at_pkt?: string;
  markets: {
    symbol: string;
    snapshot_price: number | null;
    later_price: number | null;
    change_pct: number | null;
    later_session_date: string;
  }[];
};

export type HistoryEntry = {
  session_date: string;
  session_label: string;
  generated_at_utc?: string;
  generated_at_pkt: string;
  freshness: Freshness;
  markets: MarketRow[];
  boxes: Boxes;
  verdicts?: Verdict[];
  mood?: Mood;
  follow_through?: FollowThrough | null;
};
