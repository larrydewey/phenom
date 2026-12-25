# The compiler: RESIDC, or the one an install put in ~/.resid.
RESIDC=${RESIDC:-$HOME/.resid/bin/residc}
if [ ! -x "$RESIDC" ]; then
    echo "residc not found at $RESIDC: run install.sh in Resid, or set RESIDC" >&2
    exit 1
fi
# Where the packages of resid.toml are: resid-toml and resid-serial, checked
# out beside this repository.
MANIFEST=${MANIFEST:-$(dirname "$RESIDC")/resid-manifest}
depmap() { "$MANIFEST" depmap "$PWD/resid.toml" "$1" > "$1.log" 2>&1 || { cat "$1.log" >&2; exit 1; }; }
