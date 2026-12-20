/**
 * Injectable navigation and current-path seam shared by module-level UI stores.
 * Production wires Next.js `useRouter`/`usePathname` from `AppProviders`; tests inject an
 * in-memory adapter without monkey-patching `globalThis.window`.
 */

export interface NavigationAdapter {
  getPath: () => string;
  navigate: (href: string, replace?: boolean) => void;
}

const defaultAdapter: NavigationAdapter = {
  getPath: () => (typeof window !== "undefined" ? window.location.pathname : ""),
  navigate: () => {},
};

let adapter: NavigationAdapter = defaultAdapter;

export function setNavigationAdapter(next: Partial<NavigationAdapter> | null): void {
  adapter = next ? { ...defaultAdapter, ...next } : defaultAdapter;
}

export function getCurrentPath(): string {
  return adapter.getPath();
}

export function navigateTo(href: string, replace = false): void {
  adapter.navigate(href, replace);
}
