#!/usr/bin/env bash
# This file is part of LeadScraper-Google.
#
# (c) Christian Säum <Christian.Saeum@Web-SEO-Consulting.eu> - Web-SEO-Consulting.eu
#
# This source file is subject to the GNU Affero General Public License v3
# that is bundled with this source code in the file LICENSE.
#
# Runs the Forgejo CI workflow locally (no push, no pull request needed).
#
# Usage:
#   FORGEJO_RUNNER=/path/to/forgejo-runner scripts/ci-local.sh [forgejo-runner exec options]
#   FORGEJO_RUNNER=/path/to/forgejo-runner scripts/ci-local.sh -j lint
#
# Only COMMITTED changes are tested (the script works on a clean clone of the current
# branch), exactly like the real CI. The shell-based checkout steps are swapped for
# actions/checkout, which `forgejo-runner exec` replaces by copying the clone into the job
# container. Everything else in the workflow stays untouched.
set -euo pipefail

RUNNER="${FORGEJO_RUNNER:-forgejo-runner}"
WORKFLOW=".forgejo/workflows/ci.yml"

if ! command -v "${RUNNER}" >/dev/null 2>&1 && [ ! -x "${RUNNER}" ]; then
  echo "forgejo-runner not found. Set FORGEJO_RUNNER=/path/to/forgejo-runner" >&2
  exit 1
fi

REPO_DIR="$(git rev-parse --show-toplevel)"
BRANCH="$(git -C "${REPO_DIR}" branch --show-current)"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT

if [ -n "$(git -C "${REPO_DIR}" status --porcelain -- . ':!STATUS.md' ':!.idea')" ]; then
  echo "Note: uncommitted changes are NOT part of this run (commit them first)." >&2
fi

git clone -q --no-hardlinks --branch "${BRANCH}" "${REPO_DIR}" "${WORK_DIR}"
cd "${WORK_DIR}"

python3 - "${WORKFLOW}" <<'PY'
import re
import sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
pattern = r"      - name: Checkout[^\n]*\n(?:        [^\n]*\n|\n)*?(?=      - name: |\n  \S|\Z)"
text = re.sub(pattern, "      - uses: actions/checkout@v4\n", text)
open(path, "w", encoding="utf-8").write(text)
PY

"${RUNNER}" exec -W "${WORKFLOW}" -E push "$@"
