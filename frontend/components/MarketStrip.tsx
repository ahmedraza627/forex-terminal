import type { Latest } from "@/lib/types";
import { fmtPrice, fmtSigned } from "@/lib/format";

/** Futures & cross-asset flow strip: raw reference prices and multi-day moves. */
export default function MarketStrip({ data }: { data: Latest }) {
  return (
    <section className="panel mt-2.5 p-3">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-desk-text">Futures, FX &amp; cross-asset flow</h2>
        <span className="text-2xs text-desk-dim">
          ATR {data.regime.atr_state} · {data.regime.atr14.toFixed(2)} · regime {data.regime.label}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
        {data.markets.map((row) => (
          <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
            <div className="label">{row.symbol}</div>
            <div className="num mt-0.5 text-base text-desk-text">{fmtPrice(row.price)}</div>
            <div className="num mt-0.5 flex items-center justify-between text-2xs text-desk-dim">
              <span>1d {fmtSigned(row.change_pct_1d, 2)}</span>
              <span>20d {fmtSigned(row.change_pct_20d, 2)}</span>
            </div>
            <div className="mt-0.5 truncate text-2xs text-desk-dim">{row.name}</div>
          </div>
        ))}
      </div>
      <p className="mt-2 text-2xs text-desk-dim">
        Raw reference data only. Open interest / volume feeds are an extension point (not present in this pipeline).
      </p>
    </section>
  );
}
