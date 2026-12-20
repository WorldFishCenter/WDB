/** Platform version injected from `read-ui/package.json` at build time (`next.config.mjs`). */
export const APP_VERSION = process.env.NEXT_PUBLIC_APP_VERSION || "";

export const CHANGELOG_URL = "https://github.com/WorldFishCenter/WDB/blob/main/CHANGELOG.md";

/**
 * Format the version badge label and tooltip. When the API reports a different version than the
 * web app (for example during a rolling deploy), the tooltip surfaces both.
 */
export function formatVersion(
  webVersion: string,
  apiVersion?: string | null,
): { label: string; title: string; mismatch: boolean } {
  const web = webVersion.trim();
  const api = apiVersion?.trim() || "";
  const label = web ? `v${web}` : api ? `v${api}` : "";
  if (web && api && web !== api) {
    return {
      label,
      title: `WorldFish Digital Brain — Web v${web}, API v${api}`,
      mismatch: true,
    };
  }
  return {
    label,
    title: label ? `WorldFish Digital Brain ${label}` : "WorldFish Digital Brain",
    mismatch: false,
  };
}
