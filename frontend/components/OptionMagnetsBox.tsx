"use client";

import { useEffect, useMemo, useState } from "react";
import type { Latest, StrikeRow } from "@/lib/types";
import BoxFrame from "./BoxFrame";
import {
  clearOverrides,
  formatStrikes,
  loadOverrides,
  ManualOverrides,
  parseStrikes,
  saveOverrides,
  subscribeOverrides,
} from "@/lib/local-inputs";

type Draft = Record<string, { iv: string; text: string }>;

function distancePips(strike: number, spot: number | null, pip: number): number | null {
  if (spot === null || !pip) return null;
  return Math.round((strike - spot) / pip);
}

export default function OptionMagnetsBox({ data }: { data: Latest }) {
  const box = data.boxes.option_magnets;
  const [overrides, setOverrides] = useState<ManualOverrides>({ pairs: {} });
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>({});

  useEffect(() => {
    setOverrides(loadOverrides());
    return subscribeOverrides(() => setOverrides(loadOverrides()));
  }, []);

  const rows = useMemo(
    () =>
      box.rows.map((row) => {
        const override = overrides.pairs[row.symbol];
        const source: StrikeRow[] =
          override?.strikes?.map((strike) => ({
            strike: strike.strike,
            notional_b: strike.notional_b,
            distance_pips: distancePips(strike.strike, row.spot, pipOf(row.symbol)),
          })) ?? row.strikes;
        return { ...row, strikes: source, iv_pct: override?.iv_pct ?? row.iv_pct };
      }),
    [box.rows, overrides],
  );

  function pipOf(symbol: string): number {
    return symbol === "XAUUSD" ? 0.1 : symbol === "USDJPY" ? 0.01 : 0.0001;
  }

  function startEdit() {
    const next: Draft = {};
    for (const row of rows) {
      next[row.symbol] = {
        iv: row.iv_pct === null ? "" : String(row.iv_pct),
        text: formatStrikes(row.strikes.map((strike) => ({ strike: strike.strike, notional_b: strike.notional_b }))),
      };
    }
    setDraft(next);
    setOpen(true);
  }

  function commit() {
    const pairs: ManualOverrides["pairs"] = {};
    for (const row of rows) {
      const entry = draft[row.symbol];
      if (!entry) continue;
      const iv = entry.iv.trim() === "" ? null : Number(entry.iv);
      const strikes = parseStrikes(entry.text);
      if ((iv === null || Number.isFinite(iv)) && strikes.length === 0 && iv === null) continue;
      pairs[row.symbol] = {
        iv_pct: iv !== null && Number.isFinite(iv) ? iv : null,
        strikes,
      };
    }
    saveOverrides({ pairs });
    setOpen(false);
  }

  function reset() {
    clearOverrides();
    setOpen(false);
  }

  const totalStrikes = rows.reduce((sum, row) => sum + row.strikes.length, 0);

  return (
    <>
      <BoxFrame
        index={box.index}
        title={box.title}
        subtitle={box.subtitle}
        aside={<span className="text-2xs text-desk-dim">{totalStrikes} strikes</span>}
        action={
          <button
            type="button"
            onClick={startEdit}
            className="chip border-desk-soft text-desk-muted transition hover:border-info/40 hover:text-info"
          >
            Quick edit
          </button>
        }
      >
        <div className="space-y-1">
          {rows.map((row) => (
            <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2 py-1">
              <div className="flex items-baseline justify-between">
                <span className="num text-2xs font-semibold text-desk-text">{row.pair}</span>
                <span className="num text-2xs text-desk-dim">
                  spot {row.spot ?? "—"}
                  {row.iv_pct !== null ? ` · IV ${row.iv_pct.toFixed(1)}%` : ""}
                </span>
              </div>
              {row.strikes.length === 0 ? (
                <button
                  type="button"
                  onClick={startEdit}
                  className="mt-0.5 text-left text-2xs text-desk-dim underline decoration-dotted underline-offset-2 hover:text-info"
                >
                  Paste today&apos;s strikes
                </button>
              ) : (
                <div className="mt-0.5 flex flex-wrap gap-1">
                  {row.strikes.map((strike) => (
                    <span
                      key={strike.strike}
                      className="chip border-desk-soft bg-white/[0.02] text-desk-muted"
                      title={strike.distance_pips === null ? "" : `${strike.distance_pips} pips from spot`}
                    >
                      <span className="num text-desk-text">{strike.strike}</span>
                      {strike.notional_b !== null ? <span className="num">${strike.notional_b}B</span> : null}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </BoxFrame>

      {open ? (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4">
          <div className="panel mt-10 w-full max-w-3xl p-4">
            <div className="flex items-baseline justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-desk-text">Option magnets &amp; IV</h2>
                <p className="mt-0.5 text-2xs text-desk-dim">
                  One strike per line: <span className="num">1.0820 1.8</span> (strike, then $B notional). Saved in this
                  browser only.
                </p>
              </div>
              <button type="button" onClick={() => setOpen(false)} className="chip border-desk-soft text-desk-muted">
                Close
              </button>
            </div>

            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {rows.map((row) => (
                <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] p-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="num text-2xs font-semibold text-desk-text">{row.pair}</span>
                    <label className="flex items-center gap-1 text-2xs text-desk-dim">
                      IV %
                      <input
                        value={draft[row.symbol]?.iv ?? ""}
                        onChange={(event) =>
                          setDraft((prev) => ({
                            ...prev,
                            [row.symbol]: { ...prev[row.symbol], iv: event.target.value },
                          }))
                        }
                        inputMode="decimal"
                        className="field w-16 px-1.5 py-0.5 text-2xs"
                        placeholder="est"
                      />
                    </label>
                  </div>
                  <textarea
                    value={draft[row.symbol]?.text ?? ""}
                    onChange={(event) =>
                      setDraft((prev) => ({
                        ...prev,
                        [row.symbol]: { ...prev[row.symbol], text: event.target.value },
                      }))
                    }
                    rows={3}
                    spellCheck={false}
                    className="field mt-1 resize-y font-mono text-2xs"
                    placeholder={"1.0820 1.8\n1.0880 1.2"}
                  />
                </div>
              ))}
            </div>

            <div className="mt-3 flex items-center justify-end gap-2">
              <button type="button" onClick={reset} className="chip border-desk-soft text-desk-muted">
                Reset
              </button>
              <button
                type="button"
                onClick={commit}
                className="chip border-info/40 bg-info/5 text-info"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
