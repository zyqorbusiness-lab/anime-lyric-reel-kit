#!/usr/bin/env bash
# Integrate lane patches one at a time, gating after every merge.
#
#   scripts/integrate.sh patches/*.patch          # apply in the order given
#   scripts/integrate.sh --no-gate patches/*.patch
#   scripts/integrate.sh --status                 # what is on the integration branch
#
# Rules this script enforces:
#   * work happens on the `integration` branch, so `master` stays clean and every lane's patch still applies
#   * a patch that will not apply is left un-applied and reported; the tree is restored before moving on
#   * after each successful apply the full pipeline runs (make_reel + qc); a red gate is reported, not hidden
#   * nothing is ever amended or squashed: each lane's commit message survives
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

PLAN=examples/example-05/plan.json
LINES=examples/example-04/lyrics_source.txt
DEFAULT_BRANCH=$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||')
if [ -z "${DEFAULT_BRANCH:-}" ]; then
  if git rev-parse --verify main >/dev/null 2>&1; then DEFAULT_BRANCH=main; else DEFAULT_BRANCH=master; fi
fi
BASE=$(git rev-parse --short "$DEFAULT_BRANCH")
GATE=1
STATUS=0
PATCHES=()

for arg in "$@"; do
  case "$arg" in
    --no-gate) GATE=0 ;;
    --status) STATUS=1 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) PATCHES+=("$arg") ;;
  esac
done

if [ "$STATUS" = 1 ]; then
  echo "$DEFAULT_BRANCH: $(git rev-parse --short "$DEFAULT_BRANCH")"
  if git rev-parse --verify integration >/dev/null 2>&1; then
    echo "integration: $(git rev-parse --short integration)"
    git log --oneline "$DEFAULT_BRANCH..integration" | sed 's/^/  /'
  else
    echo "integration: (not created yet)"
  fi
  exit 0
fi

if [ ${#PATCHES[@]} -eq 0 ]; then
  echo "no patches given; see --help"; exit 2
fi

if ! git rev-parse --verify integration >/dev/null 2>&1; then
  git switch -c integration "$BASE" || exit 1
else
  git switch integration || exit 1
fi
if [ -n "$(git status --porcelain)" ]; then
  echo "working tree is dirty - commit or stash before integrating"; exit 1
fi

applied=(); failed=(); gated=()
for p in "${PATCHES[@]}"; do
  name=$(basename "$p" .patch)
  if git am --3way "$p" >/tmp/am.log 2>&1; then
    applied+=("$name")
    if [ "$GATE" = 1 ]; then
      echo "== gate after $name"
      if python3 tools/make_reel.py "$PLAN" --lines "$LINES" --out out/integration.mp4 \
           >/tmp/gate.log 2>&1 && grep -q "GATE: PASS" /tmp/gate.log; then
        gated+=("$name:PASS")
        grep -E "GATE:|entry gap|exit gap|lyric gate|shot median" /tmp/gate.log | sed 's/^/   /'
      else
        gated+=("$name:FAIL")
        echo "   GATE FAILED - last 15 lines:"
        tail -15 /tmp/gate.log | sed 's/^/   /'
      fi
    fi
  else
    failed+=("$name")
    echo "== $name did not apply"
    tail -6 /tmp/am.log | sed 's/^/   /'
    git am --abort >/dev/null 2>&1
  fi
done

echo
echo "---- summary ----"
printf 'applied : %s\n' "${applied[*]:-none}"
printf 'failed  : %s\n' "${failed[*]:-none}"
printf 'gates   : %s\n' "${gated[*]:-none}"
echo "$DEFAULT_BRANCH stays at $BASE; integration is $(git rev-parse --short integration)"
echo "fast-forward when everything is green:  git switch $DEFAULT_BRANCH && git merge --ff-only integration"
[ ${#failed[@]} -eq 0 ] || exit 1
case " ${gated[*]:-} " in
  *:FAIL*) echo "a gate failed - not fit to fast-forward"; exit 1 ;;
esac
exit 0
