export type NewsEvent = {
  event_id?: string;
  title: string;
  currency: string;
  impact?: string;
  time_pkt?: string;
  event_time_pkt?: string;
  forecast?: string;
  previous?: string;
  event_time_utc?: string;
  minutes_until?: number;
  updated_at?: string;
};

export type LayerDetail = {
  as_of?: string | null;
  regime?: string;
  dxy_alignment?: string;
  atr_state?: string;
  vix?: number;
  markets?: Record<
    string,
    {
      market: string;
      contract_name: string;
      report_date: string;
      noncomm_net: number;
      net_change_wow: number;
      cot_index: number;
      extreme: string;
      commercial_net?: number | null;
    }
  >;
  next?: NewsEvent | null;
  lock?: { active: boolean; until_utc?: string | null; events?: NewsEvent[] };
  [key: string]: unknown;
};

export type LayerBreakdown = {
  layer: number;
  title: string;
  weight: number;
  usd_bias: number;
  pair_bias: number;
  label: string;
  available: boolean;
  stale: boolean;
  contribution: number;
  summary: string;
  detail: LayerDetail;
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

export type MacroData = {
  label: string;
  usd_bias: number;
  as_of?: string;
  dgs10?: number;
  dgs2?: number;
  fedfunds?: number;
  spread_10y2y?: number;
  ten_year_chg_bp?: number;
  spread_chg_bp?: number;
  fed_chg_bp?: number;
  ten_year_trend?: string;
  source?: string;
  [key: string]: unknown;
};

export type CotMarket = {
  market: string;
  contract_name: string;
  report_date: string;
  noncomm_net: number;
  noncomm_long?: number | null;
  noncomm_short?: number | null;
  commercial_net?: number | null;
  net_change_wow: number;
  cot_index: number;
  extreme: string;
  weeks: number;
};

export type CotData = {
  label: string;
  usd_bias: number;
  as_of?: string;
  markets: Record<string, CotMarket>;
};

export type RegimeData = {
  label: string;
  dxy_alignment: string;
  atr_state: string;
  atr14: number;
  vix: number;
  dxy_close: number;
  dxy_change_1d_pct?: number | null;
  dxy_change_20d_pct: number;
  spx_change_20d_pct: number;
  gold_change_20d_pct?: number | null;
  vix_change_1d_pct?: number | null;
  vix_change_20d_pct?: number | null;
};

export type IntermarketData = {
  regime: string;
  dxy_close: number;
  dxy_change_1d_pct?: number | null;
  dxy_change_20d_pct: number;
  vix: number;
  vix_change_1d_pct?: number | null;
  vix_change_20d_pct?: number | null;
  atr_state: string;
  atr14: number;
  spx_change_20d_pct: number;
  gold_change_20d_pct?: number | null;
};

export type PriorityBrief = {
  focus_priority?: {
    rank: number;
    symbol: string;
    name?: string;
    asset_class?: string | null;
    focus_score?: number;
    why?: string;
    when?: string;
    move_1d_pct?: number | null;
    move_20d_pct?: number | null;
    cot_extreme?: string | null;
    cot_percentile?: number | null;
    cot_weekly_change?: number | null;
  }[];
  focus?: unknown;
  priorities?: unknown;
  top_instruments?: unknown;
  short_term?: string;
  medium_term?: string;
  long_term?: string;
  short?: string;
  medium?: string;
  long?: string;
  short_term_summary?: string;
  medium_term_summary?: string;
  long_term_summary?: string;
  horizons?: {
    short_term?: string;
    medium_term?: string;
    long_term?: string;
  };
  session_label?: string;
  regime?: string;
};

export type Latest = {
  schema_version: number;
  generated_at_utc: string;
  generated_at_pkt: string;
  session_date: string;
  session_label: string;
  server_clock_pkt: string;
  data_status: Record<string, string>;
  regime: RegimeData;
  macro: MacroData;
  cot: CotData;
  intermarket: IntermarketData;
  markets: MarketRow[];
  priority_brief?: PriorityBrief;
  priority_summary?: PriorityBrief;
  brief?: PriorityBrief;
  layers: Record<
    string,
    { title: string; label: string; usd_bias: number; weight: number; status: string; summary: string }
  >;
};

export type HistoryEntry = {
  session_date: string;
  session_label: string;
  generated_at_utc?: string;
  generated_at_pkt: string;
  regime: string;
  macro_bias: string;
  cot_bias: string;
  data_status: Record<string, string>;
  macro: {
    dgs10?: number;
    dgs2?: number;
    spread_10y2y?: number;
    ten_year_chg_bp?: number;
    spread_chg_bp?: number;
    fed_chg_bp?: number;
    usd_bias?: number;
  };
  cot: {
    usd_bias?: number;
    as_of?: string;
    markets: Record<string, CotMarket>;
  };
  intermarket: IntermarketData;
  markets: MarketRow[];
  priority_brief?: PriorityBrief;
  follow_through?: {
    next_session_date: string;
    next_generated_at_pkt?: string;
    markets: {
      symbol: string;
      snapshot_price: number | null;
      later_price: number | null;
      change_pct: number | null;
      later_session_date: string;
    }[];
  } | null;
};
