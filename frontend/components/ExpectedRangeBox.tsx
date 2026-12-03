"use client";

import { useEffect, useState } from "react";
import type { Latest } from "@/lib/types";
import BoxFrame from "./BoxFrame";
import { loadOverrides, subscribeOverrides } from "@/lib/local-inputs";

const SQRT_252 = Math.sqrt(252);

function roundTo(value: number, decimals: number): number {
  return Number(value.toFixed(decimals));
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
      aside={<span className="text-2xs text-desk-dim">spot × IV ÷ √252</span>}
    >
      <div className="space-y-1">
        {box.rows.map((row) => {
          const overrideIv = ivOverrides[row.symbol];
          const iv = typeof overrideIv === "number" ? overrideIv : row.iv_pct;
          const source = typeof overrideIv === "number" ? "IV" : row.iv_source;

          let low = row.low;
          let high = row.high;
          let units = row.move_units;
          if (typeof overrideIv === "number" && row.spot !== null) {
            const move = (row.spot * (overrideIv / 100)) / SQRT_252;
            low = roundTo(row.spot - move, row.decimals);
            high = roundTo(row.spot + move, row.decimals);
            units = Math.round(move / row.pip_size);
          }

          return (
            <div
              key={row.symbol}
              className="flex items-center justify-between gap-2 rounded border border-desk-line bg-white/[0.015] px-2 py-1"
            >
              <div className="min-w-0">
                <div className="num text-2xs font-semibold text-desk-text">{row.pair}</div>
                <div className="num mt-0.5 text-2xs text-desk-dim">
                  {low ?? "—"} – {high ?? "—"}
                </div>
              </div>
              <div className="text-right">
                <div className="num text-sm text-desk-text">
                  ±{units ?? "—"} <span className="text-2xs text-desk-dim">{row.unit}</span>
                </div>
                <div className="num text-2xs text-desk-dim">
                  {iv === null ? "no vol" : `${iv.toFixed(1)}%`}
                  <span className={`ml-1 chip ${source === "IV" ? "border-info/30 text-info" : "border-desk-soft text-desk-dim"}`}>
                    {source ?? "—"}
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-1.5 text-2xs text-desk-dim">
        IV rows use your pasted implied vol; Est rows use 20-day realised volatility.
      </p>
    </BoxFrame>
  );
}
