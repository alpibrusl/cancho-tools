#!/bin/sh
# tests/lock_enoent.sh [BUILD] -- a lock file that several processes make at the same moment (contract/atomic.cho, `open_lock`).
# macOS answers ENOENT to some of them. Linux does not, so here strace puts that answer in: four times, and the writer asks again
# and succeeds; every time, as for a directory that is gone, and it stops and says `io.not-found`. Needs Linux, strace and jq.
set -eu
build=$(cd "${1:-build}" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT; cd "$work"
printf 'two\n' > new; bad=0
# traced INJECT TOOL ARGUMENT...: one run on a fresh a.txt; its openings in `trace`, its answer in `said`, its status in $got
traced() {
  inject=$1; tool=$2; shift 2; got=0
  rm -f ./*.cancho-lock b.txt; printf 'one\n' > a.txt
  strace -f -qq -o trace -e trace=openat ${inject:+-e "inject=openat:error=ENOENT:when=$inject"} "$build/$tool" --root . "$@" > said < new || got=$?
}
# check NAME STATUS RULE TIMES TOOL ARGUMENT...: the first opening of the lock file and those after it, TIMES in all, answer ENOENT
check() {
  name=$1 status=$2 rule=$3 times=$4; shift 4
  traced '' "$@"; first=$(grep -n 'a.txt.cancho-lock' trace | head -n 1 | cut -d: -f1)
  case $times in always) when=$first+ ;; *) when=$first..$((first + times - 1)) ;; esac
  traced "$when" "$@"
  injected=$(grep -c 'a.txt.cancho-lock.*INJECTED' trace || true); said=$(jq -r '.error.rule // "ok"' said)
  echo "$name: ENOENT $injected times, exit $got, $said"
  if [ "$injected" = 0 ] || [ "$got $said" != "$status $rule" ]; then echo "FAILED: expected exit $status, $rule"; bad=1; fi
}
sha=$(printf 'one\n' | sha256sum | cut -c 1-64)
for times in 1 4; do
  check replace 0 ok $times replace --old one --new two a.txt
  check write 0 ok $times write --if-sha256 "$sha" --stdin a.txt
  check move 0 ok $times move a.txt b.txt
done
check 'replace, always' 3 io.not-found always replace --old one --new two a.txt
[ "$(cat a.txt)" = one ] || { echo "FAILED: a refused replace changed the file"; bad=1; }
exit $bad
