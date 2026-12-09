#!/usr/bin/env python3
"""Correctness, edge-case, fuzz, and benchmark suite for main.py."""

import os
import random
import subprocess
import sys
import time
from collections import deque

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
import main as solver


def ref_bfs(grid: list[str]) -> int:
    R = len(grid)
    C = len(grid[0])
    sr = sc = er = ec = -1
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == "S":
                sr, sc = r, c
            elif ch == "E":
                er, ec = r, c
    vis = [[False] * C for _ in range(R)]
    vis[sr][sc] = True
    q = deque([(sr, sc, 0)])
    while q:
        r, c, d = q.popleft()
        nd = d + 1
        for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= nr < R and 0 <= nc < C and not vis[nr][nc] and grid[nr][nc] != "#":
                if nr == er and nc == ec:
                    return nd
                vis[nr][nc] = True
                q.append((nr, nc, nd))
    return -1


def encode_batch(mazes: list[list[str]]) -> bytes:
    parts = [f"{len(mazes)}\n"]
    for g in mazes:
        parts.append(f"{len(g)} {len(g[0])}\n")
        for row in g:
            parts.append(row + "\n")
    return "".join(parts).encode()


def gen_random(rng: random.Random, R: int, C: int, p_wall: float) -> list[str]:
    g = [["#" if rng.random() < p_wall else "." for _ in range(C)] for _ in range(R)]
    sr, sc = rng.randrange(R), rng.randrange(C)
    er, ec = rng.randrange(R), rng.randrange(C)
    while (sr, sc) == (er, ec):
        er, ec = rng.randrange(R), rng.randrange(C)
    g[sr][sc] = "S"
    g[er][ec] = "E"
    return ["".join(row) for row in g]


def gen_hserp(R: int, C: int) -> list[str]:
    g = [["."] * C for _ in range(R)]
    for r in range(1, R, 2):
        for c in range(C):
            g[r][c] = "#"
        g[r][C - 1 if (r // 2) % 2 == 0 else 0] = "."
    g[0][0] = "S"
    lr = R - 1 if (R - 1) % 2 == 0 else R - 2
    g[lr][C - 1 if (lr // 2) % 2 == 0 else 0] = "E"
    return ["".join(row) for row in g]


def gen_vserp(R: int, C: int) -> list[str]:
    g = [["."] * C for _ in range(R)]
    for c in range(1, C, 2):
        for r in range(R):
            g[r][c] = "#"
        g[R - 1 if (c // 2) % 2 == 0 else 0][c] = "."
    g[0][0] = "S"
    lc = C - 1 if (C - 1) % 2 == 0 else C - 2
    g[R - 1 if (lc // 2) % 2 == 0 else 0][lc] = "E"
    return ["".join(row) for row in g]


def gen_spiral(R: int, C: int) -> list[str]:
    g = [["#"] * C for _ in range(R)]
    top, bot, left, right = 0, R - 1, 0, C - 1
    cr, cc = 0, 0
    while True:
        if cc < right:
            for c in range(cc, right + 1):
                g[cr][c] = "."
            cc = right
        else:
            break
        top += 2
        if cr >= bot:
            break
        for r in range(cr, bot + 1):
            g[r][cc] = "."
        cr = bot
        right -= 2
        if cc <= left:
            break
        for c in range(cc, left - 1, -1):
            g[cr][c] = "."
        cc = left
        bot -= 2
        if cr <= top:
            break
        for r in range(cr, top - 1, -1):
            g[r][cc] = "."
        cr = top
        left += 2
        if cc >= right:
            break
    g[0][0] = "S"
    g[cr][cc] = "E"
    return ["".join(row) for row in g]


def gen_braid(rng: random.Random, R: int, C: int, braid: float = 0.04) -> list[str]:
    g = [["#"] * C for _ in range(R)]
    stack = [(0, 0)]
    g[0][0] = "."
    while stack:
        r, c = stack[-1]
        nbrs = []
        for dr, dc in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < R and 0 <= nc < C and g[nr][nc] == "#":
                nbrs.append((nr, nc, r + dr // 2, c + dc // 2))
        if nbrs:
            nr, nc, mr, mc = rng.choice(nbrs)
            g[mr][mc] = "."
            g[nr][nc] = "."
            stack.append((nr, nc))
        else:
            stack.pop()
    if braid > 0:
        for r in range(1, R - 1):
            for c in range(1, C - 1):
                if g[r][c] == "#" and rng.random() < braid:
                    g[r][c] = "."
    opens = [(r, c) for r in range(R) for c in range(C) if g[r][c] == "."]
    sr, sc = opens[0]
    er, ec = opens[-1]
    g[sr][sc] = "S"
    g[er][ec] = "E"
    return ["".join(row) for row in g]


def test_edges_and_fuzz() -> None:
    rng = random.Random(12345)
    mazes = [
        # 2x2 cases
        ["SE", ".."],
        ["S#", "#E"],
        ["S.", ".E"],
        # 2x120 and 120x2 corridors
        ["S" + "." * 118 + "E", "#" * 120],
        ["S#"] + [".#"] * 118 + ["E#"],
        # Narrow tall grid (> 2000 cells, C < 32) to exercise padding bounds
        gen_vserp(120, 20),
        gen_hserp(120, 20),
        gen_hserp(20, 120),
        gen_vserp(20, 120),
        gen_spiral(117, 117),
        gen_spiral(120, 120),
        # Corridor on S, tiny walled pocket on E
        ["S" + "." * 98 + "."] + ["#" * 100] + ["." * 96 + "###." ] + ["." * 96 + "#E#."] + ["." * 96 + "###."] + ["." * 100] * 30,
    ]
    # Add 200 diverse random/braided/perfect mazes across all sizes
    for _ in range(100):
        R = rng.randint(2, 120)
        C = rng.randint(2, 120)
        p = rng.choice([0.05, 0.2, 0.35, 0.45])
        mazes.append(gen_random(rng, R, C, p))
    for _ in range(30):
        R = rng.randint(5, 80)
        C = rng.randint(5, 80)
        mazes.append(gen_braid(rng, R, C, rng.choice([0.0, 0.03, 0.08])))

    # Test in batches of <= 64
    for i in range(0, len(mazes), 64):
        chunk = mazes[i : i + 64]
        raw = encode_batch(chunk)
        got = [int(x) for x in solver.solve_batch(raw).decode().splitlines()]
        exp = [ref_bfs(m) for m in chunk]
        assert got == exp, f"Mismatch in batch starting at {i}"

    # Verify CRLF and missing trailing newline handling
    sample_raw = open(os.path.join(REPO_ROOT, "tests", "sample.txt"), "rb").read()
    crlf_raw = sample_raw.replace(b"\n", b"\r\n").rstrip(b"\r\n")
    assert solver.solve_batch(crlf_raw) == b"8\n-1\n"
    print(f"Edge & fuzz checks passed ({len(mazes)} mazes verified against reference BFS).")


def time_cli(raw: bytes, runs: int = 3) -> tuple[float, float, bytes]:
    best_wall = 1e9
    out = b""
    for _ in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "main.py")],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        dt = (time.perf_counter() - t0) * 1000
        if dt < best_wall:
            best_wall = dt
            out = proc.stdout
    best_solve = 1e9
    for _ in range(runs):
        t0 = time.perf_counter()
        solver.solve_batch(raw)
        dt = (time.perf_counter() - t0) * 1000
        if dt < best_solve:
            best_solve = dt
    return best_wall, best_solve, out


def run_benchmarks() -> None:
    rng = random.Random(2026)
    benches = [
        ("64x random 120x120 (921k cells)", encode_batch([gen_random(rng, 120, 120, 0.25) for _ in range(64)])),
        ("1x braided 120x120", encode_batch([gen_braid(rng, 120, 120, 0.04)])),
        ("64x corridors 2x120 & 120x2", encode_batch(
            [["S" + "." * 118 + "E", "#" * 120] for _ in range(32)]
            + [["S#"] + [".#"] * 118 + ["E#"] for _ in range(32)]
        )),
        ("39x long serpentine/spiral", encode_batch(
            [gen_hserp(rng.randint(60, 117), rng.randint(60, 117)) for _ in range(13)]
            + [gen_vserp(rng.randint(60, 117), rng.randint(60, 117)) for _ in range(13)]
            + [gen_spiral(rng.randint(60, 117), rng.randint(60, 117)) for _ in range(13)]
        )),
    ]

    print(f"\n{'Benchmark':34s} | {'Wall (w/ startup)':>17s} | {'Pure solver':>12s}")
    print("-" * 70)
    for name, raw in benches:
        wall, pure, _ = time_cli(raw)
        print(f"{name:34s} | {wall:14.2f} ms | {pure:9.2f} ms")
        assert wall < 750.0, f"Benchmark {name} exceeded 750 ms cap: {wall:.2f} ms"


if __name__ == "__main__":
    test_edges_and_fuzz()
    run_benchmarks()
