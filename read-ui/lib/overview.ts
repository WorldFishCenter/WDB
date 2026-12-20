/**
 * The Overview (T30): what `GET /overview` counts of the items a reader may see, and what the page
 * makes of it. Counting only: nothing here, nor on the server, calls a model.
 */

import { cachedQuery } from "./coreClient";
import type { ItemType } from "./items";
import { THIN } from "./mapData";
import type { Since } from "./review";
import type { Choice } from "./search";

/** The Overview's filters, the Library's own: a bar's count is what the Library then lists. */
export interface Filters {
  type: ItemType | "";
  since: Since;
}
export const FILTERS: Filters = { type: "", since: "any" };

export interface Counts {
  total: number;
  types: Choice[];
  places: Choice[]; // value: a thing's id
  topics: Choice[]; // value: a thing's id
  added: Choice[]; // value and label: "2026-12"
}

/** The query string for `f` and any other Library filter, leaving out what is the default. */
export function params(f: Partial<Filters> & { place?: string }): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v && v !== "any") p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const overviewQuery = (f: Filters) => cachedQuery<Counts>(`/overview${params(f)}`, "items");
export const overview = (f: Filters) => overviewQuery(f).fetch();

/** Largest first, then by name: a ranked bar chart's order. */
export const ranked = (c: Choice[]) => [...c].sort((a, b) => b.n - a.n || a.label.localeCompare(b.label));

/** The counts that rest on `THIN` items or fewer (as a thin cluster on the Map), by name. */
export const thin = (c: Choice[]) =>
  c.filter((x) => x.n <= THIN).sort((a, b) => a.label.localeCompare(b.label));

const DAY = 864e5;
const fmt = (t: number, o: Intl.DateTimeFormatOptions) =>
  new Date(t).toLocaleDateString("en-GB", { ...o, timeZone: "UTC" });

/** Monday to Sunday: "8–14 Dec 2026", or "29 Dec 2026 – 4 Jan 2027" across a month. */
function week(t: number): string {
  const end = t + 6 * DAY;
  const [a, b] = [new Date(t), new Date(end)];
  return a.getUTCMonth() === b.getUTCMonth()
    ? `${a.getUTCDate()}–${fmt(end, { day: "numeric", month: "short", year: "numeric" })}`
    : `${fmt(t, { day: "numeric", month: "short", year: "numeric" })} – ${fmt(end, { day: "numeric", month: "short", year: "numeric" })}`;
}

const PERIODS = {
  week: {
    start: (t: number) => t - ((new Date(t).getUTCDay() + 6) % 7) * DAY,
    next: (t: number) => t + 7 * DAY,
    label: week,
  },
  month: {
    start: (t: number) => Date.UTC(new Date(t).getUTCFullYear(), new Date(t).getUTCMonth()),
    next: (t: number) => Date.UTC(new Date(t).getUTCFullYear(), new Date(t).getUTCMonth() + 1),
    label: (t: number) => fmt(t, { month: "short", year: "numeric" }),
  },
  year: {
    start: (t: number) => Date.UTC(new Date(t).getUTCFullYear(), 0),
    next: (t: number) => Date.UTC(new Date(t).getUTCFullYear() + 1, 0),
    label: (t: number) => String(new Date(t).getUTCFullYear()),
  },
};
export type Period = keyof typeof PERIODS;

/**
 * Items added per week from the first day to the last, a week with none at 0 so the axis is even;
 * per month past 26 weeks, per year past 24 months. `added` is per day ("2026-12-08"), oldest first.
 */
export function timeline(added: Choice[]): { per: Period; rows: Choice[] } {
  if (!added.length) return { per: "week", rows: [] };
  const day = (v: string) => Date.parse(`${v}T00:00:00Z`);
  const [first, last] = [day(added[0].value), day(added[added.length - 1].value)];
  const months = (new Date(last).getUTCFullYear() - new Date(first).getUTCFullYear()) * 12
    + new Date(last).getUTCMonth() - new Date(first).getUTCMonth();
  const per: Period = last - first < 26 * 7 * DAY ? "week" : months < 24 ? "month" : "year";
  const { start, next, label } = PERIODS[per];
  const n = new Map<number, number>();
  for (const c of added) n.set(start(day(c.value)), (n.get(start(day(c.value))) ?? 0) + c.n);
  const rows: Choice[] = [];
  for (let t = start(first); t <= last; t = next(t))
    rows.push({ value: new Date(t).toISOString().slice(0, 10), label: label(t), n: n.get(t) ?? 0 });
  return { per, rows };
}
