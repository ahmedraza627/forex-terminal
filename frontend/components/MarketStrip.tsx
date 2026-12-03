import type { Latest } from "@/lib/types";
import { fmtPrice, fmtSigned } from "@/lib/format";

/** Futures & cross-asset flow strip: raw reference prices and multi-day moves. */
export default function MarketStrip({ data }: { data: Latest }) {
  const { regime, markets } = data;
  const cells: { label: string; price: string; change1d: string; change20d: string }[] = [
    { label: "DXY", price: regime.dxy_close.toFixed(2), change1d: "—", change20d: fmtSigned(regime.dxy_change_20d_pct, 2) },
    { label: "VIX", price: regime.vix.toFixed(2), change1d: "—", change20d: "—" },
    ...markets.map((m) => ({
      label: m.symbol,
      price: fmtPrice(m.price),
      change1d: fmtSigned(m.change_pct_1d, 2),
      change20d: fmtSigned(m.change_pct_20d, 2),
    })),
  ];

  return (
    <section className="panel mt-2.5 p-3">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-desk-text">Futures &amp; cross-asset flow · CME / intermarket</h2>
        <span className="text-2xs text-desk-dim">
          ATR {regime.atr_state} · {regime.atr14.toFixed(2)} · regime {regime.label}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {cells.map((cell) => (
          <div key={cell.label} className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
            <div className="label">{cell.label}</div>
            <div className="num mt-0.5 text-base text-desk-text">{cell.price}</div>
            <div className="num mt-0.5 flex items-center justify-between text-2xs text-desk-dim">
              <span>1d {cell.change1d}</span>
              <span>20d {cell.change20d}</span>
            </div>
          </div>
        ))}
      </div>
      <p className="mt-2 text-2xs text-desk-dim">
        Raw reference data only. Open interest / volume feeds are an extension point (not present in this pipeline).
      </p>
    </section>
  );
}
