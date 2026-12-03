import type { HistoryEntry, Latest, PriorityBrief } from "@/lib/types";

function briefOf(data: Latest | HistoryEntry): PriorityBrief | undefined {
  return data.priority_brief;
}

export default function PriorityBrief({ data }: { data: Latest | HistoryEntry }) {
  const brief = briefOf(data);
  const focus = brief?.focus_priority ?? [];
  const shortTerm = brief?.short_term ?? brief?.short ?? brief?.short_term_summary;
  const mediumTerm = brief?.medium_term ?? brief?.medium ?? brief?.medium_term_summary;
  const longTerm = brief?.long_term ?? brief?.long ?? brief?.long_term_summary;

  return (
    <section className="panel mt-2.5 p-3">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-desk-text">Priority &amp; timeframe brief</h2>
        <span className="text-2xs text-desk-dim">
          Plain-English read of the current snapshot
        </span>
      </div>

      {focus.length > 0 ? (
        <div className="mb-3">
          <div className="label mb-1">Focus priority</div>
          <ol className="space-y-1.5">
            {focus.slice(0, 5).map((item) => (
              <li key={`${item.rank}-${item.symbol}`} className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="num text-xs font-semibold text-desk-text">
                    {item.rank}. {item.symbol}
                  </span>
                  {item.move_1d_pct !== null && item.move_1d_pct !== undefined ? (
                    <span className="num text-2xs text-desk-dim">
                      1d {item.move_1d_pct >= 0 ? "+" : ""}
                      {item.move_1d_pct.toFixed(2)}%
                    </span>
                  ) : null}
                  {item.cot_extreme && item.cot_extreme !== "BALANCED" ? (
                    <span className="chip border-desk-soft text-desk-muted">
                      {item.cot_extreme}
                    </span>
                  ) : null}
                </div>
                <p className="mt-0.5 text-2xs leading-relaxed text-desk-muted">{item.why}</p>
                <p className="mt-0.5 text-2xs text-desk-dim">{item.when}</p>
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
        <div className="rounded border border-desk-line bg-white/[0.015] p-2.5">
          <div className="label">Short-term (intraday / next few sessions)</div>
          <p className="mt-1 text-2xs leading-relaxed text-desk-muted">{shortTerm ?? "—"}</p>
        </div>
        <div className="rounded border border-desk-line bg-white/[0.015] p-2.5">
          <div className="label">Medium-term (weeks)</div>
          <p className="mt-1 text-2xs leading-relaxed text-desk-muted">{mediumTerm ?? "—"}</p>
        </div>
        <div className="rounded border border-desk-line bg-white/[0.015] p-2.5">
          <div className="label">Long-term (months)</div>
          <p className="mt-1 text-2xs leading-relaxed text-desk-muted">{longTerm ?? "—"}</p>
        </div>
      </div>
    </section>
  );
}
