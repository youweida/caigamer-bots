# -*- coding: utf-8 -*-
"""中国象棋引擎：negamax + alpha-beta + 置换表 + 静态搜索 + 子力位置表。

棋盘 10 行 × 9 列，第 0 行是黑方底线，第 9 行是红方底线。
红子大写 K A B N R C P，黑子小写，空位 '.'。

对外接口保持原样：入参是 10×9 字符矩阵，着法是 (r, c, nr, nc)。
内部一律在 90 格一维数组上跑、着法压成整数 f*90+t：
旧版 legal_moves 每走一步就把对手全部走法重算一遍来判将，是 O(n²)；
新版只查「自己的将有没有被攻击」，一个节点里每个着法 O(1)。
"""
from __future__ import annotations

import random
import time

ROWS, COLS = 10, 9
N = 90

VALUES = {"K": 10000, "R": 900, "N": 400, "C": 450, "A": 200, "B": 200, "P": 100}
MATE = 30000

START_FEN = [
    "rnbakabnr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RNBAKABNR",
]

# ---------------------------------------------------------------- 基础工具
def is_red(p: str) -> bool:
    return p != "." and p.isupper()


def side_of(p: str) -> str:
    return "red" if is_red(p) else ("black" if p != "." else "")


def in_board(r, c):
    return 0 <= r < ROWS and 0 <= c < COLS


def in_palace(r, c, red: bool):
    if not (3 <= c <= 5):
        return False
    return (7 <= r <= 9) if red else (0 <= r <= 2)


# ---------------------------------------------------------------- 子力位置表
# 红方视角，r=0 是黑方底线（越靠上越深入敌阵）。黑方查表时把行镜像成 9-r。
_PST = {
    "P": [
        [40, 50, 60, 70, 70, 70, 60, 50, 40],
        [80, 90, 100, 110, 115, 110, 100, 90, 80],
        [80, 90, 100, 110, 115, 110, 100, 90, 80],
        [70, 80, 90, 100, 105, 100, 90, 80, 70],
        [50, 60, 70, 80, 85, 80, 70, 60, 50],
        [20, 25, 30, 35, 40, 35, 30, 25, 20],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
    ],
    "R": [
        [8, 8, 8, 12, 12, 12, 8, 8, 8],
        [10, 12, 14, 18, 20, 18, 14, 12, 10],
        [8, 10, 12, 16, 18, 16, 12, 10, 8],
        [6, 8, 10, 14, 16, 14, 10, 8, 6],
        [4, 6, 8, 12, 14, 12, 8, 6, 4],
        [0, 2, 4, 8, 10, 8, 4, 2, 0],
        [-2, 0, 2, 6, 8, 6, 2, 0, -2],
        [-2, 0, 2, 6, 8, 6, 2, 0, -2],
        [0, 0, 2, 6, 8, 6, 2, 0, 0],
        [0, 0, 0, 4, 6, 4, 0, 0, 0],
    ],
    "N": [
        [4, 8, 12, 16, 16, 16, 12, 8, 4],
        [8, 12, 16, 20, 20, 20, 16, 12, 8],
        [12, 16, 20, 24, 24, 24, 20, 16, 12],
        [10, 14, 20, 26, 28, 26, 20, 14, 10],
        [8, 12, 18, 22, 24, 22, 18, 12, 8],
        [4, 8, 14, 18, 20, 18, 14, 8, 4],
        [2, 6, 10, 14, 16, 14, 10, 6, 2],
        [0, 4, 8, 12, 14, 12, 8, 4, 0],
        [0, 0, 4, 8, 10, 8, 4, 0, 0],
        [-4, 2, 4, 6, 8, 6, 4, 2, -4],
    ],
    "C": [
        [6, 6, 6, 8, 8, 8, 6, 6, 6],
        [6, 8, 10, 12, 12, 12, 10, 8, 6],
        [4, 6, 8, 10, 12, 10, 8, 6, 4],
        [2, 4, 6, 8, 10, 8, 6, 4, 2],
        [0, 2, 4, 6, 8, 6, 4, 2, 0],
        [0, 0, 2, 4, 6, 4, 2, 0, 0],
        [0, 2, 4, 6, 8, 6, 4, 2, 0],
        [2, 4, 6, 8, 10, 8, 6, 4, 2],
        [0, 2, 4, 6, 8, 6, 4, 2, 0],
        [0, 0, 2, 4, 6, 4, 2, 0, 0],
    ],
    "A": [[0] * 9 for _ in range(10)],
    "B": [[0] * 9 for _ in range(10)],
    "K": [
        [0] * 9,
        [0] * 9,
        [0] * 9,
        [0] * 9,
        [0] * 9,
        [0] * 9,
        [0] * 9,
        [-10, -10, -10, -20, -30, -20, -10, -10, -10],
        [0, 0, 0, -10, -20, -10, 0, 0, 0],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
    ],
}
# 展平成 90 格
_PST_FLAT = {k: [v for row in tbl for v in row] for k, tbl in _PST.items()}

# ---------------------------------------------------------------- 走法生成
_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_KNIGHT_DELTA = (
    (2, 1, 1, 0), (2, -1, 1, 0), (-2, 1, -1, 0), (-2, -1, -1, 0),
    (1, 2, 0, 1), (-1, 2, 0, 1), (1, -2, 0, -1), (-1, -2, 0, -1),
)
_BISHOP_DELTA = ((2, 2), (2, -2), (-2, 2), (-2, -2))
_ADVISOR_DELTA = ((1, 1), (1, -1), (-1, 1), (-1, -1))

# 马的攻击来源：_KNIGHT_ATK[sq] = [(马所在格, 马腿格), ...]
_KNIGHT_ATK = [[] for _ in range(N)]
for _sq in range(N):
    _r, _c = divmod(_sq, 9)
    for _dr, _dc, _lr, _lc in _KNIGHT_DELTA:
        _sr, _sc = _r - _dr, _c - _dc
        if 0 <= _sr < ROWS and 0 <= _sc < COLS:
            _leg = (_r - _dr + _lr) * 9 + (_c - _dc + _lc)
            _KNIGHT_ATK[_sq].append((_sr * 9 + _sc, _leg))

# 兵/卒的攻击来源：红兵向上、过河才有横吃；黑卒向下、过河才有横吃
_PAWN_ATK_RED = [[] for _ in range(N)]
_PAWN_ATK_BLACK = [[] for _ in range(N)]
for _sq in range(N):
    _r, _c = divmod(_sq, 9)
    if _r + 1 < ROWS:
        _PAWN_ATK_RED[_sq].append((_r + 1) * 9 + _c)      # 红兵从下面顶上来
    if _r <= 4:
        if _c - 1 >= 0:
            _PAWN_ATK_RED[_sq].append(_r * 9 + _c - 1)
        if _c + 1 < COLS:
            _PAWN_ATK_RED[_sq].append(_r * 9 + _c + 1)
    if _r - 1 >= 0:
        _PAWN_ATK_BLACK[_sq].append((_r - 1) * 9 + _c)     # 黑卒从上面冲下来
    if _r >= 5:
        if _c - 1 >= 0:
            _PAWN_ATK_BLACK[_sq].append(_r * 9 + _c - 1)
        if _c + 1 < COLS:
            _PAWN_ATK_BLACK[_sq].append(_r * 9 + _c + 1)


def _attacked(bd, sq, by_red):
    """sq 是否被红方/黑方攻击。只用来判将，所以士、相可以忽略（永远碰不到对方将）。"""
    r, c = divmod(sq, 9)
    enemy_rook = "R" if by_red else "r"
    enemy_cannon = "C" if by_red else "c"
    enemy_king = "K" if by_red else "k"
    # 车 / 炮 / 将（含飞将）
    for dr, dc in _DIRS:
        nr, nc = r + dr, c + dc
        first = True
        while 0 <= nr < ROWS and 0 <= nc < COLS:
            p = bd[nr * 9 + nc]
            if p != ".":
                if first:
                    if p == enemy_rook or p == enemy_king:
                        return True
                    first = False
                else:
                    if p == enemy_cannon:
                        return True
                    break
            nr += dr
            nc += dc
    # 马
    knight = "N" if by_red else "n"
    for src, leg in _KNIGHT_ATK[sq]:
        if bd[src] == knight and bd[leg] == ".":
            return True
    # 兵/卒
    if by_red:
        for src in _PAWN_ATK_RED[sq]:
            if bd[src] == "P":
                return True
    else:
        for src in _PAWN_ATK_BLACK[sq]:
            if bd[src] == "p":
                return True
    return False


def _gen_pseudo(bd, red):
    out = []
    append = out.append
    for i in range(N):
        p = bd[i]
        if p == "." or ((p < "a") != red):
            continue
        r, c = divmod(i, 9)
        k = p.upper()
        if k == "R":
            for dr, dc in _DIRS:
                nr, nc = r + dr, c + dc
                while 0 <= nr < ROWS and 0 <= nc < COLS:
                    j = nr * 9 + nc
                    q = bd[j]
                    if q == ".":
                        append(i * N + j)
                    else:
                        if (q < "a") != red:
                            append(i * N + j)
                        break
                    nr += dr
                    nc += dc
        elif k == "C":
            for dr, dc in _DIRS:
                nr, nc = r + dr, c + dc
                screen = False
                while 0 <= nr < ROWS and 0 <= nc < COLS:
                    j = nr * 9 + nc
                    q = bd[j]
                    if not screen:
                        if q == ".":
                            append(i * N + j)
                        else:
                            screen = True
                    else:
                        if q != ".":
                            if (q < "a") != red:
                                append(i * N + j)
                            break
                    nr += dr
                    nc += dc
        elif k == "N":
            for dr, dc, lr, lc in _KNIGHT_DELTA:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < ROWS and 0 <= nc < COLS):
                    continue
                if bd[(r + lr) * 9 + (c + lc)] != ".":
                    continue
                j = nr * 9 + nc
                q = bd[j]
                if q == "." or ((q < "a") != red):
                    append(i * N + j)
        elif k == "B":
            for dr, dc in _BISHOP_DELTA:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < ROWS and 0 <= nc < COLS):
                    continue
                if red and nr < 5:
                    continue
                if (not red) and nr > 4:
                    continue
                if bd[(r + dr // 2) * 9 + (c + dc // 2)] != ".":
                    continue
                j = nr * 9 + nc
                q = bd[j]
                if q == "." or ((q < "a") != red):
                    append(i * N + j)
        elif k == "A":
            for dr, dc in _ADVISOR_DELTA:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < ROWS and 0 <= nc < COLS):
                    continue
                if not in_palace(nr, nc, red):
                    continue
                j = nr * 9 + nc
                q = bd[j]
                if q == "." or ((q < "a") != red):
                    append(i * N + j)
        elif k == "K":
            for dr, dc in _DIRS:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < ROWS and 0 <= nc < COLS):
                    continue
                if not in_palace(nr, nc, red):
                    continue
                j = nr * 9 + nc
                q = bd[j]
                if q == "." or ((q < "a") != red):
                    append(i * N + j)
            # 飞将：同列中间没子，可以直接吃对方将
            dr = -1 if red else 1
            nr = r + dr
            while 0 <= nr < ROWS:
                q = bd[nr * 9 + c]
                if q != ".":
                    if q == ("k" if red else "K"):
                        append(i * N + nr * 9 + c)
                    break
                nr += dr
        elif k == "P":
            nr = r - 1 if red else r + 1
            if 0 <= nr < ROWS:
                j = nr * 9 + c
                q = bd[j]
                if q == "." or ((q < "a") != red):
                    append(i * N + j)
            crossed = (r <= 4) if red else (r >= 5)
            if crossed:
                for dc in (-1, 1):
                    nc = c + dc
                    if 0 <= nc < COLS:
                        j = r * 9 + nc
                        q = bd[j]
                        if q == "." or ((q < "a") != red):
                            append(i * N + j)
    return out


def _gen_legal(bd, red, captures_only=False):
    king_ch = "K" if red else "k"
    if king_ch not in bd:
        return []
    ksq = bd.index(king_ch)
    enemy_king = "k" if red else "K"
    out = []
    for mv in _gen_pseudo(bd, red):
        f, t = divmod(mv, N)
        if captures_only and bd[t] == ".":
            continue
        p = bd[f]
        cap = bd[t]
        bd[f] = "."
        bd[t] = p
        ks = t if p == king_ch else ksq
        ok = True if cap == enemy_king else not _attacked(bd, ks, not red)
        bd[f] = p
        bd[t] = cap
        if ok:
            out.append(mv)
    return out


# ---------------------------------------------------------------- Zobrist / 置换表
_PIECE_CHARS = "KRNCABPkrncabp"
_PI = {ch: i for i, ch in enumerate(_PIECE_CHARS)}
_rand = random.Random(20261213)
_ZOB = [[_rand.getrandbits(64) for _ in range(14)] for _ in range(N)]
_SIDE = _rand.getrandbits(64)


def _hash(bd, red):
    h = _SIDE if red else 0
    for i in range(N):
        p = bd[i]
        if p != ".":
            h ^= _ZOB[i][_PI[p]]
    return h


# ---------------------------------------------------------------- 评估
# 每颗子在每个格子上的有符号分值（红正黑负）：搜索里拿它做增量评估，
# 每走一步只算「走的这颗子 + 被吃的那颗子」的差值，不用每次重扫 90 格。
_PVAL = []
for _ch in _PIECE_CHARS:
    if _ch < "a":
        _PVAL.append([VALUES[_ch] + _PST_FLAT[_ch][_i] for _i in range(N)])
    else:
        _k = _ch.upper()
        _PVAL.append([-(VALUES[_k] + _PST_FLAT[_k][(9 - _i // 9) * 9 + _i % 9]) for _i in range(N)])


def _evaluate(bd):
    """正数对红方有利。"""
    score = 0
    for i in range(N):
        p = bd[i]
        if p != ".":
            score += _PVAL[_PI[p]][i]
    return score


def _eval_signed(bd, red):
    s = _evaluate(bd)
    return s if red else -s


def _mvv_lva(bd, mv):
    f, t = divmod(mv, N)
    return VALUES[bd[t].upper()] * 16 - VALUES[bd[f].upper()]


# ---------------------------------------------------------------- 搜索
_TT = {}
_KILLERS = [[0, 0] for _ in range(128)]
_HISTORY = [[0] * N for _ in range(N)]
_NODES = 0
_DEADLINE = 0.0
_PATH = set()
_MAX_EXT = 10
_MAX_QPLY = 28

LAST_INFO = {"depth": 0, "score": 0, "nodes": 0, "seconds": 0.0}


class _Timeout(Exception):
    pass


def _negamax(bd, red, depth, alpha, beta, ply, h, sc):
    global _NODES
    _NODES += 1
    if (_NODES & 1023) == 0 and time.time() > _DEADLINE:
        raise _Timeout

    ent = _TT.get(h)
    tt_mv = 0
    if ent is not None:
        ed, es, ef, em = ent
        tt_mv = em
        if ed >= depth:
            if ef == 0:
                return es
            if ef == 1 and es >= beta:
                return es
            if ef == 2 and es <= alpha:
                return es

    kch = "K" if red else "k"
    if kch not in bd:
        return -MATE + ply
    in_chk = _attacked(bd, bd.index(kch), not red)
    if in_chk:
        depth += 1                     # 被将多算一层
        if depth > _MAX_EXT:
            depth = _MAX_EXT
    if depth <= 0:
        return _quiesce(bd, red, alpha, beta, ply, h, sc)

    moves = _gen_legal(bd, red)
    if not moves:
        return -MATE + ply

    # 走法排序：置换表着法 > 吃子(MVV-LVA) > 杀手着法 > 历史表
    killers = _KILLERS[ply]
    scored = []
    for mv in moves:
        if mv == tt_mv:
            s = 1 << 30
        else:
            t = mv % N
            cap = bd[t]
            if cap != ".":
                s = (1 << 20) + VALUES[cap.upper()] * 16 - VALUES[bd[mv // N].upper()]
            elif mv == killers[0]:
                s = (1 << 19) + 1
            elif mv == killers[1]:
                s = 1 << 19
            else:
                s = _HISTORY[mv // N][t]
        scored.append((s, mv))
    scored.sort(reverse=True)

    enemy_king = "k" if red else "K"
    best = -MATE * 2
    best_mv = scored[0][1]
    a = alpha
    for _, mv in scored:
        f, t = divmod(mv, N)
        p = bd[f]
        cap = bd[t]
        if cap == enemy_king:
            return MATE - ply
        bd[f] = "."
        bd[t] = p
        nh = h ^ _ZOB[f][_PI[p]] ^ _ZOB[t][_PI[p]]
        if cap != ".":
            nh ^= _ZOB[t][_PI[cap]]
        nh ^= _SIDE
        if nh in _PATH:
            val = 0
            bd[f] = p
            bd[t] = cap
        else:
            nsc = sc + _PVAL[_PI[p]][t] - _PVAL[_PI[p]][f]
            if cap != ".":
                nsc -= _PVAL[_PI[cap]][t]
            _PATH.add(nh)
            try:
                val = -_negamax(bd, not red, depth - 1, -beta, -a, ply + 1, nh, nsc)
            finally:
                _PATH.discard(nh)
                bd[f] = p
                bd[t] = cap
        if val > best:
            best = val
            best_mv = mv
            if val > a:
                a = val
                if a >= beta:
                    if cap == ".":
                        k = _KILLERS[ply]
                        if k[0] != mv:
                            k[1] = k[0]
                            k[0] = mv
                        _HISTORY[f][t] += depth * depth
                    break
    flag = 1 if best >= beta else (2 if best <= alpha else 0)
    _TT[h] = (depth, best, flag, best_mv)
    return best


def _quiesce(bd, red, alpha, beta, ply, h, sc):
    """静态搜索：被将时必须应着；否则只搜吃子，避免「算到最后一步正好在换子」。"""
    global _NODES
    _NODES += 1
    if (_NODES & 1023) == 0 and time.time() > _DEADLINE:
        raise _Timeout

    kch = "K" if red else "k"
    if kch not in bd:
        return -MATE + ply
    in_chk = _attacked(bd, bd.index(kch), not red)

    if not in_chk:
        stand = sc if red else -sc
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        if ply >= _MAX_QPLY:
            return alpha
        moves = _gen_legal(bd, red, captures_only=True)
        if not moves:
            return alpha
        moves.sort(key=lambda m: _mvv_lva(bd, m), reverse=True)
    else:
        moves = _gen_legal(bd, red)
        if not moves:
            return -MATE + ply

    enemy_king = "k" if red else "K"
    best = alpha
    for mv in moves:
        f, t = divmod(mv, N)
        p = bd[f]
        cap = bd[t]
        if cap == enemy_king:
            return MATE - ply
        bd[f] = "."
        bd[t] = p
        nh = h ^ _ZOB[f][_PI[p]] ^ _ZOB[t][_PI[p]]
        if cap != ".":
            nh ^= _ZOB[t][_PI[cap]]
        nh ^= _SIDE
        nsc = sc + _PVAL[_PI[p]][t] - _PVAL[_PI[p]][f]
        if cap != ".":
            nsc -= _PVAL[_PI[cap]][t]
        try:
            val = -_quiesce(bd, not red, -beta, -best, ply + 1, nh, nsc)
        finally:
            bd[f] = p
            bd[t] = cap
        if val > best:
            best = val
            if best >= beta:
                return best
    return best


def _root_search(bd, red, depth, prefer, h, sc):
    moves = _gen_legal(bd, red)
    if not moves:
        return None, -MATE
    if prefer in moves:
        moves.remove(prefer)
        moves.insert(0, prefer)
    alpha = -MATE * 2
    beta = MATE * 2
    best = -MATE * 2
    best_mv = moves[0]
    enemy_king = "k" if red else "K"
    for mv in moves:
        f, t = divmod(mv, N)
        p = bd[f]
        cap = bd[t]
        if cap == enemy_king:
            return mv, MATE - 1
        bd[f] = "."
        bd[t] = p
        nh = h ^ _ZOB[f][_PI[p]] ^ _ZOB[t][_PI[p]]
        if cap != ".":
            nh ^= _ZOB[t][_PI[cap]]
        nh ^= _SIDE
        if nh in _PATH:
            val = 0
            bd[f] = p
            bd[t] = cap
        else:
            nsc = sc + _PVAL[_PI[p]][t] - _PVAL[_PI[p]][f]
            if cap != ".":
                nsc -= _PVAL[_PI[cap]][t]
            _PATH.add(nh)
            try:
                val = -_negamax(bd, not red, depth - 1, -beta, -alpha, 1, nh, nsc)
            finally:
                _PATH.discard(nh)
                bd[f] = p
                bd[t] = cap
        if val > best:
            best = val
            best_mv = mv
            if val > alpha:
                alpha = val
    return best_mv, best


def best_move(board, red: bool = True, depth: int = 0, seconds: float = 3.0):
    """返回 ((r, c, nr, nc), 分数)。

    depth=0 表示不设层数上限，按 seconds 走迭代加深（推荐）。
    传正数则最多算到该层。
    """
    global _NODES, _DEADLINE
    bd = _to_flat(board)
    if _gen_legal(bd, red) == []:
        return None, -MATE
    root_moves = _gen_legal(bd, red)
    max_depth = 64 if (depth is None or int(depth) <= 0) else int(depth)

    _TT.clear()
    _PATH.clear()
    for k in _KILLERS:
        k[0] = 0
        k[1] = 0
    for row in _HISTORY:
        for j in range(N):
            row[j] = 0
    _NODES = 0
    _DEADLINE = time.time() + max(0.05, float(seconds))
    t0 = time.time()
    h = _hash(bd, red)
    _PATH.add(h)

    best_mv = root_moves[0]
    best_score = 0
    achieved = 0
    sc0 = _evaluate(bd)
    try:
        for d in range(1, max_depth + 1):
            if time.time() >= _DEADLINE - 0.02:
                break
            mv, score = _root_search(bd, red, d, best_mv, h, sc0)
            if mv is not None:
                best_mv = mv
                best_score = score
                achieved = d
            if abs(best_score) > MATE - 200:
                break
    except _Timeout:
        pass

    LAST_INFO["depth"] = achieved
    LAST_INFO["score"] = best_score
    LAST_INFO["nodes"] = _NODES
    LAST_INFO["seconds"] = time.time() - t0
    return _from_int(best_mv), best_score


# ---------------------------------------------------------------- 兼容旧接口
def _to_flat(board):
    bd = []
    for r in range(ROWS):
        row = board[r]
        for c in range(COLS):
            bd.append(row[c])
    return bd


def _to_2d(bd):
    return [[bd[r * 9 + c] for c in range(COLS)] for r in range(ROWS)]


def _from_int(mv):
    f, t = divmod(mv, N)
    return (f // 9, f % 9, t // 9, t % 9)


def gen_moves(board, red_to_move):
    return [_from_int(m) for m in _gen_pseudo(_to_flat(board), red_to_move)]


def legal_moves(board, red):
    return [_from_int(m) for m in _gen_legal(_to_flat(board), red)]


def evaluate(board) -> int:
    return _evaluate(_to_flat(board))


def find_king(board, red: bool):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if board[r][c] == target:
                return (r, c)
    return None


def kings_face(board) -> bool:
    kr = find_king(board, True)
    kb = find_king(board, False)
    if not kr or not kb or kr[1] != kb[1]:
        return False
    c = kr[1]
    for r in range(min(kr[0], kb[0]) + 1, max(kr[0], kb[0])):
        if board[r][c] != ".":
            return False
    return True


def in_check(board, red: bool) -> bool:
    bd = _to_flat(board)
    kch = "K" if red else "k"
    if kch not in bd:
        return True
    return _attacked(bd, bd.index(kch), not red)


def apply_move(board, mv):
    r, c, nr, nc = mv
    p = board[r][c]
    cap = board[nr][nc]
    board[nr][nc] = p
    board[r][c] = "."
    return cap


def undo_move(board, mv, cap):
    r, c, nr, nc = mv
    board[r][c] = board[nr][nc]
    board[nr][nc] = cap


def parse_board(rows):
    return [list(r) for r in rows]


def board_from_text(lines):
    return [list(line) for line in lines]


def perft(board, red: bool, depth: int) -> int:
    if depth == 0:
        return 1
    bd = _to_flat(board)
    n = 0
    for mv in _gen_legal(bd, red):
        f, t = divmod(mv, N)
        p = bd[f]
        cap = bd[t]
        bd[f] = "."
        bd[t] = p
        n += perft(_to_2d(bd), not red, depth - 1)
        bd[f] = p
        bd[t] = cap
    return n


if __name__ == "__main__":
    b = board_from_text(START_FEN)
    print("开局红方走法数:", len(legal_moves(b, True)))
    t = time.time()
    mv, val = best_move(b, True, depth=0, seconds=3)
    print("红方建议:", mv, "评分", val, "耗时 %.2fs" % (time.time() - t), LAST_INFO)
