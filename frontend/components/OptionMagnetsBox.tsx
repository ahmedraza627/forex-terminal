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

const ACTIVE_MIN = 15;
const ACTIVE_MAX = 40;
const WALL_B = 2.0;

function tagFor(
  strike: StrikeRow,
  qualified: boolean,
  expired: boolean,
): string {
  if (expired) return "EXPIRED";
  if (!qualified) return "IGNORED";
  if (strike.notional_b !== null && strike.notional_b >= WALL_B) return "GAMMA WALL";
  const abs = Math.abs(strike.distance_pips ?? 0);
  if (abs >= ACTIVE_MIN && abs <= ACTIVE_MAX) return "ACTIVE MAGNET";
  return "WATCH";
}

function tagTone(tag: string): string {
  if (tag === "ACTIVE MAGNET") return "border-info/40 bg-info/5 text-info";
  if (tag === "GAMMA WALL") return "border-warn/40 bg-warn/5 text-warn";
  if (tag === "EXPIRED") return "border-short/30 bg-short/5 text-short";
  if (tag === "WATCH") return "border-desk-soft bg-white/[0.02] text-desk-muted";
  return "border-desk-line bg-desk-raised/40 text-desk-dim";
}

export default function OptionMagnetsBox({ data }: { data: Latest }) {
  const box = data.boxes.option_magnets;
  const [overrides, setOverrides] = useState<ManualOverrides>({ pairs: {} });
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>({});
  const expired = box.cut_status === "EXPIRED";

  useEffect(() => {
    setOverrides(loadOverrides());
    return subscribeOverrides(() => setOverrides(loadOverrides()));
  }, []);

  const rows = useMemo(
    () =>
      box.rows.map((row) => {
        const override = overrides.pairs[row.symbol];
        let strikes: StrikeRow[] = row.strikes;
        if (override?.strikes) {
          strikes = override.strikes.map((strike) => {
            const distance =
              row.spot === null ? null : Math.round((strike.strike - row.spot) / row.pip_size);
            const abs = distance === null ? null : Math.abs(distance);
            const sizeOk =
              (strike.notional_b !== null && strike.notional_b >= 1) ||
              (strike.contracts != null && strike.contracts >= 2500);
            const qualified = Boolean(sizeOk && abs !== null && abs <= row.max_distance);
            const item: StrikeRow = {
              strike: strike.strike,
              notional_b: strike.notional_b,
              contracts: strike.contracts ?? null,
              distance_pips: distance,
              size_ok: sizeOk,
              distance_ok: abs !== null && abs <= row.max_distance,
              qualified,
              unit: row.unit,
            };
            item.tag = tagFor(item, qualified, expired);
            return item;
          });
        }
        return {
          ...row,
          strikes,
          magnets: strikes.filter((strike) => strike.qualified && !expired),
          magnet_count: strikes.filter((strike) => strike.qualified && !expired).length,
        };
      }),
    [box.rows, overrides, expired],
  );

  function startEdit() {
    const next: Draft = {};
    for (const row of rows) {
      next[row.symbol] = {
        iv: row.iv_pct === null ? "" : String(row.iv_pct),
        text: formatStrikes(
          row.strikes.map((strike) => ({
            strike: strike.strike,
            notional_b: strike.notional_b,
            contracts: strike.contracts ?? null,
          })),
        ),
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
      if (strikes.length === 0 && iv === null) continue;
      pairs[row.symbol] = { iv_pct: iv !== null && Number.isFinite(iv) ? iv : null, strikes };
    }
    saveOverrides({ pairs });
    setOpen(false);
  }

  function reset() {
    clearOverrides();
    setOpen(false);
  }

  const totalMagnets = rows.reduce((sum, row) => sum + row.magnet_count, 0);

  return (
    <>
      <BoxFrame
        index={box.index}
        title={box.title}
        subtitle={box.subtitle}
        aside={
          <span className={`chip ${expired ? "border-short/30 bg-short/5 text-short" : "border-info/30 bg-info/5 text-info"}`}>
            {box.cut_status}
          </span>
        }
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
        {expired || totalMagnets === 0 ? (
          <p className="text-2xs text-desk-dim">
            {expired
              ? "No live strikes — NY cut passed (10:00 NY). Paste strikes for the next session."
              : "No live strikes yet — paste today's $1B+ strikes (Quick edit)."}
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
            {rows.map((row) => (
              <div key={row.symbol} className="rounded border border-desk-line bg-white/[0.015] px-2 py-1">
                <div className="flex items-baseline justify-between gap-1">
                  <span className="num text-2xs font-semibold text-desk-text">{row.pair}</span>
                  <span className="num text-2xs text-desk-dim">
                    {row.spot ?? "—"} · {row.magnet_count} live
                  </span>
                </div>
                {row.magnets.length === 0 ? (
                  <span className="mt-0.5 text-2xs text-desk-dim">—</span>
                ) : (
                  <div className="mt-0.5 flex flex-wrap gap-1">
                    {row.magnets.map((strike) => (
                      <span
                        key={`${strike.strike}-${strike.tag}`}
                        className={`chip ${tagTone(strike.tag ?? "")}`}
                        title={`${strike.tag} · ${strike.notional_b !== null ? `$${strike.notional_b}B` : `${strike.contracts} contracts`}`}
                      >
                        <span className="num text-desk-text">{strike.strike}</span>
                        <span className="num">
                          {strike.distance_pips === null
                            ? ""
                            : `${strike.distance_pips > 0 ? "+" : ""}${strike.distance_pips}${row.unit === "pts" ? "pt" : "p"}`}
                        </span>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
        <p className="mt-1 text-2xs text-desk-dim">
          {totalMagnets} active · $1B+ / 2,500+ contracts · within 80 pips or 1.5× range · cut 10:00 NY.
        </p>
      </BoxFrame>

      {open ? (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4">
          <div className="panel mt-10 w-full max-w-3xl p-4">
            <div className="flex items-baseline justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-desk-text">Option magnets &amp; IV</h2>
                <p className="mt-0.5 text-2xs text-desk-dim">
                  One per line: <span className="num">1.0820 1.8</span> ($B notional) or{" "}
                  <span className="num">1.0820 3200</span> (contracts). Saved in this browser only.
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
              <button type="button" onClick={commit} className="chip border-info/40 bg-info/5 text-info">
                Save
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
