import os
import sys

# Constant-folded 256-byte translation tables (zero runtime build cost):
# _TRANS_01:  '.' (46), 'E' (69), 'S' (83) -> b'1', everything else -> b'0'
_TRANS_01 = b"0" * 46 + b"1" + b"0" * 22 + b"1" + b"0" * 13 + b"1" + b"0" * 172
# _TRANS_G:   '.' (46) -> 1, everything else ('#', '\n', 'S', 'E') -> 0
_TRANS_G = b"\x00" * 46 + b"\x01" + b"\x00" * 209
# _TRANS_G01: 1 -> b'1', everything else (0, 2, 4) -> b'0'
_TRANS_G01 = b"01" + b"0" * 254

_ZPAD = bytes(160)
_CORR_TABLES: tuple[list[bytes], list[bytes], list[bytes], list[bytes]] | None = None


def _get_corr_tables() -> tuple[list[bytes], list[bytes], list[bytes], list[bytes]]:
    global _CORR_TABLES
    if _CORR_TABLES is None:
        _CORR_TABLES = (
            [b"\x01" * i for i in range(123)],
            [b"\x00" * i for i in range(123)],
            [b"\x02" * i for i in range(123)],
            [b"\x04" * i for i in range(123)],
        )
    return _CORR_TABLES


def _checker_bfs(
    rem0: int,
    rem1: int,
    bfa: int,
    bfb: int,
    pa: int,
    pb: int,
    h: int,
    steps: int,
    manh: int,
) -> int:
    """Exact bidirectional BFS on a factored checkerboard bipartite bitset.

    With odd row stride W = 2*h + 1, even/odd flat indices match grid parity (r+c)&1,
    halving every bigint to L/2 bits. Padding low bits by h+1 allows factoring all 4
    orthogonal neighbors into just 2 shifts and 2 ORs:
      even -> odd :  t = x | (x >> h);      nxt = t | (t << (h + 1))
      odd  -> even:  t = x | (x >> (h + 1)); nxt = t | (t << h)
    Once both frontiers share parity, collisions can only happen on same-parity layers
    (every 2 steps) and both frontiers update rem in one combined XOR.
    """
    h1 = h + 1

    if pa != pb:
        if pa:
            bfa |= bfa >> h1
            nxt = bfa | (bfa << h)
            if nxt & bfb:
                return steps + 1
            bfa = nxt & rem0
            if not bfa:
                return -1
            rem0 ^= bfa
            pa = 0
        else:
            bfa |= bfa >> h
            nxt = bfa | (bfa << h1)
            if nxt & bfb:
                return steps + 1
            bfa = nxt & rem1
            if not bfa:
                return -1
            rem1 ^= bfa
            pa = 1
        steps += 1

    if pa:
        bfa |= bfa >> h1
        bfa = (bfa | (bfa << h)) & rem0
        if not bfa:
            return -1
        bfb |= bfb >> h1
        bfb = (bfb | (bfb << h)) & rem0
        if bfa & bfb:
            return steps + 2
        if not bfb:
            return -1
        rem0 ^= bfa | bfb
        steps += 2

    rem_skip = manh - steps
    if rem_skip >= 6:
        quads = (rem_skip - 2) >> 2
        steps += quads << 2
        for _ in range(quads):
            bfa |= bfa >> h
            bfa = (bfa | (bfa << h1)) & rem1
            if not bfa:
                return -1
            bfb |= bfb >> h
            bfb = (bfb | (bfb << h1)) & rem1
            if not bfb:
                return -1
            rem1 ^= bfa | bfb

            bfa |= bfa >> h1
            bfa = (bfa | (bfa << h)) & rem0
            if not bfa:
                return -1
            bfb |= bfb >> h1
            bfb = (bfb | (bfb << h)) & rem0
            if not bfb:
                return -1
            rem0 ^= bfa | bfb

    while True:
        bfa |= bfa >> h
        bfa = (bfa | (bfa << h1)) & rem1
        if not bfa:
            return -1
        bfb |= bfb >> h
        bfb = (bfb | (bfb << h1)) & rem1
        if bfa & bfb:
            return steps + 2
        if not bfb:
            return -1
        rem1 ^= bfa | bfb

        bfa |= bfa >> h1
        bfa = (bfa | (bfa << h)) & rem0
        if not bfa:
            return -1
        bfb |= bfb >> h1
        bfb = (bfb | (bfb << h)) & rem0
        if bfa & bfb:
            return steps + 4
        if not bfb:
            return -1
        rem0 ^= bfa | bfb
        steps += 4


def _pocket_bfs(raw: bytes, pos: int, end: int, W0: int, p0: int, tgt: int) -> int:
    """Zero-grid-allocation capped BFS directly on raw bytes for small walled pockets.

    Returns exact shortest distance if tgt is reached, -1 if p0's connected component
    is completely sealed within the cap, or 0 to fall back to the full bitset solver.
    """
    vis = {p0}
    vis_add = vis.add
    fr = [p0]
    d = 0
    while fr:
        d += 1
        nf = []
        nf_app = nf.append
        for u in fr:
            v = u + 1
            if v not in vis:
                ch = raw[v]
                if ch == 46:
                    vis_add(v)
                    nf_app(v)
                elif v == tgt:
                    return d
            v = u - 1
            if v >= pos and v not in vis:
                ch = raw[v]
                if ch == 46:
                    vis_add(v)
                    nf_app(v)
                elif v == tgt:
                    return d
            v = u + W0
            if v < end and v not in vis:
                ch = raw[v]
                if ch == 46:
                    vis_add(v)
                    nf_app(v)
                elif v == tgt:
                    return d
            v = u - W0
            if v >= pos and v not in vis:
                ch = raw[v]
                if ch == 46:
                    vis_add(v)
                    nf_app(v)
                elif v == tgt:
                    return d
        if len(nf) >= 12 or len(vis) > 36:
            return 0
        fr = nf
    return -1


def _corridor_hybrid(
    raw: bytes,
    pos: int,
    end: int,
    R: int,
    C: int,
    W0: int,
    s0: int,
    e0: int,
    manh: int,
    _transg=_TRANS_G,
    _transg01=_TRANS_G01,
    _zpad=_ZPAD,
    _cbfs=_checker_bfs,
) -> int:
    """One-shot C-speed corridor turbo-jump BFS with instant handover to checkerboard bigint."""
    ones, zeros, twos, fours = _get_corr_tables()

    W = W0
    L = R * W
    pad = W + 2
    g = bytearray(_zpad[:pad] + raw[pos:end].translate(_transg) + _zpad[:pad])
    s = s0 + pad
    e = e0 + pad
    g[s] = 2
    g[e] = 4
    fa = [s]
    fb = [e]
    ta = 2
    tb = 4
    steps = 0
    scalar_steps = 0
    g_sw = g.startswith
    g_find = g.find
    g_rfind = g.rfind
    pad_end = pad + L
    W2 = W + W
    W4 = W2 + W2
    skip_swap = False

    while fa and fb:
        if skip_swap:
            skip_swap = False
        elif len(fa) > len(fb):
            fa, fb = fb, fa
            ta, tb = tb, ta
        lfa = len(fa)

        if lfa == 1:
            u = fa[0]
            limit = 2048
            mfill = twos if ta == 2 else fours
            while limit:
                limit -= 1
                c1 = g[u + 1]
                c2 = g[u - 1]
                c3 = g[u + W]
                c4 = g[u - W]
                if (c1 | c2 | c3 | c4) & tb:
                    return steps + 1
                cnt = (c1 & 1) + (c2 & 1) + (c3 & 1) + (c4 & 1)
                if cnt == 1:
                    if c1 == 1:
                        u += 1
                        g[u] = ta
                        steps += 1
                        if g[u + 1] == 1 and not g[u - W] and not g[u + W]:
                            if g[u + 2] == 1:
                                k = g_find(0, u + 1) - u - 1
                                if k > limit:
                                    k = limit
                                if k > 0:
                                    if g_sw(zeros[k], u - W) and g_sw(zeros[k], u + W) and g_sw(ones[k], u + 1):
                                        g[u + 1 : u + k + 1] = mfill[k]
                                        u += k
                                        steps += k
                                        limit -= k
                                        continue
                                    d = g_find(1, u - W, u - W + k)
                                    if d != -1:
                                        k = d - (u - W)
                                    if k > 0:
                                        d = g_find(1, u + W, u + W + k)
                                        if d != -1:
                                            k = d - (u + W)
                                    if k > 0 and g_sw(zeros[k], u - W) and g_sw(zeros[k], u + W) and g_sw(ones[k], u + 1):
                                        g[u + 1 : u + k + 1] = mfill[k]
                                        u += k
                                        steps += k
                                        limit -= k
                                        continue
                            while limit and g[u + 1] == 1 and not g[u - W] and not g[u + W]:
                                u += 1
                                g[u] = ta
                                steps += 1
                                limit -= 1
                    elif c2 == 1:
                        u -= 1
                        g[u] = ta
                        steps += 1
                        if g[u - 1] == 1 and not g[u - W] and not g[u + W]:
                            if g[u - 2] == 1:
                                k = u - 1 - g_rfind(0, u - C - 1, u)
                                if k > limit:
                                    k = limit
                                if k > 0:
                                    if g_sw(zeros[k], u - W - k + 1) and g_sw(zeros[k], u + W - k + 1) and g_sw(ones[k], u - k):
                                        g[u - k : u] = mfill[k]
                                        u -= k
                                        steps += k
                                        limit -= k
                                        continue
                                    d = g_rfind(1, u - W - k + 1, u - W + 1)
                                    if d != -1:
                                        k = u - W - d
                                    if k > 0:
                                        d = g_rfind(1, u + W - k + 1, u + W + 1)
                                        if d != -1:
                                            k = u + W - d
                                    if k > 0 and g_sw(zeros[k], u - W - k + 1) and g_sw(zeros[k], u + W - k + 1) and g_sw(ones[k], u - k):
                                        g[u - k : u] = mfill[k]
                                        u -= k
                                        steps += k
                                        limit -= k
                                        continue
                            while limit and g[u - 1] == 1 and not g[u - W] and not g[u + W]:
                                u -= 1
                                g[u] = ta
                                steps += 1
                                limit -= 1
                    elif c3 == 1:
                        u += W
                        g[u] = ta
                        steps += 1
                        if g[u + W] == 1 and not g[u - 1] and not g[u + 1]:
                            if u + W4 < pad_end and g[u + W2] == 1 and g[u + W4] == 1:
                                col = g[u + W : pad_end : W]
                                k = col.find(0)
                                if k == -1:
                                    k = len(col)
                                if k > limit:
                                    k = limit
                                if k > 0:
                                    kw = k * W
                                    cl = g[u - 1 : u + kw - W + 1 : W]
                                    cr = g[u + 1 : u + kw - W + 2 : W]
                                    zk = zeros[k]
                                    if cl == zk and cr == zk and col.startswith(ones[k]):
                                        g[u + W : u + kw + 1 : W] = mfill[k]
                                        u += kw
                                        steps += k
                                        limit -= k
                                        continue
                                    d = cl.find(1)
                                    if d != -1:
                                        k = d
                                    if k > 0:
                                        d = cr.find(1, 0, k)
                                        if d != -1:
                                            k = d
                                    if k > 0 and cl.startswith(zeros[k]) and cr.startswith(zeros[k]) and col.startswith(ones[k]):
                                        kw = k * W
                                        g[u + W : u + kw + 1 : W] = mfill[k]
                                        u += kw
                                        steps += k
                                        limit -= k
                                        continue
                            while limit and g[u + W] == 1 and not g[u - 1] and not g[u + 1]:
                                u += W
                                g[u] = ta
                                steps += 1
                                limit -= 1
                    else:
                        u -= W
                        g[u] = ta
                        steps += 1
                        if g[u - W] == 1 and not g[u - 1] and not g[u + 1]:
                            if u >= pad + W4 and g[u - W2] == 1 and g[u - W4] == 1:
                                rem_rows = (u - pad) // W
                                if rem_rows > limit:
                                    rem_rows = limit
                                if rem_rows > 0:
                                    top = u - rem_rows * W
                                    col = g[top : u : W]
                                    k = rem_rows - 1 - col.rfind(0)
                                    if k > 0:
                                        kw = k * W
                                        cl = g[u - kw + W - 1 : u : W]
                                        cr = g[u - kw + W + 1 : u + 2 : W]
                                        zk = zeros[k]
                                        if cl == zk and cr == zk and col.endswith(ones[k]):
                                            g[u - kw : u : W] = mfill[k]
                                            u -= kw
                                            steps += k
                                            limit -= k
                                            continue
                                        orig_k = k
                                        d = cl.rfind(1)
                                        if d != -1:
                                            k = orig_k - 1 - d
                                        if k > 0:
                                            d = cr.rfind(1, orig_k - k)
                                            if d != -1:
                                                k = orig_k - 1 - d
                                        if k > 0 and cl.endswith(zeros[k]) and cr.endswith(zeros[k]) and col.endswith(ones[k]):
                                            kw = k * W
                                            g[u - kw : u : W] = mfill[k]
                                            u -= kw
                                            steps += k
                                            limit -= k
                                            continue
                            while limit and g[u - W] == 1 and not g[u - 1] and not g[u + 1]:
                                u -= W
                                g[u] = ta
                                steps += 1
                                limit -= 1
                elif cnt == 0:
                    return -1
                else:
                    steps += 1
                    nf = []
                    if c1 == 1:
                        g[u + 1] = ta
                        nf.append(u + 1)
                    if c2 == 1:
                        g[u - 1] = ta
                        nf.append(u - 1)
                    if c3 == 1:
                        g[u + W] = ta
                        nf.append(u + W)
                    if c4 == 1:
                        g[u - W] = ta
                        nf.append(u - W)
                    fa = nf
                    break
            else:
                fa = fb
                fb = [u]
                ta, tb = tb, ta
                skip_swap = True
            continue

        if lfa >= 3 or scalar_steps >= 4:
            if W & 1:
                Wo = W
                s01 = g[pad:pad_end].translate(_transg01)
                Le = L
                if Le & 1:
                    s01 += b"0"
                    Le += 1
                M = Le >> 1
                h = Wo >> 1
                h1 = h + 1
                sb = M - 1 + h1
                bfa = 0
                for u in fa:
                    bfa |= 1 << (sb - ((u - pad) >> 1))
                bfb = 0
                for u in fb:
                    bfb |= 1 << (sb - ((u - pad) >> 1))
                pa = (fa[0] - pad) & 1
                pb = (fb[0] - pad) & 1
            else:
                Wo = W + 1
                mv = g[pad:pad_end].translate(_transg01)
                s01 = b"0".join(mv[r * W : (r + 1) * W] for r in range(R)) + b"0"
                Le = R * Wo
                if Le & 1:
                    s01 += b"0"
                    Le += 1
                M = Le >> 1
                h = Wo >> 1
                h1 = h + 1
                sb = M - 1 + h1
                bfa = 0
                for u in fa:
                    ur, uc = divmod(u - pad, W)
                    bfa |= 1 << (sb - ((ur * Wo + uc) >> 1))
                bfb = 0
                for u in fb:
                    ur, uc = divmod(u - pad, W)
                    bfb |= 1 << (sb - ((ur * Wo + uc) >> 1))
                ur, uc = divmod(fa[0] - pad, W)
                pa = (ur + uc) & 1
                ur, uc = divmod(fb[0] - pad, W)
                pb = (ur + uc) & 1
            rem0 = int(s01[0::2], 2) << h1
            rem1 = int(s01[1::2], 2) << h1
            return _cbfs(rem0, rem1, bfa, bfb, pa, pb, h, steps, manh)

        steps += 1
        scalar_steps += 1
        nf = []
        nf_app = nf.append
        for u in fa:
            v = u + 1
            c = g[v]
            if c == 1:
                g[v] = ta
                nf_app(v)
            elif c == tb:
                return steps
            v = u - 1
            c = g[v]
            if c == 1:
                g[v] = ta
                nf_app(v)
            elif c == tb:
                return steps
            v = u + W
            c = g[v]
            if c == 1:
                g[v] = ta
                nf_app(v)
            elif c == tb:
                return steps
            v = u - W
            c = g[v]
            if c == 1:
                g[v] = ta
                nf_app(v)
            elif c == tb:
                return steps
        fa = nf

    return -1


def solve_maze(
    raw: bytes,
    pos: int,
    R: int,
    C: int,
    _trans01=_TRANS_01,
    _cbfs=_checker_bfs,
    _corr=_corridor_hybrid,
    _pbfs=_pocket_bfs,
) -> int:
    W0 = C + 1
    L0 = R * W0
    end = pos + L0
    s0 = raw.find(b"S", pos, end) - pos
    e0 = raw.find(b"E", pos, end) - pos

    sr, sc = divmod(s0, W0)
    er, ec = divmod(e0, W0)
    dr = er - sr
    dc = ec - sc
    rr = dr if dr >= 0 else -dr
    cc = dc if dc >= 0 else -dc
    manh = rr + cc
    if manh == 1:
        return 1

    ps = pos + s0
    pe = pos + e0

    # Zero-allocation monotone 0-detour check (exact when shortest path == Manhattan distance)
    step_r = W0 if dr > 0 else (-W0 if dr < 0 else 0)
    step_c = 1 if dc > 0 else (-1 if dc < 0 else 0)
    ur, uc, p = rr, cc, ps
    while ur or uc:
        if ur and raw[p + step_r] != 35:
            p += step_r
            ur -= 1
        elif uc and raw[p + step_c] != 35:
            p += step_c
            uc -= 1
        else:
            break
    if p == pe:
        return manh

    if rr and cc:
        ur, uc, p = rr, cc, pe
        while ur or uc:
            if uc and raw[p - step_c] != 35:
                p -= step_c
                uc -= 1
            elif ur and raw[p - step_r] != 35:
                p -= step_r
                ur -= 1
            else:
                break
        if p == ps:
            return manh

    # Zero-allocation endpoint degree check, 1-cell corridor probe, and asymmetric pocket check
    if L0 > 400:
        ds = (
            (sc + 1 < C and raw[ps + 1] == 46)
            + (sc > 0 and raw[ps - 1] == 46)
            + (sr + 1 < R and raw[ps + W0] == 46)
            + (sr > 0 and raw[ps - W0] == 46)
        )
        if ds == 0:
            return -1
        de = (
            (ec + 1 < C and raw[pe + 1] == 46)
            + (ec > 0 and raw[pe - 1] == 46)
            + (er + 1 < R and raw[pe + W0] == 46)
            + (er > 0 and raw[pe - W0] == 46)
        )
        if de == 0:
            return -1

        if ds == 1 or de == 1:
            probes = ((ps, pe), (pe, ps)) if (ds == 1 and de == 1) else (((ps, pe),) if ds == 1 else ((pe, ps),))
            for p, tgt in probes:
                prev = -1
                is_corr = True
                for st in range(1, 8):
                    nxt_p = -1
                    cnt = 0
                    v = p + 1
                    if v < end and v != prev:
                        if raw[v] == 46:
                            nxt_p = v
                            cnt += 1
                        elif v == tgt:
                            return st
                    v = p - 1
                    if v >= pos and v != prev:
                        if raw[v] == 46:
                            nxt_p = v
                            cnt += 1
                        elif v == tgt:
                            return st
                    v = p + W0
                    if v < end and v != prev:
                        if raw[v] == 46:
                            nxt_p = v
                            cnt += 1
                        elif v == tgt:
                            return st
                    v = p - W0
                    if v >= pos and v != prev:
                        if raw[v] == 46:
                            nxt_p = v
                            cnt += 1
                        elif v == tgt:
                            return st
                    if cnt == 0:
                        return -1
                    if cnt > 1:
                        is_corr = False
                        break
                    prev = p
                    p = nxt_p
                if is_corr:
                    return _corr(raw, pos, end, R, C, W0, s0, e0, manh)

        # O(1) asymmetric ray-gated small-pocket check on large grids:
        # Triggers only when one endpoint is horizontally boxed (<=6 cells each side)
        # while the other sits in open space (>=6 open cells on at least one side).
        if L0 > 4000:
            rf = raw.find
            rrf = raw.rfind
            s_open = (sc + 6 < C and rf(35, ps + 1, ps + 7) == -1) or (sc >= 6 and rrf(35, ps - 6, ps) == -1)
            e_open = (ec + 6 < C and rf(35, pe + 1, pe + 7) == -1) or (ec >= 6 and rrf(35, pe - 6, pe) == -1)
            if s_open ^ e_open:
                res = _pbfs(raw, pos, end, W0, ps if e_open else pe, pe if e_open else ps)
                if res:
                    return res

    # Direct factored 2-shift checkerboard bipartite half-width bigint BFS
    if W0 & 1:
        W = W0
        s01 = raw[pos:end].translate(_trans01)
        s = s0
        e = e0
    else:
        W = W0 + 1
        s01 = raw[pos:end].replace(b"\n", b"##").translate(_trans01)
        s = sr * W + sc
        e = er * W + ec

    L = R * W
    if L & 1:
        s01 += b"0"
        L += 1
    M = L >> 1
    h = W >> 1
    h1 = h + 1
    rem0 = int(s01[0::2], 2) << h1
    rem1 = int(s01[1::2], 2) << h1
    pa = s & 1
    pb = e & 1
    sb = M - 1 + h1
    bfa = 1 << (sb - (s >> 1))
    bfb = 1 << (sb - (e >> 1))
    if pa:
        rem1 ^= bfa
    else:
        rem0 ^= bfa
    if pb:
        rem1 ^= bfb
    else:
        rem0 ^= bfb
    return _cbfs(rem0, rem1, bfa, bfb, pa, pb, h, 0, manh)


def solve_batch(raw: bytes) -> bytes:
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    if b"\r" in raw:
        raw = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if not raw:
        return b""
    if raw[-1] != 10:
        raw += b"\n"

    pos = 0
    n = len(raw)
    while pos < n and raw[pos] == 10:
        pos += 1
    nl = raw.find(b"\n", pos)
    if nl == -1:
        return b""
    T = int(raw[pos:nl])
    pos = nl + 1

    out = []
    out_append = out.append
    raw_find = raw.find
    solve = solve_maze
    for _ in range(T):
        nl = raw_find(b"\n", pos)
        sp = raw_find(b" ", pos, nl)
        R = int(raw[pos:sp])
        C = int(raw[sp + 1 : nl])
        pos = nl + 1
        out_append(str(solve(raw, pos, R, C)))
        pos += R * (C + 1)

    return ("\n".join(out) + "\n").encode()


def main() -> None:
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    try:
        names = os.listdir(in_dir)
    except OSError:
        names = None
    if names:
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
        found = False
        for name in names:
            if name.endswith(".in"):
                with open(f"{in_dir}/{name}", "rb") as f:
                    raw = f.read()
                out = solve_batch(raw)
                with open(f"{out_dir}/{name[:-3]}.out", "wb") as f:
                    f.write(out)
                found = True
        if found:
            return

    raw = sys.stdin.buffer.read()
    if raw:
        sys.stdout.buffer.write(solve_batch(raw))


if __name__ == "__main__":
    main()
