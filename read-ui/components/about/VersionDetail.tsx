"use client";

import { Icon } from "@/components/Icon";
import { useHeaderStatus } from "@/components/useAppState";
import { APP_VERSION, CHANGELOG_URL, formatVersion } from "@/lib/version";
import s from "./about.module.scss";

/** Displays the running platform version (and API version if different) with a link to the changelog. */
export function VersionDetail() {
  const apiVersion = useHeaderStatus().health?.version;
  const info = formatVersion(APP_VERSION, apiVersion);
  if (!info.label) return null;

  return (
    <>
      <a className={s.external} href={CHANGELOG_URL} target="_blank" rel="noreferrer" title={info.title}>
        {info.label} <Icon name="external" size={13} />
      </a>
      {info.mismatch && apiVersion ? ` (API v${apiVersion})` : null}
    </>
  );
}
