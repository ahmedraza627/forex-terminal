import MacroStrip from "@/components/MacroStrip";
import PriorityBrief from "@/components/PriorityBrief";
import CotPanel from "@/components/CotPanel";
import MarketStrip from "@/components/MarketStrip";
import TopStatusBar from "@/components/TopStatusBar";
import { dataStatusTone, getLatest } from "@/lib/data";

export const dynamic = "force-static";

function EmptyState() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[760px] flex-col justify-center px-6 py-16">
      <div className="panel p-6">
        <div className="label">Snapshot missing</div>
        <h1 className="mt-1 text-lg font-semibold text-desk-text">No session snapshot found</h1>
        <p className="mt-2 text-sm leading-relaxed text-desk-muted">
          The terminal reads <span className="num text-desk-text">frontend/public/data/latest.json</span>. Generate it
          from the backend pipeline:
        </p>
        <pre className="mt-3 overflow-x-auto rounded border border-desk-line bg-desk-raised p-3 text-xs text-desk-text">
          <code>{`cd backend
python scripts/sync_macro_yields.py
python scripts/sync_cftc_cot.py
python scripts/sync_intermarket.py
python scripts/process_fx_session.py`}</code>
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
      <TopStatusBar data={data} />

      <main className="mx-auto w-full max-w-[1280px] px-4 pb-8 pt-1">
        <PriorityBrief data={data} />
        <MacroStrip data={data} />
        <CotPanel data={data} />
        <MarketStrip data={data} />

        <footer className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-desk-line pt-2 text-2xs text-desk-dim">
          <span className="flex flex-wrap items-center gap-1.5">
            <span>Data</span>
            {Object.entries(data.data_status).map(([key, status]) => (
              <span key={key} className={`chip ${dataStatusTone(status)}`}>
                {key} <span className="num">{status}</span>
              </span>
            ))}
            <span className="ml-1">
              · snapshot <span className="num text-desk-muted">{data.generated_at_pkt}</span>
            </span>
          </span>
          <span className="num">
            {data.macro.source ?? "FRED"} · macro {data.macro.label} · COT {data.cot.label} · intermarket {data.regime.label}
          </span>
        </footer>
      </main>
    </div>
  );
}
