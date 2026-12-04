"use client";

import { useEffect, useState } from "react";
import type { Latest } from "@/lib/types";
import BoxFrame from "./BoxFrame";
import { loadOverrides, subscribeOverrides } from "@/lib/local-inputs";
import { scoreTone, verdictTone } from "@/lib/format";

const DIVISOR = 15.8745;

function verdictFor(score: number): string {
  if (score >= 7) return "STRONG BUY";
  if (score >= 4) return "MILD BUY";
  if (score >= -3) return "NO TRADE / WAIT";
  if (score >= -6) return "MILD SELL";
  return "STRONG SELL";
}

function guardFor(used: number | null): { label: string; tone: string } {
  if (used === null) return { label: "NO RANGE DATA", tone: "border-desk-soft text-desk-dim" };
  if (used >= 0.85) return { label: "RANGE EXHAUSTED — DO NOT CHASE", tone: "border-short/40 bg-short/5 text-short" };
  if (used <= 0.35) return { label: "PLENTY OF ROOM", tone: "border-long/30 bg-long/5 text-long" };
  return { label: "NORMAL", tone: "border-desk-soft text-desk-muted" };
}

export default function ExpectedRangeBox({ data }: { data: Latest }) {
  const box = data.boxes.expected_range;
  const [ivOverrides, setIvOverrides] = useState<Record<string, number | null>>({});

  useEffect(() => {
    const sync = () => {
      const overrides = loadOverrides();
      const next: Record<string, number | null> = {};
      for (const [symbol, entry] of Object.entries(overrides.pairs)) {
        next[symbol] = typeof entry.iv_pct === "number" ? entry.iv_pct : null;
      }
      setIvOverrides(next);
    };
    sync();
    return subscribeOverrides(sync);
  }, []);

  return (
    <BoxFrame
      index={box.index}
      title={box.title}
      subtitle={box.subtitle}
      className="lg:col-span-2"
      aside={<span className="text-2xs text-desk-dim">weighted −10 … +10</span>}
    >
      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
        {box.rows.map((row) => {
          const overrideIv = ivOverrides[row.symbol];
          const hasOverride = typeof overrideIv === "number";
          const iv = hasOverride ? overrideIv : row.iv_pct;
          const source = hasOverride ? "IV" : row.iv_source;

          let units = row.move_units;
          let low = row.low;
          let high = row.high;
          if (hasOverride && row.spot !== null) {
            const move = (row.spot * (overrideIv / 100)) / DIVISOR;
            units = Math.round(move / row.pip_size);
            low = Number((row.spot - move).toFixed(row.decimals));
            high = Number((row.spot + move).toFixed(row.decimals));
          }

          const used =
            row.intraday_units !== null && units
              ? Number((row.intraday_units / units).toFixed(3))
              : null;
          const guard = guardFor(used);
          const components = row.components || {};
          const rawScore = Object.values(components).reduce((sum, value) => sum + (value ?? 0), 0);
          let score = Math.max(-10, Math.min(10, rawScore));
          if (used !== null && used >= 0.85 && score !== 0) {
            score = Math.sign(score) * Math.min(Math.abs(score), 3);
          }
          const verdict = hasOverride ? verdictFor(score) : row.verdict;
          const standAside = verdict === "NO TRADE / WAIT" || guard.tone === "exhausted";

          return (
            <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2.5 py-1.5">
              <div className="flex items-baseline justify-between gap-1">
                <span className="num text-xs font-semibold text-desk-text">{row.pair}</span>
                {standAside ? (
                  <span className="chip border-short/50 bg-short/10 text-short font-semibold">DO NOT TRADE / STAND ASIDE</span>
                ) : (
                  <span className={`chip ${verdictTone(verdict)}`}>{verdict}</span>
                )}
              </div>

              <div className="mt-1 flex items-baseline justify-between">
                <span className="num text-sm text-desk-text">
                  ±{units ?? "—"} <span className="text-2xs text-desk-dim">{row.unit}</span>
                </span>
                <span className={`num text-sm font-semibold ${scoreTone(score)}`}>
                  {score > 0 ? "+" : ""}
                  {score}
                </span>
              </div>

              <div className="num mt-0.5 text-2xs text-desk-dim">
                {low ?? "—"} – {high ?? "—"}
              </div>

              <div className="mt-1.5">
                <span className={`chip ${guard.tone}`} title={`intraday ${row.intraday_units ?? "—"} ${row.unit}`}>
                  {guard.label}
                </span>
              </div>

              <div className="mt-1 num text-2xs text-desk-dim">
                {iv === null ? "no vol" : `${iv.toFixed(1)}%`}
                <span className={`ml-1 chip ${source === "IV" ? "border-info/30 text-info" : "border-desk-soft text-desk-dim"}`}>
                  {source ?? "—"}
                </span>
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-2xs text-desk-dim">
        <span>Weights: rate gap ±3 · banks ±2 · flow ±3 · magnets ±2.</span>
        <span>IV rows use your pasted implied vol; Est rows use 20-day realised volatility.</span>
      </p>
    </BoxFrame>
  );
}
