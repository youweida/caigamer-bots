# -*- coding: utf-8 -*-
"""浏览器驱动：连上你已经登录的 Edge（CDP），三个小游戏共用的读盘/落子逻辑。

前提：Edge 用 `--remote-debugging-port=9222`（或任意端口）启动，且已登录菜玩社区。
"""
import asyncio
import time
from typing import Dict, List, Optional, Tuple

from playwright.async_api import async_playwright

from .minesweeper_solver import MINE_COUNTS, neighbors, solve

BASE = "https://bbs.caigamer.cn"
DEFAULT_CDP = "http://127.0.0.1:9743"


def _log(msg: str) -> None:
    print(time.strftime("%H:%M:%S ") + msg, flush=True)


async def connect(cdp_url: str = DEFAULT_CDP):
    p = await async_playwright().start()
    browser = await p.chromium.connect_over_cdp(cdp_url)
    return p, browser


async def get_page(browser, kind: str, url: str, new_if_missing: bool = True):
    """优先复用已经打开的标签页，没有再新开。"""
    ctx = browser.contexts[0]
    pages = [pg for pg in ctx.pages if kind in pg.url]
    if pages:
        page = pages[0]
        await page.bring_to_front()
        return page
    if not new_if_missing:
        return None
    page = await ctx.new_page()
    await page.goto(url, wait_until="domcontentloaded", timeout=40000)
    await page.wait_for_timeout(2000)
    return page


# ---------------- 扫雷 ----------------
MS_URL = BASE + "/minesweeper"
MS_READ_JS = """() => {
    const cells = [...document.querySelectorAll('.powell-minesweeper-cell')];
    const n = cells.length;
    const cols = Math.max(...cells.map(c => Number(c.getAttribute('aria-colindex') || 0))) || Math.round(Math.sqrt(n));
    return {n, cols, cells: cells.map(c => ({
        i: Number(c.dataset.msIndex),
        state: c.dataset.msCell || '',
        txt: (c.innerText || '').trim(),
    }))};
}"""


async def ms_read(page) -> Tuple[int, int, Dict[int, Tuple[str, int]]]:
    data = await page.evaluate(MS_READ_JS)
    n, cols = data["n"], data["cols"]
    rows = n // cols
    state: Dict[int, Tuple[str, int]] = {}
    for c in data["cells"]:
        st = (c["state"] or "").strip()
        if st == "covered" or not st:
            state[c["i"]] = ("unknown",)
        elif st == "clear":
            state[c["i"]] = ("open", 0)
        elif st.startswith("number-"):
            # 数字以属性为准：动画期间文字可能是空的，读文字会误判成 0
            try:
                state[c["i"]] = ("open", int(st.split("-", 1)[1]))
            except ValueError:
                t = c["txt"]
                state[c["i"]] = ("open", int(t) if t.isdigit() else 0)
        else:
            state[c["i"]] = ("open", 0)
    return rows, cols, state


async def ms_click(page, idx: int) -> bool:
    try:
        await page.locator(f'.powell-minesweeper-cell[data-ms-index="{idx}"]').first.click(timeout=2500)
        return True
    except Exception:
        return False


async def ms_start(page, difficulty: str = "初级") -> None:
    """清掉站点存的残局，开一局新的。"""
    js = """(names) => {
        for (const n of names) {
            const b = [...document.querySelectorAll('button')].find(x => x.innerText.trim() === n);
            if (b) { b.click(); return n; }
        }
        return null;
    }"""
    for attempt in range(3):
        opened = await page.evaluate(
            "() => [...document.querySelectorAll('.powell-minesweeper-cell')]"
            ".filter(c => (c.dataset.msCell||'covered') !== 'covered').length")
        if opened == 0 and attempt > 0:
            break
        await page.evaluate("() => localStorage.removeItem('powell-minesweeper:round:v1')")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(2200)
        await page.evaluate(js, [difficulty])
        await page.wait_for_timeout(900)


async def ms_play(page, difficulty: str = "初级", verbose: bool = True) -> str:
    """完整打一局，返回 'win' / 'lose' / 'stuck'。"""
    rows, cols = None, None
    for _ in range(200):
        rows, cols, state = await ms_read(page)
        if rows:
            break
        await page.wait_for_timeout(300)
    if not rows:
        return "stuck"
    total_mines = MINE_COUNTS.get(difficulty, 99)

    await ms_click(page, (rows // 2) * cols + cols // 2)
    await page.wait_for_timeout(1000)

    stall, opened_before, guesses = 0, 0, 0
    t0 = time.time()
    for step in range(3000):
        rows, cols, state = await ms_read(page)
        unknown = [i for i, v in state.items() if v[0] != "open"]
        if not unknown:
            if verbose:
                _log(f"全部开完，赢！用时 {time.time()-t0:.1f}s，猜 {guesses} 次")
            return "win"
        safe, mines, guess = solve(state, rows, cols, total_mines)
        if set(unknown) <= set(mines):
            if verbose:
                _log(f"剩下的全是雷 → 通关，用时 {time.time()-t0:.1f}s，猜 {guesses} 次")
            return "win"
        targets = safe[:]
        if not targets and guess is not None:
            targets = [guess]
            guesses += 1
        if not targets:
            return "stuck"
        for t in targets[:40]:
            await ms_click(page, t)
            await page.wait_for_timeout(100)
        await page.wait_for_timeout(350)
        rows, cols, state = await ms_read(page)
        opened_now = sum(1 for v in state.values() if v[0] == "open")
        if opened_now == opened_before:
            stall += 1
            if stall >= 3:
                return "lose"
        else:
            stall = 0
        opened_before = opened_now
        if verbose and step % 15 == 0:
            _log(f"  已开 {opened_now}/{rows*cols}，猜 {guesses} 次")
    return "timeout"


# ---------------- 五子棋 ----------------
GOMOKU_URL = BASE + "/gomoku"
GOMOKU_BOARD = "#powell_gomoku-single-board"


async def gomoku_read(page) -> Optional[List[List[int]]]:
    flat = await page.evaluate(
        """(sel) => [...document.querySelectorAll(sel + ' .powell_gomoku-board-intersection')]
            .map(c => { const s = c.querySelector('.powell_gomoku-stone');
                        if (!s) return 0;
                        return s.classList.contains('is-black') ? 1 : 2; })""",
        GOMOKU_BOARD)
    if len(flat) != 225:
        return None
    return [flat[r * 15:(r + 1) * 15] for r in range(15)]


async def gomoku_place_fast(page, r: int, c: int) -> bool:
    """页面内直接派发 click：跳过 Playwright 的可点击性检查和滚动，每手省几十毫秒。"""
    try:
        return bool(await page.evaluate(
            """(idx) => {
                const cells = document.querySelectorAll('#powell_gomoku-single-board .powell_gomoku-board-intersection');
                const cell = cells[idx];
                if (!cell) return false;
                cell.click();
                return true;
            }""", r * 15 + c))
    except Exception:
        return False


async def gomoku_place(page, r: int, c: int) -> bool:
    """落子用定位器点击：让 Playwright 自己滚动 + 命中测试，比按坐标点稳。"""
    idx = r * 15 + c
    sel = f"{GOMOKU_BOARD} .powell_gomoku-board-intersection"
    try:
        await page.locator(sel).nth(idx).click(timeout=3000)
        return True
    except Exception:
        return False


# ---------------- 中国象棋 ----------------
XIANGQI_URL = BASE + "/xiangqi"
XQ_BOARD = "#powell_xiangqi-board"
XQ_NAMES = {"车": "R", "马": "N", "相": "B", "象": "B", "仕": "A", "士": "A",
            "帅": "K", "将": "K", "炮": "C", "兵": "P", "卒": "P"}


async def xq_read(page) -> List[List[str]]:
    data = await page.evaluate(
        """(sel) => [...document.querySelectorAll(sel + ' .powell_xiangqi-point')].map(p => {
            const s = p.querySelector('.powell_xiangqi-piece');
            return {r: Number(p.dataset.row), c: Number(p.dataset.col),
                    t: s ? s.innerText.trim() : '',
                    red: s ? s.classList.contains('is-red') : false};
        })""", XQ_BOARD)
    grid = [["." for _ in range(9)] for _ in range(10)]
    for d in data:
        if d["t"]:
            mini = XQ_NAMES.get(d["t"], "?")
            grid[d["r"]][d["c"]] = mini if d["red"] else mini.lower()
    return grid


async def xq_click(page, r: int, c: int) -> bool:
    sel = f'{XQ_BOARD} .powell_xiangqi-point[data-row="{r}"][data-col="{c}"]'
    try:
        await page.locator(sel).first.click(timeout=2500)
        return True
    except Exception:
        pass
    # 视口外时定位器点击会超时，退到页面内点击
    try:
        await page.evaluate(
            "(sel) => { const e = document.querySelector(sel); if (e) { "
            "e.scrollIntoView({block: 'center'}); e.click(); } }", sel)
        return True
    except Exception:
        return False


async def xq_turn_is_mine(page) -> bool:
    try:
        t = await page.inner_text("#powell_xiangqi-status-turn", timeout=1200)
        return "你的回合" in t
    except Exception:
        return False


XQ_LEVEL = {"简单": "easy", "中等": "medium", "困难": "hard"}


async def xq_set_difficulty(page, level: str) -> bool:
    """设难度并回读校验，避免被页面默认值盖掉（和五子棋一样的坑）。"""
    want = XQ_LEVEL.get(level, level)
    for _ in range(6):
        try:
            await page.select_option("#powell_xiangqi-difficulty", want, timeout=3000)
        except Exception:
            pass
        try:
            got = await page.evaluate(
                "() => document.getElementById('powell_xiangqi-difficulty').value")
        except Exception:
            got = ""
        if got == want:
            return True
        await page.wait_for_timeout(300)
    return False


async def xq_result(page) -> str:
    """读结果栏。取值：未开始 / 进行中 / 红方将军 / 黑方将军 / 红方获胜 / 黑方获胜 …"""
    try:
        return (await page.inner_text("#powell_xiangqi-status-result", timeout=1000)).strip()
    except Exception:
        return ""


def xq_game_over(text: str) -> bool:
    """结果栏只有「XX获胜 / 和棋」才是真的结束；「XX将军」只是局面提示。"""
    return bool(text) and ("获胜" in text or "和棋" in text)


async def _xq_click_id(page, el_id: str) -> bool:
    """按钮可能在视口外（页面滚下去了），定位器点击会超时；滚到中间再用页面内 click。"""
    try:
        await page.evaluate(
            "(id) => { const e = document.getElementById(id); if (e) { "
            "e.scrollIntoView({block: 'center'}); e.click(); } }", el_id)
        return True
    except Exception:
        return False


async def xq_start(page, level: str = "中等", side: str = "red") -> bool:
    """把页面摆到「新的一局刚开始」，执红/执黑由 side 决定。"""
    ok = await xq_set_difficulty(page, level)
    try:
        await page.select_option("#powell_xiangqi-player-side", side, timeout=2500)
    except Exception:
        pass
    # 正在下的话先「重新准备」回到开局前
    res = await xq_result(page)
    if res and res not in ("未开始",):
        await _xq_click_id(page, "powell_xiangqi-new-game")
        await page.wait_for_timeout(400)
    for _ in range(3):
        await _xq_click_id(page, "powell_xiangqi-ai-start")
        await page.wait_for_timeout(500)
        if (await xq_result(page)) not in ("未开始", ""):
            break
        await page.wait_for_timeout(400)
    return ok


async def xq_play(page, level: str = "中等", seconds: float = 2.0,
                  max_moves: int = 200, side: str = "red", verbose: bool = True):
    """完整打一局人机象棋。返回 {"result", "moves"}。

    每手：等到「你的回合」→ 读盘 → 引擎算 → 点起点、点终点 → 回读确认。
    """
    from .xiangqi_engine import best_move, legal_moves, parse_board, LAST_INFO

    await xq_start(page, level, side)
    me_red = (side == "red")
    played = 0
    for _ in range(max_moves):
        waited = 0
        while waited < 200:
            res = await xq_result(page)
            if xq_game_over(res):
                return {"result": res, "moves": played}
            if await xq_turn_is_mine(page):
                break
            await page.wait_for_timeout(250)
            waited += 1
        else:
            res = await xq_result(page)
            return {"result": res if xq_game_over(res) else "等不到回合",
                    "moves": played}

        grid = await xq_read(page)
        board = parse_board(grid)
        if not legal_moves(board, me_red):
            res = await xq_result(page)
            return {"result": res if xq_game_over(res) else "无棋可走",
                    "moves": played}
        mv, val = best_move(board, me_red, depth=0, seconds=seconds)
        if mv is None:
            return {"result": "引擎没算出来", "moves": played}
        r, c, nr, nc = mv
        await xq_click(page, r, c)
        await page.wait_for_timeout(120)
        await xq_click(page, nr, nc)
        played += 1
        await page.wait_for_timeout(350)
        after = await xq_read(page)
        landed = after[nr][nc] == grid[r][c] and after[r][c] == "."
        if verbose:
            _log(f"第 {played} 手 ({r},{c})->({nr},{nc}) 分数 {val} 深度 {LAST_INFO['depth']}"
                 + ("" if landed else "  ← 没落上，重试"))
        if not landed:                       # 落子没生效，再点一次
            await xq_click(page, r, c)
            await page.wait_for_timeout(120)
            await xq_click(page, nr, nc)
            await page.wait_for_timeout(400)
    res = await xq_result(page)
    return {"result": res if xq_game_over(res) else "步数上限", "moves": played}


async def gomoku_play(page, level: str = "困难", turbo: bool = True, max_moves: int = 120, dom_click: bool = False):
    """完整打一局（人机）。turbo=True 时把等待压到最小——冲榜用的就是这套参数。

    返回 {"result": "win"/"lose"/"timeout", "moves": n, "timer": "00:05"}
    """
    from .gomoku_engine import BLACK, WHITE, best_move, winner

    level_map = {"简单": "easy", "中等": "medium", "困难": "hard"}
    want = level_map.get(level, "hard")
    # 页面刚加载时 select 还没被应用接管，直接设会被默认值盖掉（实测「简单」变成 hard）。
    # 这里设完回读校验，不对就再等等重试。
    for _ in range(6):
        try:
            await page.select_option("#powell_gomoku-single-difficulty", want, timeout=3000)
        except Exception:
            pass
        try:
            got = await page.evaluate("() => document.getElementById('powell_gomoku-single-difficulty').value")
        except Exception:
            got = ""
        if got == want:
            break
        await page.wait_for_timeout(400)
    for sel in ("#powell_gomoku-single-start",):
        try:
            await page.click(sel, timeout=2500)
        except Exception:
            try:
                await page.get_by_role("button", name="再来一局").first.click(timeout=2000)
            except Exception:
                pass
    await page.wait_for_timeout(600)

    poll = 20 if turbo else 200
    after_click = 30 if turbo else 200
    played = 0
    for _ in range(max_moves):
        await page.wait_for_timeout(poll)
        board = await gomoku_read(page)
        if board is None:
            return {"result": "error", "error": "读不到棋盘"}
        blacks = sum(r.count(BLACK) for r in board)
        whites = sum(r.count(WHITE) for r in board)
        won = winner(board)
        if won:
            timer = ""
            try:
                timer = (await page.inner_text("#powell_gomoku-single-timer")).strip()
            except Exception:
                pass
            return {"result": "win" if won == BLACK else "lose", "moves": blacks + whites, "timer": timer}
        if blacks != whites:
            continue
        mv = (7, 7) if blacks + whites == 0 else best_move(board, BLACK)
        if dom_click:
            await gomoku_place_fast(page, mv[0], mv[1])
        else:
            await gomoku_place(page, mv[0], mv[1])
        played += 1
        if not turbo:
            await page.wait_for_timeout(after_click)
    return {"result": "timeout", "moves": played}
