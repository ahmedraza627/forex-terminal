import fs from "node:fs";
import path from "node:path";
import type { HistoryEntry, Latest } from "./types";

export * from "./format";

const DATA_DIR = path.join(process.cwd(), "public", "data");

function readJson<T>(file: string): T | null {
  try {
    return JSON.parse(fs.readFileSync(path.join(DATA_DIR, file), "utf8")) as T;
  } catch {
    return null;
  }
}

export function getLatest(): Latest | null {
  return readJson<Latest>("latest.json");
}

export function getHistory(): HistoryEntry[] {
  return readJson<HistoryEntry[]>("history.json") ?? [];
}
