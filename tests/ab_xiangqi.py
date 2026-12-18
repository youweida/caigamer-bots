# -*- coding: utf-8 -*-
"""新引擎 vs 旧引擎自对弈（A/B 对照）。

    python tests/ab_xiangqi.py --games 8 --seconds 0.5 --max-plies 120

旧引擎在 tests/legacy_xiangqi_engine.py（上一版原样留存）。
"""
import argparse
import importlib.util
import os
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from caigamer_bots import xiangqi_engine as new_eng  # noqa: E402


def _load_legacy():
    path = os.path.join(ROOT, "tests", "legacy_xiangqi_engine.py")
    spec = importlib.util.spec_from_file_location("legacy_xq", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


legacy_eng = _load_legacy()


def play_game(new_is_red: bool, seconds: float, max_plies: int):
    board = [list(r) for r in new_eng.START_FEN]
    red = True
    seen = Counter()
    seen[tuple("".join(r) for r in board)] = 1
    for ply in range(max_plies):
        side_is_new = (new_is_red == red)
        if side_is_new:
            mv, _ = new_eng.best_move(board, red, depth=0, seconds=seconds)
        else:
            mv, _ = legacy_eng.best_move(board, red, depth=3, seconds=seconds)
            if mv is None:                      # 旧版超时会返回 None，给它多一倍时间重试
                mv, _ = legacy_eng.best_move(board, red, depth=3, seconds=seconds * 3)
                if mv is None:
                    mv, _ = legacy_eng.best_move(board, red, depth=3, seconds=seconds * 8)
        if mv is None:
            mover = "新引擎" if side_is_new else "旧引擎"
            winner = "旧引擎" if side_is_new else "新引擎"
            if not new_eng.legal_moves(board, red):
                return f"{winner}胜（{mover}无棋可走）"
            return f"{winner}胜（{mover}超时没算出）"
        if mv not in new_eng.legal_moves(board, red):
            winner = "旧引擎" if side_is_new else "新引擎"
            return f"{winner}胜（对方走了非法着法）"
        cap = new_eng.apply_move(board, mv)
        if cap.upper() == "K":
            return f"{'新引擎' if side_is_new else '旧引擎'}胜（吃将）"
        red = not red
        key = tuple("".join(r) for r in board)
        seen[key] += 1
        if seen[key] >= 3:
            return "和棋（三次重复）"
    return "和棋（步数上限）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--seconds", type=float, default=0.5)
    ap.add_argument("--max-plies", type=int, default=120)
    args = ap.parse_args()

    new_wins = 0
    old_wins = 0
    draws = 0
    t0 = time.time()
    for i in range(args.games):
        new_is_red = (i % 2 == 0)
        r = play_game(new_is_red, args.seconds, args.max_plies)
        if r.startswith("新引擎胜"):
            new_wins += 1
        elif r.startswith("旧引擎胜"):
            old_wins += 1
        else:
            draws += 1
        print(f"第{i + 1}局  新引擎执{'红' if new_is_red else '黑'}  ->  {r}   "
              f"[新 {new_wins} 旧 {old_wins} 和 {draws}]", flush=True)
    print(f"合计: 新 {new_wins} / 旧 {old_wins} / 和 {draws}，用时 {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
