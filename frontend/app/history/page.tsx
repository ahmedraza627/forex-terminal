import Link from "next/link";
import PriorityBrief from "@/components/PriorityBrief";
import type { Metadata } from "next";
import type { HistoryEntry } from "@/lib/types";
import { dataStatusTone, fmtBias, fmtMoney, getHistory } from "@/lib/data";

export const dynamic = "force-static";

export const metadata: Metadata = {
  title: "Historical data log · Institutional Data Terminal",
  description: "Audited archive of macro yield, COT and intermarket/futures snapshots.",
};

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="panel px-3 py-2">
      <div className="label">{label}</div>
      <div className="num mt-0.5 text-lg leading-tight text-desk-text">{value}</div>
      <div className="mt-0.5 truncate text-2xs text-desk-dim">{note}</div>
    </div>
  );
}

function MarketRow({ row }: { row: HistoryEntry["markets"][number] }) {
  return (
    <div className="rounded border border-desk-line bg-desk-raised/60 px-2.5 py-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-desk-text">{row.symbol}</span>
        <span className="num text-sm text-desk-text">{row.price === null ? "—" : row.price}</span>
      </div>
      <div className="num mt-1 flex items-center justify-between text-2xs text-desk-dim">
        <span>1d {fmtBias(row.change_pct_1d)}%</span>
        <span>20d {fmtBias(row.change_pct_20d)}%</span>
      </div>
    </div>
  );
}

function SessionCard({ entry }: { entry: HistoryEntry }) {
  const cotMarkets = Object.values(entry.cot.markets ?? {});

  return (
    <article className="panel p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="num text-sm text-desk-text">{entry.session_date}</span>
            <span className="chip border-desk-soft text-desk-muted">{entry.session_label}</span>
            <span className="chip border-info/30 bg-info/5 text-info">{entry.regime}</span>
          </div>
          <div className="mt-1 text-2xs text-desk-dim">
            Logged {entry.generated_at_pkt} · L1 {entry.macro_bias} · L2 {entry.cot_bias}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {Object.entries(entry.data_status).map(([key, status]) => (
            <span key={key} className={`chip ${dataStatusTone(status)}`}>
              {key} <span className="num">{status}</span>
            </span>
          ))}
        </div>
      </header>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
          <div className="label">2Y</div>
          <div className="num mt-0.5 text-sm text-desk-text">{entry.macro.dgs2?.toFixed(2) ?? "—"}</div>
        </div>
        <div className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
          <div className="label">10Y</div>
          <div className="num mt-0.5 text-sm text-desk-text">{entry.macro.dgs10?.toFixed(2) ?? "—"}</div>
        </div>
        <div className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
          <div className="label">10Y − 2Y</div>
          <div className="num mt-0.5 text-sm text-desk-text">{fmtBias(entry.macro.spread_10y2y)}</div>
        </div>
        <div className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
          <div className="label">10Y chg (bp)</div>
          <div className="num mt-0.5 text-sm text-desk-text">{fmtBias(entry.macro.ten_year_chg_bp)}</div>
        </div>
      </div>

      {cotMarkets.length > 0 ? (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-2xs">
            <thead>
              <tr className="text-desk-dim">
                <th className="px-2 py-1 text-left font-medium">Market</th>
                <th className="px-2 py-1 text-right font-medium">Net</th>
                <th className="px-2 py-1 text-right font-medium">WoW</th>
                <th className="px-2 py-1 text-right font-medium">Pctile</th>
              </tr>
            </thead>
            <tbody>
              {cotMarkets.map((row) => (
                <tr key={row.market} className="border-t border-desk-line">
                  <td className="px-2 py-1 text-desk-text">{row.market}</td>
                  <td className="num px-2 py-1 text-right text-desk-text">{fmtMoney(row.noncomm_net).replace("$", "")}</td>
                  <td className={`num px-2 py-1 text-right ${row.net_change_wow >= 0 ? "text-long" : "text-short"}`}>
                    {fmtBias(row.net_change_wow)}
                  </td>
                  <td className="num px-2 py-1 text-right text-desk-muted">{row.cot_index.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {entry.markets.map((row) => (
          <MarketRow key={row.symbol} row={row} />
        ))}
      </div>

      {entry.follow_through ? (
        <div className="mt-3 rounded border border-desk-line bg-desk-raised/40 p-2.5">
          <div className="mb-1 flex items-center justify-between gap-2">
            <span className="text-2xs font-semibold text-desk-text">Post-snapshot follow-through</span>
            <span className="num text-2xs text-desk-dim">
              vs {entry.follow_through.next_session_date} · {entry.follow_through.next_generated_at_pkt ?? "—"}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-2xs">
              <thead>
                <tr className="text-desk-dim">
                  <th className="px-2 py-1 text-left font-medium">Asset</th>
                  <th className="px-2 py-1 text-right font-medium">Snapshot</th>
                  <th className="px-2 py-1 text-right font-medium">Later</th>
                  <th className="px-2 py-1 text-right font-medium">Change</th>
                </tr>
              </thead>
              <tbody>
                {entry.follow_through.markets.map((row) => (
                  <tr key={row.symbol} className="border-t border-desk-line">
                    <td className="px-2 py-1 text-desk-text">{row.symbol}</td>
                    <td className="num px-2 py-1 text-right text-desk-muted">{row.snapshot_price ?? "—"}</td>
                    <td className="num px-2 py-1 text-right text-desk-muted">{row.later_price ?? "—"}</td>
                    <td
                      className={`num px-2 py-1 text-right ${
                        (row.change_pct ?? 0) >= 0 ? "text-long" : "text-short"
                      }`}
                    >
                      {fmtBias(row.change_pct)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <footer className="divider mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 pt-2 text-2xs text-desk-dim">
        <span>
          Intermarket · DXY {entry.intermarket.dxy_close.toFixed(2)} ({fmtBias(entry.intermarket.dxy_change_20d_pct)}%) ·
          VIX {entry.intermarket.vix.toFixed(2)} · ATR {entry.intermarket.atr_state}
        </span>
        <span>Data snapshot · append-only archive</span>
      </footer>
    </article>
  );
}

export default function HistoryPage() {
  const history = getHistory();
  const ordered = [...history].sort((a, b) => (a.session_date < b.session_date ? 1 : -1));

  const totalSessions = ordered.length;
  const latest = ordered[0];

  return (
    <div className="min-h-screen">
      <div className="sticky top-0 z-30 border-b border-desk-line bg-desk-bg/90 backdrop-blur">
        <div className="mx-auto flex w-full max-w-[1500px] flex-wrap items-center justify-between gap-2 px-5 py-2">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="chip border-desk-soft text-desk-muted transition hover:border-info/40 hover:text-info"
            >
              ← Terminal
            </Link>
            <div>
              <div className="label">Historical data log</div>
              <div className="text-sm text-desk-text">Macro yields · COT · intermarket / futures snapshots</div>
            </div>
          </div>
          <span className="num text-2xs text-desk-dim">
            {totalSessions} session{totalSessions === 1 ? "" : "s"} on record · immutable append log
          </span>
        </div>
      </div>

      <main className="mx-auto w-full max-w-[1500px] px-5 pb-10 pt-4">
        <header>
          <h1 className="text-lg font-semibold tracking-tight text-desk-text">Historical data log</h1>
          <p className="mt-1 max-w-3xl text-2xs leading-relaxed text-desk-dim">
            Every processed session is appended by{" "}
            <span className="num text-desk-muted">backend/scripts/process_fx_session.py</span>. Raw institutional
            reference data only — no trade signals, prop rules, or news lockouts.
          </p>
        </header>

        <section className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
          <Stat
            label="Sessions logged"
            value={String(totalSessions)}
            note={latest ? `latest ${latest.session_date} · ${latest.session_label}` : "no sessions yet"}
          />
          <Stat
            label="Latest regime"
            value={latest?.regime ?? "—"}
            note={latest ? `VIX ${latest.intermarket.vix.toFixed(2)}` : "no sessions yet"}
          />
          <Stat
            label="Latest 10Y"
            value={latest ? (latest.macro.dgs10?.toFixed(2) ?? "—") : "—"}
            note={latest ? `2Y ${latest.macro.dgs2?.toFixed(2) ?? "—"}` : "no sessions yet"}
          />
          <Stat
            label="Latest COT USD bias"
            value={latest ? fmtBias(latest.cot.usd_bias) : "—"}
            note={latest ? `as of ${latest.cot.as_of ?? "—"}` : "no sessions yet"}
          />
        </section>

        {latest ? <PriorityBrief data={latest} /> : null}

        <div className="mt-4 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold text-desk-text">Session log</h2>
          <span className="text-2xs text-desk-dim">newest first</span>
        </div>

        {ordered.length === 0 ? (
          <div className="panel mt-2 p-6 text-sm text-desk-muted">
            No sessions recorded yet. Run{" "}
            <span className="num text-desk-text">python scripts/process_fx_session.py</span> in the backend to append
            the first snapshot.
          </div>
        ) : (
          <section className="mt-2 space-y-3">
            {ordered.map((entry) => (
              <SessionCard key={`${entry.session_date}-${entry.session_label}`} entry={entry} />
            ))}
          </section>
        )}

        <footer className="mt-4 border-t border-desk-line pt-3 text-2xs text-desk-dim">
          Ledger is append-only · raw data snapshots in <span className="num">backend/fx_history.db</span>.
        </footer>
      </main>
    </div>
  );
}
