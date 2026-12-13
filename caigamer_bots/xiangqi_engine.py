# -*- coding: utf-8 -*-
"""中国象棋引擎：走法生成 + 负极大值搜索。

棋盘 10 行 × 9 列，第 0 行是黑方底线，第 9 行是红方底线。
红子大写 K A B N R C P，黑子小写，空位 '.'。
"""
import time
from typing import List, Optional, Tuple

ROWS, COLS = 10, 9

VALUES = {"K": 10000, "R": 900, "N": 400, "C": 450, "A": 200, "B": 200, "P": 100}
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


def gen_moves(board: List[List[str]], red_to_move: bool) -> List[Tuple[int, int, int, int]]:
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            p = board[r][c]
            if p == "." or is_red(p) != red_to_move:
                continue
            kind = p.upper()
            if kind == "R" or kind == "C":
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = r + dr, c + dc
                    screen = False
                    while in_board(nr, nc):
                        q = board[nr][nc]
                        if kind == "R":
                            if q == ".":
                                moves.append((r, c, nr, nc))
                            else:
                                if is_red(q) != red_to_move:
                                    moves.append((r, c, nr, nc))
                                break
                        else:  # 炮
                            if not screen:
                                if q == ".":
                                    moves.append((r, c, nr, nc))
                                else:
                                    screen = True
                            else:
                                if q != ".":
                                    if is_red(q) != red_to_move:
                                        moves.append((r, c, nr, nc))
                                    break
                        nr, nc = nr + dr, nc + dc
            elif kind == "N":
                for dr, dc, lr, lc in ((2, 1, 1, 0), (2, -1, 1, 0), (-2, 1, -1, 0), (-2, -1, -1, 0),
                                       (1, 2, 0, 1), (-1, 2, 0, 1), (1, -2, 0, -1), (-1, -2, 0, -1)):
                    nr, nc = r + dr, c + dc
                    if not in_board(nr, nc):
                        continue
                    if board[r + lr][c + lc] != ".":
                        continue
                    q = board[nr][nc]
                    if q == "." or is_red(q) != red_to_move:
                        moves.append((r, c, nr, nc))
            elif kind == "B":
                for dr, dc in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                    nr, nc = r + dr, c + dc
                    if not in_board(nr, nc):
                        continue
                    if board[r + dr // 2][c + dc // 2] != ".":
                        continue
                    if red_to_move and nr < 5:
                        continue
                    if (not red_to_move) and nr > 4:
                        continue
                    q = board[nr][nc]
                    if q == "." or is_red(q) != red_to_move:
                        moves.append((r, c, nr, nc))
            elif kind == "A":
                for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                    nr, nc = r + dr, c + dc
                    if not in_board(nr, nc) or not in_palace(nr, nc, red_to_move):
                        continue
                    q = board[nr][nc]
                    if q == "." or is_red(q) != red_to_move:
                        moves.append((r, c, nr, nc))
            elif kind == "K":
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = r + dr, c + dc
                    if not in_board(nr, nc) or not in_palace(nr, nc, red_to_move):
                        continue
                    q = board[nr][nc]
                    if q == "." or is_red(q) != red_to_move:
                        moves.append((r, c, nr, nc))
                # 飞将：同列无子相隔可以直接吃对方将
                for dr in (1, -1):
                    nr = r + dr
                    while in_board(nr, c):
                        q = board[nr][c]
                        if q != ".":
                            if q.upper() == "K" and is_red(q) != red_to_move:
                                moves.append((r, c, nr, c))
                            break
                        nr += dr
            elif kind == "P":
                fwd = -1 if red_to_move else 1
                nr = r + fwd
                if in_board(nr, c):
                    q = board[nr][c]
                    if q == "." or is_red(q) != red_to_move:
                        moves.append((r, c, nr, c))
                crossed = (r <= 4) if red_to_move else (r >= 5)
                if crossed:
                    for dc in (1, -1):
                        nc = c + dc
                        if in_board(r, nc):
                            q = board[r][nc]
                            if q == "." or is_red(q) != red_to_move:
                                moves.append((r, c, r, nc))
    return moves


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
    if kings_face(board):
        return True
    king = find_king(board, red)
    if not king:
        return True
    kr, kc = king
    for (sr, sc, dr, dc) in gen_moves(board, not red):
        if (dr, dc) == (kr, kc):
            return True
    return False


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


def legal_moves(board, red: bool):
    out = []
    for mv in gen_moves(board, red):
        cap = apply_move(board, mv)
        bad = in_check(board, red)
        undo_move(board, mv, cap)
        if not bad:
            # 吃到将/帅也直接算合法（对面已经输了）
            out.append(mv)
    return out


def evaluate(board) -> int:
    """正数对红方有利。"""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            p = board[r][c]
            if p == ".":
                continue
            v = VALUES[p.upper()]
            if p.upper() == "P":
                # 兵/卒过河加分，越靠前越好
                v += (4 - r) * 8 if p.isupper() and r <= 4 else 0
                v += (r - 5) * 8 if p.islower() and r >= 5 else 0
            elif p.upper() in ("N", "C", "R"):
                v += (4 - abs(c - 4)) * 3      # 中路稍好
            score += v if p.isupper() else -v
    return score


def move_order(board, moves):
    def key(mv):
        cap = board[mv[2]][mv[3]]
        return -VALUES[cap.upper()] if cap != "." else 0
    return sorted(moves, key=key)


def quiescence(board, red: bool, alpha: int, beta: int, deadline, depth=0):
    """只看吃子，避免“算到最后一步正好在换子”的瞎评估。"""
    stand = evaluate(board) if red else -evaluate(board)
    if stand >= beta:
        return stand
    if stand > alpha:
        alpha = stand
    if depth > 6 or time.time() > deadline:
        return alpha
    caps = [m for m in gen_moves(board, red) if board[m[2]][m[3]] != "."]
    for mv in move_order(board, caps)[:8]:
        cap = apply_move(board, mv)
        val = -quiescence(board, not red, -beta, -alpha, deadline, depth + 1)
        undo_move(board, mv, cap)
        if val >= beta:
            return val
        if val > alpha:
            alpha = val
    return alpha


def negamax(board, red: bool, depth: int, alpha: int, beta: int, deadline):
    if time.time() > deadline:
        return None, evaluate(board) if red else -evaluate(board)
    moves = legal_moves(board, red)
    if not moves:
        return None, -100000 + depth      # 无棋可走 = 输
    if depth == 0:
        return None, quiescence(board, red, alpha, beta, deadline)
    best_move = None
    best = -10**9
    for mv in move_order(board, moves):
        cap = apply_move(board, mv)
        _, val = negamax(board, not red, depth - 1, -beta, -alpha, deadline)
        val = -val
        undo_move(board, mv, cap)
        if val > best:
            best = val
            best_move = mv
        alpha = max(alpha, val)
        if alpha >= beta:
            break
    return best_move, best


def parse_board(rows: List[List[str]]):
    return [list(r) for r in rows]


def board_from_text(lines: List[str]):
    return [list(line) for line in lines]


def best_move(board, red: bool, depth: int = 3, seconds: float = 3.0):
    deadline = time.time() + seconds
    for d in range(1, depth + 1):
        mv, val = negamax(board, red, d, -10**9, 10**9, deadline)
        if mv is None:
            return None, val
        best = (mv, val)
        if time.time() > deadline:
            break
    return best


if __name__ == "__main__":
    b = board_from_text(START_FEN)
    print("开局红方走法数:", len(legal_moves(b, True)))   # 应为 44
    print("开局黑方走法数:", len(legal_moves(b, False)))
    t = time.time()
    mv, val = best_move(b, True, depth=3, seconds=5)
    print("红方建议:", mv, "评分", val, "耗时 %.2fs" % (time.time() - t))
