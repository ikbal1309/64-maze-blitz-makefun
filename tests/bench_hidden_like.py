#!/usr/bin/env python3
"""Hidden-test-like benchmark & correctness verifier derived from kit RULES.txt.

Generates 12 deterministic batches mirroring the 12 sealed hidden test profiles:
  1. 64 mazes: 15 rotated edge mazes + 49 mixed small mazes (2..40)
  2. 64 mazes with random walls (30..60)
  3. 64 mixed mazes of every kind (2..70)
  4. 37 mazes with dense random walls near percolation threshold (40..120)
  5. 31 mixed mazes of every kind (4..118)
  6. 29 grids of rooms joined by doors (41..119)
  7. 19 open grids with few walls (81..120)
  8. 26 mazes, 23 unreachable (S or E inside small walled pocket, rest open)
  9. 19 open cave maps with rock rims and few interior walls (60..120)
 10. 39 serpentine & spiral corridors (30..117, answers up to ~4,000+)
 11. 31 perfect and braided 1-cell-wide mazes (60..120)
 12. 1 single 120x120 braided maze

Verifies every maze answer against a simple independent reference BFS and measures
both pure solver time (`solve_batch`) and end-to-end subprocess wall time.
"""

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
    """Simple, independent 4-directional BFS oracle."""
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


def place_se(rng: random.Random, g: list[list[str]], far: bool = False) -> list[str]:
    R, C = len(g), len(g[0])
    opens = [(r, c) for r in range(R) for c in range(C) if g[r][c] == "."]
    if len(opens) < 2:
        g[0][0] = "."
        g[R - 1][C - 1] = "."
        opens = [(0, 0), (R - 1, C - 1)]
    if far and len(opens) >= 4:
        sr, sc = opens[rng.randrange(len(opens) // 4)]
        er, ec = opens[len(opens) - 1 - rng.randrange(len(opens) // 4)]
        if (sr, sc) == (er, ec):
            sr, sc = opens[0]
            er, ec = opens[-1]
    else:
        sr, sc = rng.choice(opens)
        er, ec = rng.choice(opens)
        while (sr, sc) == (er, ec):
            er, ec = rng.choice(opens)
    g[sr][sc] = "S"
    g[er][ec] = "E"
    return ["".join(row) for row in g]


def gen_random_walls(rng: random.Random, R: int, C: int, p_wall: float) -> list[str]:
    g = [["#" if rng.random() < p_wall else "." for _ in range(C)] for _ in range(R)]
    sr, sc = rng.randrange(R), rng.randrange(C)
    er, ec = rng.randrange(R), rng.randrange(C)
    while (sr, sc) == (er, ec):
        er, ec = rng.randrange(R), rng.randrange(C)
    g[sr][sc] = "S"
    g[er][ec] = "E"
    return ["".join(row) for row in g]


def gen_rooms(rng: random.Random, R: int, C: int, seal_some: bool = False) -> list[str]:
    g = [["."] * C for _ in range(R)]
    step_r = rng.randint(8, 15)
    step_c = rng.randint(8, 15)
    wall_rows = list(range(step_r, R - 2, step_r))
    wall_cols = list(range(step_c, C - 2, step_c))
    for r in wall_rows:
        for c in range(C):
            g[r][c] = "#"
    for c in wall_cols:
        for r in range(R):
            g[r][c] = "#"
    # Open doors along walls
    for r in wall_rows:
        if seal_some and rng.random() < 0.25:
            continue
        for _ in range(max(1, C // step_c)):
            c = rng.randrange(C)
            if c not in wall_cols:
                g[r][c] = "."
    for c in wall_cols:
        if seal_some and rng.random() < 0.25:
            continue
        for _ in range(max(1, R // step_r)):
            r = rng.randrange(R)
            if r not in wall_rows:
                g[r][c] = "."
    return place_se(rng, g, far=True)


def gen_open_cave(rng: random.Random, R: int, C: int) -> list[str]:
    g = [["."] * C for _ in range(R)]
    # Rock rims with organic jagged edge + sparse interior pillars
    for r in range(R):
        for c in range(C):
            rim = min(r, R - 1 - r, c, C - 1 - c)
            if rim == 0 or (rim <= 3 and rng.random() < 0.72 - 0.15 * rim):
                g[r][c] = "#"
            elif rng.random() < 0.04:
                g[r][c] = "#"
    # Add a few small interior rock clusters
    for _ in range(rng.randint(3, 8)):
        cr = rng.randint(5, max(5, R - 6))
        cc = rng.randint(5, max(5, C - 6))
        rad = rng.randint(1, 3)
        for dr in range(-rad, rad + 1):
            for dc in range(-rad, rad + 1):
                if 0 <= cr + dr < R and 0 <= cc + dc < C and dr * dr + dc * dc <= rad * rad:
                    g[cr + dr][cc + dc] = "#"
    return place_se(rng, g, far=True)


def gen_pocket(rng: random.Random, R: int, C: int, reachable: bool = False) -> list[str]:
    g = [["#" if rng.random() < 0.06 else "." for _ in range(C)] for _ in range(R)]
    pr = rng.randint(3, R - 4)
    pc = rng.randint(3, C - 4)
    rad = rng.randint(1, 2)
    for dr in range(-rad - 1, rad + 2):
        for dc in range(-rad - 1, rad + 2):
            if abs(dr) == rad + 1 or abs(dc) == rad + 1:
                g[pr + dr][pc + dc] = "#"
            else:
                g[pr + dr][pc + dc] = "."
    if reachable:
        # Punch one door out of the pocket
        g[pr + rad + 1][pc] = "."
    # Pick the other endpoint outside the pocket
    while True:
        orow = rng.randrange(R)
        ocol = rng.randrange(C)
        if (abs(orow - pr) > rad + 2 or abs(ocol - pc) > rad + 2) and g[orow][ocol] == ".":
            break
    if rng.random() < 0.5:
        g[pr][pc] = "S"
        g[orow][ocol] = "E"
    else:
        g[orow][ocol] = "S"
        g[pr][pc] = "E"
    return ["".join(row) for row in g]


def gen_serpentine(rng: random.Random, R: int, C: int, vertical: bool = False) -> list[str]:
    if not vertical:
        g = [["."] * C for _ in range(R)]
        for r in range(1, R, 2):
            for c in range(C):
                g[r][c] = "#"
            g[r][C - 1 if (r // 2) % 2 == 0 else 0] = "."
        g[0][0] = "S"
        lr = R - 1 if (R - 1) % 2 == 0 else R - 2
        g[lr][C - 1 if (lr // 2) % 2 == 0 else 0] = "E"
    else:
        g = [["."] * C for _ in range(R)]
        for c in range(1, C, 2):
            for r in range(R):
                g[r][c] = "#"
            g[R - 1 if (c // 2) % 2 == 0 else 0][c] = "."
        g[0][0] = "S"
        lc = C - 1 if (C - 1) % 2 == 0 else C - 2
        g[R - 1 if (lc // 2) % 2 == 0 else 0][lc] = "E"
    if rng.random() < 0.5:
        g.reverse()
    return ["".join(row) for row in g]


def gen_spiral(rng: random.Random, R: int, C: int) -> list[str]:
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
    if rng.random() < 0.5:
        for row in g:
            row.reverse()
    return ["".join(row) for row in g]


def gen_perfect_braid(rng: random.Random, R: int, C: int, braid: float) -> list[str]:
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
    return place_se(rng, g, far=True)


def gen_mixed_one(rng: random.Random, lo: int, hi: int) -> list[str]:
    R = rng.randint(lo, hi)
    C = rng.randint(lo, hi)
    kind = rng.randrange(6)
    if kind == 0:
        return gen_random_walls(rng, R, C, rng.uniform(0.05, 0.38))
    if kind == 1 and R >= 12 and C >= 12:
        return gen_rooms(rng, R, C, seal_some=rng.random() < 0.2)
    if kind == 2 and R >= 10 and C >= 10:
        return gen_open_cave(rng, R, C)
    if kind == 3 and R >= 9 and C >= 9:
        return gen_pocket(rng, R, C, reachable=rng.random() < 0.3)
    if kind == 4 and R >= 6 and C >= 6:
        return gen_serpentine(rng, R, C, vertical=rng.random() < 0.5) if rng.random() < 0.6 else gen_spiral(rng, R, C)
    return gen_perfect_braid(rng, R, C, rng.choice([0.0, 0.03, 0.07]))


def build_hidden_like_suites(seed: int = 20261209) -> list[tuple[str, list[list[str]]]]:
    rng = random.Random(seed)

    # 1. 64 mazes: 15 rotated edge mazes + 49 mixed small (2..40)
    edges15 = [
        ["..", "ES"],
        ["E#", "#S"],
        ["E.", ".S"],
        ["E#", ".S"],
        [".S", ".E"],
        ["#" * 120, "E" + "." * 118 + "S"],
        ["#E"] + ["#."] * 118 + ["#S"],
        ["#####S", "E....."],
        ["." * 10, "E........S", "." * 10],
        ["E.#", "..#", "##S"],
        ["E#.", "#..", "..S"],
        [".....", "..#..", "E.#.S"],
        ["E#...", ".#.#.", ".#.#.", ".#.#.", "...#S"],
        ["S..", ".#.", ".#E"],
        gen_spiral(rng, 10, 10),
    ]
    h01 = edges15 + [gen_mixed_one(rng, 2, 40) for _ in range(49)]

    # 2. 64 mazes with random walls (30..60)
    h02 = [gen_random_walls(rng, rng.randint(30, 60), rng.randint(30, 60), rng.uniform(0.22, 0.33)) for _ in range(64)]

    # 3. 64 mixed mazes (2..70), total cells <= 250k
    h03 = [gen_mixed_one(rng, 2, 70) for _ in range(64)]

    # 4. 37 mazes with dense random walls near percolation (40..120, total <= 250k)
    h04 = [gen_random_walls(rng, rng.randint(40, 110), rng.randint(40, 110), rng.uniform(0.36, 0.41)) for _ in range(37)]

    # 5. 31 mixed mazes (4..118, total <= 250k)
    h05 = [gen_mixed_one(rng, 4, 115) for _ in range(31)]

    # 6. 29 grids of rooms joined by doors (41..119, ~7 unreachable)
    h06 = [gen_rooms(rng, rng.randint(41, 115), rng.randint(41, 115), seal_some=(i < 7)) for i in range(29)]

    # 7. 19 open grids with few walls (81..120)
    h07 = [gen_random_walls(rng, rng.randint(81, 120), rng.randint(81, 120), rng.uniform(0.03, 0.10)) for _ in range(19)]

    # 8. 26 pocket mazes: 23 unreachable, 3 reachable (75..112)
    h08 = [gen_pocket(rng, rng.randint(75, 112), rng.randint(75, 112), reachable=(i >= 23)) for i in range(26)]

    # 9. 19 open cave maps (60..120)
    h09 = [gen_open_cave(rng, rng.randint(60, 120), rng.randint(60, 120)) for _ in range(19)]

    # 10. 39 serpentine & spiral corridors (30..117, answers up to ~4000+)
    h10 = []
    for i in range(39):
        R = rng.randint(30, 110)
        C = rng.randint(30, 110)
        if i % 3 == 0:
            h10.append(gen_serpentine(rng, R, C, vertical=False))
        elif i % 3 == 1:
            h10.append(gen_serpentine(rng, R, C, vertical=True))
        else:
            h10.append(gen_spiral(rng, R, C))

    # 11. 31 perfect & braided mazes (60..120, mix of pure perfect and braided)
    h11 = [
        gen_perfect_braid(rng, rng.randint(60, 110), rng.randint(60, 110), 0.0 if i < 15 else rng.uniform(0.02, 0.06))
        for i in range(31)
    ]

    # 12. 1 single 120x120 braided maze
    h12 = [gen_perfect_braid(rng, 120, 120, 0.04)]

    return [
        ("h01_edge_small_64", h01),
        ("h02_rand_walls_64", h02),
        ("h03_mixed_64", h03),
        ("h04_dense_perc_37", h04),
        ("h05_mixed_31", h05),
        ("h06_rooms_doors_29", h06),
        ("h07_open_grids_19", h07),
        ("h08_pocket_unreach_26", h08),
        ("h09_open_caves_19", h09),
        ("h10_serp_spiral_39", h10),
        ("h11_perfect_braid_31", h11),
        ("h12_single_120", h12),
    ]


def main() -> None:
    suites = build_hidden_like_suites()
    print(f"{'Batch':22s} | {'T':>2s} | {'Cells':>7s} | {'Unr':>3s} | {'MaxAns':>6s} | {'Pure ms':>8s} | {'Wall ms':>8s} | Status")
    print("-" * 82)
    total_pure = 0.0
    total_wall = 0.0
    all_ok = True

    for name, mazes in suites:
        raw = encode_batch(mazes)
        cells = sum(len(g) * len(g[0]) for g in mazes)
        expected = [ref_bfs(g) for g in mazes]
        unr = sum(1 for x in expected if x == -1)
        max_ans = max(expected)

        # Pure solver timing (min of 5 runs)
        best_pure = 1e9
        got_bytes = b""
        for _ in range(5):
            t0 = time.perf_counter()
            got_bytes = solver.solve_batch(raw)
            dt = (time.perf_counter() - t0) * 1000
            if dt < best_pure:
                best_pure = dt

        got = [int(x) for x in got_bytes.decode().splitlines()]

        # Subprocess end-to-end wall timing (min of 3 runs)
        best_wall = 1e9
        cli_bytes = b""
        for _ in range(3):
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
                cli_bytes = proc.stdout

        ok = (got == expected) and (cli_bytes == got_bytes) and (best_wall < 300.0)
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_ok = False
        total_pure += best_pure
        total_wall += best_wall
        print(
            f"{name:22s} | {len(mazes):2d} | {cells:7d} | {unr:3d} | {max_ans:6d} | "
            f"{best_pure:8.2f} | {best_wall:8.2f} | {status}"
        )

    print("-" * 82)
    print(f"{'TOTAL (12 batches)':22s} | {'':2s} | {'':7s} | {'':3s} | {'':6s} | {total_pure:8.2f} | {total_wall:8.2f} | {'PASS' if all_ok else 'FAIL'}")
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
