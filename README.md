# Glomph Maze

<!-- BADGES:START -->
[![c](https://img.shields.io/badge/-c-blue?style=flat-square)](https://github.com/topics/c) [![cli-game](https://img.shields.io/badge/-cli--game-blue?style=flat-square)](https://github.com/topics/cli-game) [![cmake](https://img.shields.io/badge/-cmake-blue?style=flat-square)](https://github.com/topics/cmake) [![console-game](https://img.shields.io/badge/-console--game-blue?style=flat-square)](https://github.com/topics/console-game) [![cross-platform](https://img.shields.io/badge/-cross--platform-blue?style=flat-square)](https://github.com/topics/cross-platform) [![maze-game](https://img.shields.io/badge/-maze--game-blue?style=flat-square)](https://github.com/topics/maze-game) [![ncurses](https://img.shields.io/badge/-ncurses-blue?style=flat-square)](https://github.com/topics/ncurses) [![pacman](https://img.shields.io/badge/-pacman-blue?style=flat-square)](https://github.com/topics/pacman) [![retro-gaming](https://img.shields.io/badge/-retro--gaming-blue?style=flat-square)](https://github.com/topics/retro-gaming) [![terminal](https://img.shields.io/badge/-terminal-blue?style=flat-square)](https://github.com/topics/terminal)
<!-- BADGES:END -->

![Glomph Mascot](images/glomph-mascot.png)

A terminal maze-chase game in the style of Pac-Man. Eat every dot, dodge
the ghosts, and turn the tables with a power pellet. Glomph Maze is a
revived fork of [MyMan](https://sourceforge.net/projects/myman/), the
text-mode game Benjamin C. Wiley Sittler wrote between 1997 and 2009,
rewritten in Python. It plays all 241 of MyMan's maze files (over 1,100
levels).

## Play

```bash
cd python
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
glomph               # MyMan's default maze
glomph --list        # every maze, with what inspired it
glomph pac           # a maze by name, or a path to your own maze file
glomph --help        # all options
```

Keys: arrows, WASD or HJKL to move; P or Esc to pause; `?` for the full
list. See [python/README.md](python/README.md) for options, maze files
and development.

## Features

- 241 maze files from MyMan, read by the same rules as the original
  engine: per-level layouts, colours, teleport cells and tunnels.
- Endless play: mazes repeat once a file runs out, a little faster each
  level, with shorter fright time, as in MyMan.
- Four ghost personalities, scatter and chase waves, ghosts leaving the
  house one at a time, bonus fruit, extra lives and saved high scores.
- A title screen, a self-playing demo when idle, and original cutscenes
  between levels.
- Two cell sizes (two columns per cell, or one for small terminals),
  colour or monochrome, terminal-beep or synthesised sound.

## The C version

`src/`, `include/` and `CMakeLists.txt` hold the MyMan C engine this
fork started from. It still builds (`cmake -B build && cmake --build
build`) but is kept only as a reference for how MyMan behaves, and will
be removed. New work goes into `python/`.

## History

- **1998**: MyMan by Benjamin C. Wiley Sittler, a public-domain ncurses
  game.
- **1998-2009**: ports (DOS, VMS, Cygwin, SDL, GTK and more), tile sizes,
  game variants and the large maze collection. Version 0.4 (2003) moved
  the code from the public domain to a permissive licence; the maze,
  tile and sprite data stayed public domain. Last release: 0.7.0.
- **2025**: forked as Glomph Maze and modernised.
- **2026**: rewritten in Python, which is now the main version.

## Credits and licence

Code is under the MIT licence, the same terms as MyMan's (its README
calls them "BSD-style"; the text is the MIT licence). See
[LICENSE](LICENSE). Copyright 1997-2009 Benjamin C. Wiley Sittler for
MyMan; copyright 2025 Michael Borck for Glomph Maze.

Mazes, tiles, sprites and sounds were placed in the public domain by
MyMan's authors and are dedicated under CC0 here; see
[assets/LICENSE](assets/LICENSE). Each maze's `ABOUT` line names the
game that inspired it.

Original sources:
- Author's homepage: <https://xent.com/~bsittler/geocities/#myman>
- SourceForge project: <https://sourceforge.net/projects/myman/>
- Git mirror of the CVS history: <https://github.com/kragen/myman>

Pac-Man is a trademark of Bandai Namco Entertainment. Glomph Maze, like
MyMan, is unofficial and not affiliated with or endorsed by Bandai Namco.
`glomph --credits` prints this information from the game itself.
