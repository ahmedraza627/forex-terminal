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

function moodTone(label: string): string {
  if (label === "USD STRONG") return "border-info/40 bg-info/5 text-info";
  if (label === "USD WEAK") return "border-warn/40 bg-warn/5 text-warn";
  return "border-desk-soft bg-white/[0.02] text-desk-muted";
}

function cutLabel(cutAtUtc: string, now: Date | null): string {
  if (!now) return "cut —";
  const target = new Date(cutAtUtc).getTime();
  if (Number.isNaN(target)) return "cut —";
  const minutes = Math.round((target - now.getTime()) / 60000);
  if (minutes <= 0) return "cut passed";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h > 0 ? `cut ${h}h ${String(m).padStart(2, "0")}m` : `cut ${m}m`;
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
  const cutPassed = data.option_cut.status === "EXPIRED";

  return (
    <header className="sticky top-0 z-30 border-b border-desk-line bg-desk-bg/95 backdrop-blur">
      <div className="mx-auto flex w-full max-w-[1500px] flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2">
        <h1 className="text-[13px] font-semibold uppercase tracking-[0.16em] text-desk-text">
          PURE FOREX INSTITUTIONAL TERMINAL
        </h1>

        <span className={`chip ${moodTone(data.mood.label)}`} title="Average USD bias across all eight assets">
          {data.mood.label}
          <span className="num">{data.mood.usd_score > 0 ? "+" : ""}{data.mood.usd_score.toFixed(2)}</span>
        </span>

        <span className="chip border-desk-soft text-desk-muted">
          NY <span className="num text-desk-text" suppressHydrationWarning>{now ? nyClock(now) : "—"}</span>
        </span>
        <span className="chip border-desk-soft text-desk-muted">
          PKT <span className="num text-desk-text" suppressHydrationWarning>{now ? pktClock(now) : data.server_clock_pkt}</span>
        </span>
        <span className={`chip ${sessionTone[session] ?? sessionTone["OFF-HOURS"]}`}>{session}</span>

        <span
          className={`chip ${
            cutPassed ? "border-warn/30 bg-warn/5 text-warn" : "border-info/30 bg-info/5 text-info"
          }`}
          title={data.option_cut.label}
        >
          {cutPassed ? "NY CUT EXPIRED" : "NY CUT LIVE"}
          <span className="num">{cutPassed ? "passed" : cutLabel(data.option_cut.at_utc, now)}</span>
        </span>

        <span
          className={`chip ${
            fresh ? "border-long/30 bg-long/5 text-long" : "border-warn/30 bg-warn/5 text-warn"
          }`}
          title={stale.map((source) => `${source.name} ${source.status} (${source.age_days ?? "?"}d)`).join(" · ")}
        >
          {fresh ? `Snapshot ${data.generated_at_pkt}` : `Stale feed · ${stale.length}`}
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
