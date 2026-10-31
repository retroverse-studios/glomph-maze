# Glomph Maze — Full Code Audit

Date: 2026-10-31. Scope: C game (src/ + include/, ~13k LOC, ncurses),
Python rewrite (python/glomph/, ~1.3k LOC), CMake, CI, packaging, docs.

## Baseline (verified by running)

- C: `cmake -B build -DCMAKE_BUILD_TYPE=Debug && cmake --build` — builds,
  14 warnings. `ctest` — 4/4 pass, but they only exercise `--help`,
  `--version`, `--legal` and invalid-option exits.
- C binary with no arguments (or `-M`): prints `Usage:` and exits 2.
  **The game cannot start at all** (H1).
- `cmake --install` — fails (H3).
- Python: `python -m glomph --list` works from the source tree;
  `ruff check` 13 errors; `mypy` 4 errors; no tests exist for the rewrite.
  `python/pyproject.toml` references a `python/README.md` that does not
  exist, so building the package as configured cannot succeed.

## HIGH

### H1. C argument loop has no braces — game exits 2 on every launch

`src/args.c:248-255`: the `while (getopt_long(...))` loop body is only
`handle_info_options(...)` (which exits for -h/-V/-k/-L). The display,
audio, file and dump handlers and the whole option `switch` run once,
after the loop, with `i == -1` — straight into `default:` at
`args.c:336-339` (SUMMARY + `exit(2)`). Every other option
(-m/-s/-t/-d/-l/-g/-M/-S/-T/…) is dead, and even a bare `glomph` cannot
start. Introduced by the args.c extraction (6d176eb). The CMake smoke
tests pass precisely because the only working options are the ones they
test.

### H2. CI never runs

`.github/workflows/ci.yml` triggers on branch `master` (repo is `main`),
runs `make clean all` (no Makefile — CMake only), tests `./glomph-maze`
(binary is `glomph`), lints `inc/` (directory is `include/`) and references
`src/mygetopt.c` (under `src/getopt/`). Every step after checkout would
fail if it ever ran. This is how H1 shipped unnoticed.

### H3. Install rules reference a layout that no longer exists

`CMakeLists.txt:153-193` installs directories `lvl/ chr/ spr/` and files
`THANKS NEWS` (verified: `cmake --install` errors out). Data now lives in
`assets/{mazes,tiles,sprites,sfx}`. Even with that fixed, the game locates
data relative to the working directory / executable dir
(`fopen_datafile`, `src/utils.c`), not the install prefix — `PRIVATEDATADIR`
is never defined by the CMake build, so an installed binary only works
when run from a build tree (which cheats via asset symlinks).

### H4. Python rewrite cannot be installed or run outside the source tree

- `python/pyproject.toml:7` `readme = "README.md"` → file missing.
- Assets are not package data; `__main__.py` hunts for them relative to
  the repo root (`parent.parent.parent / "assets"`), so an installed
  `glomph` console script finds no mazes.
- `simpleaudio` is imported optionally but declared nowhere; the
  documented beep fallback is unreachable because `SoundEngine.enabled`
  requires simpleaudio and `beep()` is never called from `play()`
  (`sound.py:37-76`). Sound is silently always off.

## HIGH — Python gameplay logic (all probe-verified)

### P1. Power pellets don't count toward winning

`Maze.dot_count` counts DOT cells only (`maze.py:66`), `remove_dot`
decrements only for DOT (`maze.py:88-89`), and the win check is
`dot_count <= 0` (`game.py:176`). A level can be "won" with every pellet
uneaten, while `dots_eaten` (which counts pellets) can exceed
`total_dots` (which doesn't) — the HUD ratio can pass 100%.

### P2. Scatter-mode ghosts are harmless

Collision handling (`game.py:200-215`) only acts on `FRIGHTENED` (eat) and
`HUNTING` (die). In scatter waves ghosts are in `GhostState.SCATTER`, so
they pass through the hero with no effect for the first ~7 seconds of
every wave.

### P3. Extra lives are skipped on large score jumps

`game.py:219` awards only if `score >= threshold > score - 10`. Eating a
ghost (+200…1600) or pellet (+50) across a threshold fails the predicate
forever (verified arithmetically). Track awarded thresholds instead.

### P4. Multi-level files never advance; hero can wrap through any edge

`__main__.py` always plays `mazes[0]` and winning ends the program —
`GameState.level` is never incremented. Separately, `Maze.at`/passability
wrap every coordinate modulo the grid (`maze.py:72-90`), so movement wraps
top↔bottom as well as at tunnels, and the hero can enter the ghost-house
door (DOOR is passable for everyone). Hero/ghost swaps also tunnel:
collision is only checked after ghosts move, so hero and ghost crossing
each other in one tick never collide.

## MEDIUM — C

- **C1. Maze dimensions unbounded, int-overflow allocations.**
  `readmaze` checks `rw/rh/rn < 1` only (`maze_io.c:82-88`), then
  `malloc(*levels * *h * (*w+1))` in `int` arithmetic (also repeated in
  `args.c:424-475`). A crafted header like `1 99999x99999` overflows to a
  small allocation before the fill loops. Local-file threat model, but
  the fix is cheap: cap dimensions and compute sizes in `size_t` with
  overflow checks. (Could not fuzz the parser end-to-end because H1
  blocks reaching it with `-m`.)
- **C2. Dead colour-pair branch.** `src/myman.c:1105`:
  `(!pen[...] & A_REVERSE)` — `!` binds first, so the value is
  `1 & A_REVERSE == 0`; the reverse-video reuse path never runs.
  Intended `!(pen[...] & A_REVERSE)`. Flagged by -Wall as
  logical-not-parentheses.
- **C3. Warning debt as signal.** 14 build warnings include an unused
  `settings` struct duplicating the live globals (`myman.c:640`),
  `sprite_w` may-be-uninitialized in `sprite_io.c:435`, a non-literal
  format string in `render.c:798`, and unused parameters. AGENTS.md asks
  for zero warnings; nobody can see new ones arrive.
- **C4. Leaks/early-return hygiene in parsers.** `readmaze` returns 1 on
  several error paths without `fclose`; harmless today because callers
  `exit(1)`, brittle if the loader is ever reused.
- **C5. Test suite can't catch a dead game.** Four ctest cases, all
  arg-exit paths. Nothing loads a maze, dumps a maze (-M), or runs headless
  ticks. Add at least: `-M` round-trip on every shipped maze, malformed
  maze rejection, no-arg startup reaching the maze load (e.g. via a pty or
  dump mode).

## MEDIUM — Python

- **P5. Dead speed configuration.** `SpeedConfig.ghost_base_tick`,
  `frightened_tick`, `eyes_tick` are never read; ghost speed is the
  hard-coded `move_counter % 2` in `entities.py:120`, which also makes
  `frightened_timer` tick at half rate. `renderer.py` imports `SpeedConfig`
  unused.
- **P6. Parser fragility.** `_parse_metadata` numeric regex `([\d.]+)`
  accepts `11.` then `int()` raises; negative offsets never parse; header
  dimensions are uncapped; truncated grids produce a short `cell_types`
  and crash later in `Maze.at` instead of at load. `hero_col == 0.0` is
  used as an "unset" sentinel so a legitimate column 0 breaks the
  centre-search (`load_maze` auto-detect).
- **P7. Lint/type debt.** ruff 13 (unused imports `field`, `TYPE_CHECKING`,
  `SpeedConfig`; line lengths; try/except/pass), mypy 4 (all in
  `sound.py`'s simpleaudio handling).
- **P8. Event/sound wiring.** `play()` early-returns when disabled so no
  event ever sounds (see H4); `__main__.run()` calls `curses.endwin()`
  inside `curses.wrapper` on the load-error path.

## LOW

- **Version skew everywhere:** `VERSION` 0.8.0, CMake project 0.7.0,
  `--version` prints `myman-standard (myman) devel`, Python 0.1.0.
- **Docs archaeology:** 22 files in `docs/` (multiple superseded
  "analysis"/"plan"/"summary" generations) describing layouts and binary
  counts that no longer exist (e.g. ANALYSIS.md's 4-binary build).
  `scripts/modernize_headers.sh`, `remove_feature_flags.py` etc. are one-shot refactor codemods left in
  the tree. README says controls Q/P only, while `-k` documents ~25 keys —
  fine, but README's feature list (sound wars, multiple variants) doesn't
  say C-only vs Python.
- **Two implementations, no parity statement:** Python lacks
  tiles/sprites/variants/file dumps/high-score persistence of the C game;
  nothing in either README scopes the rewrite. Decide: is Python the
  future (then C maintenance should be minimal-but-working) or a port
  in progress (then parity gaps belong on a list).
- **clang-format not clean** (checked `src/game_state.c` violations) and
  no format gate anywhere.
- Vendored `mygetopt` is compiled always though `getopt_long` is
  detected; `HAVE_GETOPT_LONG` path could drop it (keep for Windows —
  PDCurses support is claimed but CI has never built it).
- `cmp` character-encoding conversion (CP437/UTF-8, `fgetc_cp437_utf8`)
  is intricate, global-stateful (`utils.c:101`), and untested beyond
  shipping mazes loading.

## Checked and found sound

- No `system()`/`popen()`/`gets()`; `strcpy`/`sprintf` uses are into
  `malloc`-sized buffers computed from the same strings (`utils.c`,
  `main.c`) — old-fashioned but not overflowing as written.
- `fopen_datafile` recursion terminates (prefix check / `.txt` suffix
  check), though it is convoluted.
- Python ghost targeting/personalities and scatter/chase wave table are
  faithful to the arcade rules they cite; `load_maze` correctly splits
  multi-level files (the game just never uses levels >1).
- The shipped maze files all parsed in Python at audit time (`--list`).

---

## Resolution (same day; decision: Python is the future, full scope)

C received life-support so it builds, installs, starts and is covered by
CI. Python received the full fix pass and is now the documented primary.

- H1 fixed. Braces restored around the `args.c` option loop, and the
  shared switch no longer rejects helper-handled options. New
  `maze_dump_glomph` ctest loads the default maze end to end, so this
  class of regression fails CI.
- H2 fixed. CI rewritten. Correct `main` branch, CMake build, ctest, an
  install smoke test that runs the installed binary from another
  directory, plus a Python job (pytest, ruff, mypy, installed `--list`).
- H3 fixed. Install rules point at `assets/{mazes,tiles,sprites,sounds}`,
  doc list matches real files, and `PRIVATEDATADIR` and `MYMANVERSION`
  are compiled in from the CMake project version (now 0.8.0, matching
  `VERSION`). Verified: installed binary dumps its maze from `/tmp`.
  Note the prefix is baked in at configure time, as in upstream.
- H4 fixed. `python/README.md` written; mazes are force-included into
  wheel and sdist (`glomph/mazes/`, 478 files in the built wheel);
  asset lookup checks `$GLOMPH_ASSETS`, bundled package data, then
  source-tree parents. Verified by running the unpacked wheel's module
  from `/tmp`. Sound works without simpleaudio now: beep fallback for
  notable events, tones when the new `[sound]` extra is installed.
- P1: pellets count in `dot_count`, `remove_dot` and the win check.
- P2: scatter ghosts kill on contact; collisions resolve after the
  hero moves and again after ghosts move, which also catches swaps.
- P3: extra-life thresholds tracked in a set and awarded once each.
- P4: `next_level()` carries score and lives through multi-level
  files; `__main__` advances on WON. Rows no longer wrap. Columns
  still wrap for tunnels. The ghost-house door blocks the hero only.
- P5: `SpeedConfig` now drives ghost movement (`move_every` from the
  ghost and fright rates; eyes take two steps per tick when
  `eyes_tick` allows). State timers tick every call.
- P6: dimensions capped (100 levels, 512x512), truncated grids raise,
  negative and comma-list metadata values parse, hero column search
  uses a found flag. A new test loads all 241 shipped maze files. It
  caught three list-value parse bugs during the fix itself.
- P7: ruff at zero, mypy strict clean, `ruff format` applied.
- P8: maze loading moved before `curses.wrapper` in `__main__`, so
  load errors print plainly. No manual `endwin`.
- C1: maze headers capped at 100 levels of 512x512 and glyph cells at
  64x64 in the C loaders, with a `bad_maze_glomph` ctest. The parser
  can now be fuzzed through `-M`, which H1 previously blocked.
- C2: `!(pen[...] & A_REVERSE)` fixed.
- C3: warning count is zero under macOS clang. Duplicate
  `SPRITE_REGISTERS` guarded, dead `settings` struct and two unused
  tile variables removed, clang-format sweep applied. Linux GCC still
  flags legacy implicit-fallthrough and sign-compare sites in
  `myman.c`; left as warnings (the fallthroughs are intentional
  upstream code). The first real CI run also exposed a latent Linux
  build break (glibc hides `fileno` under strict `-std=c17`); fixed
  with `_POSIX_C_SOURCE`/`_DEFAULT_SOURCE`/`_DARWIN_C_SOURCE` compile
  definitions and verified in a `gcc:13` container.
- C4: noted earlier. The loaders still return without `fclose` on some
  error paths. Callers exit immediately, so this stays as recorded
  legacy behaviour rather than churn in the legacy engine.
- C5: ctest grew from 4 help smokes to 6 tests including the maze
  dump and bad-maze cases. ASAN+UBSan build passes them too.
- Low: versions aligned at 0.8.0 (CMake, `--version` output, Python
  package). Root README states which implementation is primary.
  `docs/STATUS.md` marks current versus historical documents and the
  status of the `scripts/` codemods. The 22 historical docs were
  indexed rather than deleted.
- Tests: 13 new Python tests in `python/tests/` covering counting,
  truncation and dimension rejection, metadata forms, scatter
  lethality, stepping onto a ghost, extra lives, vertical wrap, the
  ghost-house door, and level advancement.
