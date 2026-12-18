# -*- coding: utf-8 -*-
"""离线测试中国象棋引擎：走法数对标准值、杀棋/困毙判定。

perft(1..3) 的标准值是 44 / 1920 / 79666，对不上就是走法生成或判将写错了。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from caigamer_bots import xiangqi_engine as x  # noqa: E402


def test_start_legal_moves_count():
    b = x.board_from_text(x.START_FEN)
    assert len(x.legal_moves(b, True)) == 44
    assert len(x.legal_moves(b, False)) == 44


def test_perft():
    b = x.board_from_text(x.START_FEN)
    assert x.perft(b, True, 1) == 44
    assert x.perft(b, True, 2) == 1920
    assert x.perft(b, True, 3) == 79666


def test_king_face():
    board = [list("....k....")] + [["."] * 9 for _ in range(8)] + [list("....K....")]
    assert x.kings_face(board) is True
    assert x.in_check(board, True) is True
    assert x.in_check(board, False) is True
    # 中间挡一个子就不算照面
    board[4][4] = "P"
    assert x.kings_face(board) is False
    assert x.in_check(board, True) is False


def test_checkmate_position():
    board = [list("R...k...R"), list("....R....")] + [["."] * 9 for _ in range(7)] + [list("....K....")]
    assert x.in_check(board, False) is True
    assert x.legal_moves(board, False) == []


def test_stalemate_position():
    board = [list("....k...."), list("...R.R..."), list("....P....")] \
        + [["."] * 9 for _ in range(6)] + [list("....K....")]
    assert x.in_check(board, False) is False
    assert x.legal_moves(board, False) == []


def test_search_returns_legal_move():
    b = x.board_from_text(x.START_FEN)
    mv, val = x.best_move(b, True, depth=0, seconds=0.3)
    assert mv in x.legal_moves(b, True)
    assert x.LAST_INFO["depth"] >= 2


if __name__ == "__main__":
    test_start_legal_moves_count()
    test_perft()
    test_king_face()
    test_checkmate_position()
    test_stalemate_position()
    test_search_returns_legal_move()
    print("全部通过")
