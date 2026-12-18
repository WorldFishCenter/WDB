/**
 * Adding many files or links at once on the Add page. Each is its own request to the API, at most
 * AT_ONCE at a time, so one that fails never holds up the rest.
 */

export const MAX_BATCH = 20;
export const AT_ONCE = 3;
export const FILE_TYPES = [".pdf", ".docx", ".md", ".markdown", ".csv", ".xlsx"];

export type Status =
  | { state: "waiting" | "adding" }
  | { state: "added" | "duplicate"; id: string }
  | { state: "failed"; error: string };

export const readable = (name: string) => FILE_TYPES.some((t) => name.toLowerCase().endsWith(t));

/** The links in pasted text, one per line; blank lines and repeats dropped. */
export function parseLinks(text: string): string[] {
  return [...new Set(text.split("\n").map((l) => l.trim()).filter(Boolean))];
}

/**
 * Which of `incoming` join a list that already holds `held` (keys) with `room` places left:
 * not a repeat, `ok`, and within the room. `over` is what the limit left out, so it can be offered
 * again; `note` says in words what was left out, or is null.
 */
export function admit<T>(held: string[], room: number, incoming: T[], key: (t: T) => string,
                         ok: (t: T) => boolean = () => true) {
  const seen = new Set(held);
  const fresh: T[] = [];
  for (const t of incoming) {
    if (!seen.has(key(t))) fresh.push(t);
    seen.add(key(t));
  }
  const repeats = incoming.length - fresh.length;
  const fit = fresh.filter(ok);
  const unread = fresh.length - fit.length;
  const add = fit.slice(0, Math.max(0, room));
  const over = fit.slice(add.length);
  const parts = [
    repeats && `${repeats} already in the list`,
    unread && `${unread} not a kind WDB reads`,
    over.length && `${over.length} over the limit of ${MAX_BATCH} at a time`,
  ].filter(Boolean);
  return { add, over, note: parts.length ? `Left out: ${parts.join(", ")}.` : null };
}

/** Send each entry on its own, AT_ONCE at a time, telling `report` how each one goes. */
export async function sendAll<T>(entries: T[], send: (e: T) => Promise<{ item: { id: string }; new: boolean }>,
                                 report: (e: T, s: Status) => void): Promise<void> {
  let next = 0;
  async function worker() {
    while (next < entries.length) {
      const e = entries[next++];
      report(e, { state: "adding" });
      try {
        const r = await send(e);
        report(e, { state: r.new ? "added" : "duplicate", id: r.item.id });
      } catch (err) {
        report(e, { state: "failed", error: err instanceof Error ? err.message : String(err) });
      }
    }
  }
  await Promise.all(Array.from({ length: AT_ONCE }, worker));
}

/** One line on the whole list, for the screen reader and the eye: what is going on, or how it went. */
export function summary(statuses: Status[]): string {
  const n = (s: Status["state"]) => statuses.filter((x) => x.state === s).length;
  const sent = statuses.length - n("waiting");
  if (!sent) return "";
  if (n("adding")) return `Adding: ${sent - n("adding")} of ${sent} done.`;
  const parts = [
    n("added") && `${n("added")} added`,
    n("duplicate") && `${n("duplicate")} already in WDB`,
    n("failed") && `${n("failed")} failed`,
  ].filter(Boolean);
  return `All ${sent} done: ${parts.join(", ")}.`;
}
