# -*- coding: utf-8 -*-
"""扫雷解题器（纯逻辑，不依赖浏览器，方便测试）。

盘面用一维下标（0..rows*cols-1，按行优先），状态用 dict:
    {idx: ("open", 数字)} 或 {idx: ("unknown",)}
"""
from math import comb as _comb
from typing import Dict, List, Optional, Set, Tuple

MINE_COUNTS = {"初级": 10, "中级": 40, "高级": 99}
SIZES = {"初级": (9, 9), "中级": (16, 16), "高级": (16, 30)}


def neighbors(idx: int, rows: int, cols: int) -> List[int]:
    r, c = divmod(idx, cols)
    out = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols:
                out.append(nr * cols + nc)
    return out


def solve(state: Dict[int, Tuple[str, int]], rows: int, cols: int,
          total_mines: int = 99) -> Tuple[List[int], List[int], Optional[int]]:
    """返回 (必定安全的下标列表, 必定是雷的下标列表, 需要猜时的推荐下标)。

    推理三步：基础规则 → 子集排除 → 在有解空间里按全局雷数加权算概率。
    """
    opened = {i: v[1] for i, v in state.items() if v[0] == "open"}
    unknown = {i for i, v in state.items() if v[0] != "open"}
    mines: Set[int] = set()
    safe: Set[int] = set()
    cons: List[Tuple[frozenset, int]] = []

    # 推理到不动点：每轮用“当前已知的雷”重算，冲突时雷优先
    while True:
        cand_mines, cand_safe = set(), set()
        cons = []
        for i, n in opened.items():
            nb = neighbors(i, rows, cols)
            unk = [x for x in nb if x in unknown]
            if not unk:
                continue
            known_mine = sum(1 for x in nb if x in mines)
            need = n - known_mine
            if need < 0:
                continue
            if need == 0:
                cand_safe.update(unk)
            elif need == len(unk):
                cand_mines.update(unk)
            else:
                cons.append((frozenset(unk), need))

        cand_safe -= (cand_mines | mines)
        cand_mines -= safe

        grew = False
        if cand_mines - mines:
            mines |= cand_mines
            grew = True
        if cand_safe - safe:
            safe |= cand_safe
            grew = True
        safe -= mines
        if not grew:
            break
        unknown -= (mines | safe)

    if safe:
        return sorted(safe), sorted(mines), None

    if not cons:
        if not unknown:
            return [], sorted(mines), None
        cand = sorted(unknown, key=lambda i: -min(
            *divmod(i, cols), rows - 1 - divmod(i, cols)[0], cols - 1 - divmod(i, cols)[1]))
        return [], sorted(mines), cand[0]

    # 穷举前沿约束的所有解（带剪枝）
    cells = sorted(set().union(*[set(a) for a, _ in cons]))
    sols: List[Dict[int, int]] = []
    limit = 40000

    def rec(k: int, assign: Dict[int, int]) -> None:
        if len(sols) > limit:
            return
        if k == len(cells):
            for a, need in cons:
                if sum(assign[i] for i in a) != need:
                    return
            sols.append(dict(assign))
            return
        c = cells[k]
        for v in (0, 1):
            assign[c] = v
            ok = True
            for a, need in cons:
                if c in a:
                    s = sum(assign[i] for i in a if i in assign)
                    rest = len(a) - sum(1 for i in a if i in assign)
                    if s > need or s + rest < need:
                        ok = False
                        break
            if ok:
                rec(k + 1, assign)
        assign.pop(c, None)

    rec(0, {})
    if not sols:
        return [], sorted(mines), None

    # 按「盘外还剩多少雷」的组合数给每个解加权
    frontier = set(cells)
    outside = [i for i in unknown if i not in frontier]

    weights = []
    for s in sols:
        left = total_mines - len(mines) - sum(s.values())
        if outside:
            w = _comb(len(outside), left) if 0 <= left <= len(outside) else 0
        else:
            w = 1 if left == 0 else 0
        weights.append(w)
    if sum(weights) == 0:
        weights = [1] * len(sols)
    tot = sum(weights)

    risk = {c: sum(s[c] * w for s, w in zip(sols, weights)) / tot for c in cells}
    risk = {c: v for c, v in risk.items() if c in unknown}

    if outside:
        exp_front = sum(sum(s.values()) * w for s, w in zip(sols, weights)) / tot
        p_out = max(0.0, min(1.0, (total_mines - len(mines) - exp_front) / len(outside)))
    else:
        p_out = 2.0

    best_f = min(risk, key=risk.get) if risk else None
    if best_f is not None and risk[best_f] <= p_out:
        return [], sorted(mines), best_f
    if outside:
        def corner_dist(i):
            r, c = divmod(i, cols)
            return -min(r, c, rows - 1 - r, cols - 1 - c)
        return [], sorted(mines), sorted(outside, key=corner_dist)[0]
    return [], sorted(mines), best_f
