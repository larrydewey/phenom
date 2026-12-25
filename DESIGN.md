# Phenom: engine design

**Status, 2026-12-24: steps 1 and 2 of §22 are done, the rest is a draft.** What
exists is the world of §3, §4, §6 and §7 in `engine/`, and `games/walkers`, which
runs on it without drawing; §25 has its numbers. This is the whole design in one document, so the parts can be checked against each other.
"Settled" marks what the owner has already decided. Everything else is a
proposal, and §23 lists what is decided and what is still open.

Phenom is a game engine written in Resid. It replaces Surreal, whose ideas
are reused where they fit. Its proving game is Veilmark, which stays in Godot
until Phenom matches it (§22).

---

## 1. What it has to carry

Measured in Veilmark's repository on 2026-12-22, unless marked.

| Fact | Consequence |
|---|---|
| World of 8 × 8 km, eight regions, about 30 minutes on foot between far towns | Streaming; positions that stay exact far from the origin (§5, §6) |
| Ashford's square draws 34 million triangles counting shadows; 1.4 GB of video memory (Veilmark's own notes) | Automatic levels of detail and culling on the GPU, or integrated graphics cannot run it (§14) |
| 220 GLB models, 3.7 million source triangles, 298 animation clips, a median rig of 58 joints and one of 729 | The importer and the animation system (§11, §12) |
| Textures are JPEG (755) and PNG (407); materials use nine glTF extensions | The decoders and the material model (§12, §14) |
| 1,117 Ogg Vorbis files, mono, 44.1 kHz | A Vorbis decoder (§15) |
| 1.4 MB of JSON game data: quests, dialogue, spells, recipes | Data tables are a first-class asset (§13) |
| Towns whose people live by the clock; caravans simulated by formula while nobody looks | Simulation at two levels of detail (§5.4) |
| Two to four players, who may split up across the map; dedicated server | Several streamed areas at once (§17) |
| Remappable keys, gamepad in every menu, large full-screen interface | Input actions (§16) and an interface library (§19) |
| Players reshape terrain, build settlements; dungeons are rebuilt from a seed | A baked world plus a saved record of changes (§5.5, §18) |

## 2. Rules that do not bend

1. **No ambient authority, at four levels** (settled). The game holds only the
   grants its `main` lists. Each engine system holds only its own. Gameplay
   holds none. Mods and assets are data and hold none.
2. **World state is packed columns** (settled): a record of lists, where row
   `i` of every list is the same entity.
3. **A system is a pure function** (settled). It reads only its parameters and
   replaces only what it returns.
4. **One schedule function holds the World** (settled) and imports systems
   with `@requires()`, so the compiler proves they touch nothing outside.
5. **What a system cannot write, it asks for** (settled): it returns requests,
   which the owning system checks.
6. **Threads start inside a system's own function** (settled), never in the
   schedule.
7. **Everything that parses bytes from outside is total.** A broken model,
   save, packet or mod is an `Err`, never an abort.
8. **The same inputs give the same world on the same platform, whatever the
   thread count** (settled). Saves load on every platform.
9. **Memory safety is never traded for speed.** What the compiler cannot prove
   it copies; the engine then changes shape until it can be proved.

## 3. The shape of the program

```
 ┌──────────────── game process: Resid only ────────────────┐
 │  schedule (holds World)                                   │
 │    input → streaming → gameplay → AI → physics →           │
 │    animation → rules → structure → extract                 │
 │  io region      audio region      net region               │
 └────┬──────────────────┬────────────────┬──────────────────┘
      │ shared memory    │ socket         │ UDP
 ┌────▼─────────────┐  ┌─▼──────────┐  ┌──▼─────────┐
 │ GPU host         │  │ sound      │  │ other      │
 │ (Vulkan, later   │  │ server     │  │ players    │
 │ a Resid driver)  │  └────────────┘  └────────────┘
 └──────────────────┘
        offline: the baker (§12), confined, no network
```

The simulation runs at a fixed **60 ticks a second**. Drawing runs at whatever
rate the machine manages and blends between the last two ticks. A slow frame
never changes the simulation; if a machine cannot hold 60 ticks the game slows
down rather than skipping.

### 3.1 Schedule

```resid
World tick(World w, InputFrame input, List(Arrival) arrived) {
    World { .clock, .bodies, .people, .health, .grid, .. } = w;
    Clock t = advance(clock);
    Bodies b1 = steer(bodies, input, t);
    Grid g = grid_build(b1.sector, b1.x, b1.z, b1.live);
    AiOut ai = think(people, b1, g, t);
    Physics p = step(b1, ai.moves, g, t);
    Health h = settle_harm(health, ai.harm.concat(p.harm));
    ...
}
```

The World is taken apart, each column is moved to the system that owns it, and
the results are put back. That shape matters: a column with one owner is
updated in place, and one that is still held elsewhere is copied. `--own-report`
runs in CI on the schedule, and **a column that starts being copied fails the
build**.

### 3.2 Work inside a system

- Rows are split into **pieces of a fixed size**, chosen for each system by what
  a row costs (`walkers` uses 128). The size never depends on how many cores
  there are, and results are joined in piece order. That is what
  makes rule 8 true.
- A piece *hands over* the part of the columns it writes and is *lent* what it
  reads. This is why hand-over and packed lists come first.
- A system calls `par_rows` (`lib/par.resid`) on the record of the columns it
  owns. Columns that one system writes together are therefore a record of their
  own inside the table.
- Below about 0.2 ms of work a system runs on one thread.

## 4. World tables

### 4.1 One table for each kind of thing

Tables are fixed when the game is compiled, such as `Bodies`, `People`,
`Creatures`, `Projectiles`, `Doors`. There is no run-time "add any component to
any entity": the compiler could not check it, and Veilmark has a few dozen
kinds, not thousands. A thing with parts in several tables holds the other
parts' ids.

```resid
type Bodies = {
    List(Int) id;             // who: the stable id of row i
    List(Int(32)) sector;     // which square of the world (§6)
    List(Float(32)) x; List(Float(32)) y; List(Float(32)) z;
    List(Float(32)) vx; List(Float(32)) vy; List(Float(32)) vz;
    List(Int(32)) shape;
    List(UInt(8)) flags;
};
```

Numbers that are read together sit in packed columns, 4 bytes each, in the
layout the GPU reads. Rare or odd state (a name, an inventory) lives in a
separate table that hot loops never touch.

### 4.2 Identity

An id is one `Int`: 24 bits of slot, 24 bits of generation, 5 bits of table. It
stays under 2^53, so a list stores it without a box. A directory maps slot to
row. Following an id to something that has died gives `None`, never a stranger
that took its slot: the generation differs. A slot whose generations are used
up is never given out again.

### 4.3 Adding and removing

Entities appear and disappear at **one point in the tick**, in the `structure`
step:

1. Systems return `Spawn` and `Remove` requests during the tick.
2. The step sorts them by (system, piece, position in the piece), so the order
   does not depend on threads.
3. Removals first: the last row moves into the hole, in every column of the
   table, and the directory is updated.
4. Then additions at the end, taking free slots lowest first.

So row numbers are stable for a whole tick and never beyond it. Nothing stores
a row number across ticks; ids are for that.

### 4.4 Requests

A request is a plain value with the asker's id: `Harm {from, to, amount, kind}`.
The system that owns the column checks it (is the target alive, in reach, able
to be hurt) and applies it. Mods use the same door (§20).

## 5. World streaming

### 5.1 Cells

The world is a grid of **128 m cells**, 64 × 64 for Veilmark. The baker writes
each cell as three independent parts:

| Part | Holds | Needed by |
|---|---|---|
| **Ground** | height samples, collision shapes, walkable surface | the simulation |
| **Things** | the entities that start here | the simulation |
| **Looks** | meshes, textures, grass, lights | drawing only |

### 5.2 Loading without breaking determinism

Disk speed must not change what happens. So:

- **Ground and Things are requested early and required at a fixed distance.**
  They enter the World on the tick a player comes within 256 m, no earlier. If
  they have not arrived by then, the simulation waits. It never runs without
  them. (Veilmark once let the player fall through ground still being built.)
- They are requested at 512 m, which is over 15 seconds ahead at a gallop.
- **Looks** arrive whenever they arrive and change only the picture. A coarse
  whole-world version is always in memory, so a missing cell looks plain, not
  empty.

### 5.3 The IO region

One long-lived region reads files, checks and unpacks them. It holds
`filesystem(readonly)` for the content folder and nothing else. The World never
touches a file. Cells are asked for and handed over through channels. Each cell
has its length and SHA-256 in the pack's head, so a damaged one is refused by
name.

### 5.4 Far away

Beyond the loaded cells people and caravans are **records with a formula**, as
Veilmark's `whereabouts(party, minute)` already does. When a cell loads, its
people become entities at the place the formula gives. When it unloads they
become records again. The change is made in one function for each kind, and a
test checks that going out and back loses nothing.

### 5.5 A world that changes

The baked world is never edited. Each cell has a **change record**: things
taken, killed, built, terrain raised. It is applied when the cell loads, and it
is what a save holds (§18).

**Built so far** (`engine/ground.resid`, `pack.resid`, `stream.resid`, and
`games/ride`): Ground and Things in one part of the file, and no Looks. A tick is
*given* the cells that must come in on it, so it can neither wait nor read. Two
things are simpler than planned: walls are upright boxes found through squares of
8 m, in place of the baked tree of §7, and the change record is one list for the
whole world, searched when a cell comes in.

## 6. Positions

A 32-bit float is exact to about half a millimetre at 8 km and gets worse
beyond. That is visible in a first-person hand and unkind to physics.

**Proposal, and built that way:** a position is a **sector** (a square of
1,024 m, one `Int(32)`) and a `Float(32)` offset from its middle. A power of two
rather than 1 km, so that moving a position between sectors rounds nothing. It is then exact to 0.03 mm anywhere, in
any size of world, stays packed, and the GPU gets offsets relative to the
camera's sector without conversion. An entity changes sector 16 m past the
edge, so one that walks along a border does not flicker between two.

The cost: code that compares two positions must go through `gap(a, b)`. Only
`engine/place.resid` knows how a sector is laid out, so one 64-bit float each
stays possible (§23).

## 7. Spatial lookup

"Who is near here" is asked thousands of times a tick, by AI, combat, sound and
co-op.

- **Moving things: a hash grid rebuilt every tick** with a counting sort into
  packed columns: `start` for each bucket and `row` for each entity. 4 m
  buckets. Rebuilding is cheaper than keeping a tree correct, has no history,
  and so cannot depend on the order of past changes. Things larger than a
  bucket go in a second, coarser grid.
- **Fixed things: a tree baked in each cell** (four boxes to a node, tested
  together with `Vec`).
- **Queries**: `near(point, radius)`, `ray(from, to)`, `sweep(shape, from, to)`,
  `box(..)`. Results come back in row order, so nothing depends on the tree's
  shape.
- Target: 10,000 moving things rebuilt in under 0.3 ms on one core of the P14s.

## 8. Physics

All Resid (settled). Aimed at Veilmark, which needs solid characters,
projectiles, ragdolls and some loose objects, not machines.

- **Shapes:** sphere, capsule, box, convex hull (32 corners at most), height
  field, triangle mesh (fixed things only).
- **Characters** are capsules moved by sweeping, not by forces: steps, slopes,
  sliding, standing on moving ground. This is what makes a game feel right and
  it is built first.
- **Fast things** (arrows, blades) sweep their whole path each tick, so nothing
  passes through a wall. A blade sweeps an arc between two ticks.
- **Loose bodies:** a solver with small substeps and soft contacts (four a
  tick), with contacts remembered between ticks. Contacts are coloured so that
  no two in a colour share a body; colours run one after another and each
  colour's contacts in parallel pieces. The colouring goes by row order, so the
  result does not depend on threads.
- **Sleep:** a group that has been still for half a second is skipped.
- **Joints:** ball, hinge, fixed and distance; enough for doors, chains and
  ragdolls.
- **Not in the first version:** cloth, fluids, vehicles, soft bodies.

Contact results are ordinary values: `List(Touch)`. Gameplay reads them on the
same tick.

## 9. Gameplay code

- Gameplay is Resid, in modules imported with `@requires()`. It gets columns to
  read and returns new values and requests.
- **State machines are sums**, so the compiler reports a state nobody handles.
- **Random numbers** come from `roll(seed, tick, entity, use)`, a function and
  not a stream. Adding a roll in one place then changes nothing elsewhere.
- **Time** is a tick count. Real time never enters the simulation.
- **Reloading while working:** the World is saved to shared memory, the new
  build starts and loads it (the window and GPU host stay). Target: under two
  seconds from saving a file. The compiler's own speed for a game-sized program
  is unknown and measured first (§21).

## 10. AI and finding a way

- **Thinking is spread out.** Each creature thinks every 4 to 16 ticks by
  distance, on the ticks its id says, so the load is even and repeatable.
- **Behaviour** is a scoring table in data: a list of actions, each with the
  conditions that raise or lower it. Designers and mods can change it.
- **Paths** use the walkable surface baked with each cell, with links across
  cell borders. Long routes use the road graph first. Path requests are
  answered under a fixed budget a tick, oldest first.
- **Built or broken walls** change the surface: only the 16 m tiles touched are
  baked again, by the same code the baker uses.

## 11. Animation

- **Clips** are baked: unmoving joints dropped, turns stored in 48 bits,
  positions in ranges, with an error limit measured at the skin (0.5 mm), not
  at the joint.
- **Poses** are columns: all turns, then all positions. A pose is a slice, and
  blending two is one loop.
- **The blend graph is data**: clips, blends, layers with masks, transitions.
  It is checked and flattened by the baker.
- **Root motion** moves the capsule through physics, so an animation can never
  push someone through a wall.
- **Fixing up:** two-bone reach for hands and feet, looking, aiming.
- **Two uses, kept apart.** Combat needs the hand on the tick a blade lands, so
  *those few joints* are computed in the simulation. The full body is computed
  only for figures on screen, at a lower rate when far away, and never feeds
  back into the simulation.
- **Skinning** is done on the GPU. Joint matrices are written straight into
  shared memory.
- **One skeleton for people.** Veilmark dresses all its peoples from two base
  bodies; retargeting happens in the baker.
- **Ragdolls** start from the current pose and use §8's joints.

## 12. Asset import: the baker

`phenom bake` turns source files into packs. The game never reads a source
file, so none of these decoders ship in it.

- **Reads:** glTF 2.0 and GLB with the nine extensions Veilmark uses, PNG,
  JPEG, Radiance HDR, Ogg Vorbis, TrueType, the filled shapes of SVG that icons
  are made of, scenes and data tables. All
  decoders are Resid, total, and fuzzed. No FBX: Veilmark has none, and Blender
  writes glTF.
- **Each file is decoded in a region with no grants.** A hostile model can at
  worst fail to import.
- **Writes** packs named by the SHA-256 of their contents. Baking the same input
  gives the same bytes on any machine, so results are cached by the hash of the
  input and the baker's version, and only changed files are baked again.
- **Meshes** become clusters of up to 124 triangles, with coarser versions of
  groups of clusters, so detail changes smoothly without hand-made levels. A
  group's rim does not move when it is thinned, so whatever mix of levels is
  drawn has no cracks. No level adds corners, so joints and shapes move them all.
- **Textures** become BC7 and BC5 for PCs and ASTC for Android. The encoders are
  a large piece of work and slow in any language; a fast mode is for daily use
  and a slow one for release. All take 16 bytes for 4 x 4 points. In a normal
  packed as BC5 the two numbers are red and green; as ASTC, red and cover. The
  shader makes the third.
- **Smaller copies** are averaged as light, normals as arrows, and the cover of
  leaves is raised so that they do not thin out far away.
- **Vorbis files** are checked and repacked, not encoded again.
- **A model** is one file of columns the GPU can read as they are. Places are
  three numbers of 16 bits on a grid as fine as the model's size allows, a power
  of two so that they are exact; directions are two of 16 bits; a corner hangs
  on its four strongest joints. Of a clip's keys only those are kept that the
  skin would miss by a tenth of a millimetre for that track alone.
- **What the game reads of all this it checks once**, strictly, so that nothing
  after needs to. The baker reads each model back before it says it is good.
- **Credits** stand in a `credits.toml` beside the files, for its folder and
  those below: a table for each work, with its files, title, maker, licence and
  source. A file that none names is not baked, nor is one whose licence asks for
  a name that is missing. The credits screen reads the pack made of them.
  Veilmark ships CC BY work and must name it.

## 13. Data tables

Items, spells, quests, dialogue: rows in JSON files, checked against a Resid
record type.

- **The record is the schema.** A game's data folder has a file `rows.resid`
  with its types. The record `Rows` in it names the tables: `List(Ore) ores` is
  `ores.json` beside it. The baker reads the types, so it needs nothing of the
  game's own.

  ```resid
  pub type Tier = Int where value >= 1 && value <= 8;
  pub type OreRow = Int;
  pub type IconAsset = Str;
  pub type Ore = { Str id; Str name; Tier tier; Option(OreRow) needs; IconAsset icon; };
  pub type Rows = { List(Ore) ores; };
  ```

- **A wrong field, a missing one, a missing reference or a number out of range
  is an error** with file, line and the way to the value:
  `data/ores.json:3: iron.tier: 9 is no Tier: value >= 1 && value <= 8`. Nothing
  is packed then.
- **References** are of a type named for the record, `OreRow`, written by id
  (`"iron"`) and baked to row numbers. `...Asset` is a file that is baked too.
- **Choices** are written in small letters, `"deep_frost"`, and with what they
  hold as `{"harm": {...}}`. No two types of a Resid program may have a choice
  of the same name, so one may start with its type's: `EffectHarm`.
- **People write less.** A record may be a list of its fields in order; a list of
  records an object by id; a list of one thing the thing alone.
- **The game loads one packed file, not JSON.** `bake reader` writes the
  functions that read it from the same types. They check each number against its
  rule again, and each row number against its table.
- Mods add and change rows through the same checks (§20).

## 14. Drawing

The GPU host's plan (`PLAN-gpu-host.md` in the Resid repository) covers how commands reach the GPU.
This is what Phenom sends.

- **Extract:** at the end of a tick, one function reads the World and writes
  this frame's columns to shared memory: positions, turns, joints, lights,
  sounds. Packed columns are one copy each. Nothing after that point touches
  the World, so the next tick starts at once.
- **The GPU decides what is drawn.** The scene lives in GPU buffers, and a
  compute pass culls and picks levels of detail. The program sends tens of
  commands a frame, not thousands.
- **The frame is a graph of passes** that state what they read and write. The
  host derives barriers.

### 14.1 One scene, three levels

| | Pixel 8a | ThinkPad P14s | Desktop card, later |
|---|---|---|---|
| Target | 30 frames, 720p scaled up | 60 frames, 1200p scaled up | 60+, 1440p |
| Geometry | about 1 million triangles after culling | about 5 million | about 20 million |
| Visibility | one pass, tile-friendly | triangle-id buffer, then shading | same |
| Sun shadow | 2 maps | 3 maps, cached when still | 4 maps |
| Light from surroundings | baked probes | baked probes | traced, later |
| Texture memory | 700 MB | 1.5 GB | 4 GB |

These are targets to test, not measurements. One material model and one set of
assets serve all three; the level is picked at start and can change while
running.

- **Materials** are a fixed set of inputs (colour, normal, roughness, metal,
  glow, cloth, clear coat, cut-out) with a few surface kinds: standard, skin,
  hair, leaves, glass, water, terrain. That covers what Veilmark's two dozen shader
  files do, apart from its special effects (§14.2).
- **Terrain** is a height field in nested rings, with a layer map, triplanar
  cliffs and edits from §5.5.
- **Grass and leaves** are placed by the GPU from the layer map.
- **A bad pixel is contained.** Not-a-number and infinite values are cleaned
  before the glow pass. One such pixel made Veilmark flash white.

### 14.2 Shaders

**Shaders are Resid functions** (settled), compiled to SPIR-V by the Resid
compiler. A shader is a pure function already, the types are shared with the
columns it reads, and there is one language to learn and one checker to trust.

- The subset: `Float(32)`, `Int(32)`, `UInt(32)`, `Bool`, `Vec`, matrices,
  records of these, functions without recursion, loops with a bound the compiler
  can see. No lists, strings, maps or spawns. Anything else is a compile error
  naming the line.
- Buffers and textures are parameters of view types. An index is checked, and
  reading outside gives zero. The check disappears where the reducer proves it.
- The host accepts only SPIR-V that this compiler made. How it knows is in
  Resid's `PLAN-gpu-shaders.md` §3.
- Shaders a mod brings are not allowed. A mod may set a material's values.

The fallback, if this proves too invasive for the compiler, is WGSL with its
own parser and checker in Resid.

## 15. Audio

- **The mixer is Resid**, in a region of its own: 48 kHz, blocks of 256 samples
  (5.3 ms). It holds no grant but its output.
- **The simulation asks for sounds**; it never learns whether one was heard.
  Requests carry a place, an id and an importance.
- **Voices:** 64 mixed, the rest tracked silently by importance and distance,
  so a sound that becomes audible starts in the right place.
- **Place:** level, direction, low-pass for distance and walls (one ray each, a
  few a frame), and one reverb for each kind of room.
- **Music and beds** are data: moods, layers, cross-fades and the quiet between
  pieces, as Veilmark's music director does.
- **Decoding:** short sounds are unpacked when their cell loads, music as it
  plays.
- **Output on Linux:** the PulseAudio protocol over its Unix socket, which
  PipeWire also speaks. Pure Resid, no driver. **On Android** the mixer's
  blocks go to the shell process, which plays them (§23). **Hafen** is not known yet.
- **Never late:** the mixer allocates nothing once started, and it is given its
  own core budget. An underrun is counted and shown in the profiler.

## 16. Input

- **Devices** give raw events: keyboard, mouse, gamepad, touch. Window input
  comes from `resid-gui`'s Wayland and X11 clients. Gamepads on Linux need new
  device descriptors for `/dev/input`, read-only (§21, N6).
- **Actions** are what the game sees: `attack`, `interact`, `move`. Each has a
  name, default bindings for every device, and hold, tap and double-tap rules.
  Every binding can be changed, and text shown to the player asks for the
  binding rather than naming a key.
- **An `InputFrame` for each tick** holds the actions' values. It is the only
  way input enters the simulation, so recording input frames records a game.
- **Touch** is a layout of virtual sticks and buttons that produce the same
  actions.
- **Accessibility** is here, not in each game: remapping, hold-to-toggle, stick
  dead zones, one-handed layouts.

## 17. Co-op

The host's game runs the world and sends it to the others (settled). Two to
four players, or a dedicated server, which is the same program without drawing.

- **The host simulates around every player.** Players may be kilometres apart,
  so up to four areas are loaded. This doubles or quadruples the host's
  simulation work and is the hardest performance case in the engine.
- **What is sent:** 20 times a second, each client gets the changes to the
  entities near it since the last state it confirmed. Because a tick's World is
  a value, "changes since tick N" is a comparison of columns, and a lost packet
  needs no special handling.
- **Size:** positions to 1 cm, turns in 32 bits. Target: under 256 kbit/s for
  each client in a town.
- **Your own character** moves at once on your machine by running the same
  movement code, and is corrected when the host disagrees. Everything else is
  shown 100 ms in the past, smoothly. Hits are decided by the host, checking
  where the target was when you saw it, at most 200 ms back.
- **Clients are not trusted.** A client sends input frames, never state. The
  decoder is total and fuzzed, and every rate is limited.
- **Different machines are fine.** A client never simulates what others see, so
  a phone and a PC can play together though their arithmetic differs.
- **Transport:** UDP, encrypted, with the key exchange Resid's TLS already has
  (post-quantum hybrid). A join code carries the host's key fingerprint, so
  nobody in the middle can pose as the host. A password and an allow-list, no
  accounts, no matchmaking.
- **Each player's own things** (character, charter, choices) are a record in the
  host's save, and a copy goes to the player.
- **Joining** sends the seed, the change records and the current cells. Packs
  and mods must match by hash; a mismatch names the file.

## 18. Saves

- **A save is the World**: the tables' columns, the change records, the clock,
  the seed and the quest state. Nothing derived is saved.
- **Format:** CBOR (already in the standard library, with a strict decoder) with
  columns as packed little-endian byte strings. Floats are saved as their exact
  bits, so a save made on ARM loads unchanged on a PC. After loading, the two
  platforms may drift apart, as settled.
- **Saving does not stop the game.** The World is immutable, so the IO region is
  handed that tick's value and writes it while play goes on. The price: a
  column changed during the write is copied once. For Veilmark's size that is a
  few megabytes.
- **Never lose one:** written beside the old file, checksummed, flushed, then
  renamed. The last good save is kept. A damaged one is refused with its reason
  and the previous one offered.
- **Old saves:** each table has a version, and a function brings it up one
  version. Every released version keeps a sample save that CI loads.
- **Missing mods:** rows from a mod that is gone are kept aside and return with
  it. The player is told.
- **A save is untrusted input.** People share saves.

**Built so far** (`engine/save.resid`, `games/ride/keep.resid`): all but the
versions, the missing mods and offering the previous save, which is kept but must
be chosen by hand. Checking a loaded save covers everything the schedule relies
on, such as ids that lead to their row and beasts that have ground under them.
A save names its pack and is refused with another.

## 19. Interface, text and tools

Not on the original list, but Veilmark is a large interface with a world behind
it.

- **Interface library:** `resid-gui`'s layout and widgets, drawn by Phenom.
  Screens are functions from state to a tree. Focus by gamepad is part of
  layout, not added by each screen.
- **Text:** outlines from TrueType in the baker, drawn from distance fields;
  line breaking and fallback fonts. Right-to-left and complex scripts are later
  work and are said to be missing until then.
- **In-game tools:** an inspector (any table, any row), a profiler with CPU and
  GPU on one line, a view of loaded cells, a step-by-tick control, and
  **replay**: a recorded game played back exactly, which is how bugs are
  reported and fixed.
- **When something fails:** an abort in a system's region comes back as an
  `Err`. In development the game stops on that tick with the World intact. In a
  release it writes a rescue save and a report and closes. It never plays on
  with a half-applied tick.

## 20. Mods

Settled: data first, WebAssembly later, limited by instruction count.

**First, data.** A mod is a pack: data rows, scenes, models, textures, sounds,
translations.
- It goes through the same baker checks. It cannot name a file or address
  outside itself.
- Rows are added or changed by name. Two mods that change the same field are
  reported, and the load order decides.
- Limits on size, texture memory and entity count are per mod, and shown.

**Later, WebAssembly.** An interpreter in Resid, so a mod is still data to us.
- It sees what gameplay sees, through the same views, and returns the same
  requests. It holds no grant, and there is none it could ask for.
- It runs for a fixed number of instructions each tick. Counting instructions
  and not time keeps rule 8. A mod that runs out is stopped for that tick and
  named to the player.
- Not-a-number results are made uniform, since WebAssembly leaves their bits
  open.
- Mods that affect the simulation run on the host only; clients need them only
  for looks.
- An interpreter will be perhaps 20 to 50 times slower than compiled code. Data
  tables must therefore carry most of what a mod wants.

## 21. Scene files, and what Resid still needs

Code first, with scenes as text (settled), and a visual editor later that reads
and writes the same files.

**TOML** (settled), with one table for each entity, read by `resid-toml`.

```toml
[scene]
version = 1
cell = [31, 40]

[smithy_door]
kind = "door"
at = [12.5, 0.0, -3.25]
turn = 90
leads_to = "shops/ashford_smithy"
locked = false

[anvil]
kind = "prop"
model = "props/anvil"
at = [14.0, 0.0, -1.5]
```

- **The table's name is the entity's permanent name.** Saves and other scenes
  refer to it, and TOML itself refuses two of the same.
- **Fields are checked** against the Resid record for that `kind`; unknown ones
  are errors with a line number. The record `Scene` in `rows.resid` (§13) names
  the kinds: `List(Door) door`. What is no list is a table of its own, as
  `Head scene`. Things refer to each other (`DoorRow`) and to rows by id.
- **Reuse:** `kind = "scene"`, with `from = "houses/vale_cottage"`, `at` and
  `turn`, and `[name.set.door]` for the few things that differ in its `door`. Its
  things are then called `name/door`, and their `at` and `turn` move along.
- **Later: one way to print it.** `phenom fmt` orders fields by the record,
  numbers to the millimetre. An editor that changes one thing changes one line,
  so two people's work merges.
- **Later: large scatterings** (grass, 46 small ruins) are rules with a seed, not
  thousands of tables. A rule is a kind like any other to the baker.
- **Units:** metres, degrees, y up, facing -z, as glTF and Godot do.

### 21.1 What Resid still needs

| | Missing today | Needed by |
|---|---|---|
| **P1**, **P2**, **N1**, **N2**, **N3**, **N9** | Nothing: lists handed to regions, 4-byte columns, `par_rows`, channels, a cheap start and shortening a list where it lies are in Resid | |
| **N4** | GPU access: the host is in; its real commands wait for a run on the P14s | Drawing (`PLAN-gpu-host.md`) |
| **N5** | Resid functions to SPIR-V | Shaders |
| **N6** | Read-only `/dev/input` descriptors | Gamepads on Linux |
| **N7** | A program Android can start, with window, touch and sound | Android |
| **N8** | Compile time for a game-sized program: the compiler takes about 34 s for itself | Working speed |

## 22. Order of work

Each step ends in something that runs, with its numbers written down.

1. **Language:** N1, N2, N3, and P1 and P2 merged. *Done.*
2. **World:** tables, ids, schedule, spatial lookup, structure step, replay.
   *Test: 10,000 walkers, no drawing; the same result on 1, 2, 4 and 8 threads.*
   *Done, §25.*
3. **Ground:** cells, streaming, characters, saves. *Test: cross the whole world
   at a gallop without drawing, save and load on the way, x86 and ARM.*
   *Done under emulation for ARM, §25; not on a device.*
4. **Baker:** glTF, images, sound, data tables, scenes. *Test: every Veilmark
   asset bakes; hostile files are refused.*
5. **Picture:** GPU host, shaders, the P14s level. *Test: Ashford's square at 60
   frames.*
6. **Feel:** animation, combat, input, audio, interface. *Test: one fight,
   played by a person.*
7. **Together:** co-op, dedicated server. *Test: four players in four regions.*
8. **Android**, then **mods**, then the visual editor.
9. **Veilmark moves over.**

Steps 2 to 4 need no GPU, so they run while step 5's host is built.

**Phenom matches Godot for Veilmark when** all of this is true: every asset
bakes; its heaviest views run at least as fast as in Godot on the P14s; all
of its rule tests pass, ported; a save round-trips; four players finish a
dungeon; and a person has played the opening hour and prefers it.

**Budget for a tick and a frame on the P14s**, 16.6 ms, as targets:

| Simulation | ms | Drawing | ms |
|---|---:|---|---:|
| Gameplay and AI | 2.0 | Extract and copy | 0.7 |
| Physics | 2.0 | Commands and the host | 0.5 |
| Animation | 1.5 | GPU, in parallel | 14.0 |
| Lookup, structure, rest | 1.0 | | |
| **Together** | **6.5** | | |

## 23. Decided, and still open

Decided by the owner on 2026-12-23:

1. **Shaders are Resid** (§14.2).
2. **Android's foreign code** lives in one small shell process: window, touch
   and sound, from a short fixed list. The game itself stays all Resid.
3. **The GPU host copies uploads once more** than first planned, because AMD's
   driver refuses our shared memory. §22's 0.7 ms for the copy must hold with
   both copies in it.

Still open, with this document's proposal:

1. **Sector positions** (§6), rather than one 64-bit float each.
2. **Hafen.** What a program gets there for graphics, sound and input is not
   known here. It decides whether Hafen can come before a Resid GPU driver.

## 24. What could sink it

- **Speed of parallel work.** `par_rows` is safe and the world step fits its
  part of §22's budget on the test machine. Physics and animation are still to
  show the same.
- **Integrated graphics.** Ashford as it stands is far beyond it. Automatic
  levels of detail are not optional.
- **The size of the baker.** Texture encoders and cluster building are each
  serious work.
- **Co-op with a split party** multiplies the host's simulation. If four areas
  do not fit, the honest limit is fewer active creatures in each.
- **Memory while saving and drawing.** Every place that keeps an old column
  alive causes a copy. The ownership report in CI is what keeps this from
  creeping in.

## 25. Measured

**The baker, 2026-12-25.** All of Veilmark's sources, 2,149 files of 1 GB with
what lies beside them, for a PC with the fast packing: 4 minutes 5 s with 3
threads on the same busy machine, 1.8 GB in 3,245 packs. Four plants from Poly
Haven are refused, rightly: each names a picture that is not in the project.

- Every model was read again from outside and held against its file: nodes stand
  within 5 parts in 10 million, no corner is further off than half a step of its
  grid, normals and tangents turn by less than 0.004 degrees, weights are off by
  less than 1/160.
- Clips shrank from 28.4 MB to 3.0 MB. At the skin, looked at on up to 400 places
  of each model, they are off by at most 0.58 mm, where 0.5 was the aim: 3 of the
  229 models go past it.
- Not one of 9,000 damaged packs stopped the game's readers, and each model that
  was still read held together.
- The same bytes on x86 and on ARM under emulation, for a PC and for Android.
- Tangents a file lacks are made here, not by MikkTSpace, which many bakers of
  normal maps use: a seam may show where a map was baked for that. Not looked at.
- **Not built yet:** `phenom fmt` and scatterings (§21).

**Data tables, 2026-12-25.** All 41 of Veilmark's, 1.4 MB of JSON, held against
208 types drawn from them. They bake in 0.2 s into 773 KB, and a program that
does nothing but read them is done in 27 ms. All 46,186 values are what Python
reads in the JSON.

- One field must change: a sound's `loop` is sometimes `true` and sometimes a
  number of seconds.
- The types were drawn from the files by a script, so they are looser than those
  one would write: no reference between tables was checked.
- The reader for them is 3,500 lines and takes the compiler 16 s.

**Clusters, 2026-12-25.** All 233 of Veilmark's models, 4.88 million triangles,
became 124,902 clusters in 237 s of one thread on the same machine, still busy;
the longest, a cliff of 194,080 triangles, took about 11 s.

- From 12 points of view each, what is drawn has no crack in any of them, in 12
  made surfaces that are hard (sheets on each other, 3,000 triangles on one
  edge, no corner shared), and the finest level is the file's, triangle for
  triangle.
- The coarsest levels together have 109,906 triangles. Where a model stays finer,
  it is made of many small pieces.
- How far a level is off, measured by 400,000 points on each side, is about what
  the clusters say of themselves, in the three models measured. A helmet of
  36,238 triangles is as near with 11,342 and 5,503 as meshoptimizer gets
  with as many; at 2,347 its mean distance is 1.3 times, and at 684 2.2 times
  meshoptimizer's, which works on the whole surface at once and here kept only
  places.
- The same bytes on x86 and on ARM under emulation.

**Packed textures, 2026-12-25.** One thread of the same cloud machine, with
Resid's test suites on the other three. Decibels are how near the packed picture
is to the source, unpacked by texture2ddecoder; more is nearer, and past about
45 no one sees a difference. Beside it bc7enc (in etcpak) and ARM's astcenc at
about the same pains, each in millions of points a second:

| | Phenom | others |
|---|---:|---:|
| BC7 fast, map of the world | 42.8 dB, 14 | 42.9 dB, 19 |
| BC7 fast, a cliff's colours | 46.7 dB, 11 | 47.0 dB, 18 |
| BC7 slow, map of the world | 44.9 dB, 0.6 | 45.2 dB, 1.5 |
| BC7 slow, a cliff's colours | 47.9 dB, 0.4 | 48.2 dB, 1.0 |
| BC5 fast, normals of mail | 37.1 dB, 14 | |
| ASTC fast, map of the world | 43.0 dB, 12 | 45.9 dB, 5 |
| ASTC slow, map of the world | 45.3 dB, 0.8 | 46.3 dB, 1.5 |
| ASTC fast, normals of mail | 33.1 dB, 4 | 35.3 dB, 0.7 |
| ASTC slow, normals of mail | 35.6 dB, 0.6 | 37.2 dB, 0.4 |

- The smaller copies are what numpy makes of the same sums, or one step of 255
  beside it. All ten of a map 1,520 wide take 0.25 s, with reading it.
- 84 packings of small pictures give the same bytes on x86 and on ARM under
  emulation, slow and fast.
- **Not built:** ASTC blocks larger than 4 x 4, which would save a phone memory,
  and BC7's other four ways, two of which are for clear pictures.
- **Not measured:** the P14s and any phone.

**The baker's readers, 2026-12-25.** PNG, JPEG, Radiance HDR, JSON, glTF 2.0,
Ogg Vorbis, TrueType and SVG icons, on the same cloud machine:

- **Every picture and model Veilmark has is read, and read right:** 1,028 PNGs
  point for point as Pillow reads them, 784 JPEGs as libjpeg does, and 233
  models number for number as numpy reads their buffers. All models take 2 s.
- **Sounds:** all 1,117 have the length they say, and no sample is off by more
  than 0.0000004 from ffmpeg's decoder. The sky is right to the bit; the three
  fonts are the same as fontTools reads them, and so are the 96 icons (curves to
  a few hundred-thousandths of a point).
- 180,000 damaged files were each refused or read; none stopped the reader, and
  none got it past 1.5 GB.
- **Refused by name:** progressive and CMYK JPEG, interlaced PNG, and in glTF
  lines, points, strips, sparse accessors, cubic curves and buffers packed with
  Draco or meshopt. Veilmark has none of them. A model may hold at most 128
  million numbers.
- Also refused: Vorbis with floors of the first kind (an old
  way that no encoder at hand writes) and chained files; a font without outlines of its own kind
  (OpenType's CFF); in SVG styles, transforms, groups that say something, lines
  along paths, and gradients. A font's hints and its newer pair tables (GPOS)
  are passed over.
- The SVG reader found a fault in the Resid compiler: a record rebuilt in place
  from its own fields could keep an old value. It needs a Resid with that fixed.
- Sheen and any extension a file does not require are passed over.

**The ground step, 2026-12-24.** `games/ride`: a rider gallops at up to 14 m/s
from one end to the other of a made-up land 8 km long and 2 km wide, 48,000 ticks
or 13 minutes. The land has hills, houses and about 6 beasts in each cell. They
graze, flee, get struck, and are remembered when they are left behind. On a cloud
machine with 4 shared cores, not the P14s:

| | middle | one in a hundred | most |
|---|---:|---:|---:|
| Tick, with 200 to 400 beasts and 60 to 100 cells | 0.09 ms | 0.2 ms | 0.4 to 4 ms |
| Handing a world to the region that saves | 0.03 ms | | |
| One character's step on ground among 120 yards | 0.001 ms | | |

- The world at the end is the same, bit for bit, with a slow disk, with a save
  on the way, going on from that save, and on ARM under emulation, which also went
  on from a save made on x86.
- **Disk.** A cell is asked for when its near edge is at least 640 m away, and
  must be there at 384 m, 18 seconds later at a gallop. Played for 50 seconds at
  60 ticks a second, no tick after the first waited for one, even when every read
  took 100 ms. At 500 ms the longest wait was 10 s, and the world was still the
  same.
- 1,500 saves with bytes changed inside their body were each refused or played on.
- A character is an **upright cylinder**, not yet the capsule of §8. It climbs
  steps and slopes, slides along walls and falls. Moving ground is not built.
- **Not measured:** the P14s, any ARM device, and a land with as much in a cell as
  Veilmark's.


**The world step, 2026-12-24.** `games/walkers`: 10,000 people walk about a
square 512 m wide, keep clear of each other, throw bolts, are hurt, fall and are
replaced. Six systems, a grid, requests, ids across two tables, input and
replay. On a cloud machine with 4 shared cores, not the P14s:

| | middle | one in a hundred |
|---|---:|---:|
| Tick, plain loops | 2.7 to 3.6 ms | 4.1 to 6.4 ms |
| Tick, pieces of 128, 1 thread | 3.3 to 4.7 ms | 5.0 to 5.1 ms |
| Tick, pieces of 128, 2 threads | 2.8 ms | 3.7 ms |
| Tick, pieces of 128, 4 threads | **2.0 ms** | 2.6 to 3.7 ms |
| Grid of 10,000 (limit 0.3 ms, §7) | 0.19 ms | 0.37 ms |
| Everyone asks who is within 2 m | 2.2 ms | 2.2 to 3.3 ms |
| Structure step, 100 leave and 100 come | 0.025 ms | 0.08 ms |
| The same step in a table of 100,000 | 0.13 ms | 1.1 ms |

§22 gives gameplay, AI, lookup and structure 3.0 ms together.

- The world is the same, bit for bit, on 1, 2, 4 and 8 threads, for two sizes
  of piece and for plain loops, compared every 16 ticks (`tests/run.sh`). An
  ARM build under emulation gave the same world too, over 100 ticks; nothing
  promises that yet.
- Importing the systems with no capability at all (rule 4) made a tick four
  times slower at first. Resid's compiler now leaves the run-time check out
  where it proves that nothing can reach it.
- **Shortening a table copies nothing.** It did at first, whatever left: 0.09
  and 1.5 ms for the two structure steps above. Resid now shortens a list that
  nobody else holds where it lies.
- `tests/copies.txt` lists every place in the engine and the game where the
  compiler decides at run time whether to copy, or copies. A new line fails the
  tests.
- **Not measured:** the P14s, and any ARM device.
