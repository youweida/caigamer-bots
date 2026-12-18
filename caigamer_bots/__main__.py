# -*- coding: utf-8 -*-
"""命令行入口。

    python -m caigamer_bots minesweeper 初级
    python -m caigamer_bots minesweeper 高级 --rounds 5
    python -m caigamer_bots gomoku
    python -m caigamer_bots xiangqi
"""
import argparse
import asyncio
import sys

from . import browser


async def _minesweeper(args):
    p, b = await browser.connect(args.cdp)
    try:
        page = await browser.get_page(b, "minesweeper", browser.MS_URL)
        wins = 0
        for i in range(1, args.rounds + 1):
            browser._log(f"=== 第 {i} 局（{args.difficulty}）===")
            await browser.ms_start(page, args.difficulty)
            r = await browser.ms_play(page, args.difficulty)
            wins += (r == "win")
            browser._log(f"第 {i} 局: {r}")
        browser._log(f"战绩 {wins}/{args.rounds}")
    finally:
        await p.stop()


async def _gomoku(args):
    from .gomoku_engine import BLACK, best_move, winner
    p, b = await browser.connect(args.cdp)
    try:
        page = await browser.get_page(b, "gomoku", browser.GOMOKU_URL)
        if getattr(args, "full", False):
            r = await browser.gomoku_play(page, level=getattr(args, "level", "困难"),
                                           turbo=getattr(args, "turbo", False),
                                           dom_click=getattr(args, "dom", False))
            browser._log(f"结果：{r}")
            return
        for _ in range(args.moves):
            board = await browser.gomoku_read(page)
            if board is None:
                browser._log("读不到棋盘")
                return
            blacks = sum(r.count(BLACK) for r in board)
            whites = sum(r.count(3 - BLACK) for r in board)
            if winner(board):
                browser._log("对局结束")
                return
            if blacks != whites:
                await page.wait_for_timeout(800)
                continue
            mv = (7, 7) if blacks + whites == 0 else best_move(board, BLACK)
            browser._log(f"下 {mv[0]+1},{mv[1]+1}")
            await browser.gomoku_place(page, *mv)
            await page.wait_for_timeout(700)
    finally:
        await p.stop()


async def _xiangqi(args):
    from .xiangqi_engine import best_move, legal_moves, parse_board
    p, b = await browser.connect(args.cdp)
    try:
        page = await browser.get_page(b, "xiangqi", browser.XIANGQI_URL)
        if getattr(args, "full", False):
            r = await browser.xq_play(page, level=getattr(args, "level", "中等"),
                                       seconds=args.seconds, max_moves=args.moves,
                                       side=getattr(args, "side", "red"))
            browser._log(f"结果：{r}")
            return
        for _ in range(args.moves):
            if not await browser.xq_turn_is_mine(page):
                await page.wait_for_timeout(600)
                continue
            grid = await browser.xq_read(page)
            board = parse_board(grid)
            if not legal_moves(board, True):
                browser._log("无棋可走")
                return
            mv, val = best_move(board, True, depth=args.depth, seconds=args.seconds,)
            if mv is None:
                return
            r, c, nr, nc = mv
            browser._log(f"({r},{c}) -> ({nr},{nc}) 评分 {val}")
            await browser.xq_click(page, r, c)
            await page.wait_for_timeout(350)
            await browser.xq_click(page, nr, nc)
            await page.wait_for_timeout(800)
            while not await browser.xq_turn_is_mine(page):
                await page.wait_for_timeout(500)
    finally:
        await p.stop()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="caigamer_bots", description="菜玩社区小游戏自动打")
    ap.add_argument("--cdp", default=browser.DEFAULT_CDP, help="Edge 的 CDP 地址")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ms = sub.add_parser("minesweeper", help="扫雷")
    ms.add_argument("difficulty", nargs="?", default="初级", choices=["初级", "中级", "高级"])
    ms.add_argument("--rounds", type=int, default=1)
    ms.set_defaults(func=_minesweeper)

    gm = sub.add_parser("gomoku", help="五子棋（人机）")
    gm.add_argument("--moves", type=int, default=120)
    gm.add_argument("--full", action="store_true", help="打完整一局（否则只走一步）")
    gm.add_argument("--level", default="困难", choices=["简单", "中等", "困难"])
    gm.add_argument("--turbo", action="store_true", help="把等待压到最小，冲榜用")
    gm.add_argument("--dom", action="store_true", help="页面内直接派发 click，再快一点")
    gm.set_defaults(func=_gomoku)

    xq = sub.add_parser("xiangqi", help="中国象棋（人机）")
    xq.add_argument("--moves", type=int, default=120)
    xq.add_argument("--depth", type=int, default=0, help="最多几层；0 = 按时间自动迭代加深（推荐）")
    xq.add_argument("--seconds", type=float, default=4.0)
    xq.add_argument("--full", action="store_true", help="打完整一局（自动开始、选难度、判胜负）")
    xq.add_argument("--level", default="中等", choices=["简单", "中等", "困难"])
    xq.add_argument("--side", default="red", choices=["red", "black"])
    xq.set_defaults(func=_xiangqi)

    args = ap.parse_args(argv)
    asyncio.run(args.func(args))


if __name__ == "__main__":
    main()
