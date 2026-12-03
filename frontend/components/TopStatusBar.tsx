"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Latest } from "@/lib/types";
import { pktClock, pktDate, sessionFor } from "@/lib/session";

const sessionTone: Record<string, string> = {
  ASIAN: "text-info border-info/30 bg-info/5",
  "LONDON KILLZONE": "text-warn border-warn/30 bg-warn/5",
  "NY KILLZONE": "text-long border-long/30 bg-long/5",
  "OFF-HOURS": "text-desk-muted border-desk-soft bg-white/[0.02]",
};

/** Compact data-only header: session, sync status, regime reference, history link. */
export default function TopStatusBar({ data }: { data: Latest }) {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    setNow(new Date());
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const clock = now ? pktClock(now) : data.server_clock_pkt;
  const session = now ? sessionFor(now) : data.session_label;
  const dateLabel = now ? pktDate(now) : data.session_date;
  const utcClock = now ? now.toISOString().slice(11, 19) : data.generated_at_utc.slice(11, 19);

  const dxy = data.regime.dxy_alignment.replace(/^DXY\s*/, "");

  return (
    <div className="sticky top-0 z-30 border-b border-desk-line bg-desk-bg/95 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1280px] flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2">
        <span className="text-sm font-semibold tracking-wide text-desk-text">Institutional Data Terminal</span>
        <span className="num text-sm text-desk-text">{dateLabel}</span>
        <span className={`chip ${sessionTone[session] ?? sessionTone["OFF-HOURS"]}`}>{session}</span>
        <span className="num text-2xs text-desk-dim" suppressHydrationWarning>
          {clock} PKT · {utcClock} UTC
        </span>

        <span className="h-4 w-px bg-desk-line" />

        <span className="chip border-desk-soft text-desk-muted">
          FRED <span className={`num ${data.data_status.macro === "OK" ? "text-long" : "text-warn"}`}>{data.data_status.macro}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          COT <span className={`num ${data.data_status.cot === "OK" ? "text-long" : "text-warn"}`}>{data.data_status.cot}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          Market <span className={`num ${data.data_status.intermarket === "OK" ? "text-long" : "text-warn"}`}>{data.data_status.intermarket}</span>
        </span>

        <span className="chip border-desk-soft text-desk-muted">
          Regime <span className="text-desk-text">{data.regime.label}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          VIX <span className="num">{data.regime.vix.toFixed(2)}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          DXY <span className="text-desk-text">{dxy}</span>
        </span>

        <span className="ml-auto">
          <Link
            href="/history"
            className="chip border-desk-soft text-desk-muted transition hover:border-info/40 hover:text-info"
          >
            History →
          </Link>
        </span>
      </div>
    </div>
  );
}
