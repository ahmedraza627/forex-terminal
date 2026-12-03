import { PKT_OFFSET_MS } from "./session";

/** Pure formatting + tone helpers. Safe to import from client components. */

export function fmtPrice(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (Math.abs(value) >= 1000) return value.toFixed(2);
  if (Math.abs(value) >= 10) return value.toFixed(3);
  return value.toFixed(4);
}

export function fmtSigned(value: number | null | undefined, digits = 2, suffix = "%"): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}${suffix}`;
}

export function fmtMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  });
}

export function fmtBias(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export type EventTiming = {
  time_pkt?: string;
  event_time_pkt?: string;
  event_time_utc?: string;
};

export function eventTimePkt(event?: EventTiming | null): string {
  if (!event) return "—";
  const direct = event.time_pkt ?? event.event_time_pkt;
  if (typeof direct === "string" && direct.trim().length > 0) return direct.trim();
  if (event.event_time_utc) {
    const parsed = new Date(event.event_time_utc);
    if (!Number.isNaN(parsed.getTime())) {
      const pkt = new Date(parsed.getTime() + PKT_OFFSET_MS);
      const pad = (value: number) => String(value).padStart(2, "0");
      return `${pkt.getUTCFullYear()}-${pad(pkt.getUTCMonth() + 1)}-${pad(pkt.getUTCDate())} ${pad(
        pkt.getUTCHours(),
      )}:${pad(pkt.getUTCMinutes())}`;
    }
  }
  return "—";
}

export function eventStamp(event?: EventTiming | null): string {
  const raw = eventTimePkt(event);
  if (raw === "—") return "time TBC";
  const [datePart, timePart] = raw.split(" ");
  const [, month, day] = (datePart ?? "").split("-");
  const monthLabel = MONTHS[Number(month) - 1] ?? month ?? "";
  if (!day || !monthLabel) return `${raw} PKT`;
  return timePart ? `${day} ${monthLabel} · ${timePart} PKT` : `${day} ${monthLabel} PKT`;
}

export function verdictTone(verdict: string): string {
  if (verdict === "STRONG BUY") return "border-long/50 bg-long/10 text-long";
  if (verdict === "MILD BUY") return "border-long/30 bg-long/5 text-long";
  if (verdict === "STRONG SELL") return "border-short/50 bg-short/10 text-short";
  if (verdict === "MILD SELL") return "border-short/30 bg-short/5 text-short";
  return "border-desk-soft bg-white/[0.02] text-desk-muted";
}

export function scoreTone(score: number): string {
  if (score >= 4) return "text-long";
  if (score <= -4) return "text-short";
  return "text-desk-muted";
}

export function directionTone(direction: "up" | "down" | "flat"): string {
  if (direction === "up") return "text-long";
  if (direction === "down") return "text-short";
  return "text-desk-dim";
}

export function dataStatusTone(status: string): string {
  if (status === "OK") return "text-long border-long/30 bg-long/5";
  if (status === "STALE") return "text-warn border-warn/30 bg-warn/5";
  return "text-short border-short/30 bg-short/5";
}
