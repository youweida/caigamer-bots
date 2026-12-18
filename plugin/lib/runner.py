# -*- coding: utf-8 -*-
"""插件用的命令行桥：吃一个 JSON 指令，吐一个 JSON 结果。

由 index.js 用子进程调用，所以这里**只认标准输出的一行 JSON**，
中间过程一律走 stderr，免得污染结果。
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from caigamer_bots import browser  # noqa: E402
from caigamer_bots.gomoku_engine import BLACK, WHITE, best_move as gomoku_best, winner as gomoku_winner  # noqa: E402
from caigamer_bots.xiangqi_engine import best_move as xq_best, legal_moves as xq_legal, parse_board  # noqa: E402


def out(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)


async def cmd_probe(args):
    p, b = await browser.connect(args.get("cdp"))
    try:
        pages = [pg.url for pg in b.contexts[0].pages]
        return {"ok": True, "tabs": pages, "count": len(pages)}
    finally:
        await p.stop()


async def cmd_minesweeper(args):
    difficulty = args.get("difficulty", "初级")
    if difficulty not in ("初级", "中级", "高级"):
        return {"ok": False, "error": f"难度只能是 初级/中级/高级，收到 {difficulty}"}
    rounds = max(1, min(int(args.get("rounds", 1)), 20))
    p, b = await browser.connect(args.get("cdp"))
    try:
        page = await browser.get_page(b, "minesweeper", browser.MS_URL)
        results = []
        for i in range(rounds):
            await browser.ms_start(page, difficulty)
            r = await browser.ms_play(page, difficulty, verbose=False)
            results.append(r)
            if r == "win":
                break
        wins = results.count("win")
        return {"ok": True, "difficulty": difficulty, "rounds": len(results),
                "wins": wins, "results": results, "won": wins > 0}
    finally:
        await p.stop()


async def cmd_gomoku(args):
    p, b = await browser.connect(args.get("cdp"))
    try:
        page = await browser.get_page(b, "gomoku", browser.GOMOKU_URL)
        board = await browser.gomoku_read(page)
        if board is None:
            return {"ok": False, "error": "读不到棋盘"}
        blacks = sum(r.count(BLACK) for r in board)
        whites = sum(r.count(WHITE) for r in board)
        win = gomoku_winner(board)
        if win:
            return {"ok": True, "gameOver": True, "winner": "黑" if win == BLACK else "白"}
        if blacks != whites:
            return {"ok": True, "gameOver": False, "waiting": True, "blacks": blacks, "whites": whites}
        mv = (7, 7) if blacks + whites == 0 else gomoku_best(board, BLACK)
        if args.get("dryRun"):
            return {"ok": True, "move": [mv[0] + 1, mv[1] + 1], "placed": False}
        placed = await browser.gomoku_place(page, *mv)
        return {"ok": True, "move": [mv[0] + 1, mv[1] + 1], "placed": placed}
    finally:
        await p.stop()


async def cmd_xiangqi(args):
    p, b = await browser.connect(args.get("cdp"))
    try:
        page = await browser.get_page(b, "xiangqi", browser.XIANGQI_URL)
        if not await browser.xq_turn_is_mine(page):
            return {"ok": True, "waiting": True, "note": "现在不是你的回合"}
        grid = await browser.xq_read(page)
        board = parse_board(grid)
        if not xq_legal(board, True):
            return {"ok": True, "gameOver": True, "note": "红方无棋可走"}
        mv, val = xq_best(board, True, depth=int(args.get("depth", 0)), seconds=float(args.get("seconds", 4.0)))
        if mv is None:
            return {"ok": False, "error": "引擎没算出来"}
        r, c, nr, nc = mv
        if args.get("dryRun"):
            return {"ok": True, "move": [r, c, nr, nc], "score": val, "placed": False}
        await browser.xq_click(page, r, c)
        await page.wait_for_timeout(350)
        await browser.xq_click(page, nr, nc)
        await page.wait_for_timeout(800)
        after = await browser.xq_read(page)
        ok = after[nr][nc] == grid[r][c] and after[r][c] == "."
        return {"ok": True, "move": [r, c, nr, nc], "score": val, "placed": ok}
    finally:
        await p.stop()


COMMANDS = {
    "probe": cmd_probe,
    "minesweeper": cmd_minesweeper,
    "gomoku": cmd_gomoku,
    "xiangqi": cmd_xiangqi,
}


def main():
    raw = sys.argv[1] if len(sys.argv) > 1 else ""
    if raw.startswith("@"):            # 从文件读，省得被 shell 的引号折腾
        try:
            raw = Path(raw[1:]).read_text(encoding="utf-8-sig").lstrip("\ufeff")
        except OSError as exc:
            out({"ok": False, "error": f"读不到参数文件: {exc}"})
            return
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        out({"ok": False, "error": f"参数不是合法 JSON: {exc}"})
        return
    cmd = payload.pop("cmd", "")
    fn = COMMANDS.get(cmd)
    if not fn:
        out({"ok": False, "error": f"未知指令 {cmd}，可用: {list(COMMANDS)}"})
        return
    try:
        out(asyncio.run(fn(payload)))
    except Exception as exc:  # 任何异常都变成 JSON，别让调用方看到栈
        out({"ok": False, "error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    main()
