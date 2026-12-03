export const PKT_OFFSET_MS = 5 * 60 * 60 * 1000;

export type SessionWindow = { start: number; end: number; label: string };

/** Same windows as backend/scripts/fx_config.py (minutes since 00:00 PKT). */
export const SESSIONS: SessionWindow[] = [
  { start: 5 * 60, end: 12 * 60, label: "ASIAN" },
  { start: 12 * 60, end: 17 * 60, label: "LONDON KILLZONE" },
  { start: 17 * 60, end: 20 * 60, label: "NY KILLZONE" },
  { start: 20 * 60, end: 24 * 60, label: "OFF-HOURS" },
  { start: 0, end: 5 * 60, label: "OFF-HOURS" },
];

export function pktNow(now: Date = new Date()): Date {
  return new Date(now.getTime() + PKT_OFFSET_MS);
}

export function pktClock(now: Date = new Date()): string {
  const d = pktNow(now);
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mm = String(d.getUTCMinutes()).padStart(2, "0");
  const ss = String(d.getUTCSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

export function pktDate(now: Date = new Date()): string {
  const d = pktNow(now);
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(
    d.getUTCDate(),
  ).padStart(2, "0")}`;
}

export function sessionFor(now: Date = new Date()): string {
  const d = pktNow(now);
  const minutes = d.getUTCHours() * 60 + d.getUTCMinutes();
  for (const window of SESSIONS) {
    if (minutes >= window.start && minutes < window.end) return window.label;
  }
  return "OFF-HOURS";
}

export function countdown(targetIso: string | null | undefined, now: Date = new Date()): string | null {
  if (!targetIso) return null;
  const target = new Date(targetIso).getTime();
  if (Number.isNaN(target)) return null;
  let delta = Math.round((target - now.getTime()) / 1000);
  const expired = delta < 0;
  delta = Math.abs(delta);
  const h = Math.floor(delta / 3600);
  const m = Math.floor((delta % 3600) / 60);
  const s = delta % 60;
  const body = h > 0 ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m ${String(s).padStart(2, "0")}s`;
  return expired ? null : body;
}

export function isNewsLockLive(untilUtc: string | null | undefined, now: Date = new Date()): boolean {
  if (!untilUtc) return false;
  const until = new Date(untilUtc).getTime();
  return !Number.isNaN(until) && until >= now.getTime();
}
