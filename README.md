# Phenom

A game engine written in [Resid](https://github.com/larrydewey/Resid). It is at
its beginning: worlds of tables, ids, a grid, replay, ground read while one
rides over it, walking characters and saves work, and nothing is drawn.
[DESIGN.md](DESIGN.md) says where it goes.

- `engine/`: the engine.
- `games/walkers/`: 10,000 people who walk, throw and fall, without a picture.
- `games/ride/`: a rider crosses 8 km of hills and houses, read from disk on the
  way, and can save and go on.
- `bake/`: the baker, so far its readers: PNG, JPEG, Radiance HDR, glTF, Ogg
  Vorbis, TrueType and SVG icons. `bake/look.resid`
  prints what they make of a file. It packs
  textures for the GPU (BC7, BC5, ASTC) and makes their smaller copies;
  `bake/pack.resid` does so for one picture.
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
```

`tests/bake/check.py build/look DIR` reads every picture and model below DIR and
compares each with numpy's and Pillow's reading of it (needs both).
