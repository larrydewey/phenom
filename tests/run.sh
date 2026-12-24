#!/usr/bin/env bash
# Every test. `tests/run.sh --copies` also writes tests/copies.txt again:
# look at the difference before committing it.
set -uo pipefail
cd "$(dirname "$0")/.."
. tests/env.sh
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
pass=0; fail=0
ok() { pass=$((pass + 1)); }
bad() { fail=$((fail + 1)); echo "FAIL $1"; }

# The tests beside the code, and those over several modules.
for f in $(grep -lE '^test "' engine/*.resid games/*/*.resid tests/*_test.resid); do
    if "$RESIDC" test "$PWD/$f" --testbin-dir "$W" > "$W/log" 2>&1; then ok; else bad "$f"; tail -20 "$W/log"; fi
done

# The walkers.
if ! "$RESIDC" "$PWD/games/walkers/main.resid" -o "$W/walkers" --own-report "$W/own" > "$W/log" 2>&1; then
    bad "games/walkers does not build"; tail -20 "$W/log"; echo "$pass passed, $fail failed"; exit 1
fi

# One world, however many threads work on it and whatever the pieces: the
# plain loops write the replay, and every other way of running must match its
# sum every 16 ticks and at the end.
"$W/walkers" record "$W/run" 7 10000 240 0 > "$W/want" || bad "record"
want=$(sed 's/.*sum //' "$W/want")
for threads in 1 2 4 8; do
    for piece in 64 1000; do
        got=$(RESID_PAR_THREADS=$threads "$W/walkers" play "$W/run" 10000 $piece)
        if [ "$got" = "the same world for 240 ticks, sum $want" ]; then ok; else bad "$threads threads, pieces of $piece: $got"; fi
    done
done
# A world that differs is noticed, and a file that is no replay is refused.
"$W/walkers" play "$W/run" 9999 0 > "$W/out"; [ $? = 1 ] && grep -q "another world by tick 16" "$W/out" && ok || bad "a different world passes"
head -c 100 "$W/run" > "$W/cut"; "$W/walkers" play "$W/cut" 10000 0 > "$W/out"; [ $? = 2 ] && ok || bad "a cut replay is read"

# Where the compiler may copy a list or a record of the engine or the game
# rather than write into it. A new line here is a column that something keeps
# alive (DESIGN.md §24).
grep '^own ' "$W/own" | grep -v 'inplace$' | grep -v 'argbad (fresh)' | grep -v '^own __mlib_' | sed -E 's/__m[A-Za-z0-9_]*_(engine|games_[a-z0-9]+)_([a-z0-9]+)_resid__/\2./g; s/__rs[0-9]+//g' | sort -u > "$W/copies"
[ "${1:-}" = --copies ] && cp "$W/copies" tests/copies.txt
if diff tests/copies.txt "$W/copies" > "$W/diff"; then ok; else bad "other copies than tests/copies.txt says (< there, > now)"; cat "$W/diff"; fi

echo "$pass passed, $fail failed"
[ $fail = 0 ]
