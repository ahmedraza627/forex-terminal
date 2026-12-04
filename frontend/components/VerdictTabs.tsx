"use client";

import { useMemo, useState } from "react";
import type { Verdict } from "@/lib/types";

const GROUPS: { label: string; symbols: string[] }[] = [
  { label: "ALL VERDICTS", symbols: [] },
  { label: "FOREX (7)", symbols: ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"] },
  { label: "COMMODITIES (5)", symbols: ["XAUUSD", "XAGUSD", "CL", "NG", "HG"] },
  { label: "INDICES (3)", symbols: ["NAS100", "SP500", "UK100"] },
  { label: "CRYPTO (2)", symbols: ["BTCUSD", "ETHUSD"] },
];

export default function VerdictTabs({ verdicts }: { verdicts: Verdict[] }) {
  const [active, setActive] = useState(0);
  const filtered = useMemo(() => {
    const symbols = GROUPS[active].symbols;
    if (symbols.length === 0) return verdicts;
    return verdicts.filter((v) => symbols.includes(v.symbol));
  }, [active, verdicts]);

  return (
    <section className="mt-3">
      <div className="flex flex-wrap gap-1.5">
        {GROUPS.map((group, index) => (
          <button
            key={group.label}
            onClick={() => setActive(index)}
            className={`chip cursor-pointer transition ${
              active === index
                ? "border-info/40 bg-info/10 text-info"
                : "border-desk-soft text-desk-muted hover:text-desk-text"
            }`}
          >
            {group.label}
          </button>
        ))}
      </div>
      <div className="panel mt-2 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-desk-line text-left text-desk-dim">
              <th className="px-3 py-2">Asset</th>
              <th className="px-3 py-2">Score</th>
              <th className="px-3 py-2">Final Signal</th>
              <th className="px-3 py-2">Reason</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((v) => (
              <tr key={v.symbol} className="border-b border-desk-line/60">
                <td className="px-3 py-2 font-semibold text-desk-text">{v.pair}</td>
                <td className="px-3 py-2 num">{v.score > 0 ? `+${v.score}` : v.score}</td>
                <td className="px-3 py-2">{v.verdict}</td>
                <td className="px-3 py-2 text-desk-muted">{v.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}