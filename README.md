# Phenom

A game engine written in [Resid](https://github.com/larrydewey/Resid). It is at
its beginning: worlds of tables, ids, a grid, replay, ground read while one
rides over it, walking characters and saves work, and nothing is drawn.
[DESIGN.md](DESIGN.md) says where it goes.

- `engine/`: the engine.
- `games/walkers/`: 10,000 people who walk, throw and fall, without a picture.
- `games/ride/`: a rider crosses 8 km of hills and houses, read from disk on the
  way, and can save and go on.
- `bake/`: the baker. It turns PNG, JPEG, Radiance HDR, glTF, Ogg Vorbis, TrueType
  and SVG icons into packs the game reads (`engine/looks.resid`,
  `engine/media.resid`), and bakes only what changed. A file whose licence no `credits.toml`
  says is refused. A game's data tables (JSON) and scenes (TOML) are held
  against its own record types, and `bake reader` writes the functions that read
  them back.
- `bench/world.resid`: what the engine's own parts of a tick cost.

With Resid installed:

```sh
tests/run.sh
residc games/walkers/main.resid -o build/walkers
build/walkers 10000 600 128      # people, ticks, rows in a piece

residc games/ride/make.resid -o build/make
residc games/ride/main.resid -o build/ride
build/make build/land 64 16 5    # cells of 128 m each way, seed
build/ride go build/land 48000 0

resid-manifest depmap $PWD/resid.toml build/depmap
residc bake/bake.resid -depmap build/depmap -o build/bake
build/bake ASSETS build/packs            # or: android, slow, most=2048, threads=8
```

The baker needs [resid-toml](https://github.com/larrydewey/resid-toml) and
[resid-serial](https://github.com/larrydewey/resid-serial) beside this
repository; `resid-manifest` is Resid's `tools/resid-manifest.resid`.

`tests/bake/check.py build/look DIR` reads every picture and model below DIR and
compares each with numpy's and Pillow's reading of it (needs both).
`tests/bake/models_check.py ASSETS build/packs` holds each baked model against its
file (needs numpy).
