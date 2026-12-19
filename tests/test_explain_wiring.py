import chess

from core.engine import Engine
from llm import explain

START_FEN = chess.STARTING_FEN


def runExplain(playedSan, fen=START_FEN):
    engine = Engine("/usr/games/stockfish")
    try:
        return explain.explainMove(fen, playedSan, engine, depth=8, pvDepth=2)
    finally:
        engine.Quit()


def test_pawn_move_explanation_is_grounded():
    result = runExplain("e4")
    assert result != explain.UNVERIFIED_MESSAGE
    assert "puts a piece on e4" in result
    assert "classified as" in result


def test_knight_move_explanation_names_its_destination():
    result = runExplain("Nf3")
    assert result != explain.UNVERIFIED_MESSAGE
    assert "puts a piece on f3" in result

def test_pawn_move_explanation_is_grounded():
    result = runExplain("e4")
    assert result != explain.UNVERIFIED_MESSAGE
    assert "moves to e4" in result
    assert "classified as" in result


def test_knight_move_explanation_names_its_destination():
    result = runExplain("Nf3")
    assert result != explain.UNVERIFIED_MESSAGE
    assert "moves to f3" in result