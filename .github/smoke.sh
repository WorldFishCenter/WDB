#!/usr/bin/env bash
# After a deploy: /health is ok, and every API path the web app calls exists on the deployed API.
# Signed out, each path answers 401 to the method it serves (405 to the others), never 404.
# Run from the repo root: .github/smoke.sh <api-url>
set -euo pipefail
api=${1:?usage: .github/smoke.sh <api-url>}

# The API scales to zero; its cold start takes about 5 s.
curl -fsS -m 30 --retry 5 --retry-all-errors "$api/health" | grep -q '"status": *"ok"' \
  || { echo "FAIL /health is not ok"; exit 1; }
echo "ok   /health"

# The paths the web app sends through its /api/core proxy, read from its call(...) sites; an id (its
# own segment, `/${id}`) becomes x, and any other `${...}` is a query string, dropped (`/overview${params(f)}`).
paths=$(grep -rhoE 'call(<[^(]*>)?\(["`]/[^"`?]*' read-ui/lib read-ui/app read-ui/components \
  | sed -E 's/.*["`]//; s#/\$\{[^}]*\}#/x#g; s/\$\{.*//' | sort -u)
[ -n "$paths" ] || { echo "FAIL found no API calls in read-ui"; exit 1; }

failed=0
for path in $paths; do
  codes="" signed=0 bad=0
  for method in GET POST PATCH DELETE; do
    code=$(curl -s -o /dev/null -m 30 -w '%{http_code}' -X "$method" "$api$path")
    codes+=" $code"
    case $code in 401) signed=1 ;; 405) ;; *) bad=1 ;; esac
  done
  if [[ $signed == 1 && $bad == 0 ]]; then
    echo "ok   $path"
  else
    echo "FAIL $path (GET POST PATCH DELETE:$codes)"; failed=1
  fi
done
exit $failed
