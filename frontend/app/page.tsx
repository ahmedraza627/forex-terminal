import MoneyFlowBox from "@/components/MoneyFlowBox";
import PositioningBox from "@/components/PositioningBox";
import RateGapBox from "@/components/RateGapBox";
import TerminalHeader from "@/components/TerminalHeader";
import VerdictTabs from "@/components/VerdictTabs";
import { getLatest } from "@/lib/data";

export const dynamic = "force-static";

function EmptyState() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[720px] flex-col justify-center px-6 py-16">
      <div className="panel p-6">
        <div className="label">Snapshot missing</div>
        <h1 className="mt-1 text-lg font-semibold text-desk-text">No session snapshot found</h1>
        <p className="mt-2 text-sm leading-relaxed text-desk-muted">
          Generate <span className="num text-desk-text">frontend/public/data/latest.json</span> from the backend:
        </p>
        <pre className="mt-3 overflow-x-auto rounded border border-desk-line bg-desk-raised p-3 text-xs text-desk-text">
          <code>{`cd backend\npython scripts/process_fx_session.py`}</code>
        </pre>
      </div>
    </main>
  );
}

export default function DeskPage() {
  const data = getLatest();
  if (!data) return <EmptyState />;

  return (
    <div className="min-h-screen">
      <TerminalHeader data={data} />

      <main className="mx-auto w-full max-w-[1500px] px-4 pb-5 pt-2">
        <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
          <RateGapBox data={data} />
          <PositioningBox data={data} />
          <MoneyFlowBox data={data} />
        </div>

        <p className="mt-2 text-2xs text-desk-dim">
          Rate gap: 2Y base-minus-quote spread and 5-day shift. Positioning: 52-week COT index (inverted for USD/JPY, USD/CAD, USD/CHF). Money flow: price x open interest x volume quadrant.
        </p>

        <VerdictTabs verdicts={data.verdicts} />

        <footer className="mt-2 flex flex-wrap items-center justify-between gap-1.5 border-t border-desk-line pt-1.5 text-2xs text-desk-dim">
          <span className="flex flex-wrap items-center gap-1.5">
            {data.freshness.sources.map((source) => (
              <span
                key={source.name}
                className={`chip ${
                  source.status === "OK"
                    ? "border-long/30 bg-long/5 text-long"
                    : "border-warn/30 bg-warn/5 text-warn"
                }`}
              >
                {source.name} <span className="num">{source.status}</span>
                {source.as_of ? <span className="num text-desk-dim">{source.as_of}</span> : null}
              </span>
            ))}
          </span>
          <span className="num">
            snapshot {data.generated_at_pkt} · FRED / CFTC / Yahoo · manual inputs tagged MANUAL
          </span>
        </footer>
      </main>
    </div>
  );
}
