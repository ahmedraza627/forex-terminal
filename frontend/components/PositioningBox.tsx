import type { Latest, PositioningRow } from "@/lib/types";
import BoxFrame from "./BoxFrame";

function statusTone(row: PositioningRow): string {
  if (row.status === "Extreme Watch Out") return "border-short/40 bg-short/5 text-short";
  if (row.status === "Banks Bullish") return "border-long/30 bg-long/5 text-long";
  if (row.status === "Banks Bearish") return "border-warn/30 bg-warn/5 text-warn";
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
      <div className="space-y-1">
        {box.rows.map((row) => {
          const long = row.long_pct ?? 0;
          return (
            <div key={row.market} className="rounded border border-desk-line bg-white/[0.015] px-2 py-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-2xs font-semibold text-desk-text">
                  {row.market}
                  <span className="ml-1 font-normal text-desk-dim">{row.label}</span>
                </span>
                <span className={`chip ${statusTone(row)}`}>{row.status}</span>
              </div>
              <div className="mt-1 flex items-center gap-2">
                <div className="flex h-2 flex-1 overflow-hidden rounded-sm bg-desk-raised">
                  <div
                    className="h-full bg-long/70"
                    style={{ width: `${Math.max(0, Math.min(100, long))}%` }}
                  />
                  <div className="h-full flex-1 bg-short/60" />
                </div>
                <span className="num w-[86px] text-right text-2xs text-desk-muted">
                  <span className="text-long">{row.long_pct?.toFixed(0) ?? "—"}%</span>
                  <span className="mx-1 text-desk-dim">/</span>
                  <span className="text-short">{row.short_pct?.toFixed(0) ?? "—"}%</span>
                </span>
              </div>
              <div className="num mt-0.5 flex items-center justify-between text-2xs text-desk-dim">
                <span>long / short</span>
                <span>
                  net {fmtNet(row.net)}
                  {row.net_change_wow !== null ? (
                    <span className={row.net_change_wow >= 0 ? " text-long" : " text-short"}>
                      {" "}
                      ({row.net_change_wow >= 0 ? "+" : ""}
                      {fmtNet(row.net_change_wow)} w/w)
                    </span>
                  ) : null}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </BoxFrame>
  );
}
