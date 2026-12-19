import chess

from facts.tactics import walk_pv_and_collect_facts
from llm.explain import buildPrompt
from llm.guardrail import checkGrounding, groundingSets

START_FEN = chess.STARTING_FEN

# A fake prompt: contains squares e4, e5, e7, the UCI move e2e4,
# and the file phrase "e-file". Ranks 4, 5, 7 are derived from the squares.
FAKE_PROMPT = """
Move played: e4
classification: Best (expected points loss: 0.0)

Line that follows:
Ply 1: e4
    White facts:
        - central_control: 2
        - pawn_breaks: e2e4
    Black facts:
        - rooks_on_open_files: e-file
        - weak_squares: e7
        - central_control: e5
"""


def test_clean_explanation_passes():
    result = checkGrounding("After e4 e5 the position opens.", FAKE_PROMPT)
    assert result["ok"] is True
    assert result["ungrounded"] == []


def test_ungrounded_square_is_flagged():
    result = checkGrounding("The h7 square is weak.", FAKE_PROMPT)
    assert result["ok"] is False
    assert {"type": "square", "value": "h7"} in result["ungrounded"]


def test_ungrounded_move_is_flagged_without_square_noise():
    result = checkGrounding("Then g1f3 develops the knight.", FAKE_PROMPT)
    assert result["ok"] is False
    assert {"type": "move", "value": "g1f3"} in result["ungrounded"]
    # g1 and f3 must not also be reported as squares
    assert not any(
        item["type"] == "square" and item["value"] in ("g1", "f3")
        for item in result["ungrounded"]
    )


def test_ungrounded_rank_and_file_are_flagged():
    result = checkGrounding("Control of the 2nd rank and the d-file matters.", FAKE_PROMPT)
    assert result["ok"] is False
    assert {"type": "rank", "value": "2"} in result["ungrounded"]
    assert {"type": "file", "value": "d"} in result["ungrounded"]


def promptFor(fen, pvUci):
    """Build the real prompt for a position and PV, without calling the engine or LLM."""
    board = chess.Board(fen)
    plies = walk_pv_and_collect_facts(board, pvUci, pv_depth=1)
    classification = {"label": "Best", "expected_points_lost": 0.0}
    return buildPrompt("e4", classification, plies)


def test_explanation_from_other_position_is_flagged():
    promptA = promptFor(START_FEN, ["e2e4"])
    promptB = promptFor(START_FEN, ["d2d4"])

    groundA = groundingSets(promptA)["squares"]
    groundB = groundingSets(promptB)["squares"]
    onlyB = sorted(groundB - groundA)
    shared = sorted(groundB & groundA)
    assert onlyB, "positions must differ in at least one square"
    assert shared, "positions must share at least one square"

    # Explanation written from position B, checked against position A's prompt.
    explanation = f"The move reaches {onlyB[0]} and {shared[0]}."
    result = checkGrounding(explanation, promptA)

    flagged = {item["value"] for item in result["ungrounded"] if item["type"] == "square"}
    assert result["ok"] is False
    assert onlyB[0] in flagged
    assert shared[0] not in flagged