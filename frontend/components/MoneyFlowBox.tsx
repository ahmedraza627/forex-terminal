import type { Latest } from "@/lib/types";
import BoxFrame from "./BoxFrame";
import { directionTone } from "@/lib/format";

function arrow(direction: "up" | "down" | "flat"): string {
  if (direction === "up") return "↑";
  if (direction === "down") return "↓";
  return "·";
}

function fmtCompact(value: number | null): string {
  if (value === null) return "—";
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (Math.abs(value) >= 1_000) return `${(value / 1_000).toFixed(0)}k`;
  return value.toFixed(0);
}

function quadrantTone(score: number, verdict: string): string {
  if (verdict === "FAKE") return "border-warn/30 bg-warn/5 text-warn";
  if (score > 0) return "border-long/40 bg-long/5 text-long";
  if (score < 0) return "border-short/40 bg-short/5 text-short";
  return "border-desk-soft bg-white/[0.02] text-desk-dim";
}

export default function MoneyFlowBox({ data }: { data: Latest }) {
  const box = data.boxes.money_flow;

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      aside={<span className="text-2xs text-desk-dim">{box.as_of ?? "—"}</span>}
    >
      <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
        {box.rows.map((row) => (
          <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2 py-1">
            <div className="flex items-baseline justify-between gap-1">
              <span className="num text-2xs font-semibold text-desk-text">
                {row.pair}
                <span className="ml-1 font-normal text-desk-dim">{row.futures}</span>
              </span>
              <span className={`chip ${quadrantTone(row.score, row.verdict)}`}>{row.quadrant}</span>
            </div>

            <div className="num mt-1 flex items-center gap-2 text-2xs text-desk-muted">
              <span className={directionTone(row.price_dir)}>
                {arrow(row.price_dir)} px
                <span className="ml-0.5 text-desk-dim">
                  {row.price_chg_pct === null ? "" : `${row.price_chg_pct >= 0 ? "+" : ""}${row.price_chg_pct.toFixed(2)}%`}
                </span>
              </span>
              <span className={directionTone(row.oi_dir)}>
                {arrow(row.oi_dir)} OI
                <span className="ml-0.5 text-desk-dim">{row.oi_basis ?? ""}</span>
              </span>
              <span className={row.high_volume ? "text-long" : "text-desk-dim"}>
                {row.volume_ratio === null ? "vol —" : `${row.volume_ratio.toFixed(1)}× vol`}
              </span>
              <span className="ml-auto text-desk-dim">
                {fmtCompact(row.volume)} / {fmtCompact(row.avg_volume_20d)}
              </span>
            </div>
          </div>
        ))}
      </div>
      <p className="mt-1 text-2xs text-desk-dim">
        Price↑ + OI↑ = real buying · Price↑ + OI↓ = short covering · Price↓ + OI↑ = real selling ·
        Price↓ + OI↓ = exhaustion.
      </p>
    </BoxFrame>
  );
}
