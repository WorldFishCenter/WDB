"use client";

import { useState } from "react";
import styles from "./queryform.module.scss";

/**
 * The question field. `large` is the start page's field (Enter asks, Shift+Enter adds a line);
 * the compact one sits in the header once an answer is on screen.
 */
export function QueryForm({
  onSubmit,
  loading,
  initial = "",
  large = false,
}: {
  onSubmit: (question: string) => void;
  loading: boolean;
  initial?: string;
  large?: boolean;
}) {
  const [value, setValue] = useState(initial);

  function submit() {
    const q = value.trim();
    if (q && !loading) onSubmit(q);
  }

  return (
    <form
      className={`${styles.form} ${large ? styles.large : styles.compact}`}
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <label htmlFor={large ? "q-large" : "q-compact"} className="wf-sr-only">
        Your question
      </label>
      {large ? (
        <textarea
          id="q-large"
          className={styles.field}
          value={value}
          rows={2}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder="Ask about a project, dataset, place or method"
          autoFocus
        />
      ) : (
        <input
          id="q-compact"
          className={styles.field}
          type="search"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Ask another question"
        />
      )}
      <button className={styles.submit} type="submit" disabled={loading || !value.trim()}>
        {loading ? "Asking…" : "Ask"}
      </button>
    </form>
  );
}
