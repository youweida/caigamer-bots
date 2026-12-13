# -*- coding: utf-8 -*-
"""五子棋引擎：给棋盘算一手。

思路是「一招评估」+ 双威胁：对每个空点，分别算它对我方（进攻）和对方（防守）的
连线价值，取综合分最高的；同时优先处理必胜/必堵。够打网站上的真人，也没有搜索树的延迟。
"""
from typing import List, Tuple

N = 15
EMPTY, BLACK, WHITE = 0, 1, 2

# 同一条线上的形状分（越大越值钱）
SCORE = {
    "five": 10_000_000,
    "open_four": 500_000,
    "four": 60_000,        # 冲四：一头被堵
    "open_three": 20_000,
    "three": 3_000,
    "open_two": 1_200,
    "two": 200,
    "one": 10,
}

DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))


def in_board(r: int, c: int) -> bool:
    return 0 <= r < N and 0 <= c < N


def line_info(board, r, c, dr, dc, color) -> Tuple[int, int, int]:
    """假设 (r,c) 落 color，返回 (连续同色数, 正方向空格数, 反方向空格数)。"""
    cnt = 1
    opens = []
    for sign in (1, -1):
        step = 0
        seen_gap = False
        while True:
            nr, nc = r + dr * sign * (step + 1), c + dc * sign * (step + 1)
            if not in_board(nr, nc):
                break
            v = board[nr][nc]
            if v == color:
                if seen_gap:          # 隔一个空位的另一颗，不算连续
                    break
                cnt += 1
                step += 1
                continue
            if v == EMPTY:
                if not seen_gap:
                    seen_gap = True
                    step += 1
                    if step > 4:
                        break
                    continue
                break
            break
        opens.append(step - (0))
    return cnt, opens[0], opens[1]


def point_score(board, r, c, color) -> int:
    """在 (r,c) 落 color 能形成的最大形状分（四方向取最大，再按方向数量加成）。"""
    total = 0
    best = 0
    for dr, dc in DIRS:
        cnt, a, b = line_info(board, r, c, dr, dc, color)
        opens = (1 if a > 0 else 0) + (1 if b > 0 else 0)
        if cnt >= 5:
            s = SCORE["five"]
        elif cnt == 4:
            s = SCORE["open_four"] if opens == 2 else (SCORE["four"] if opens == 1 else 0)
        elif cnt == 3:
            s = SCORE["open_three"] if opens == 2 else (SCORE["three"] if opens == 1 else 0)
        elif cnt == 2:
            s = SCORE["open_two"] if opens == 2 else (SCORE["two"] if opens == 1 else 0)
        elif cnt == 1:
            s = SCORE["one"]
        else:
            s = 0
        total += s
        best = max(best, s)
    return best + total // 2


def candidates(board, radius: int = 2) -> List[Tuple[int, int]]:
    cells = []
    for r in range(N):
        for c in range(N):
            if board[r][c] != EMPTY:
                continue
            near = False
            for dr in range(-radius, radius + 1):
                for dc in range(-radius, radius + 1):
                    nr, nc = r + dr, c + dc
                    if in_board(nr, nc) and board[nr][nc] != EMPTY:
                        near = True
                        break
                if near:
                    break
            if near:
                cells.append((r, c))
    return cells


def best_move(board, me: int) -> Tuple[int, int]:
    opp = WHITE if me == BLACK else BLACK
    cells = candidates(board)
    if not cells:
        return (N // 2, N // 2)

    scored = []
    for (r, c) in cells:
        attack = point_score(board, r, c, me)
        defend = point_score(board, r, c, opp)

        # 能直接赢：立刻下
        if attack >= SCORE["five"]:
            return (r, c)
        # 对方能直接赢：必须堵
        if defend >= SCORE["five"]:
            scored.append((SCORE["five"] * 2 + defend, r, c))
            continue

        # 进攻权重略高于防守：能成四/活三就先去逼他
        val = attack * 1.15 + defend
        scored.append((val, r, c))

    scored.sort(reverse=True)
    return (scored[0][1], scored[0][2])


def winner(board):
    """谁赢了（给程序自检用）。"""
    for color in (BLACK, WHITE):
        for r in range(N):
            for c in range(N):
                if board[r][c] != color:
                    continue
                for dr, dc in DIRS:
                    if all(in_board(r + dr * k, c + dc * k) and board[r + dr * k][c + dc * k] == color
                           for k in range(5)):
                        return color
    return 0


if __name__ == "__main__":
    # 自检：空盘 + 几个典型局面
    b = [[EMPTY] * N for _ in range(N)]
    print("空盘:", best_move(b, BLACK))
    b[7][7] = BLACK
    b[6][7] = WHITE
    print("我天元、他上方:", best_move(b, BLACK))
    b2 = [[EMPTY] * N for _ in range(N)]
    for c in range(4):
        b2[7][c] = WHITE
    print("对方四连、必须堵:", best_move(b2, BLACK))
