"use client";

export type StrikeInput = {
  strike: number;
  notional_b: number | null;
  contracts?: number | null;
};
export type PairOverride = { iv_pct?: number | null; strikes?: StrikeInput[] };
export type ManualOverrides = { pairs: Record<string, PairOverride> };

const KEY = "fx-term:manual-inputs:v1";
const EVENT = "fx-term:manual-inputs-changed";
const EMPTY: ManualOverrides = { pairs: {} };

export function loadOverrides(): ManualOverrides {
  if (typeof window === "undefined") return EMPTY;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return EMPTY;
    const parsed = JSON.parse(raw) as ManualOverrides;
    return parsed && typeof parsed === "object" && parsed.pairs ? parsed : EMPTY;
  } catch {
    return EMPTY;
  }
}

export function saveOverrides(overrides: ManualOverrides): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(KEY, JSON.stringify(overrides));
  window.dispatchEvent(new Event(EVENT));
}

export function clearOverrides(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(EVENT));
}

export function subscribeOverrides(callback: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => callback();
  window.addEventListener(EVENT, handler);
  window.addEventListener("storage", handler);
  return () => {
    window.removeEventListener(EVENT, handler);
    window.removeEventListener("storage", handler);
  };
}

/** Parse pasted "1.0820 1.8" (or "1.0820 3200" contracts) lines. */
export function parseStrikes(text: string): StrikeInput[] {
  const rows: StrikeInput[] = [];
  for (const chunk of text.replace(/;/g, "\n").replace(/,/g, "\n").split("\n")) {
    const parts = chunk.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) continue;
    const strike = Number(parts[0].replace(/\$/g, ""));
    if (!Number.isFinite(strike) || strike <= 0) continue;
    let notional: number | null = null;
    let contracts: number | null = null;
    if (parts[1]) {
      const cleaned = parts[1].replace(/[$bB]/g, "").replace(/bn/i, "");
      const value = Number(cleaned);
      if (Number.isFinite(value)) {
        if (value >= 1000) contracts = value;
        else notional = value;
      }
    }
    rows.push({ strike, notional_b: notional, contracts });
  }
  rows.sort((a, b) => a.strike - b.strike);
  return rows;
}

export function formatStrikes(strikes: StrikeInput[]): string {
  return strikes
    .map((row) => {
      if (row.notional_b !== null && row.notional_b !== undefined) return `${row.strike} ${row.notional_b}`;
      if (row.contracts !== null && row.contracts !== undefined) return `${row.strike} ${row.contracts}`;
      return `${row.strike}`;
    })
    .join("\n");
}
