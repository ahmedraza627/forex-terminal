"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Latest } from "@/lib/types";
import { pktClock } from "@/lib/session";

const sessionTone: Record<string, string> = {
  ASIAN: "text-info border-info/30 bg-info/5",
  LONDON: "text-warn border-warn/30 bg-warn/5",
  "NEW YORK": "text-long border-long/30 bg-long/5",
  "OFF-HOURS": "text-desk-muted border-desk-soft bg-white/[0.02]",
};

function nyClock(now: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "America/New_York",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(now);
}

function sessionNow(now: Date): string {
  const pkt = new Date(now.getTime() + 5 * 60 * 60 * 1000);
  const minutes = pkt.getUTCHours() * 60 + pkt.getUTCMinutes();
  if (minutes >= 5 * 60 && minutes < 12 * 60) return "ASIAN";
  if (minutes >= 12 * 60 && minutes < 17 * 60) return "LONDON";
  if (minutes >= 17 * 60 && minutes < 20 * 60) return "NEW YORK";
  return "OFF-HOURS";
}

export default function TerminalHeader({ data }: { data: Latest }) {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    setNow(new Date());
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const session = now ? sessionNow(now) : data.session_label;
  const fresh = data.freshness.status === "OK";
  const stale = data.freshness.sources.filter((source) => source.status !== "OK");

  return (
    <header className="sticky top-0 z-30 border-b border-desk-line bg-desk-bg/95 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1500px] flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2">
        <h1 className="text-[13px] font-semibold uppercase tracking-[0.16em] text-desk-text">
          PURE FOREX INSTITUTIONAL TERMINAL
        </h1>

        <span className="chip border-desk-soft text-desk-muted">
          NY <span className="num text-desk-text" suppressHydrationWarning>{now ? nyClock(now) : "—"}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          PKT <span className="num text-desk-text" suppressHydrationWarning>{now ? pktClock(now) : data.server_clock_pkt}</span>
        </span>
        <span className={`chip ${sessionTone[session] ?? sessionTone["OFF-HOURS"]}`}>{session}</span>

        <span
          className={`chip ${
            fresh ? "border-long/30 bg-long/5 text-long" : "border-warn/30 bg-warn/5 text-warn"
          }`}
          title={stale.map((source) => `${source.name} ${source.status} (${source.age_days ?? "?"}d)`).join(" · ")}
        >
          {fresh ? "Data live" : `Data stale · ${stale.length}`}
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
    </header>
  );
}
