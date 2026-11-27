"use client";

/**
 * The ingestion store wired to `wdb_ingest` via `/api/ingest/*`. The role is derived from the
 * route (`/contribute` = contributor, `/curate` = curator) and enforced server-side by the gate.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import * as api from "./api";
import type { Role, BuildState } from "./api";
import type { DraftedNote, Submission, SubmissionInput } from "./types";

const POLL_MS = 2500;

interface IngestionContextValue {
  submissions: Submission[];
  initiatives: string[];
  /** An initiative's proper name: its hub note's title, else a readable form of the folder. */
  initiativeName: (folder: string) => string;
  loading: boolean;
  backendOnline: boolean;
  role: Role;
  currentUser: string;
  build: BuildState | null;
  building: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  submit: (input: SubmissionInput, bytes: Blob) => Promise<Submission | null>;
  openForReview: (id: string) => Promise<void>;
  approve: (id: string) => Promise<void>;
  resubmit: (id: string) => Promise<void>;
  editDraft: (id: string, draft: DraftedNote) => Promise<boolean>;
  curatorApprove: (id: string) => Promise<void>;
  reject: (id: string, reason: string) => Promise<void>;
  runBuild: () => Promise<void>;
  confirmBuild: () => Promise<void>;
}

const IngestionContext = createContext<IngestionContextValue | null>(null);

export function IngestionProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const role: Role = pathname.startsWith("/curate") ? "curator" : "contributor";
  const currentUser = role === "curator" ? "curator" : "amina.k";

  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [initiatives, setInitiatives] = useState<string[]>([]);
  const [hubTitles, setHubTitles] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [backendOnline, setBackendOnline] = useState(true);
  const [build, setBuild] = useState<BuildState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const roleRef = useRef(role);
  roleRef.current = role;
  const userRef = useRef(currentUser);
  userRef.current = currentUser;

  const refresh = useCallback(async () => {
    try {
      const r = roleRef.current;
      const user = userRef.current;
      const [subs, bs] = await Promise.all([api.listSubmissions(r, user), api.buildStatus(r, user)]);
      setSubmissions(subs);
      setBuild(bs);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    } finally {
      setLoading(false);
    }
  }, []);

  // Load canonical initiatives from the server (and retry when backend comes online).
  useEffect(() => {
    if (!backendOnline || initiatives.length > 0) return;
    api
      .getConfig()
      .then((cfg) => {
        if (cfg.initiatives?.length) setInitiatives(cfg.initiatives);
      })
      .catch(() => {
        /* wait for backendOnline */
      });
  }, [backendOnline, initiatives.length]);

  // Proper names come from each initiative's hub note (`<folder>/<folder>_about.md`, its `# H1`).
  useEffect(() => {
    let alive = true;
    initiatives.forEach((folder) => {
      fetch(`/api/source?path=${encodeURIComponent(`${folder}/${folder}_about.md`)}`)
        .then((r) => (r.ok ? r.json() : null))
        .then((body) => {
          const title = body?.text?.match(/^#\s+(.+)$/m)?.[1]?.trim();
          if (alive && title) setHubTitles((prev) => ({ ...prev, [folder]: title }));
        })
        .catch(() => undefined);
    });
    return () => {
      alive = false;
    };
  }, [initiatives]);

  const initiativeName = useCallback(
    (folder: string) => hubTitles[folder] ?? readableFolder(folder),
    [hubTitles],
  );

  // Initial load + poll. Re-fetch immediately when the role (route) changes.
  useEffect(() => {
    setLoading(true);
    refresh();
    const t = setInterval(refresh, POLL_MS);
    return () => clearInterval(t);
  }, [refresh, role]);

  const run = useCallback(
    async (fn: () => Promise<unknown>): Promise<boolean> => {
      setError(null);
      try {
        await fn();
        return true;
      } catch (e) {
        setError((e as Error).message);
        return false;
      } finally {
        await refresh();
      }
    },
    [refresh],
  );

  const submit = useCallback(
    async (input: SubmissionInput, bytes: Blob): Promise<Submission | null> => {
      setError(null);
      try {
        const sub = await api.submit(input, bytes, currentUser);
        await refresh();
        return sub;
      } catch (e) {
        setError((e as Error).message);
        return null;
      }
    },
    [currentUser, refresh],
  );

  const openForReview = useCallback(async (id: string) => {
    await run(() => api.openForReview(id, "contributor", currentUser));
  }, [run, currentUser]);
  const approve = useCallback(async (id: string) => {
    await run(() => api.approve(id, "contributor", currentUser));
  }, [run, currentUser]);
  const resubmit = useCallback(async (id: string) => {
    await run(() => api.resubmit(id, "contributor", currentUser));
  }, [run, currentUser]);
  const editDraft = useCallback(
    (id: string, draft: DraftedNote) => run(() => api.editDraft(id, draft, roleRef.current, currentUser)),
    [run, currentUser],
  );
  const curatorApprove = useCallback(async (id: string) => {
    await run(() => api.curatorApprove(id, "curator", currentUser));
  }, [run, currentUser]);
  const reject = useCallback(async (id: string, reason: string) => {
    await run(() => api.reject(id, reason, currentUser));
  }, [run, currentUser]);
  const runBuild = useCallback(async () => {
    await run(() => api.build(currentUser));
  }, [run, currentUser]);
  const confirmBuild = useCallback(async () => {
    await run(() => api.confirmBuild(currentUser));
  }, [run, currentUser]);

  const value = useMemo<IngestionContextValue>(
    () => ({
      submissions,
      initiatives,
      initiativeName,
      loading,
      backendOnline,
      role,
      currentUser,
      build,
      building: build?.status === "AWAITING_BUILD",
      error,
      refresh,
      submit,
      openForReview,
      approve,
      resubmit,
      editDraft,
      curatorApprove,
      reject,
      runBuild,
      confirmBuild,
    }),
    [submissions, initiatives, initiativeName, loading, backendOnline, role, currentUser, build, error, refresh, submit, openForReview, approve, resubmit, editDraft, curatorApprove, reject, runBuild, confirmBuild],
  );

  return <IngestionContext.Provider value={value}>{children}</IngestionContext.Provider>;
}

// ponytail: a folder without a hub note gets a guessed label ("ssf_research" → "SSF research");
// short first words are read as acronyms. Add a hub note to give it its real name.
function readableFolder(folder: string): string {
  const [first = "", ...rest] = folder.split("_");
  const head = first.length <= 3 ? first.toUpperCase() : first[0].toUpperCase() + first.slice(1);
  return [head, ...rest].join(" ");
}

export function useIngestion(): IngestionContextValue {
  const ctx = useContext(IngestionContext);
  if (!ctx) throw new Error("useIngestion must be used within an IngestionProvider");
  return ctx;
}
