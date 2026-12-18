"use client";

import { TYPES, type Item, type ItemType } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** What an item is (T29): WDB picks it; whoever may edit the item changes it in one click. */
export function TypePicker({ item, canEdit, busy, onSave }: {
  item: Pick<Item, "type">;
  canEdit: boolean;
  busy: boolean;
  onSave: (type: ItemType) => void;
}) {
  if (!canEdit) return <span>{item.type ?? "item"}</span>;
  return (
    <select aria-label="Type" className={`${s.select} ${x.typeSelect}`} value={item.type ?? ""}
      disabled={busy} onChange={(e) => onSave(e.target.value as ItemType)}>
      {!item.type && <option value="">Type…</option>}
      {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
    </select>
  );
}
