# Running WDB

## Setup

- **Python 3.14** (pinned in [.python-version](.python-version)) and
  **[uv](https://docs.astral.sh/uv/)**.
- **Node ≥ 20.9** for the web app.

```bash
uv sync --extra dev                  # .venv exactly per uv.lock; --extra dev adds pytest
cd read-ui && npm install            # the web app
```

After editing dependency ranges in [pyproject.toml](pyproject.toml): `uv lock`. Models run as
APIs (Claude, Voyage); nothing downloads model weights.

**Secrets** go in `.env` at the repo root (gitignored; copy [.env.example](.env.example)) and in
`read-ui/.env.local` (copy [read-ui/.env.local.example](read-ui/.env.local.example)). Pass them
with `uv run --env-file .env …`.

| File | Variable | What |
|---|---|---|
| `.env` | `WDB_MONGODB_URI` | the store on Atlas, with the database name (`/wdb_t57`, since T57's switch) before the `?` |
| `.env` | `VOYAGE_API_KEY` | Voyage embeddings and reranking |
| `.env` | `WDB_KEY_SECRET` | seals each person's own Claude API key before it is stored (T58): 32 random bytes in base64, `openssl rand -base64 32`; a key sealed under one secret cannot be read under another, so a laptop on the live Atlas needs the live one |
| `.env` | `ANTHROPIC_API_KEY` | optional, yours: only the tools you run yourself use it (scorecard, `wdb_process.reread`); the API never reads it |
| `.env` | `CLERK_JWKS_URL` | Clerk's Frontend API URL + `/.well-known/jwks.json` |
| `.env` | `CLERK_AUTHORIZED_PARTIES` | origins the web app runs on; default `http://localhost:3000` |
| `.env` | `GITHUB_TOKEN` | optional: lets a link to a private WorldFish repository on GitHub be read (a fine-grained token, read-only *Contents* and *Metadata*); public repositories need none, and without it a private one fails saying so |
| `read-ui/.env.local` | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY` | Clerk keys (dashboard → API keys) |
| `read-ui/.env.local` | `WDB_API_URL` | the API; default `http://127.0.0.1:8000` |

Deployed, the same variables live in Secret Manager and Cloud Run's settings (the API) and in
Vercel's environment settings (the web app): [Deploy](#deploy).

Files go to the `wdb-kb` bucket with Google application-default credentials
(`gcloud auth application-default login`). Downloading an original needs a service account to sign
its URL, so locally, signed in as yourself, **Download original** answers 500; everything else works.

## Run it

```bash
npm run dev     # or ./run.sh, which it runs
```

It installs the web app's packages when they changed, starts the API and the web app, and opens
http://localhost:3000; Ctrl+C stops both. The same by hand:

```bash
uv run --env-file .env uvicorn wdb_api.app:app     # the API → :8000
cd read-ui && npm run dev                          # the web app → http://localhost:3000
```

`GET :8000/health` returns `"backend": "live"` when `WDB_MONGODB_URI`, `VOYAGE_API_KEY` and
`WDB_KEY_SECRET` are all set; otherwise `"off"`, and `/conversations` answers 503 ("WDB is not fully
set up yet") while the API's log names what is missing: a person never sees a setting's name.
Adding works with Atlas alone but then runs Replay with nothing recorded, so every item fails
honestly.

**Each person's own Claude API key** (T58). WDB holds no Claude key of its own: everyone adds theirs
from the account menu (top right, **Claude API key**), and WDB asks Claude with the asker's key and
reads an item with its owner's ([architecture §5](docs/architecture.md#5-adding-an-item)). Each item
added costs its owner a describe, an extract and a match call (embeddings are WDB's, on Voyage).
The API checks a new key with Anthropic (listing one model, free), seals it with AES-GCM under
`WDB_KEY_SECRET`, bound to its owner, and keeps it in Atlas `claude_keys`; the browser never gets it
back. Without a key, asking and adding answer 409 saying where to add one. Processing runs in the API
process after the response; deployed, it goes on the Cloud Tasks queue ([Deploy](#deploy)).

Browsers upload files straight to GCS through an upload session the API opens with the page's
origin; the bucket needs no CORS rule. After upgrading, run `MongoStore(uri).ensure_indexes()` once.
A changed search index (`search_indexes` in [wdb_store/store.py](wdb_store/store.py)) is updated in
place, since the cluster allows three: `ensure_search_indexes(1024)`, then `wait_for_search()`, which
waits until each serves its new definition (Atlas serves the old one meanwhile, and a search on a new
field fails until then). Passages carry their item's kind since T66; those stored before are given it
once, and again after T66's deploy for any the code before it stored:

```bash
uv run --env-file .env python -c "import os; from wdb_store.store import MongoStore; s = MongoStore(os.environ['WDB_MONGODB_URI']); s.ensure_search_indexes(1024); s.wait_for_search(1200); print(s.stamp_passage_kinds(), 'items')"
```

**Sign-in (Clerk)** — invitation-only, email code. Every page and every endpoint except `/health`
needs a signed-in user; the web app forwards the Clerk session token and
[`wdb_api/auth.py`](wdb_api/auth.py) checks it. A user's public metadata `{"role": "admin"}` makes
them an admin (review, approve, return, remove links, undo merges). Customize the session token
(dashboard → **Sessions**) so the API sees role and name:
`{"metadata": "{{user.public_metadata}}", "name": "{{user.full_name || user.primary_email_address}}"}`.

*Sign-in keeps returning to the sign-in page?* An old service worker on `localhost:3000` may be
re-sending every page load: DevTools → **Application** → **Service workers** → **Unregister**.

**Atlas** — project `WDB`, cluster on Google Cloud `europe-west1`; the database user may read and
write only the `wdb` database, and Atlas accepts connections only from addresses on the project's
access list.

**Cost** — `GET :8000/cost/report` shows each question's model calls and cost since the API
started, and the reading of added items (describe, extract, match) on lines of their own; cache
writes and reads are priced at their own rates (signed in: get a token with `await Clerk.session.getToken()` in the web app's console).

**Claude connector** — [`wdb_mcp`](wdb_mcp/) is a remote MCP server that Claude reaches with the
person's own Clerk sign-in. Its tools only read, in the reader's scope, and call no model (Voyage
alone, for search). It is its own service, so the API is not changed for it:

```bash
WDB_MCP_URL=http://localhost:8001/mcp CLERK_ISSUER=<Clerk Frontend API URL> \
  uv run --env-file .env uvicorn wdb_mcp.app:app --port 8001
```

`WDB_MCP_URL` is the connector URL exactly as Claude is given it: the tokens' audience, the only
host the server answers and the route it serves. Clerk issues such tokens once its instance has, in
`/instance/oauth_application_settings`, `client_id_metadata_documents_advertised` (Claude registers
itself with a client ID metadata document) and `aud_claim_enabled` (the token's `aud` is the URL Claude
asks for); dynamic client registration stays off. Without a token the server answers 401 and names
its metadata, `/.well-known/oauth-protected-resource/mcp` (served at `/.well-known/oauth-protected-resource`
too, for clients that look there). Each tool call logs its name, outcome, time and Voyage tokens.

Claude answers with WDB's rules through two skills: [`wdb-brain`](wdb_mcp/wdb-brain/SKILL.md) for
questions, and [`wdb-proposal`](wdb_mcp/wdb-proposal/SKILL.md) for proposals: written with a colleague
from a funder's call, or their own draft gone through section by section as Consult does, and
reviewed as a peer reviewer would. Each carries [GUIDELINES.md](wdb_answer/GUIDELINES.md) and
the honesty rules word for word, and what the two share they say word for word (tests fail when any
differ). The connector serves them to Claude as `skill://wdb-brain/SKILL.md` and
`skill://wdb-proposal/SKILL.md` (MCP's Skills extension, protocol 2026-07-28, `mcp[skills]`), so
whoever adds the connector gets them, updated with each deploy; on Team and Enterprise an Owner turns
on **Skills over MCP** under the organisation's connector settings (on by default from 2027-01-21).
For the Free plan and as a fallback each is also served zipped, at `/wdb-brain.zip` and
`/wdb-proposal.zip` (the web app's **Ask in Claude** dialog links to both), uploaded in Claude's
settings where skills are added, with code execution on. `/wdb.zip` holds both as one plugin
(`.claude-plugin/plugin.json`, then `skills/`), for a single upload; it passes `claude plugin validate`,
and the dialog moves to it once a Free-plan upload is confirmed.

## Deploy

GCP project `worldfish-ai-services`, region `europe-west1` (with Atlas and the `wdb-kb` bucket).

| Piece | What |
|---|---|
| API | Cloud Run `wdb-api`, image from [Dockerfile](Dockerfile) in Artifact Registry `wdb`; runs as service account `wdb-api`; public, but every endpoint except `/health` checks Clerk |
| Secrets | Secret Manager `WDB_KEY_SECRET`, `VOYAGE_API_KEY`, `WDB_MONGODB_URI` and, optional, `GITHUB_TOKEN`, read by `wdb-api` only; no Claude key (each person adds their own, T58) |
| Queue | Cloud Tasks `wdb-process` (3 attempts: `QUEUE_ATTEMPTS` in `wdb_api/items.py` must match) calls `POST /tasks/process/{id}` (and `/tasks/refresh/{id}`, the weekly check of one link) with a Google identity token for `wdb-api`; set by `WDB_TASKS_QUEUE`, `WDB_TASKS_URL` (the service URL), `WDB_TASKS_SA` |
| Weekly check | Once switched on ([below](#the-weekly-check-of-links)), Cloud Scheduler job `wdb-refresh` calls `POST /tasks/refresh` with the same identity token, Mondays 03:00 UTC: one task per link on `wdb-process` |
| Atlas access | all egress leaves through Cloud NAT `wdb-nat` (router `wdb-router`) from the static IP `wdb-egress`, the only address on Atlas's access list for Cloud Run |
| Sign-in | Clerk application `WDB`, production instance on `wdb.worldfish.digital` as a secondary application, since another app holds the root domain (Frontend API `clerk.wdb.worldfish.digital`; DNS: the five CNAMEs Clerk lists under Domains), set up like development (invitation-only, email code, the session-token claims above); the API's `CLERK_JWKS_URL` points at it and `CLERK_AUTHORIZED_PARTIES` is `https://wdb.worldfish.digital` |
| Web app | Vercel project `wdb` (team `worldfish`, root `read-ui/`) at `https://wdb.worldfish.digital`, its functions in `cdg1` (Paris, [read-ui/vercel.json](read-ui/vercel.json)) next to the API; `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY` (Clerk's production instance) and `WDB_API_URL` in its production environment settings; DNS: `wdb` CNAME to the value Vercel shows under Domains |
| Claude connector | Cloud Run `wdb-mcp`, the API's image started as `uvicorn wdb_mcp.app:app`; runs as service account `wdb-mcp`, which reads only `WDB_MONGODB_URI`, `VOYAGE_API_KEY` and the `wdb-kb` bucket; same egress as the API; public, but every MCP call checks a Clerk access token; deployed with the API |
| Deploy from GitHub | [ci.yaml](.github/workflows/ci.yaml) signs in to Google with Workload Identity Federation (pool `github`, provider `wdb-github`, only this repository's `main`) as service account `wdb-deploy`; no key is stored in GitHub |

Every push to `main` ships all three. Vercel builds the web app. GitHub Actions
([ci.yaml](.github/workflows/ci.yaml)) runs the [tests](#tests), builds the API image, deploys
`wdb-api` and runs [.github/smoke.sh](.github/smoke.sh): `/health` is ok, and every API path the
web app calls answers 401 signed out, never 404. It then deploys the same image to `wdb-mcp`, which
keeps its own entrypoint, account, secrets and sign-in, and checks that its metadata answers and an
unsigned call gets 401. A pull request runs the same tests. The deploy
job runs once the repository variable `GCP_WIF_PROVIDER` is set (it is, since 2026-12-18).

### Versioning and releases

The top `# WDB X.Y.Z` heading in [CHANGELOG.md](CHANGELOG.md) is the single source of truth for
the platform version. Run `npm run version:sync` (or `uv run python scripts/version.py sync`)
after adding a release heading to synchronize `pyproject.toml`, `uv.lock`, `package.json`,
`read-ui/package.json`, `read-ui/package-lock.json`, `README.md` and `USER_GUIDE.md`. CI checks
that every file agrees (`npm run version:check`), the API and web app read their version
dynamically at runtime, and [release.yaml](.github/workflows/release.yaml) creates the `vX.Y.Z`
tag and GitHub Release on push to `main`.

One-time set-up, by an owner of the project:

```bash
P=worldfish-ai-services; N=475683818267; R=europe-west1; D=wdb-deploy@$P.iam.gserviceaccount.com
REPO=1257433448   # WorldFishCenter/WDB's id: a renamed or re-created repository does not match
gcloud services enable sts.googleapis.com --project $P
gcloud iam service-accounts create wdb-deploy --project $P --display-name "WDB deploy from GitHub Actions"
gcloud artifacts repositories add-iam-policy-binding wdb --project $P --location $R \
  --member serviceAccount:$D --role roles/artifactregistry.writer          # push the image
gcloud run services add-iam-policy-binding wdb-api --project $P --region $R \
  --member serviceAccount:$D --role roles/run.developer                    # deploy this one service
gcloud iam service-accounts add-iam-policy-binding wdb-api@$P.iam.gserviceaccount.com --project $P \
  --member serviceAccount:$D --role roles/iam.serviceAccountUser           # it runs as wdb-api
gcloud run services add-iam-policy-binding wdb-mcp --project $P --region $R \
  --member serviceAccount:$D --role roles/run.developer                    # and the connector
gcloud iam service-accounts add-iam-policy-binding wdb-mcp@$P.iam.gserviceaccount.com --project $P \
  --member serviceAccount:$D --role roles/iam.serviceAccountUser           # it runs as wdb-mcp
gcloud iam workload-identity-pools create github --project $P --location global
gcloud iam workload-identity-pools providers create-oidc wdb-github --project $P --location global \
  --workload-identity-pool github --issuer-uri https://token.actions.githubusercontent.com \
  --attribute-mapping google.subject=assertion.sub,attribute.repository_id=assertion.repository_id \
  --attribute-condition "assertion.repository_id=='$REPO' && assertion.ref=='refs/heads/main'"
gcloud iam service-accounts add-iam-policy-binding $D --project $P --role roles/iam.workloadIdentityUser \
  --member principalSet://iam.googleapis.com/projects/$N/locations/global/workloadIdentityPools/github/attribute.repository_id/$REPO
gh variable set GCP_WIF_PROVIDER --repo WorldFishCenter/WDB \
  --body projects/$N/locations/global/workloadIdentityPools/github/providers/wdb-github
# wdb-api signs the short-lived URL that downloads an original (no key: IAM signs it, at no cost).
gcloud iam service-accounts add-iam-policy-binding wdb-api@$P.iam.gserviceaccount.com --project $P \
  --member serviceAccount:wdb-api@$P.iam.gserviceaccount.com --role roles/iam.serviceAccountTokenCreator
```

By hand, only while Actions cannot deploy, from a clean checkout of `main`:

```bash
P=worldfish-ai-services; IMG=europe-west1-docker.pkg.dev/$P/wdb/api:$(git rev-parse HEAD)
gcloud builds submit --project $P --region europe-west1 --tag $IMG .   # .gcloudignore keeps the KB out
gcloud run deploy wdb-api --project $P --region europe-west1 --image $IMG
.github/smoke.sh https://wdb-api-lhktrrddha-ew.a.run.app
```

The connector's service, created once by hand (CI deploys it after that; to try a branch, deploy its
image the same way). Connector URL `https://wdb-mcp-lhktrrddha-ew.a.run.app/mcp`, signing in on Clerk's
production instance; for a trial on the development one, set `CLERK_ISSUER` to its Frontend API,
`https://gentle-ant-2423.clerk.accounts.dev`:

```bash
P=worldfish-ai-services; IMG=europe-west1-docker.pkg.dev/$P/wdb/mcp:$(git rev-parse HEAD)
gcloud builds submit --project $P --region europe-west1 --tag $IMG .
gcloud run deploy wdb-mcp --project $P --region europe-west1 --image $IMG \
  --service-account wdb-mcp@$P.iam.gserviceaccount.com \
  --command uvicorn --args wdb_mcp.app:app,--host,0.0.0.0,--port,8080 \
  --network default --subnet default --vpc-egress all-traffic \
  --set-secrets WDB_MONGODB_URI=WDB_MONGODB_URI:latest,VOYAGE_API_KEY=VOYAGE_API_KEY:latest \
  --set-env-vars WDB_MCP_URL=https://wdb-mcp-lhktrrddha-ew.a.run.app/mcp,CLERK_ISSUER=https://clerk.wdb.worldfish.digital \
  --allow-unauthenticated --cpu 1 --memory 1Gi --cpu-boost --min-instances 0 --max-instances 3 --timeout 300
```

**Each person's own Claude key** (T58), once, in two steps around the release that brings it to
`main`. A new `WDB_KEY_SECRET` makes every stored key unreadable (people add theirs again), so it is
made once and kept. When your `.env` already holds one and points at the live Atlas, give Secret
Manager that same value (in place of `openssl rand …` below), so the laptop and the deployed API read
the same keys. Before the merge, the secret that seals the keys (the code still live ignores it):

```bash
P=worldfish-ai-services; R=europe-west1
openssl rand -base64 32 | tr -d '\n' | gcloud secrets create WDB_KEY_SECRET --project $P --data-file=-
gcloud secrets add-iam-policy-binding WDB_KEY_SECRET --project $P \
  --member serviceAccount:wdb-api@$P.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor
gcloud run services update wdb-api --project $P --region $R --update-secrets WDB_KEY_SECRET=WDB_KEY_SECRET:latest
```

Once the release is deployed, the API without WDB's own Claude key (removed earlier, the code still
live can neither answer nor read an item):

```bash
gcloud run services update wdb-api --project $P --region $R --remove-secrets ANTHROPIC_API_KEY
```

Change a secret with
`gcloud secrets versions add <NAME> --data-file=-` and redeploy. A new environment variable:
`gcloud run services update wdb-api --update-env-vars …`.

`GITHUB_TOKEN`, once, so links to private WorldFish repositories can be read (deploys keep it):

```bash
P=worldfish-ai-services
gcloud secrets create GITHUB_TOKEN --project $P --data-file=-     # paste the token, then Ctrl+D
gcloud secrets add-iam-policy-binding GITHUB_TOKEN --project $P \
  --member serviceAccount:wdb-api@$P.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor
gcloud run services update wdb-api --project $P --region europe-west1 --update-secrets GITHUB_TOKEN=GITHUB_TOKEN:latest
```

### The weekly check of links

WDB reads a link or GitHub repository when it is added. The weekly check asks each one whether it
changed and reads again only those that did, as a new version of the same item (architecture §5). Before
switching it on, or to see what a week would cost, ask every source without changing anything:

```bash
uv run --env-file .env python -m wdb_process.refresh   # each changed or unreachable link, and the cost of reading the changed ones
```

An item that did not change is never read again, so its links stay as the extraction of the day
found them. To read chosen items' things and links again (people's own links stay; links someone
removed are forgotten, and the estimate counts them):

```bash
uv run --env-file .env python -m wdb_process.reread ITEM_ID ...        # what each would cost; changes nothing
uv run --env-file .env python -m wdb_process.reread --go ITEM_ID ...   # read them again, and what it cost
uv run --env-file .env python -m wdb_process.reread --go --text ITEM_ID ...  # after a change to reading: the text and passages too
```

`--text` reads a document's file and cuts its passages again before its things and links; its title
and summary stay. It skips tables, whose column meanings come from describe.

Reading again can leave things no link, set-aside link or merge names any more; questions and new
mentions still find them. To delete them (about 30 s to list; refused while an item is being read):

```bash
uv run --env-file .env python -m wdb_process.prune        # lists them; changes nothing
uv run --env-file .env python -m wdb_process.prune --go   # saves them to knowledge_base/.backups/, then deletes them
```

Reading again keeps the things an item names, with the names merges gave them. To make every thing
again under changed extraction rules (T57, [architecture §4.4](docs/architecture.md#44-wholes-and-their-parts-t57)),
work on a copy of the database: set `WDB_MONGODB_URI` to the copy in front of the command (it
wins over `.env`'s); both commands refuse the live `wdb`. Each says what it would do; `--go` does it.

```bash
export COPY='mongodb+srv://…/wdb_t57?…'   # the live URI with the copy's database name
WDB_MONGODB_URI=$COPY uv run --env-file .env python -m wdb_process.rebuild start --go       # next rule version: passages and curated links move to it, merges go
WDB_MONGODB_URI=$COPY uv run --env-file .env python -m wdb_process.reread --go ITEM_ID ...  # every item in use: makes every thing afresh
WDB_MONGODB_URI=$COPY uv run --env-file .env python -m wdb_process.rebuild carry --go       # curated links follow their ends' names to the new things
```

Asking costs nothing (one request to the source, a few to GitHub when a repository was pushed);
each changed item costs what adding it did (describe, extract, match). Without `GITHUB_TOKEN`
([below](#deploy)), GitHub answers 60 requests an hour from WDB's one address, enough for about a
dozen repositories that changed: set it before there are more. Switch the check on, once, by an
owner of the project (the scheduler's first 3 jobs per billing account are free, then $0.10 a month
each):

```bash
P=worldfish-ai-services; R=europe-west1; SA=wdb-api@$P.iam.gserviceaccount.com
URL=$(gcloud run services describe wdb-api --project $P --region $R --format 'value(status.url)')
gcloud services enable cloudscheduler.googleapis.com --project $P
# The audience must be the service URL alone: the API checks it as it does the queue's (WDB_TASKS_URL).
gcloud scheduler jobs create http wdb-refresh --project $P --location $R \
  --schedule "0 3 * * 1" --time-zone UTC --http-method POST --uri "$URL/tasks/refresh" \
  --oidc-service-account-email $SA --oidc-token-audience "$URL"
gcloud scheduler jobs run wdb-refresh --project $P --location $R      # check now
gcloud scheduler jobs pause wdb-refresh --project $P --location $R    # stop; resume to start again
```

What each check found is on the item's page (Versions) and, for changes and unreachable links, in
Review's admin tools.

## Tests

```bash
uv run pytest                        # offline: Replay backends, in-memory store
cd read-ui && npm run lint && npm run typecheck && npm test && npm run build
```

GitHub Actions runs both on every pull request and push to `main` ([ci.yaml](.github/workflows/ci.yaml)).

`@pytest.mark.live` tests call real model APIs and skip without the keys. The store's
`@pytest.mark.integration` tests run against MongoDB Atlas Local in Docker (transactions, Atlas
Search, Vector Search) and skip without it:

```bash
docker run -d --name wdb-atlas-local -p 27018:27017 mongodb/mongodb-atlas-local
WDB_ATLAS_LOCAL_URI="mongodb://localhost:27018/?directConnection=true" uv run pytest wdb_store
```

Reading an `.xlsx` uses DuckDB's `excel` extension, which DuckDB downloads once per machine.

## Scorecard

Measures answering on the reference questions in `knowledge_base/.scorecard/questions.toml`
(private; only `reviewed = true` count), as a reader of the organisation's items on Atlas:

```bash
uv run --env-file .env python -m scorecard                       # Claude replayed: no Anthropic cost
uv run --env-file .env python -m scorecard --live --budget 15    # Claude routes and answers; one batch judges
uv run --env-file .env python -m scorecard --live --only A01,B02 # a few questions, for a cheap check
uv run --env-file .env python -m scorecard --live --model passages=claude-sonnet-5-5  # try a model
```

It prints one row per group (A connections, B passages, C numbers, X blended, R must refuse,
L non-English) and per expected mode: routing, expected outcome, must_include and must_not as
graded by the judge ([`scorecard/judge.py`](scorecard/judge.py)), source recall, refusal precision
and recall, the connections cite-check and exact numbers. Per-question results go to
`knowledge_base/.scorecard/results/<date>.json` (`-replay` offline; a later run the same day writes
`<date>-2.json`). `--model job=model` (repeatable) tries a model for one answering job in that run only; the store's
settings, and so the deployed app, keep theirs. A live run answers every question, then judges all the answers in one
Message Batch (half price; it usually ends within minutes). It prints what it spent, per job, records
input, cache and output tokens per job, and stops early if the API rejects the account or, with
`--budget`, once answering has spent that much. Set `WDB_KB` when the knowledge base is not at
`knowledge_base/` in this checkout.
