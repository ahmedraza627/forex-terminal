import type { Latest } from "@/lib/types";
import { fmtBias, fmtSigned } from "@/lib/format";

/** Rates & yield curve panel: pure macro data, no trade labels. */
export default function MacroStrip({ data }: { data: Latest }) {
  const m = data.macro;
  return (
    <section className="panel mt-2.5 p-3">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-desk-text">Rates &amp; yield curve · macro (FRED)</h2>
        <span className="text-2xs text-desk-dim">
          USD bias <span className="num text-desk-muted">{fmtBias(m.usd_bias)}</span> · as of {m.as_of ?? "—"}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
        <Cell label="2Y yield" value={m.dgs2?.toFixed(2) ?? "—"} />
        <Cell label="10Y yield" value={m.dgs10?.toFixed(2) ?? "—"} />
        <Cell label="10Y − 2Y" value={fmtBias(m.spread_10y2y)} />
        <Cell label="10Y chg (bp)" value={fmtSigned(m.ten_year_chg_bp, 1, " bp")} />
        <Cell label="Spread chg (bp)" value={fmtSigned(m.spread_chg_bp, 1, " bp")} />
        <Cell label="Fed chg (bp)" value={fmtSigned(m.fed_chg_bp, 1, " bp")} />
        <Cell label="10Y trend" value={m.ten_year_trend ?? "—"} />
      </div>
      <p className="mt-2 text-2xs text-desk-dim">
        Fed funds {m.fedfunds?.toFixed(2) ?? "—"} · {m.source ?? "—"} · L1 macro/rate differential (data only).
      </p>
    </section>
  );
}

function Cell({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
      <div className="label">{label}</div>
      <div className="num mt-0.5 text-base text-desk-text">{value}</div>
    </div>
  );
}
