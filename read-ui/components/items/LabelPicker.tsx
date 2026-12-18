"use client";

import { LABELS, type Item, type Label } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/**
 * An item's label (T29): WDB suggests it, whoever may edit the item confirms or changes it in one
 * click. Others see it as a tag.
 */
export function LabelPicker({ item, canEdit, busy, onSave }: {
  item: Pick<Item, "label" | "label_by">;
  canEdit: boolean;
  busy: boolean;
  onSave: (label: Label) => void;
}) {
  if (!canEdit) return item.label ? <span className={x.tag}>{item.label}</span> : null;
  return (
    <>
      <select aria-label="Label" className={`${s.select} ${x.labelSelect}`} value={item.label ?? ""}
        disabled={busy} onChange={(e) => onSave(e.target.value as Label)}>
        {!item.label && <option value="">Label…</option>}
        {LABELS.map((l) => <option key={l} value={l}>{l}</option>)}
      </select>
      {item.label && !item.label_by && (
        <button type="button" className={`${s.btn} ${s.small}`} disabled={busy} onClick={() => onSave(item.label!)}
          title="WDB suggested this label">
          Confirm
        </button>
      )}
    </>
  );
}
