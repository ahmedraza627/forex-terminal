import type { Latest } from "@/lib/types";
import { fmtBias, fmtMoney } from "@/lib/format";

/** Institutional positioning (CFTC COT): raw net positions, WoW changes, percentiles. */
export default function CotPanel({ data }: { data: Latest }) {
  const { cot } = data;
  const rows = Object.values(cot.markets ?? {});

  return (
    <section className="panel p-3">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-desk-text">Institutional positioning · CFTC COT</h2>
        <span className="text-2xs text-desk-dim">
          USD bias <span className="num text-desk-muted">{fmtBias(cot.usd_bias)}</span> · as of {cot.as_of ?? "—"}
        </span>
      </div>

      {rows.length === 0 ? (
        <p className="text-2xs text-desk-dim">No COT contracts cached.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-2xs">
            <thead>
              <tr className="text-desk-dim">
                <th className="px-2 py-1 text-left font-medium">Market</th>
                <th className="px-2 py-1 text-right font-medium">Non-comm net</th>
                <th className="px-2 py-1 text-right font-medium">WoW chg</th>
                <th className="px-2 py-1 text-right font-medium">Percentile</th>
                <th className="px-2 py-1 text-right font-medium">Commercial net</th>
                <th className="px-2 py-1 text-left font-medium">Extreme</th>
                <th className="px-2 py-1 text-left font-medium">Report date</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.market} className="border-t border-desk-line">
                  <td className="px-2 py-1 text-desk-text">{row.market}</td>
                  <td className="num px-2 py-1 text-right text-desk-text">{fmtMoney(row.noncomm_net).replace("$", "")}</td>
                  <td className={`num px-2 py-1 text-right ${row.net_change_wow >= 0 ? "text-long" : "text-short"}`}>
                    {fmtBias(row.net_change_wow)}
                  </td>
                  <td className="num px-2 py-1 text-right text-desk-muted">{row.cot_index.toFixed(1)}</td>
                  <td className="num px-2 py-1 text-right text-desk-muted">
                    {row.commercial_net === null || row.commercial_net === undefined
                      ? "—"
                      : fmtMoney(row.commercial_net).replace("$", "")}
                  </td>
                  <td className="px-2 py-1 text-desk-dim">{row.extreme}</td>
                  <td className="num px-2 py-1 text-desk-dim">{row.report_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-2xs text-desk-dim">
        Participant categories available in this dataset: non-commercial (speculators) and commercial. Leveraged funds /
        asset managers require the disaggregated COT feed (extension point).
      </p>
    </section>
  );
}
