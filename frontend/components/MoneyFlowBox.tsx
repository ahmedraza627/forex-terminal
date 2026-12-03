import type { Latest } from "@/lib/types";
import BoxFrame from "./BoxFrame";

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

export default function MoneyFlowBox({ data }: { data: Latest }) {
  const box = data.boxes.money_flow;

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      aside={<span className="text-2xs text-desk-dim">{box.as_of ?? "—"}</span>}
    >
      <div className="space-y-1">
        {box.rows.map((row) => {
          const real = row.verdict === "REAL";
          const fake = row.verdict === "FAKE";
          return (
            <div
              key={row.symbol}
              className="flex items-center justify-between gap-2 rounded border border-desk-line bg-white/[0.015] px-2 py-1"
            >
              <div className="min-w-0">
                <div className="num text-2xs font-semibold text-desk-text">
                  {row.pair}
                  <span className="ml-1 font-normal text-desk-dim">{row.futures}</span>
                </div>
                <div className="num mt-0.5 text-2xs text-desk-dim">
                  px {row.price ?? "—"}{" "}
                  <span className={row.price_chg_pct !== null && row.price_chg_pct < 0 ? "text-short" : "text-long"}>
                    {row.price_chg_pct === null
                      ? ""
                      : `${row.price_chg_pct >= 0 ? "+" : ""}${row.price_chg_pct.toFixed(2)}%`}
                  </span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <div className="num text-center text-2xs leading-tight text-desk-muted">
                  <div className={row.price_dir === "down" ? "text-short" : row.price_dir === "up" ? "text-long" : ""}>
                    {arrow(row.price_dir)}
                  </div>
                  <div className="text-desk-dim">price</div>
                </div>
                <div className="num text-center text-2xs leading-tight text-desk-muted">
                  <div className={row.oi_dir === "down" ? "text-short" : row.oi_dir === "up" ? "text-long" : ""}>
                    {arrow(row.oi_dir)}
                  </div>
                  <div className="text-desk-dim">{row.oi_basis ? `OI ${row.oi_basis}` : "OI"}</div>
                </div>
                <div className="num w-12 text-right text-2xs leading-tight text-desk-muted">
                  <div>{fmtCompact(row.volume)}</div>
                  <div className="text-desk-dim">vol</div>
                </div>
                <span
                  className={`chip w-[52px] justify-center ${
                    real
                      ? "border-long/40 bg-long/5 text-long"
                      : fake
                        ? "border-short/40 bg-short/5 text-short"
                        : "border-desk-soft bg-white/[0.02] text-desk-dim"
                  }`}
                >
                  {row.verdict}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </BoxFrame>
  );
}
