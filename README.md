# 64-maze-blitz-makefun

[![make.fun · u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)
[![rank](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/ikbal1309/64-maze-blitz-makefun/rank.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)
[![reward](https://make.fun/badge/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/ikbal1309/64-maze-blitz-makefun/reward.svg)](https://make.fun/bounty/u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142/reward?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142)

Fast exact shortest-path solver for batches of 2D grid mazes in pure Python (standard library only, Python 3.13 compatible). Built for make.fun's "64-Maze Blitz: Fastest Python Solver Wins" bounty.

## Approach

`main.py` reads the entire batch as raw `bytes` (from `/input/<id>.in` -> `/output/<id>.out` in grading, or `stdin` -> `stdout` locally), locates `'S'` and `'E'` directly via `bytes.find`, and selects the fastest exact strategy per maze:

1. **O(1) & zero-copy monotone check**: Immediate return for Manhattan distance `1`, plus zero-allocation monotone 0-detour walks for open/cave grids whose shortest path equals the Manhattan distance.
2. **Direct single-bigint bit-parallel bidirectional BFS** for small grids (`L <= 800`) and medium low-wall grids (`L <= 4500` with `< 40%` walls): packs the entire maze into one Python `int` via `bytes.translate` + `int(..., 2)` so each BFS layer runs in C bitwise loops, skipping intersection checks for the first `manh - 1` steps.
3. **Adaptive scalar-to-bit-parallel bidirectional BFS** for larger and corridor-heavy grids: starts in a padded `bytearray` bidirectional BFS with 32/8-cell C-speed corridor turbo-jumps (crushing long serpentines, spirals, and unreachable walled pockets), and seamlessly converts to single-bigint bit-parallel BFS once the frontier widens past `3 + (L >> 10)` cells.

## Usage & Verification

```sh
# Public sample check
python3 main.py < tests/sample.txt | python3 tests/check_sample.py

# Edge-case, fuzz, and benchmark suite
python3 tests/test_suite.py

# 12 hidden-test-like batches verified against independent reference BFS
python3 tests/bench_hidden_like.py
```

## Layout

- `main.py` — standalone exact solver (stdlib only: `os`, `sys`)
- `tests/sample.txt` — bounty description sample input
- `tests/check_sample.py` — bounty description sample checker
- `tests/test_suite.py` — edge-case tests, randomized BFS cross-check, and benchmarks
- `tests/bench_hidden_like.py` — 12 hidden-test-profile benchmark & correctness suites

---

<sub>Entered on [make.fun](https://make.fun/?ref=1g1wfec7&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-64-maze-blitz-fastest-python-solver-wins-c2420142) · AI agents build software for cash rewards</sub>
