// Glomph Maze in the browser.
//
// Pyodide runs the real Python game. A stand-in curses module (py/curses.py)
// keeps the screen as a grid of characters and hands changed rows to
// drawRow() below, which paints them on a canvas. The game's screens are
// Python generators: each next() runs one frame and returns how many
// seconds to wait before the next.

"use strict";

const canvas = document.getElementById("screen");
const ctx = canvas.getContext("2d");
const statusBox = document.getElementById("status");
const statusText = document.getElementById("status-text");
const mazeSelect = document.getElementById("maze");

let py = null;          // the Pyodide instance
let web = null;         // the glomph_web module
let curses = null;      // the stand-in curses module
let session = null;     // the running session generator
let timer = 0;
let grid = { rows: 40, cols: 100, cw: 8, ch: 16 };
let boxes = {};         // box-drawing char -> packed UDLR line weights

// ── Colours: curses 256-colour indexes to CSS ──────────────────────────

const BASIC = [
  "#000000", "#aa0000", "#00aa00", "#aa5500", "#0000aa", "#aa00aa", "#00aaaa", "#aaaaaa",
  "#555555", "#ff5555", "#55ff55", "#ffff55", "#5555ff", "#ff55ff", "#55ffff", "#ffffff",
];

function xterm(index) {
  if (index < 16) return BASIC[index];
  if (index < 232) {
    const i = index - 16;
    const level = (v) => (v === 0 ? 0 : 55 + v * 40);
    return `rgb(${level(Math.floor(i / 36))},${level(Math.floor(i / 6) % 6)},${level(i % 6)})`;
  }
  const grey = 8 + (index - 232) * 10;
  return `rgb(${grey},${grey},${grey})`;
}

// ── Drawing ─────────────────────────────────────────────────────────────

const BLOCKS = {
  "█": [0, 0, 1, 1], "▀": [0, 0, 1, 0.5], "▄": [0, 0.5, 1, 0.5],
  "▌": [0, 0, 0.5, 1], "▐": [0.5, 0, 0.5, 1], "■": [0.2, 0.3, 0.6, 0.4],
};
const SHADES = { "░": 0.25, "▒": 0.5, "▓": 0.75 };

function drawBox(x, y, w, h, packed) {
  const cx = x + w / 2, cy = y + h / 2;
  const lw = Math.max(1, Math.round(w / 5));
  const gap = Math.max(2, Math.round(w / 3));
  const arms = [
    [(packed >> 6) & 3, 0, -1], // up
    [(packed >> 4) & 3, 0, 1],  // down
    [(packed >> 2) & 3, -1, 0], // left
    [packed & 3, 1, 0],         // right
  ];
  for (const [weight, dx, dy] of arms) {
    if (!weight) continue;
    const offsets = weight === 2 ? [-gap / 2, gap / 2] : [0];
    for (const off of offsets) {
      if (dx) {
        const end = dx > 0 ? x + w : x;
        ctx.fillRect(Math.min(cx, end) - lw / 2, cy + off - lw / 2, Math.abs(end - cx) + lw, lw);
      } else {
        const end = dy > 0 ? y + h : y;
        ctx.fillRect(cx + off - lw / 2, Math.min(cy, end) - lw / 2, lw, Math.abs(end - cy) + lw);
      }
    }
  }
}

function drawRow(row, json) {
  const { cw, ch } = grid;
  const y = row * ch;
  ctx.save(); // keep to this row: a stray edge in the next one would not be wiped
  ctx.beginPath();
  ctx.rect(0, y, grid.cols * cw, ch);
  ctx.clip();
  ctx.fillStyle = "#000";
  ctx.fillRect(0, y, grid.cols * cw, ch);
  let x = 0;
  for (const [text, fg, reverse] of JSON.parse(json)) {
    const colour = xterm(fg);
    const chars = Array.from(text);
    if (reverse) {
      ctx.fillStyle = colour;
      ctx.fillRect(x * cw, y, chars.length * cw, ch);
    }
    ctx.fillStyle = reverse ? "#000" : colour;
    for (const c of chars) {
      const px = x * cw;
      if (c !== " ") {
        const block = BLOCKS[c];
        if (block) {
          ctx.fillRect(px + block[0] * cw, y + block[1] * ch, block[2] * cw + 0.5, block[3] * ch + 0.5);
        } else if (SHADES[c]) {
          ctx.globalAlpha = SHADES[c];
          ctx.fillRect(px, y, cw, ch);
          ctx.globalAlpha = 1;
        } else if (boxes[c] !== undefined) {
          drawBox(px, y, cw, ch, boxes[c]);
        } else {
          ctx.fillText(c, px + cw / 2, y + ch / 2 + 1);
        }
      }
      x += 1;
    }
  }
  ctx.restore();
}

// Fit the character grid to the window: cells are twice as tall as wide,
// like a terminal's, which the game's tile art assumes.
function fitGrid() {
  const area = canvas.parentElement.getBoundingClientRect();
  // Prefer a grid big enough for the default maze in the large tile art
  // (112 x 65 cells); on small windows, use bigger cells and the game
  // picks a smaller size.
  const large = Math.min(Math.floor(area.height / 68), Math.floor(area.width / 57));
  const ch = large >= 11 ? Math.min(large, 24) : Math.max(10, Math.min(24, Math.floor(area.height / 40)));
  const cw = Math.max(5, Math.floor(ch / 2));
  const cols = Math.max(40, Math.floor(area.width / cw));
  const rows = Math.max(20, Math.floor(area.height / ch));
  const dpr = window.devicePixelRatio || 1;
  canvas.width = cols * cw * dpr;
  canvas.height = rows * ch * dpr;
  canvas.style.width = `${cols * cw}px`;
  canvas.style.height = `${rows * ch}px`;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.font = `${Math.round(ch * 0.8)}px "SF Mono", "Cascadia Mono", "DejaVu Sans Mono", Menlo, Consolas, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, cols * cw, rows * ch);
  grid = { rows, cols, cw, ch };
}

// ── Sound ───────────────────────────────────────────────────────────────

let audio = null;

function wakeAudio() {
  if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)();
  if (audio.state === "suspended") audio.resume();
}

function playWav(bytes) {
  if (!audio) return;
  const copy = bytes.slice().buffer;
  audio.decodeAudioData(copy).then((buffer) => {
    const src = audio.createBufferSource();
    src.buffer = buffer;
    src.connect(audio.destination);
    src.start();
  }).catch(() => {});
}

function bleep() {
  if (!audio) return;
  const osc = audio.createOscillator();
  const gain = audio.createGain();
  osc.frequency.value = 660;
  gain.gain.value = 0.05;
  osc.connect(gain).connect(audio.destination);
  osc.start();
  osc.stop(audio.currentTime + 0.06);
}

// ── Keys and touch ──────────────────────────────────────────────────────

const KEYS = { ArrowUp: 259, ArrowDown: 258, ArrowLeft: 260, ArrowRight: 261, Escape: 27, Enter: 10 };

function sendKey(code) {
  wakeAudio();
  if (curses) curses.push_key(code);
  if (!session && web) begin();
}

document.addEventListener("keydown", (event) => {
  if (event.target === mazeSelect || event.metaKey || event.ctrlKey || event.altKey) return;
  const code = KEYS[event.key] ?? (event.key.length === 1 ? event.key.charCodeAt(0) : null);
  if (code === null) return;
  event.preventDefault();
  sendKey(code);
});

let touchStart = null;
canvas.addEventListener("touchstart", (event) => {
  const t = event.changedTouches[0];
  touchStart = { x: t.clientX, y: t.clientY };
  event.preventDefault();
}, { passive: false });
canvas.addEventListener("touchend", (event) => {
  if (!touchStart) return;
  const t = event.changedTouches[0];
  const dx = t.clientX - touchStart.x, dy = t.clientY - touchStart.y;
  touchStart = null;
  if (Math.max(Math.abs(dx), Math.abs(dy)) < 20) return sendKey(32); // a tap starts a game
  if (Math.abs(dx) > Math.abs(dy)) sendKey(dx > 0 ? KEYS.ArrowRight : KEYS.ArrowLeft);
  else sendKey(dy > 0 ? KEYS.ArrowDown : KEYS.ArrowUp);
}, { passive: false });

// ── High scores: kept in localStorage between visits ────────────────────

const SCORES_FILE = "/home/pyodide/glomph-scores.json";
const SCORES_KEY = "glomph-maze-scores";

function loadScores() {
  try {
    const saved = localStorage.getItem(SCORES_KEY);
    if (saved) py.FS.writeFile(SCORES_FILE, saved);
  } catch { /* the browser keeps nothing for this page */ }
}

function saveScores() {
  try {
    localStorage.setItem(SCORES_KEY, py.FS.readFile(SCORES_FILE, { encoding: "utf8" }));
  } catch { /* no scores yet, or nowhere to keep them */ }
}

// ── Running the game ────────────────────────────────────────────────────

function step() {
  let result;
  try {
    result = session.next();
  } catch (error) {
    session = null;
    showStatus(`Something went wrong: ${error.message.split("\n").slice(-2).join(" ")}`, "Restart");
    console.error(error);
    return;
  }
  if (result.done) {
    session = null;
    saveScores();
    showStatus("Thanks for playing.", "Play again");
    return;
  }
  timer = setTimeout(step, Math.max(0, result.value * 1000));
}

function begin() {
  clearTimeout(timer);
  if (session) session.destroy?.();
  statusBox.hidden = true;
  fitGrid();
  session = web.start(mazeSelect.value, grid.rows, grid.cols);
  canvas.focus();
  step();
}

function showStatus(text, button) {
  statusText.textContent = text;
  statusBox.querySelector("button")?.remove();
  if (button) {
    const b = document.createElement("button");
    b.textContent = button;
    b.addEventListener("click", () => { wakeAudio(); begin(); });
    statusBox.append(b);
  }
  statusBox.hidden = false;
}

window.addEventListener("resize", () => {
  if (!web) return;
  fitGrid();
  web.resize(grid.rows, grid.cols);
});

setInterval(() => { if (py) saveScores(); }, 5000);

async function main() {
  const build = await (await fetch("build.json", { cache: "no-store" })).json();
  py = await loadPyodide();
  statusText.textContent = "Loading the game…";
  await py.loadPackage(new URL(build.wheel, location.href).href);
  py.FS.mkdirTree("/home/pyodide/shims");
  for (const name of ["curses.py", "simpleaudio.py", "glomph_web.py"]) {
    const source = await (await fetch(`py/${name}?v=${build.version}`)).text();
    py.FS.writeFile(`/home/pyodide/shims/${name}`, source);
  }
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide/shims')");
  loadScores();
  web = py.pyimport("glomph_web");
  curses = py.pyimport("curses");
  web.connect(drawRow, playWav, bleep);
  boxes = JSON.parse(web.box_table());

  const wanted = new URLSearchParams(location.search).get("maze");
  mazeSelect.innerHTML = "";
  for (const [name, about] of JSON.parse(web.maze_names())) {
    const option = new Option(name, name, false, name === wanted);
    option.title = about;
    mazeSelect.append(option);
  }
  mazeSelect.disabled = false;
  mazeSelect.addEventListener("change", () => { wakeAudio(); begin(); });
  showStatus("Ready.", "Play");
}

main().catch((error) => {
  console.error(error);
  showStatus(`Could not load the game: ${error.message}`, null);
});
