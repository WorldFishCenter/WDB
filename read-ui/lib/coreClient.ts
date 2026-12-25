/**
 * Deep Core client module for `/api/core/*`: JSON and Blob transport, request deduplication,
 * per-user tag-scoped caching, typed cached queries (`Query<T>`), and unified resumable
 * direct-to-storage uploads behind an injectable transport seam.
 */

export const BASE = "/api/core";

export type CacheTag = "items" | "admin" | "conversations" | "account";

export interface Transport {
  fetch: typeof fetch;
  origin: () => string;
}

const defaultTransport: Transport = {
  fetch: (input, init) => globalThis.fetch(input, init),
  origin: () => (typeof window !== "undefined" ? window.location.origin : ""),
};

let transport: Transport = defaultTransport;

/** Inject a custom transport adapter (primarily for tests); pass `null` to restore defaults. */
export function setTransport(adapter: Partial<Transport> | null): void {
  transport = adapter ? { ...defaultTransport, ...adapter } : defaultTransport;
}

export function currentOrigin(): string {
  return transport.origin();
}

interface CacheEntry {
  tag: CacheTag;
  text: string;
  body: unknown;
}

interface InflightEntry {
  tag: CacheTag;
  promise: Promise<unknown>;
}

const kept = new Map<string, CacheEntry>();
const inflight = new Map<string, InflightEntry>();
const mutationListeners = new Set<{ tags: ReadonlySet<CacheTag> | null; fn: (tags: readonly CacheTag[]) => void }>();

let sessionUserId: string | null | undefined = undefined;

/** Set the signed-in user id for cache scoping; switching users clears all cached/inflight reads. */
export function setSessionUser(id: string | null): void {
  if (sessionUserId !== undefined && sessionUserId !== id) {
    kept.clear();
    inflight.clear();
  }
  sessionUserId = id;
}

export function clearClientCache(): void {
  kept.clear();
  inflight.clear();
}

/**
 * Subscribe to mutations. When `tags` is supplied, fires only when at least one listed tag was
 * invalidated; omit `tags` to listen to every mutation.
 */
export function onMutation(fn: (tags: readonly CacheTag[]) => void, tags?: readonly CacheTag[]): () => void {
  const entry = { tags: tags ? new Set(tags) : null, fn };
  mutationListeners.add(entry);
  return () => {
    mutationListeners.delete(entry);
  };
}

function keyOf(path: string): string | null {
  return sessionUserId ? `${sessionUserId} ${path}` : null;
}

function invalidateTags(tags: readonly CacheTag[]): void {
  const set = new Set(tags);
  for (const [k, entry] of kept) {
    if (set.has(entry.tag)) kept.delete(k);
  }
  for (const [k, entry] of inflight) {
    if (set.has(entry.tag)) inflight.delete(k);
  }
}

export function peekCache<T>(path: string): T | undefined {
  const key = keyOf(path);
  return (key ? kept.get(key)?.body : undefined) as T | undefined;
}

export interface CallInit {
  method?: string;
  body?: unknown;
  /** Optional abort signal for cancellable requests (e.g. stopping an in-flight answer). */
  signal?: AbortSignal;
  /** Cache tag for GET reads (defaults to `"items"`). */
  tag?: CacheTag;
  /** Cache tags invalidated by a non-GET mutation (defaults to `["items", "admin"]`). */
  invalidates?: readonly CacheTag[];
}

export async function call<T>(path: string, init?: CallInit): Promise<T> {
  const method = init?.method ?? "GET";
  const tag: CacheTag = init?.tag ?? "items";
  const key = method === "GET" ? keyOf(path) : null;
  if (key) {
    const existing = inflight.get(key);
    if (existing) return existing.promise as Promise<T>;
  }

  const run = (async () => {
    const res = await transport.fetch(`${BASE}${path}`, {
      method,
      cache: "no-store",
      signal: init?.signal,
      headers: init?.body === undefined ? undefined : { "content-type": "application/json" },
      body: init?.body === undefined ? undefined : JSON.stringify(init.body),
    });
    const invalidated = method === "GET" ? null : (init?.invalidates ?? (["items", "admin"] as const));
    if (invalidated) invalidateTags(invalidated);

    const text = await res.text();
    let body: { detail?: unknown; error?: unknown } | null = null;
    try {
      body = JSON.parse(text);
    } catch {}
    if (!res.ok) {
      const detail = body?.detail ?? body?.error;
      throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status}).`);
    }
    if (invalidated) {
      for (const listener of mutationListeners) {
        if (!listener.tags || invalidated.some((t) => listener.tags!.has(t))) {
          listener.fn(invalidated);
        }
      }
      return body as T;
    }
    if (!key) return body as T;
    // The same reply as last time keeps object identity so UI views do not re-render.
    const before = kept.get(key);
    if (before?.text === text) return before.body as T;
    kept.set(key, { tag, text, body });
    return body as T;
  })();

  if (key) {
    inflight.set(key, { tag, promise: run });
    const clear = () => {
      if (inflight.get(key)?.promise === run) inflight.delete(key);
    };
    run.then(clear, clear);
  }
  return run;
}

/** Fetch a binary response (e.g. Word/Markdown/text export) through the same Core transport. */
export async function callBlob(path: string): Promise<Blob> {
  const res = await transport.fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = body?.detail ?? body?.error;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status}).`);
  }
  return res.blob();
}

/** A typed cached endpoint pairing `fetch()` and synchronous `peek()` over the same path and tag. */
export interface Query<T> {
  readonly path: string;
  readonly tag: CacheTag;
  fetch(): Promise<T>;
  peek(): T | undefined;
}

export function cachedQuery<T>(path: string, tag: CacheTag = "items"): Query<T> {
  return {
    path,
    tag,
    fetch: () => call<T>(path, { tag }),
    peek: () => peekCache<T>(path),
  };
}

export async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return "sha256:" + Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Progress through the 3-step direct-to-storage upload protocol (open session → PUT to GCS → confirm).
 * Passing `steps` back on retry resumes cleanly without re-creating the session or re-sending bytes.
 */
export interface UploadSteps<S> {
  session?: S;
  uploaded?: boolean;
}

export async function uploadToStorage<S extends { upload_url: string | null }, R>(
  file: File,
  protocol: {
    start: (meta: { name: string; hash: string; size: number; content_type: string; origin: string }) => Promise<S>;
    finish: (session: S, hash: string) => Promise<R>;
  },
  steps: UploadSteps<S> = {},
): Promise<R> {
  const hash = await sha256(file);
  steps.session ??= await protocol.start({
    name: file.name,
    hash,
    size: file.size,
    content_type: file.type,
    origin: currentOrigin(),
  });
  const { upload_url } = steps.session;
  if (upload_url && !steps.uploaded) {
    const put = await transport.fetch(upload_url, { method: "PUT", body: file });
    if (!put.ok) throw new Error(`The upload failed (${put.status}). Try again.`);
    steps.uploaded = true;
  }
  return protocol.finish(steps.session, hash);
}
