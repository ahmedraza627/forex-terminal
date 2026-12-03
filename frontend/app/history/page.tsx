import Link from "next/link";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import type { HistoryEntry } from "@/lib/types";
import { getHistory } from "@/lib/data";
import { scoreTone, verdictTone } from "@/lib/format";

export const dynamic = "force-static";

export const metadata: Metadata = {
  title: "Snapshot archive · Pure Forex Institutional Terminal",
  description: "Append-only archive of every 5-box snapshot and its post-snapshot follow-through.",
};

function MiniBox({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="rounded border border-desk-line bg-white/[0.015] p-2">
      <div className="label">{label}</div>
      <div className="mt-1 space-y-0.5">{children}</div>
    </div>
  );
}

function SessionCard({ entry }: { entry: HistoryEntry }) {
  const { boxes } = entry;

  return (
    <article className="panel p-3">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="num text-xs text-desk-text">{entry.session_date}</span>
          <span className="chip border-desk-soft text-desk-muted">{entry.session_label}</span>
          {entry.mood ? (
            <span className="chip border-info/30 bg-info/5 text-info">
              {entry.mood.label}
              <span className="num">
                {entry.mood.usd_score > 0 ? "+" : ""}
                {entry.mood.usd_score.toFixed(2)}
              </span>
            </span>
          ) : null}
          <span
            className={`chip ${
              entry.freshness.status === "OK"
                ? "border-long/30 bg-long/5 text-long"
                : "border-warn/30 bg-warn/5 text-warn"
            }`}
          >
            {entry.freshness.status}
          </span>
        </div>
        <span className="num text-2xs text-desk-dim">{entry.generated_at_pkt}</span>
      </header>

      <div className="mt-2 grid grid-cols-2 gap-1.5 lg:grid-cols-5">
        <MiniBox label="1 · Rate gap">
          {boxes.rate_gap.rows.slice(0, 4).map((row) => (
            <div key={row.symbol} className="num flex justify-between gap-1 text-2xs">
              <span className="text-desk-muted">{row.pair}</span>
              <span className="text-desk-text">
                {row.spread === null ? "—" : `${row.spread > 0 ? "+" : ""}${row.spread.toFixed(2)}%`}
              </span>
            </div>
          ))}
        </MiniBox>

        <MiniBox label="2 · COT 52w index">
          {boxes.positioning.rows.slice(0, 4).map((row) => (
            <div key={row.symbol} className="num flex justify-between gap-1 text-2xs">
              <span className="text-desk-muted">{row.pair}</span>
              <span className="text-desk-text">
                {row.cot_index === null ? "—" : `${row.cot_index.toFixed(0)}%`}
              </span>
            </div>
          ))}
        </MiniBox>

        <MiniBox label="3 · Money flow">
          {boxes.money_flow.rows.slice(0, 4).map((row) => (
            <div key={row.symbol} className="num flex justify-between gap-1 text-2xs">
              <span className="text-desk-muted">{row.pair}</span>
              <span className={row.verdict === "REAL" ? "text-long" : row.verdict === "FAKE" ? "text-short" : "text-desk-dim"}>
                {row.verdict}
              </span>
            </div>
          ))}
        </MiniBox>

        <MiniBox label="4 · Option magnets">
          {boxes.option_magnets.rows.slice(0, 4).map((row) => (
            <div key={row.symbol} className="num flex justify-between gap-1 text-2xs">
              <span className="text-desk-muted">{row.pair}</span>
              <span className="truncate text-desk-text">
                {row.magnets && row.magnets.length > 0
                  ? row.magnets.map((strike) => strike.strike).join(" · ")
                  : "—"}
              </span>
            </div>
          ))}
        </MiniBox>

        <MiniBox label="5 · Score / verdict">
          {boxes.expected_range.rows.slice(0, 4).map((row) => (
            <div key={row.symbol} className="num flex justify-between gap-1 text-2xs">
              <span className="text-desk-muted">{row.pair}</span>
              <span className={scoreTone(row.score)}>
                {row.score > 0 ? "+" : ""}
                {row.score}
                <span className={`ml-1 chip ${verdictTone(row.verdict)}`}>{row.verdict.replace(" / WAIT", "")}</span>
              </span>
            </div>
          ))}
        </MiniBox>
      </div>

      {entry.verdicts && entry.verdicts.length > 0 ? (
        <div className="mt-2 flex flex-wrap gap-1">
          {entry.verdicts.map((item) => (
            <span key={item.symbol} className={`chip ${verdictTone(item.verdict)}`}>
              <span className="num text-desk-text">{item.pair}</span>
              {item.verdict}
              <span className="num">
                {item.score > 0 ? "+" : ""}
                {item.score}
              </span>
            </span>
          ))}
        </div>
      ) : null}

      {entry.follow_through ? (
        <div className="mt-2 rounded border border-desk-line bg-desk-raised/40 p-2">
          <div className="flex items-baseline justify-between">
            <span className="text-2xs font-semibold text-desk-text">Post-snapshot follow-through</span>
            <span className="num text-2xs text-desk-dim">vs {entry.follow_through.next_session_date}</span>
          </div>
          <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-0.5 sm:grid-cols-4">
            {entry.follow_through.markets.map((row) => (
              <div key={row.symbol} className="num flex justify-between text-2xs">
                <span className="text-desk-muted">{row.symbol}</span>
                <span className={(row.change_pct ?? 0) >= 0 ? "text-long" : "text-short"}>
                  {row.change_pct === null ? "—" : `${row.change_pct >= 0 ? "+" : ""}${row.change_pct.toFixed(2)}%`}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="mt-2 text-2xs text-desk-dim">Post-snapshot follow-through pending the next session.</div>
      )}
    </article>
  );
}

export default function HistoryPage() {
  const history = getHistory();
  const ordered = [...history].sort((a, b) => (a.session_date < b.session_date ? 1 : -1));

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-desk-line bg-desk-bg/95 backdrop-blur">
        <div className="mx-auto flex w-full max-w-[1500px] flex-wrap items-center gap-3 px-4 py-2">
          <Link
            href="/"
            className="chip border-desk-soft text-desk-muted transition hover:border-info/40 hover:text-info"
          >
            ← Terminal
          </Link>
          <div>
            <h1 className="text-[13px] font-semibold uppercase tracking-[0.16em] text-desk-text">Snapshot archive</h1>
            <div className="text-2xs text-desk-dim">5-box history · verdict audit · post-snapshot follow-through</div>
          </div>
          <span className="num ml-auto text-2xs text-desk-dim">
            {ordered.length} session{ordered.length === 1 ? "" : "s"} · append-only
          </span>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1500px] px-4 pb-6 pt-2">
        {ordered.length === 0 ? (
          <div className="panel p-5 text-sm text-desk-muted">
            No sessions recorded yet. Run{" "}
            <span className="num text-desk-text">python backend/scripts/process_fx_session.py</span>.
          </div>
        ) : (
          <section className="space-y-2">
            {ordered.map((entry) => (
              <SessionCard key={`${entry.session_date}-${entry.generated_at_pkt}`} entry={entry} />
            ))}
          </section>
        )}

        <footer className="mt-3 border-t border-desk-line pt-2 text-2xs text-desk-dim">
          Raw snapshots persisted in <span className="num">backend/fx_history.db</span>.
        </footer>
      </main>
    </div>
  );
}
