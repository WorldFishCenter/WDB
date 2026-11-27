import s from "./ingest.module.scss";

/** The ingestion service is not reachable: say so plainly and how to start it; show nothing made up. */
export function OfflineNotice() {
  return (
    <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
      <strong>The contribution service isn’t running</strong>
      <p>
        Start it from the repository root with <code>uv run uvicorn wdb_ingest.app:app --port 8001</code>.
        Nothing is shown until it can be reached.
      </p>
    </div>
  );
}
