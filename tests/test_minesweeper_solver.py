# -*- coding: utf-8 -*-
"""离线测试扫雷解题器：随机造盘，检查它说“安全”的格子是不是真的安全。

这个测试当初抓出了两个真 bug：
  1. 同一格同时被判成“安全”和“雷”（推理没到不动点）
  2. math.comb 收到负数直接抛异常
所以它必须留在仓库里。
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from caigamer_bots.minesweeper_solver import solve  # noqa: E402

SIZES = {"初级": (9, 9, 10), "中级": (16, 16, 40)}


def build_state(mines, rows, cols, opened):
    nums = {}
    for idx in range(rows * cols):
        if idx in mines:
            continue
        r, c = divmod(idx, cols)
        nums[idx] = sum(
            1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
            if not (dr == 0 and dc == 0)
            and 0 <= r + dr < rows and 0 <= c + dc < cols
            and (r + dr) * cols + (c + dc) in mines)
    state = {}
    for idx in range(rows * cols):
        if idx in opened and idx not in mines:
            state[idx] = ("open", nums[idx])
        else:
            state[idx] = ("unknown",)
    return state, nums


def run_game(rows, cols, mine_count, seed, limit=300):
    rnd = random.Random(seed)
    mines = set(rnd.sample(range(rows * cols), mine_count))
    center = (rows // 2) * cols + cols // 2
    if center in mines:                       # 首点必安全
        mines.discard(center)
        spare = next(i for i in range(rows * cols) if i not in mines and i != center)
        mines.add(spare)

    opened = set()

    def reveal(idx):
        stack = [idx]
        while stack:
            i = stack.pop()
            if i in opened or i in mines:
                continue
            opened.add(i)
            st, nums = build_state(mines, rows, cols, {i})
            if nums.get(i, 0) == 0:
                r, c = divmod(i, cols)
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols:
                            j = nr * cols + nc
                            if j not in opened and j not in mines:
                                stack.append(j)

    reveal(center)

    for _ in range(limit):
        state, _ = build_state(mines, rows, cols, opened)
        unknown = [i for i, v in state.items() if v[0] != "open"]
        if not unknown:
            return "win"
        safe, ded_mines, guess = solve(state, rows, cols, mine_count)
        assert not [i for i in safe if i in mines], f"seed {seed}: 把雷判成安全 {[i for i in safe if i in mines]}"
        if set(unknown) <= set(ded_mines):
            return "win"
        if safe:
            for i in safe:
                reveal(i)
            continue
        if guess is None:
            return "stuck"
        if guess in mines:
            return "guess-lose"
        reveal(guess)
    return "loop"


def test_no_false_safe():
    for name, (rows, cols, mc) in SIZES.items():
        bad = 0
        for seed in range(120):
            try:
                run_game(rows, cols, mc, seed)
            except AssertionError:
                bad += 1
        assert bad == 0, f"{name}: {bad} 局出现了“把雷当安全”"


def test_winrate():
    import collections
    for name, (rows, cols, mc) in SIZES.items():
        stats = collections.Counter()
        for seed in range(120):
            stats[run_game(rows, cols, mc, seed)] += 1
        print(f"{name}: {dict(stats)}")
        assert stats["win"] / 120 > 0.4, f"{name} 胜率异常低: {dict(stats)}"


if __name__ == "__main__":
    test_no_false_safe()
    test_winrate()
    print("全部通过")
