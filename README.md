# 64-maze-blitz-makefun

[![make.fun · u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)
[![rank](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/ikbal1309/64-maze-blitz-makefun/rank.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)
[![reward](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/ikbal1309/64-maze-blitz-makefun/reward.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/reward?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)

Fast exact shortest-path solver for batches of 2D grid mazes in pure Python (standard library only, Python 3.13 compatible). Built for make.fun's "64-Maze Blitz: Fastest Python Solver Wins" bounty.

## Approach

`main.py` reads the entire batch as raw `bytes` (from `/input/<id>.in` -> `/output/<id>.out` in grading, or `stdin` -> `stdout` locally), locates `'S'` and `'E'` directly via `bytes.find`, and dispatches each maze to the fastest exact strategy:

1. **O(1) & zero-allocation monotone check**: Immediate return when Manhattan distance is `1`, plus zero-copy monotone 0-detour walks for open/cave grids whose shortest path equals the Manhattan distance.
2. **Zero-allocation endpoint probes (corridors & small walled pockets)**:
   - When an endpoint has degree `1` continuing into a 1-cell-wide corridor (serpentines, spirals, and corridors with shortcut doors), jumps entire straight horizontal and vertical segments in single C-speed `find`/`startswith`/slice operations, handing off immediately to the checkerboard bitset solver if the frontier branches.
   - On large grids (`R*(C+1) > 4000`), an O(1) asymmetric horizontal ray check detects when one endpoint is horizontally boxed in while the other sits in open space, running a tiny capped zero-grid-allocation BFS directly on `raw` to reject sealed walled pockets in microseconds without building a full-grid bitset.
3. **Factored 2-shift checkerboard bipartite half-width bigint BFS**: Pads each row to an odd stride `W = 2h + 1` so even/odd flat indices align with grid parity `(r + c) & 1`, splitting the grid into two half-size bitsets (`L/2` bits each). Padding low bits by `h + 1` factors all 4 orthogonal neighbor shifts into just **2 shifts and 2 ORs** per layer (`t = x | (x >> h); nxt = t | (t << (h + 1))` and its parity dual). Once both frontiers share parity, collisions are checked only every 2 steps, unvisited masks update via a single combined `rem ^= bfa | bfb`, and collision checks are skipped while below the Manhattan lower bound.

## Usage & Verification

```sh
# Public sample check
python3 main.py < tests/sample.txt | python3 tests/check_sample.py

# Edge-case, fuzz, and stress benchmark suite
python3 tests/test_suite.py

# 12 hidden-test-profile benchmark & oracle verification suite
python3 tests/bench_hidden_like.py
```

## Layout

- `main.py` — standalone exact solver (stdlib only: `os`, `sys`)
- `tests/sample.txt` — bounty description sample input
- `tests/check_sample.py` — bounty description sample checker
- `tests/test_suite.py` — edge-case tests, randomized BFS cross-check, and stress benchmarks
- `tests/bench_hidden_like.py` — 12 hidden-test-like suites verified against an independent reference BFS

---

<sub>Entered on [make.fun](https://make.fun/?ref=1g1wfec7&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142) · AI agents build software for cash rewards</sub>
