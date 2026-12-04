import type { Latest, PositioningRow } from "@/lib/types";
import BoxFrame from "./BoxFrame";

function statusTone(row: PositioningRow): string {
  if (row.status.startsWith("EXTREME")) return "border-warn/40 bg-warn/5 text-warn";
  if (row.status === "BULLISH TREND") return "border-long/30 bg-long/5 text-long";
  if (row.status === "BEARISH TREND") return "border-short/30 bg-short/5 text-short";
  return "border-desk-soft bg-white/[0.02] text-desk-muted";
}

function fmtNet(value: number | null): string {
  if (value === null) return "—";
  const abs = Math.abs(value);
  const sign = value < 0 ? "−" : "";
  return `${sign}${abs >= 1000 ? `${(abs / 1000).toFixed(0)}k` : abs.toFixed(0)}`;
}

export default function PositioningBox({ data }: { data: Latest }) {
  const box = data.boxes.positioning;

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      aside={<span className="text-2xs text-desk-dim">as of {box.as_of ?? "—"}</span>}
    >
      <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
        {box.rows.map((row) => (
          <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2 py-1">
            <div className="flex items-baseline justify-between gap-1">
              <span className="num text-2xs font-semibold text-desk-text">
                {row.pair}
                {row.inverted ? (
                  <span
                    className="ml-1 font-normal text-desk-dim"
                    title="Inverted scale: index is flipped for USD-quoted pairs (JPY/CAD/CHF). 0% = USD crowded long / base extreme short."
                  >
                    inv (inverted)
                  </span>
                ) : null}
              </span>
              <span className={`chip ${statusTone(row)}`}>{row.status}{row.inverted ? " (inv)" : ""}</span>
            </div>

            <div className="mt-1 flex items-center gap-1.5">
              <div className="relative h-1.5 flex-1 overflow-hidden rounded-sm bg-desk-raised">
                <div className="absolute inset-y-0 left-1/4 w-px bg-desk-soft/60" />
                <div className="absolute inset-y-0 left-1/2 w-px bg-desk-soft/60" />
                <div className="absolute inset-y-0 left-3/4 w-px bg-desk-soft/60" />
                <div
                  className={`h-full ${
                    row.score > 0 ? "bg-long/70" : row.score < 0 ? "bg-short/70" : "bg-desk-muted/50"
                  }`}
                  style={{ width: `${Math.max(0, Math.min(100, row.cot_index ?? 50))}%` }}
                />
              </div>
              <span className="num w-10 text-right text-2xs text-desk-text">
                {row.cot_index === null ? "—" : `${row.cot_index.toFixed(0)}%`}
              </span>
            </div>

            <div className="num mt-0.5 flex items-center justify-between text-2xs text-desk-dim">
              <span>
                {row.group ?? "LEGACY"} · {row.window_label}
              </span>
              <span>
                net {fmtNet(row.net)}
                <span className={row.score > 0 ? " text-long" : row.score < 0 ? " text-short" : ""}>
                  {" "}
                  ({row.score > 0 ? "+" : ""}
                  {row.score})
                </span>
              </span>
            </div>
          </div>
        ))}
      </div>
      <p className="mt-1 text-2xs text-desk-dim">
        0–20 extreme short · 21–45 bearish · 46–54 neutral · 55–79 bullish · 80–100 extreme long. inv = scale flipped for USD-quoted pairs (JPY/CAD/CHF); on those, 0% reads as USD crowded long.
      </p>
    </BoxFrame>
  );
}
