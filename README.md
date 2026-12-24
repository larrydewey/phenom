# Phenom

A game engine written in [Resid](https://github.com/larrydewey/Resid). It is at
its beginning: worlds of tables, ids, a grid and replay work, and nothing is
drawn. [DESIGN.md](DESIGN.md) says where it goes.

- `engine/`: the engine.
- `games/walkers/`: 10,000 people who walk, throw and fall, without a picture.
- `bench/world.resid`: what the engine's own parts of a tick cost.

With Resid installed:

```sh
tests/run.sh
residc games/walkers/main.resid -o build/walkers
build/walkers 10000 600 128      # people, ticks, rows in a piece
```
