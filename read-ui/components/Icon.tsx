/**
 * A small, line-based icon set — replaces emoji chrome (📄 📊 🗒️ 🔍 ⚠️) with crisp SVG that
 * inherits `currentColor` and font-size, so icons sit on the type scale and read as considered
 * UI rather than placeholder glyphs. Stroke-based, 24-grid, 1.75 weight.
 */

export type IconName =
  | "doc" //    a source document (companion note / md / pdf)
  | "data" //   a dataset (CSV / table) — Mode C source
  | "note" //   a companion context note
  | "search" // refusal / not-found
  | "warn" //   unanswered
  | "graph" //  knowledge graph
  | "arrow" //  directed relation
  | "external" // open source
  | "plus" //    zoom in
  | "minus" //   zoom out
  | "fit" //    fit to view
  | "check" //  done
  | "upload" // add a file
  | "download" // an item's original
  | "attach" // bring a draft into a conversation
  | "lock" //   private to its owner
  | "menu" //   open the conversations drawer
  | "sidebar" // toggle the conversations sidebar drawer
  | "close" //  remove, dismiss
  | "up" //     a helpful answer
  | "down" //   an unhelpful answer
  | "pin" //    kept at the top of the list
  | "sun" //    the light theme
  | "moon" //   the dark theme
  | "screen" // the device's theme
  | "chevron" // a menu that opens below
  | "help" //    quickstart & help menu
  | "stop"; //   stop an in-flight answer

const PATHS: Record<IconName, React.ReactNode> = {
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4" />
    </>
  ),
  chevron: <path d="m6 9 6 6 6-6" />,
  help: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9.25a2.5 2.5 0 0 1 4.8.9c0 1.6-2.3 2.1-2.3 3.35" />
      <path d="M12 16.75h.01" />
    </>
  ),
  stop: <rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor" stroke="none" />,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />,
  screen: (
    <>
      <rect x="3" y="4.5" width="18" height="12" rx="1.5" />
      <path d="M8.5 20h7M12 16.5V20" />
    </>
  ),
  doc: (
    <>
      <path d="M13 2.5H6.5A1.5 1.5 0 0 0 5 4v16a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 20V8.5L13 2.5Z" />
      <path d="M13 2.5V8.5H19" />
      <path d="M8.5 13h7M8.5 16.5h7" />
    </>
  ),
  data: (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="1.5" />
      <path d="M3.5 9.5h17M3.5 14.5h17M9 9.5v10M15 9.5v10" />
    </>
  ),
  note: (
    <>
      <path d="M5 3.5h11.5L19 6v14.5a0 0 0 0 1 0 0H5A0 0 0 0 1 5 20.5V3.5Z" />
      <path d="M8 8h8M8 11.5h8M8 15h5" />
    </>
  ),
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="M15.5 15.5 21 21" />
    </>
  ),
  warn: (
    <>
      <path d="M12 3.5 21.5 20H2.5L12 3.5Z" />
      <path d="M12 9.5v5M12 17.5h.01" />
    </>
  ),
  graph: (
    <>
      <circle cx="6" cy="18" r="2.5" />
      <circle cx="18" cy="17" r="2.5" />
      <circle cx="13" cy="6" r="2.5" />
      <path d="M8 16.2 11.4 8M14.7 7.6 16.7 14.8M8.3 17.2 15.6 16.6" />
    </>
  ),
  arrow: <path d="M5 12h13M13 6.5 18.5 12 13 17.5" />,
  plus: <path d="M12 5.5v13M5.5 12h13" />,
  minus: <path d="M5.5 12h13" />,
  fit: <path d="M4.5 9V4.5H9M15 4.5h4.5V9M19.5 15v4.5H15M9 19.5H4.5V15" />,
  check: <path d="M5 12.5 10 17.5 19 7" />,
  attach: <path d="m20 11.5-7.8 7.8a5 5 0 0 1-7.07-7.07l8.13-8.13a3.33 3.33 0 0 1 4.71 4.71l-8.13 8.13a1.67 1.67 0 0 1-2.36-2.36l7.48-7.48" />,
  lock: (
    <>
      <rect x="5" y="10.5" width="14" height="10" rx="1.5" />
      <path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
    </>
  ),
  menu: <path d="M4 6.5h16M4 12h16M4 17.5h16" />,
  sidebar: (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
      <path d="M9.5 4.5v15" />
    </>
  ),
  close: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  up: (
    <>
      <path d="M7.5 10.5v9H4.5a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1h3Z" />
      <path d="M7.5 10.5 11 3.5a2.5 2.5 0 0 1 2.5 2.5v3h5a2 2 0 0 1 2 2.3l-1.2 6.5a2 2 0 0 1-2 1.7H7.5" />
    </>
  ),
  down: (
    <>
      <path d="M7.5 13.5v-9H4.5a1 1 0 0 0-1 1v7a1 1 0 0 0 1 1h3Z" />
      <path d="M7.5 13.5 11 20.5a2.5 2.5 0 0 0 2.5-2.5v-3h5a2 2 0 0 0 2-2.3l-1.2-6.5a2 2 0 0 0-2-1.7H7.5" />
    </>
  ),
  pin: <path d="M9 3.5h6M10 3.5v6l-3.5 4h11L14 9.5v-6M12 13.5v7" />,
  upload: (
    <>
      <path d="M12 15.5V4.5M7.5 9 12 4.5 16.5 9" />
      <path d="M4.5 15v3a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-3" />
    </>
  ),
  download: (
    <>
      <path d="M12 4.5v11M7.5 11 12 15.5 16.5 11" />
      <path d="M4.5 15v3a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-3" />
    </>
  ),
  external: (
    <>
      <path d="M14 4.5h5.5V10" />
      <path d="M19.5 4.5 11 13" />
      <path d="M18 14v4.5A1.5 1.5 0 0 1 16.5 20H6A1.5 1.5 0 0 1 4.5 18.5V8A1.5 1.5 0 0 1 6 6.5h4" />
    </>
  ),
};

export function Icon({
  name,
  size = "1.05em",
  className,
}: {
  name: IconName;
  size?: number | string;
  className?: string;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      style={{ flex: "none", display: "block" }}
    >
      {PATHS[name]}
    </svg>
  );
}
