"use client";

import { useEffect, useId, useRef, useState } from "react";
import { applyChoice, followTheme, readChoice, type ThemeChoice } from "@/lib/theme";
import { Icon, type IconName } from "./Icon";
import styles from "./header.module.scss";

const CHOICES: { id: ThemeChoice; label: string; icon: IconName }[] = [
  { id: "light", label: "Light", icon: "sun" },
  { id: "dark", label: "Dark", icon: "moon" },
  { id: "system", label: "Match this device", icon: "screen" },
];

/**
 * The theme setting in the top bar: Light, Dark, or Match this device (the default). A native
 * popover, so Escape and a click outside close it. The button shows the theme on screen through
 * CSS alone, so server and browser render the same markup.
 */
export function ThemeMenu() {
  const id = useId();
  const menu = useRef<HTMLDivElement>(null);
  const [choice, setChoice] = useState<ThemeChoice>("system");

  useEffect(() => followTheme(), []);

  const pick = (c: ThemeChoice) => {
    applyChoice(c);
    setChoice(c);
    menu.current?.hidePopover();
  };

  return (
    <>
      <button type="button" className={styles.iconBtn} popoverTarget={id} aria-label="Theme" title="Theme">
        <span className={styles.whenLight}><Icon name="sun" size={16} /></span>
        <span className={styles.whenDark}><Icon name="moon" size={16} /></span>
      </button>
      <div
        ref={menu}
        id={id}
        popover="auto"
        className={styles.themeMenu}
        role="group"
        aria-label="Theme"
        onToggle={(e) => (e.nativeEvent as ToggleEvent).newState === "open" && setChoice(readChoice())}
      >
        {CHOICES.map((c) => (
          <button key={c.id} type="button" className={styles.themeOption} aria-pressed={choice === c.id}
            onClick={() => pick(c.id)}>
            <Icon name={c.icon} size={16} />
            <span>{c.label}</span>
            {choice === c.id && <span className={styles.themeCheck}><Icon name="check" size={14} /></span>}
          </button>
        ))}
      </div>
    </>
  );
}
