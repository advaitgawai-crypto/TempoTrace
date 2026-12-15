"""
Phase 3 verification script.

Runs classify_move, is_sacrifice, positional_facts, and the opening
book against a handful of known positions with known-correct answers,
and prints PASS/FAIL for each check instead of just dumping output --
so a wrong result is obvious instead of something you have to eyeball.

Run from the TempoTrace root, with the venv active:
    python3 test_phase3.py
"""
import chess
import chess.engine

from core.engine import Engine
from facts.classification import classify_move
from facts.tactics import is_sacrifice, positional_facts
from facts.book import open_book


STOCKFISH_PATH = "/usr/games/stockfish"
BOOK_PATH = "books/test.bin"

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}  {detail}")


def section(title):
    print(f"\n=== {title} ===")


def main():
    engine = Engine(STOCKFISH_PATH)
    reader = open_book(BOOK_PATH)

    # -----------------------------------------------------------------
    section("Book moves")
    # -----------------------------------------------------------------
    start_fen = chess.Board().fen()

    r = classify_move(start_fen, "e4", engine, depth=10, book_reader=reader)
    check("1.e4 labeled Book (in test book)", r["label"] == "Book", r)

    r = classify_move(start_fen, "Nf3", engine, depth=10, book_reader=reader)
    check("1.Nf3 NOT labeled Book (not in this small test book)", r["label"] != "Book", r)

    r = classify_move(start_fen, "e4", engine, depth=10)
    check("1.e4 without a book_reader falls through to normal eval", r["label"] != "Book", r)

    # -----------------------------------------------------------------
    section("Move classification -- known-answer positions")
    # -----------------------------------------------------------------
    # Hanging the queen to a bishop: clear Blunder.
    fen_blunder = "4k3/8/8/2b5/8/8/3Q4/4K3 w - - 0 1"
    r = classify_move(fen_blunder, "Qd4", engine, depth=12)
    check("Hanging the queen -> Blunder", r["label"] == "Blunder", r)
    check("Blunder loses a large chunk of expected points", r["expected_points_lost"] > 0.20, r)

    # A normal developing move from the start position: Best (it's rank 1,
    # and not a huge-gap position, so not Brilliant/Great either).
    r = classify_move(start_fen, "e4", engine, depth=12)
    check("1.e4 from start position -> Best", r["label"] == "Best", r)

    # -----------------------------------------------------------------
    section("is_sacrifice")
    # -----------------------------------------------------------------
    # Build a position where a sound exchange sac exists: not easy to
    # hand-construct reliably without a known tactic, so instead check
    # the simpler contract -- a quiet best move is NEVER flagged as a
    # sacrifice.
    board = chess.Board(start_fen)
    e4_move = board.parse_san("e4")
    sac = is_sacrifice(start_fen, e4_move, engine, depth=10)
    check("Quiet opening move is NOT flagged as a sacrifice", sac is False, sac)

    # -----------------------------------------------------------------
    section("positional_facts -- sanity on a known structure")
    # -----------------------------------------------------------------
    # White: isolated d-pawn, bishop pair, rook on open e-file, king castled with shield intact.
    fen = "r1bq1rk1/ppp2ppp/2n5/8/3P4/2N5/PP1B1PPP/R1BQ1RK1 w - - 0 1"
    board = chess.Board(fen)
    facts = positional_facts(board, chess.WHITE)

    check("d4 correctly identified as isolated", "d4" in facts["isolated_pawns"], facts["isolated_pawns"])
    check("White has the bishop pair", facts["bishop_pair"] is True, facts["bishop_pair"])
    check("Pawn shield intact for castled king (f2,g2,h2)", facts["pawn_shield_count"] == 3, facts["pawn_shield_count"])
    check("Phase label is a real phase", facts["phase"] in ("opening", "middlegame", "endgame"), facts["phase"])

    engine.Quit()

    print(f"\n{passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    ok = main()
    exit(0 if ok else 1)
