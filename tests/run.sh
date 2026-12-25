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

depmap "$W/depmap"

# The tests beside the code, and those over several modules.
for f in $(grep -lE '^test "' engine/*.resid bake/*.resid games/*/*.resid tests/*_test.resid); do
    if "$RESIDC" test "$PWD/$f" --testbin-dir "$W" -depmap "$W/depmap" > "$W/log" 2>&1; then ok; else bad "$f"; tail -20 "$W/log"; fi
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

# The ride: a land of 64 by 12 cells crossed from end to end, read cell by
# cell. Whether the disk is slow, and whether it was saved and gone on with on
# the way, the world is the same.
if "$RESIDC" "$PWD/games/ride/main.resid" -o "$W/ride" --own-report "$W/own-ride" > "$W/log" 2>&1 \
    && "$RESIDC" "$PWD/games/ride/make.resid" -o "$W/make" > "$W/log" 2>&1 && "$W/make" "$W/land" 64 12 5 > /dev/null; then ok; else bad "games/ride does not build"; tail -20 "$W/log"; fi
mkdir "$W/saves"
"$W/ride" go "$W/land" 48000 0 > "$W/across" 2> "$W/log" || bad "the ride: $(cat "$W/across")"
grep -qE 'rider in cell [0-9]+, ' "$W/across" && [ $(($(sed 's/.*in cell \([0-9]*\),.*/\1/' "$W/across") % 64)) = 63 ] && ok || bad "the ride does not cross the land: $(cat "$W/across")"
"$W/ride" save "$W/land" 48000 0 "$W/saves" 20011 2> /dev/null | cmp -s - "$W/across" && ok || bad "saving changes the world"
"$W/ride" on "$W/land" "$W/saves/ride.save" 48000 0 2> /dev/null | cmp -s - "$W/across" && ok || bad "going on from a save is another world"
"$W/ride" go "$W/land" 5000 0 2> /dev/null > "$W/a"; "$W/ride" go "$W/land" 5000 20 2> /dev/null | cmp -s - "$W/a" && ok || bad "a slow disk changes the world"
# A second save leaves the first as .old; a damaged save, another land's and a
# damaged cell are refused by name.
"$W/ride" save "$W/land" 300 0 "$W/saves" 200 > /dev/null 2>&1; [ -s "$W/saves/ride.save.old" ] && [ ! -e "$W/saves/ride.save.new" ] && ok || bad "the save before is not kept"
head -c 3000 "$W/saves/ride.save" > "$W/cut"; "$W/ride" on "$W/land" "$W/cut" 400 0 > "$W/out" 2>&1; [ $? = 2 ] && grep -q "the save is cut" "$W/out" && ok || bad "a cut save: $(cat "$W/out")"
"$W/make" "$W/other" 64 12 6 > /dev/null; "$W/ride" on "$W/other" "$W/saves/ride.save" 400 0 > "$W/out" 2>&1; [ $? = 2 ] && grep -q "another world" "$W/out" && ok || bad "another land's save: $(cat "$W/out")"
python3 -I - "$W/other" <<'EOF'
import sys
f = open(sys.argv[1], "r+b"); b = bytearray(f.read())
at = 21 + 768 * 36 + 100
for c in range(768):
    b[at] ^= 1; at += int.from_bytes(b[21 + c * 36:25 + c * 36], "little")
f.seek(0); f.write(b)
EOF
"$W/ride" go "$W/other" 400 0 > "$W/out" 2>&1; [ $? = 1 ] && grep -q "its bytes are not the ones" "$W/out" && ok || bad "a damaged cell: $(cat "$W/out")"

# The baker's readers: every kind of picture, model, sound, font and icon as
# others read it (want.txt, from make.py), and damaged files, which may be refused
# but may not stop it.
if "$RESIDC" "$PWD/bake/look.resid" -o "$W/look" > "$W/log" 2>&1; then
    python3 -I tests/bake/same.py "$W/look" > "$W/log" 2>&1 && ok || { bad "a file is read otherwise"; head -c 3000 "$W/log"; }
    python3 -I tests/bake/fuzz.py "$W/look" 100 > "$W/log" 2>&1 && ok || { bad "a damaged file"; cat "$W/log"; }
else bad "bake/look does not build"; tail -20 "$W/log"; fi
if "$RESIDC" "$PWD/bake/pack.resid" -o "$W/pack" > "$W/log" 2>&1; then
    python3 -I tests/bake/packs.py "$W/pack" > "$W/log" 2>&1 && ok || { bad "a picture packs otherwise"; cat "$W/log"; }
else bad "bake/pack does not build"; tail -20 "$W/log"; fi
if "$RESIDC" "$PWD/bake/cluster.resid" -o "$W/cluster" > "$W/log" 2>&1; then
    python3 -I tests/bake/shapes.py "$W/shapes"
    SUMS=tests/bake/clusters.txt python3 -I tests/bake/clusters.py "$W/cluster" "$W"/shapes/*.glb > "$W/log" 2>&1 && ok || { bad "a surface's clusters are wrong"; cat "$W/log"; }
else bad "bake/cluster does not build"; tail -20 "$W/log"; fi

# The baker as a whole: small models that have everything it keeps, against
# their files; the same bytes as ever, for a PC and for Android; a second run
# that bakes nothing; and what the game reads of all that, damaged.
if "$RESIDC" "$PWD/bake/bake.resid" -o "$W/bake" -depmap "$W/depmap" > "$W/log" 2>&1 && "$RESIDC" "$PWD/bake/read.resid" -o "$W/read" > "$W/log" 2>&1; then
    cp -r tests/bake/whole "$W/one"; cp tests/bake/files/{few.ttf,curves.svg,runs.hdr,grey.jpg} $(ls tests/bake/files/*.ogg | grep -v /x_ | head -2) "$W/one"
    for t in pc android; do
        "$W/bake" "$W/one" "$W/$t" $t > "$W/log" 2>&1 || { bad "the baker"; cat "$W/log"; }
        grep "^$t	" tests/bake/baked.txt | cut -f2- | cmp - "$W/$t/names" > "$W/log" 2>&1 && ok || { bad "baked for $t: other bytes"; cat "$W/log"; }
    done
    python3 -I tests/bake/models_check.py "$W/one" "$W/pc" > "$W/log" 2>&1 && ok || { bad "a baked model is far from its file"; cat "$W/log"; }
    "$W/bake" tests/bake/files "$W/pc" > "$W/log" 2>&1; tail -1 "$W/log" | grep -q "^46 baked, 36 refused" && ok || { bad "the baker takes or refuses other files"; cat "$W/log"; }
    mkdir -p "$W/bare/in"; cp tests/bake/files/{few.ttf,curves.svg} "$W/bare/in"; printf '[a]\nfiles = ["f*.ttf", "gone.*"]\nlicence = "own"\n' > "$W/bare/in/credits.toml"
    "$W/bake" "$W/bare" "$W/none" > "$W/log" 2>&1; [ $? = 1 ] && printf 'in/curves.svg\trefused: no credits.toml says whose it is\nin/credits.toml:2: a.files[1]: in/gone.* is no file here\n1 baked, 2 refused\n' | cmp - "$W/log" && ok || { bad "a file without a licence"; cat "$W/log"; }
    touch "$W/then"; "$W/bake" "$W/one" "$W/pc" > "$W/log" 2>&1; [ -z "$(find "$W/pc" -newer "$W/then" -type f ! -name names)" ] && ok || bad "the baker bakes again what it has"
    cp "$W"/android/????????????????* "$W/pc/"
    python3 -I tests/bake/packs_fuzz.py "$W/read" "$W/pc" 100 > "$W/log" 2>&1 && ok || { bad "a damaged pack"; cat "$W/log"; }
    # Tables and scenes: the reader the baker writes is the one beside the
    # types, and what the game reads is what the files say; then damaged packs
    # and damaged files.
    G=tests/bake/game; packed() { awk -F'[\t ]' -v f="$1" -v d="$W/game/" '$1 == f { print d $3 }' "$W/game/names"; }
    "$W/bake" reader $G/data/rows.resid ../../../../engine | cmp - $G/data/rows_read.resid > "$W/log" 2>&1 && ok || { bad "the reader of tests/bake/game is not what the baker writes"; cat "$W/log"; }
    "$W/bake" $G "$W/game" > "$W/log" 2>&1 && cmp tests/bake/game_names.txt "$W/game/names" >> "$W/log" 2>&1 && ok || { bad "tables or scenes: other bytes"; cat "$W/log"; }
    if "$RESIDC" "$PWD/$G/show.resid" -o "$W/show" > "$W/log" 2>&1; then
        "$W/show" $(packed data/rows.resid) $(packed scenes/houses/cottage.toml) $(packed scenes/vale.toml) 2>&1 | diff tests/bake/game.txt - > "$W/log" && ok || { bad "tables or scenes read otherwise"; cat "$W/log"; }
        python3 -I tests/bake/game_fuzz.py "$W/bake" "$W/show" "$W/game" 300 > "$W/log" 2>&1 && ok || { bad "a damaged table or scene"; cat "$W/log"; }
    else bad "$G/show does not build"; tail -20 "$W/log"; fi
else bad "bake/bake or bake/read does not build"; tail -20 "$W/log"; fi

# Where the compiler may copy a list or a record of the engine or the game
# rather than write into it. A new line here is a column that something keeps
# alive (DESIGN.md §24).
cat "$W/own" "$W/own-ride" | grep '^own ' | grep -v 'inplace$' | grep -v 'argbad (fresh)' | grep -v '^own __mlib_' | sed -E 's/__m[A-Za-z0-9_]*_(engine|games_[a-z0-9]+)_([a-z0-9]+)_resid__/\2./g; s/__rs[0-9]+//g' | sort -u > "$W/copies"
[ "${1:-}" = --copies ] && cp "$W/copies" tests/copies.txt
if diff tests/copies.txt "$W/copies" > "$W/diff"; then ok; else bad "other copies than tests/copies.txt says (< there, > now)"; cat "$W/diff"; fi

echo "$pass passed, $fail failed"
[ $fail = 0 ]
