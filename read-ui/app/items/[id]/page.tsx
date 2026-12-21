"use client";

import NextLink from "next/link";
import { useRouter } from "next/navigation";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { Empty, Loading, Page, Problem, Section } from "@/components/page/Page";
import { asOf, cleanQuote } from "@/lib/answerFormat";
import { ConsultAbout } from "@/components/consult/ConsultAbout";
import { GrainSection, LinkForm, VersionsSection } from "@/components/items/ItemSections";
import { TypePicker } from "@/components/items/TypePicker";
import { Confirm, DELETING } from "@/components/items/Confirm";
import { useBackgroundAction } from "@/components/useBackgroundAction";
import { eraseItem, undoMerge } from "@/lib/admin";
import {
  addLink, byQuote, editItem, editLink, itemName, itemPage, itemPageQuery, moveItem, originalHref,
  removeLink, restoreLink, STATE_LABEL, uploadVersion, when, type ItemPage, type Link, type Thing,
} from "@/lib/items";
import { getCurrentPath } from "@/lib/navigation";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";


/** One item: what WDB made of it, what it is about and connects, and what its owner or an admin can do. */
export default function ItemPageView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [page, setPage] = useState<ItemPage | null>(() => itemPageQuery(id).peek() ?? null);
  const [editing, setEditing] = useState(false);
  const [linkForm, setLinkForm] = useState<Link | "new" | null>(null);
  const [stale, setStale] = useState(false); // a look again failed while WDB reads it
  const [announce, setAnnounce] = useState("");
  const [confirm, setConfirm] = useState<"delete" | "erase" | "erase-final" | null>(null);
  const [removed, setRemoved] = useState<Removed | null>(null); // the last link taken off, to undo
  const picker = useRef<HTMLInputElement>(null); // the new version's file

  const fetchPage = useCallback(() => itemPage(id).then(setPage), [id]);
  const { busy, error, reload, run } = useBackgroundAction(`item:${id}`, `/items/${id}`, fetchPage);
  useEffect(() => {
    void reload();
  }, [reload]);

  // Processing runs after the item is added: look again until it is done, and say so when it is.
  const processing = page?.item.state === "processing";
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(() => itemPage(id).then((p) => {
      if (p.item.state !== "processing")
        setAnnounce(p.item.state === "failed" ? "WDB could not read it." : `WDB has read it: ${STATE_LABEL[p.item.state].toLowerCase()}.`);
      setPage(p);
      setStale(false);
    }, () => setStale(true)), 3000);
    return () => clearInterval(timer);
  }, [processing, id]);

  const act = (work: () => Promise<unknown>, after: () => Promise<unknown> = reload, label = "Updating item…", doneLabel?: string) =>
    run(work, { label, doneLabel, after });

  if (!page) {
    return <Page>{error ? <Problem title="This item cannot be opened">{error}</Problem> : <Loading />}</Page>;
  }

  const { item, links, things, merges, can } = page;
  const last = item.history[item.history.length - 1];
  const name = (thingId: string) => things[thingId]?.name ?? "something no longer there";
  const about = links.filter((l) => l.subject === item.id);
  const relations = links.filter((l) => l.subject !== item.id);
  const thing = (thingId: string) => <ThingName id={thingId} thing={things[thingId]} />;
  const takeOff = (l: Link, what: string, where: Removed["where"]) =>
    act(async () => { await removeLink(id, l.id); setRemoved({ id: l.id, what, where, back: false }); });
  const undo = removed && !removed.back
    ? () => act(async () => { await restoreLink(id, removed.id); setRemoved({ ...removed, back: true }); })
    : undefined;
  const removal = (where: Removed["where"]) =>
    removed?.where === where && <Undo key={`${removed.id}-${removed.back}`} removed={removed} busy={busy} onUndo={undo} />;

  return (
    <Page
      above={
        <div className={x.facts}>
          <TypePicker item={item} canEdit={can.edit} busy={busy}
            onSave={(type) => act(() => editItem(id, { type }))} />
          <span className={x.tag}>{STATE_LABEL[item.state]}</span>
          <span>added {when(item.history[0].at)}</span>
          {item.as_of && <span>as of {asOf(item.as_of)}</span>}
          {item.url && (
            <span className={x.from}>
              from <a href={item.url}>{item.url}</a>
            </span>
          )}
        </div>
      }
      title={editing ? undefined : itemName(item)}
      lead={editing ? undefined : item.summary}
    >
      {editing && (
        <EditForm page={page} busy={busy} onCancel={() => setEditing(false)}
          onSave={(fields) => act(async () => { await editItem(id, fields); setEditing(false); })} />
      )}

      <StateNotice state={item.state} note={last.note} summarised={!!item.summary} stale={stale} />
      <p className="wf-sr-only" role="status">{announce}</p>
      {error && <div className={x.after}><Problem title="That didn’t go through">{error}</Problem></div>}

      <div className={x.actions}>
        {can.edit && !editing && (
          <button type="button" className={s.btn} onClick={() => setEditing(true)}>Edit</button>
        )}
        {can.download && (
          <a className={s.btn} href={originalHref(item)}>{item.url ? "Open the source" : "Download original"}</a>
        )}
        {!processing && Object.keys(things).length > 0 && item.state !== "deleted" && item.state !== "retired" && (
          <NextLink className={s.btn} href={`/map?item=${encodeURIComponent(id)}`}>See on Map</NextLink>
        )}
        {can.share && (
          <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
            onClick={() => act(() => moveItem(id, "share"))}>
            Share with the organisation
          </button>
        )}
        {can.revise && (
          <>
            <button type="button" className={s.btn} disabled={busy} onClick={() => picker.current?.click()}>
              Upload a new version
            </button>
            <input ref={picker} type="file" hidden onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) act(() => uploadVersion(id, file), reload, "Uploading new version…", "New version uploaded");
            }} />
          </>
        )}
        {can.retry && (
          <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
            onClick={() => act(() => moveItem(id, "retry"))}>
            Try again
          </button>
        )}
        {can.restore && (
          <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
            onClick={() => act(() => moveItem(id, "restore"))}>
            Restore
          </button>
        )}
        {can.delete && (
          <button type="button" className={`${s.btn} ${s.danger}`} disabled={busy} onClick={() => setConfirm("delete")}>
            Delete
          </button>
        )}
        {can.erase && (
          <button type="button" className={`${s.btn} ${s.danger}`} disabled={busy} onClick={() => setConfirm("erase")}>
            Erase for good
          </button>
        )}
      </div>

      {confirm === "delete" && (
        <Confirm key="delete" title={`Delete “${itemName(item)}”?`} action="Delete" busy={busy}
          onCancel={() => setConfirm(null)}
          onConfirm={() => act(async () => { await moveItem(id, "delete"); setConfirm(null); },
            // Its owner can no longer open it; an admin stays, to restore or erase it.
            () => itemPage(id).then(setPage, () => {
              if (getCurrentPath() === `/items/${id}`) router.push("/add");
            }), "Deleting item…")}>
          {DELETING}
        </Confirm>
      )}
      {confirm === "erase" && (
        <Confirm key="erase" title={`Erase “${itemName(item)}” for good?`} action="Continue" busy={busy}
          onCancel={() => setConfirm(null)} onConfirm={() => setConfirm("erase-final")}>
          WDB removes the item, its file, its passages and connections, and the things no other item mentions.
          Things other items mention stay.
        </Confirm>
      )}
      {confirm === "erase-final" && (
        <Confirm key="erase-final" title="This cannot be undone" action="Erase for good" busy={busy}
          onCancel={() => setConfirm(null)}
          onConfirm={() => act(() => eraseItem(id), async () => {
            if (getCurrentPath() === `/items/${id}`) router.push("/review");
          }, "Erasing item…")}>
          Once erased, “{itemName(item)}” cannot be restored by anyone.
        </Confirm>
      )}

      {can.review && <Review busy={busy} act={act} id={id} />}

      {item.table && !processing && (item.grain || can.edit) && (
        <GrainSection item={item} canEdit={can.edit} busy={busy}
          onSave={(g) => act(() => editItem(id, { grain: g }))} />
      )}

      {!processing && (
        <Section id="about" title="What it is about"
          hint={about.length > 0 && `Things WDB found this item is about, each with the words that show it.${
            about.some((l) => l.can_remove) ? " A wrong one can be taken off." : ""}`}>
          {removal("about")}
          {about.length === 0 ? (
            <Empty title="Nothing specific">WDB found no person, place, project or other thing this item is about.</Empty>
          ) : (
            <ul className={x.rows}>
              {byQuote(about).map((g) => (
                <li key={g.links[0].id} className={x.group}>
                  <ul className={x.things}>
                    {g.links.map((l) => (
                      <li key={l.id}>
                        {thing(l.object)} <span className={x.meta}>{things[l.object]?.category}</span>
                        {l.can_remove && (
                          <TakeOff busy={busy} label="Not about this" what={name(l.object)}
                            onClick={() => takeOff(l, name(l.object), "about")} />
                        )}
                      </li>
                    ))}
                  </ul>
                  {g.quote && <q className={x.quote}>{cleanQuote(g.quote)}</q>}
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}

      {!processing && (relations.length > 0 || can.edit) && (
        <Section id="connections" title="Connections"
          hint={relations.length > 0 && `How the things this item names relate, each with the words that say so.${
            relations.some((l) => l.can_remove) ? " A wrong one can be taken off." : ""}`}>
          {removal("connections")}
          {relations.length > 0 && (
            <ul className={x.rows}>
              {byQuote(relations).map((g) => (
                <li key={g.links[0].id} className={x.group}>
                  <ul className={`${x.things} ${x.stack}`}>
                    {g.links.map((l) => {
                      const said = `${name(l.subject)} ${l.relation} ${name(l.object)}`;
                      return (
                        <li key={l.id}>
                          <span className={x.grow}>{thing(l.subject)} {l.relation} {thing(l.object)}</span>
                          {/* A stated link is the norm and goes untagged; the tag marks the exceptions. */}
                          {l.basis !== "extracted" && (
                            <span className={`${x.tag} ${l.basis === "inferred" ? x.inferred : ""}`}>
                              {l.basis === "curated" ? `added by ${l.author_name} · ${when(l.at)}` : "concluded"}
                            </span>
                          )}
                          {l.basis === "curated" && can.edit && (
                            <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                              onClick={() => setLinkForm(l)}>
                              Edit
                            </button>
                          )}
                          {l.can_remove && (
                            <TakeOff busy={busy} label={l.basis === "curated" ? "Remove" : "Not right"} what={said}
                              onClick={() => takeOff(l, said, "connections")} />
                          )}
                        </li>
                      );
                    })}
                  </ul>
                  {/* A curated link has no quote, so it stands alone with its why. */}
                  {g.links[0].basis === "curated" ? (
                    <span className={x.quote}>{g.links[0].note}</span>
                  ) : (
                    g.quote && <q className={x.quote}>{cleanQuote(g.quote)}</q>
                  )}
                </li>
              ))}
            </ul>
          )}
          {can.edit && (linkForm ? (
            <LinkForm key={linkForm === "new" ? "new" : linkForm.id} itemId={id} things={things}
              link={linkForm === "new" ? null : linkForm} busy={busy} onCancel={() => setLinkForm(null)}
              onSave={(v) => act(async () => {
                await (linkForm === "new" ? addLink(id, v) : editLink(id, linkForm.id, v));
                setLinkForm(null);
              })} />
          ) : (
            <div className={x.actions}>
              <button type="button" className={s.btn} onClick={() => setLinkForm("new")}>
                Add a connection
              </button>
            </div>
          ))}
        </Section>
      )}

      {can.consult && (
        <ConsultAbout id={id} />
      )}

      {can.review && merges.length > 0 && (
        <Section id="merges" title="Matched to things already known">
          <ul className={x.rows}>
            {merges.map((m) => (
              <li key={m.id}>
                <span className={x.grow}>
                  “{m.mention.name}” is <b>{name(m.thing)}</b>
                  <span className={x.meta}>
                    {" "}· {m.method === "code" ? "same standard code" : m.method === "name" ? "same name" : "judged the same by Claude"}
                  </span>
                </span>
                <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                  onClick={() => act(() => undoMerge(m.id))}>
                  Not the same: undo
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {(item.versions.length > 0 || item.url || can.revise) && <VersionsSection item={item} revise={can.revise} />}

      <Section id="history" title="History">
        <ul className={s.history}>
          {item.history.map((h, i) => (
            <li key={i}>
              <time dateTime={h.at}>{when(h.at)}</time>
              <span>
                {STATE_LABEL[h.state]} · {h.name || (h.actor === "system" ? "WDB" : h.actor)}
                {h.note && <span className={s.historyNote}>{h.note}</span>}
              </span>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  );
}

function StateNotice({ state, note, summarised, stale }: {
  state: string;
  note: string | null;
  summarised: boolean;
  stale: boolean;
}) {
  // The summary comes first; while WDB finds what the item is about, the page already shows it.
  const reading = summarised
    ? "The summary above is written. It now finds what the item is about."
    : "It writes a summary, then finds what the item is about. This takes a minute or so.";
  const says: Record<string, [string, string] | undefined> = {
    processing: [summarised ? "WDB is finding what it is about" : "WDB is reading it",
      `${reading} ${stale ? "The page could not refresh: reload it to see the latest." : "This page updates by itself."}`],
    private: ["Only you can see this", "Admins can too. Share it to offer it to the organisation."],
    pending: ["Waiting for an admin", "Once approved, everyone can find it and Ask can answer from it."],
    returned: ["An admin returned it", note ?? ""],
    failed: ["WDB could not read it", note ?? ""],
    deleted: ["Deleted", "It is out of answers, search, the Map and every list; only admins see it. Restore puts it back as it was."],
  };
  const said = says[state];
  if (!said) return null;
  const tone = state === "failed" ? s.noticeDanger : state === "returned" || state === "deleted" ? s.noticeGap : "";
  return (
    <div className={`${s.notice} ${s.noticeAfter} ${tone}`}>
      <strong className={state === "processing" ? s.noticeBusy : undefined}>
        {state === "processing" && !stale && <span className={s.spinner} aria-hidden />}
        {said[0]}
      </strong>
      {said[1] && <p>{said[1]}</p>}
    </div>
  );
}

function EditForm({ page, busy, onSave, onCancel }: {
  page: ItemPage;
  busy: boolean;
  onSave: (fields: { title: string; summary: string }) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(page.item.title);
  const [summary, setSummary] = useState(page.item.summary);
  return (
    <div>
      <label className={s.label} htmlFor="edit-title">Title</label>
      <input id="edit-title" className={s.field} value={title} onChange={(e) => setTitle(e.target.value)} />
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="edit-summary">Summary</label>
        <textarea id="edit-summary" className={s.field} rows={5} value={summary}
          onChange={(e) => setSummary(e.target.value)} />
      </div>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
          onClick={() => onSave({ title, summary })}>
          Save
        </button>
        <button type="button" className={s.btn} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

function Review({ id, busy, act }: { id: string; busy: boolean; act: (run: () => Promise<unknown>) => void }) {
  const [reason, setReason] = useState("");
  return (
    <section className={`${s.notice} ${s.noticeAfter}`} aria-labelledby="review">
      <strong id="review">Your review</strong>
      <p>Check the summary and the links below; remove any that are wrong, then approve or return it.</p>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
          onClick={() => act(() => moveItem(id, "approve"))}>
          Approve into the organisation
        </button>
      </div>
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="return-reason">
          Or return it with a reason
          <span className={s.labelHint}>Its owner sees this and can share it again.</span>
        </label>
        <textarea id="return-reason" className={`${s.field} ${s.fieldSans}`} rows={3} value={reason}
          onChange={(e) => setReason(e.target.value)} />
        <div className={x.actions}>
          <button type="button" className={s.btn} disabled={busy || !reason.trim()}
            onClick={() => act(() => moveItem(id, "return", reason))}>
            Return to its owner
          </button>
        </div>
      </div>
    </section>
  );
}

/** Quiet on every row, so a list of links is not a column of red buttons; says which link to screen readers. */
function TakeOff({ busy, label, what, onClick }: { busy: boolean; label: string; what: string; onClick: () => void }) {
  return (
    <button type="button" className={x.remove} disabled={busy} onClick={onClick} aria-label={`${label}: ${what}`}>
      {label}
    </button>
  );
}

interface Removed {
  id: string;
  what: string;
  where: "about" | "connections";
  back: boolean; // undone
}

/** Said where the link was, and focused, since the button pressed went with its row. */
function Undo({ removed, busy, onUndo }: { removed: Removed; busy: boolean; onUndo?: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => box.current?.focus(), []);
  return (
    <div ref={box} tabIndex={-1} role="status" className={x.undo}>
      {removed.back ? <span>Put back {removed.what}.</span> : <span>Removed {removed.what}.</span>}
      {onUndo && <button type="button" disabled={busy} onClick={onUndo}>Undo</button>}
    </div>
  );
}

/** A thing's name opens it on the Map; one no longer there stays plain. */
function ThingName({ id, thing }: { id: string; thing?: Thing }) {
  if (!thing) return <b>something no longer there</b>;
  return <NextLink className={x.thing} href={`/map?thing=${encodeURIComponent(id)}`}>{thing.name}</NextLink>;
}
