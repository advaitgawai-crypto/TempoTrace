import math
import chess

from facts.book import is_book_move
from facts.tactics import is_sacrifice


EXCELLENT_THRESHOLD = 0.05
GOOD_THRESHOLD = 0.05
INACCURACY_THRESHOLD = 0.10
MISTAKE_THRESHOLD = 0.20

GREAT_GAP = 0.15
NOT_LOSING_THRESHOLD = 0.45
ALREADY_WINNING_THRESHOLD = 0.85


def win_probability(cp):
    cp = max(-1000, min(1000, cp))
    winning_chances = 2 / (1 + math.exp(-0.00368208 * cp)) - 1
    return (winning_chances + 1) / 2


def move_accuracy(ep_lost):
    loss = max(0.0, ep_lost)
    raw = 103.1668 * math.exp(-4.354 * loss) - 3.1669
    return max(0.0, min(100.0, raw))


def classify_move(fen_before, played_san, engine, depth=15, book_reader=None):
    """
    Classify a move played from fen_before, using the already-verified
    Engine for evaluation. Returns a dict with the label plus the raw
    numbers that produced it (so callers/tests can check the math, not
    just trust the label).

    If `book_reader` is given (facts.book.open_book(path)) and this move
    is a recorded book reply from this exact position, this returns
    immediately with label "Book" -- no engine call at all, since book
    theory isn't something eval should be judging in the first place.
    book_reader=None (the default) just means "no book, always evaluate."
    """
    board = chess.Board(fen_before)
    played_move = board.parse_san(played_san)

    if is_book_move(board, played_move, book_reader):
        return {
            "label": "Book",
            "rank": None,
            "played_cp": None,
            "best_cp": None,
            "expected_points_lost": 0.0,
        }

    lines = engine.TopLines(fen_before, depth=depth)
    played_uci = played_move.uci()

    rank = None
    played_cp = None
    for i, line in enumerate(lines):
        if line["pv"][0] == played_uci:
            rank, played_cp = i + 1, line["score"]
            break

    if played_cp is None:
        # not in the engine's top 3 -- evaluate the resulting position
        # directly and flip the sign back to the mover's perspective
        board.push(played_move)
        played_cp = -engine.Eval(board.fen(), depth=depth)

    best_cp = lines[0]["score"]
    second_cp = lines[1]["score"] if len(lines) > 1 else None

    best_wp = win_probability(best_cp)
    played_wp = win_probability(played_cp)
    ep_lost = best_wp - played_wp

    if rank == 1:
        sac = is_sacrifice(fen_before, played_move, engine, depth=depth)
        quiet_alt_already_winning = (
            second_cp is not None and win_probability(second_cp) >= ALREADY_WINNING_THRESHOLD
        )
        if sac and played_wp >= NOT_LOSING_THRESHOLD and not quiet_alt_already_winning:
            label = "Brilliant"
        elif second_cp is not None and (best_wp - win_probability(second_cp)) >= GREAT_GAP:
            label = "Great"
        else:
            label = "Best"
    elif rank in (2, 3) and ep_lost < EXCELLENT_THRESHOLD:
        label = "Excellent"
    elif ep_lost < GOOD_THRESHOLD:
        label = "Good"
    elif ep_lost < INACCURACY_THRESHOLD:
        label = "Inaccuracy"
    elif ep_lost < MISTAKE_THRESHOLD:
        label = "Mistake"
    else:
        label = "Blunder"

    return {
        "label": label,
        "rank": rank,
        "played_cp": played_cp,
        "best_cp": best_cp,
        "expected_points_lost": round(ep_lost, 4),
    }