# The compiler: RESIDC, or the one an install put in ~/.resid.
RESIDC=${RESIDC:-$HOME/.resid/bin/residc}
if [ ! -x "$RESIDC" ]; then
    echo "residc not found at $RESIDC: run install.sh in Resid, or set RESIDC" >&2
    exit 1
fi
