import type { Latest } from "@/lib/types";
import BoxFrame from "./BoxFrame";

function favorTone(side: string): string {
  if (side === "USD") return "border-info/30 bg-info/5 text-info";
  if (side === "NEUTRAL") return "border-desk-soft bg-white/[0.02] text-desk-muted";
  return "border-warn/30 bg-warn/5 text-warn";
}

export default function RateGapBox({ data }: { data: Latest }) {
  const box = data.boxes.rate_gap;

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      className="lg:col-span-2"
      aside={
        <span className="text-2xs text-desk-dim">
          US 2Y <span className="num text-desk-text">{box.rows[0]?.us_2y?.toFixed(2) ?? "—"}%</span>
          <span className="ml-1 text-desk-dim">({box.rows[0]?.us_source ?? "—"})</span>
        </span>
      }
    >
      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
        {box.rows.map((row) => (
          <div
            key={row.symbol}
            className="flex items-center justify-between gap-2 rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5"
          >
            <div className="min-w-0">
              <div className="num text-xs font-semibold text-desk-text">{row.pair}</div>
              <div className="num mt-0.5 text-2xs text-desk-dim">
                US {row.us_2y?.toFixed(2) ?? "—"} − {row.foreign_currency}{" "}
                {row.foreign_2y?.toFixed(2) ?? "—"}
                <span className="ml-1 uppercase">{row.foreign_source ?? ""}</span>
              </div>
            </div>
            <div className="text-right">
              <div className="num text-sm text-desk-text">
                {row.spread === null ? "—" : `${row.spread > 0 ? "+" : ""}${row.spread.toFixed(2)}%`}
              </div>
              <span className={`chip mt-0.5 ${favorTone(row.favor_side)}`}>{row.favor}</span>
            </div>
          </div>
        ))}
      </div>
    </BoxFrame>
  );
}
