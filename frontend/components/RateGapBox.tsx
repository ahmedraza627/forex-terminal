import type { Latest, RateGapRow } from "@/lib/types";
import BoxFrame from "./BoxFrame";

function favorTone(side: string): string {
  if (side === "USD") return "border-info/30 bg-info/5 text-info";
  if (side === "NEUTRAL") return "border-desk-soft bg-white/[0.02] text-desk-muted";
  return "border-warn/30 bg-warn/5 text-warn";
}

function signalTone(signal: string): string {
  if (signal.includes("STRONG BUY")) return "border-long/50 bg-long/10 text-long";
  if (signal.includes("BUY")) return "border-long/30 bg-long/5 text-long";
  if (signal.includes("STRONG SELL")) return "border-short/50 bg-short/10 text-short";
  if (signal.includes("SELL")) return "border-short/30 bg-short/5 text-short";
  if (signal.includes("DIVERGENCE")) return "border-warn/40 bg-warn/5 text-warn";
  return "border-desk-soft bg-white/[0.02] text-desk-muted";
}

function bpsTone(row: RateGapRow): string {
  if (row.divergence) return "text-warn";
  if (row.change_bps_5d === null) return "text-desk-dim";
  return row.change_bps_5d > 0 ? "text-long" : row.change_bps_5d < 0 ? "text-short" : "text-desk-dim";
}

export default function RateGapBox({ data }: { data: Latest }) {
  const box = data.boxes.rate_gap;

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      className="lg:col-span-2"
      aside={<span className="text-2xs text-desk-dim">base 2Y − quote 2Y · 5d bps</span>}
    >
      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
        {box.rows.map((row) => (
          <div
            key={row.symbol}
            className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5"
          >
            <div className="flex items-baseline justify-between gap-1">
              <span className="num text-xs font-semibold text-desk-text">{row.pair}</span>
              <span className={`chip ${signalTone(row.signal)}`}>{row.signal}</span>
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="num text-sm text-desk-text">
                {row.spread === null ? "—" : `${row.spread > 0 ? "+" : ""}${row.spread.toFixed(2)}%`}
              </span>
              <span className={`num text-2xs ${bpsTone(row)}`}>
                {row.change_bps_5d === null
                  ? "5d —"
                  : `${row.change_bps_5d > 0 ? "+" : ""}${row.change_bps_5d.toFixed(0)} bps`}
              </span>
            </div>
            <div className="num mt-0.5 flex items-baseline justify-between gap-1 text-2xs text-desk-dim">
              <span className="truncate">
                {row.base_series} {row.base_yield?.toFixed(2) ?? "—"} − {row.quote_series}{" "}
                {row.quote_yield?.toFixed(2) ?? "—"}
                {(row.base_source === "[FEED DELAYED]" || row.quote_source === "[FEED DELAYED]")
                  ? " · [FEED DELAYED]"
                  : ""}
              </span>
              <span className={`chip ${favorTone(row.favor_side)}`}>{row.favor}</span>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-1.5 flex flex-wrap items-center gap-1.5 border-t border-desk-line pt-1.5">
        {box.macro_rows.map((row) => (
          <span
            key={row.symbol}
            className="flex items-center gap-1.5 rounded border border-desk-line bg-white/[0.015] px-2 py-0.5 text-2xs"
            title={row.driver}
          >
            <span className="num font-semibold text-desk-text">{row.pair}</span>
            <span className="text-desk-dim">{row.driver}</span>
            <span className="num text-desk-muted">
              {row.value === null ? "—" : row.value.toFixed(2)}
              {row.change_bps_5d !== null ? ` (${row.change_bps_5d > 0 ? "+" : ""}${row.change_bps_5d.toFixed(0)}bp)` : ""}
            </span>
            <span
              className={`chip ${
                row.score > 0
                  ? "border-long/30 bg-long/5 text-long"
                  : row.score < 0
                    ? "border-short/30 bg-short/5 text-short"
                    : "border-desk-soft text-desk-dim"
              }`}
            >
              {row.signal}
            </span>
          </span>
        ))}
        <span className="ml-auto text-2xs text-desk-dim">
          XAU/XAG share the 10Y real-yield driver · divergence = spot and spread disagree → fake move
        </span>
      </div>
    </BoxFrame>
  );
}
