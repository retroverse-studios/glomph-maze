# How AI was used to make Glomph Maze

This page says what generative AI models did in Glomph Maze, what people did, and how the work is checked.

## What generative AI models did

- Planned and tried out the move from MyMan's C to Python, and first tidied the C.
- Wrote most of the Python: the maze reader, the ghosts, the drawing, the sound, the title screen, the self-playing demo and the high scores.
- Wrote the three cutscenes, "Boo!", "Conga" and "Dot Thief".
- Wrote the tests.
- Built the version that plays in the browser, the website, and the page, cover and screenshots for itch.io.
- Painted Glomph, the mascot, and the Glomph family.
- Drafted the README, the changelog and this page.

More than one model was used.

## What I did

I chose to bring MyMan back, to rewrite it in Python, and to drop the C once the Python could stand alone. I directed the work, decided what went in, and reviewed, edited and approved what is released.

## What AI did not make

Glomph Maze grew from [MyMan](https://sourceforge.net/projects/myman/), which Benjamin C. Wiley Sittler wrote between 1997 and 2009. The rules of play follow his. The mazes, tiles and sprites are MyMan's, placed in the public domain by its authors, and each maze names the game that inspired it. [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md) carries MyMan's own thanks to the people who helped.

The browser version runs on [Pyodide](https://pyodide.org).

## How the work is checked

- Michael Borck reviews and approves each release. I do not review the code line by line; the automated checks below do that job.
- Automated tests cover the maze reader, the ghosts, scoring, the drawing and the browser version. One checks that every dot in every maze can be reached, apart from six levels that are sealed off in MyMan's own files.
- The itch.io version was played by a program in Chrome, at the size of a computer's window and of a phone's.
- Mistakes may remain. If you find one, please [open an issue](https://github.com/retroverse-studios/glomph-maze/issues) or send a pull request.

## The project history

Most commits since December 2026 carry a co-author line that names the model which helped. Most earlier ones do not. MyMan's own history, from before the fork, has no AI in it. Treat everything since the fork as made with AI help.
