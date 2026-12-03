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
  us_2y: number | null;
  foreign_2y: number | null;
  foreign_currency: string;
  spread: number | null;
  favor: string;
  favor_side: string;
  us_source: string | null;
  foreign_source: string | null;
};

export type PositioningRow = {
  market: string;
  label: string;
  contract_name?: string | null;
  long_pct: number | null;
  short_pct: number | null;
  net: number | null;
  net_change_wow: number | null;
  status: string;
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
  open_interest: number | null;
  oi_change: number | null;
  oi_change_pct: number | null;
  oi_dir: "up" | "down" | "flat";
  oi_basis: "1d" | "wk" | null;
  verdict: "REAL" | "FAKE" | "—";
  as_of: string | null;
};

export type StrikeRow = {
  strike: number;
  notional_b: number | null;
  distance_pips: number | null;
};

export type OptionRow = {
  symbol: string;
  pair: string;
  spot: number | null;
  decimals: number;
  strikes: StrikeRow[];
  iv_pct: number | null;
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
  move: number | null;
  move_units: number | null;
  low: number | null;
  high: number | null;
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

export type Boxes = {
  rate_gap: Box<RateGapRow>;
  positioning: Box<PositioningRow>;
  money_flow: Box<FlowRow>;
  option_magnets: Box<OptionRow>;
  expected_range: Box<RangeRow>;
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
  follow_through?: FollowThrough | null;
};
