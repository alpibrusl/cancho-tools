#!/bin/sh
# deps/cancho-token at TOKEN_REV, the revision .github/workflows/ci.yml names (docs/token.md section 6): `token` signs
# with its src/token.cho, which is checked out here and never copied. Run from the repository's root, before
# `cancho build`. Idempotent: an existing checkout is moved to the revision.
set -eu
cd "$(dirname "$0")/.."
REV=$(sed -n 's/^ *TOKEN_REV: *\([0-9a-f]\{40\}\).*/\1/p' .github/workflows/ci.yml | head -1)
[ -n "$REV" ] || { echo "deps.sh: no TOKEN_REV in .github/workflows/ci.yml" >&2; exit 2; }
if [ ! -d deps/cancho-token/.git ]; then
    mkdir -p deps
    git clone -q https://github.com/alpibrusl/cancho-token deps/cancho-token
fi
git -C deps/cancho-token fetch -q origin
git -C deps/cancho-token checkout -q "$REV"
echo "deps/cancho-token at $REV"
