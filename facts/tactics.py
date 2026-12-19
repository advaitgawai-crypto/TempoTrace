import chess
from collections import Counter

NON_PAWN_KING_TYPES = [chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN]

# How much ground (in expected points, 0-1 scale) the eval is allowed to
# give up after the exchange and still count as a "sound" sacrifice.
EVAL_DROP_THRESHOLD = 0.05


def _win_probability(cp):
    """
    Duplicated from classification.win_probability on purpose: tactics.py
    importing from classification.py (which imports is_sacrifice from
    here) would be a circular import. If this starts drifting out of
    sync with the real one, pull both into a shared facts/evaluation.py.
    """
    import math
    cp = max(-1000, min(1000, cp))
    winning_chances = 2 / (1 + math.exp(-0.00368208 * cp)) - 1
    return (winning_chances + 1) / 2


def piece_count(board, color):
    """Count of non-pawn, non-king pieces for one side. No values -- just a count."""
    return sum(
        len(board.pieces(piece_type, color))
        for piece_type in NON_PAWN_KING_TYPES
    )


def is_sacrifice(fen_before, move, engine, depth=15):
    """
    Did the mover give up material on this move, and does the engine's
    own eval still think the position is fine a couple of plies later?
    That's a sound sacrifice.

    Material lost is a plain piece count before vs. after move + the
    opponent's actual best reply (no PIECE_VALUES judging what the
    material was "worth"). Whether it was worth it is answered by the
    engine's eval, in win-probability terms, not a fixed point table.
    """
    board_before = chess.Board(fen_before)
    mover = board_before.turn
    pieces_before = piece_count(board_before, mover)

    board_after_move = board_before.copy()
    board_after_move.push(move)

    if board_after_move.is_game_over():
        return False  # a mate ends the game; there's no reply to evaluate



    opponent_best = engine.BestMove(board_after_move.fen(), depth=depth)
    board_after_reply = board_after_move.copy()
    board_after_reply.push(chess.Move.from_uci(opponent_best["pv"][0]))

    pieces_after = piece_count(board_after_reply, mover)
    material_lost = pieces_after < pieces_before

    if not material_lost:
        return False

    # board_after_reply is back to the mover's turn (move + reply = two
    # plies), so this eval is already relative to the mover -- no sign
    # flip needed here.
    best_cp = engine.TopLines(fen_before, depth=depth)[0]["score"]
    eval_after_reply = engine.Eval(board_after_reply.fen(), depth=depth)

    eval_held = _win_probability(eval_after_reply) >= _win_probability(best_cp) - EVAL_DROP_THRESHOLD

    return eval_held


# ===========================================================================
# Positional facts (for Phase 4's explanation step)
#
# Everything below answers "what's true about this position" in human
# terms -- rook on an open file, isolated pawn, bishop pair -- rather
# than re-scoring the position the way Stockfish already does. These
# are facts to hand to the LLM, not a second evaluator competing with
# the engine.
# ===========================================================================

CENTER_SQUARES = {chess.D4, chess.D5, chess.E4, chess.E5}

NON_PAWN_KING_VALUES_CP = {
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
}

# Used only to compare "is the attacker worth less than the target" in
# threat detection. Not an evaluation of the position.
PIECE_VALUES_CP = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000,
}

# Phase cut-offs on the 0-1 game_phase() scale.
OPENING_PHASE_THRESHOLD = 0.9
ENDGAME_PHASE_THRESHOLD = 0.45


def game_phase(board):
    """
    1.0 = full opening/middlegame material still on the board,
    0.0 = pure king-and-pawn-ish endgame. Based on remaining non-pawn
    material relative to a full starting set for both sides.

    Several facts below read this to decide whether they even apply --
    e.g. king activity is a *good* sign in the endgame and a bad one
    earlier; pawn shields matter most before pieces are traded off.
    """
    total = 0
    for piece_type, value in NON_PAWN_KING_VALUES_CP.items():
        total += value * len(board.pieces(piece_type, chess.WHITE))
        total += value * len(board.pieces(piece_type, chess.BLACK))
    starting_total = 2 * (320 * 2 + 330 * 2 + 500 * 2 + 900)
    return min(1.0, total / starting_total)


def _pawn_files(board, color):
    """Set of files (0-7) that still have at least one pawn of this color."""
    return {chess.square_file(sq) for sq in board.pieces(chess.PAWN, color)}


def _board_for(board, color):
    """
    A board where it is `color`'s turn to move (same position, no en
    passant). Lets move-based facts (checks, breaks, trapped pieces)
    be computed for either side regardless of whose turn it really is.
    """
    if board.turn == color:
        return board
    flipped = board.copy(stack=False)
    flipped.turn = color
    flipped.ep_square = None
    return flipped


def _is_dark_square(square):
    return bool(chess.BB_DARK_SQUARES & chess.BB_SQUARES[square])


def _relative_rank(square, color):
    """Rank 0-7 from this color's own side (0 = own back rank)."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


# --- 1. Piece-square tables ---
# A standard, widely-used set of piece-square tables (the kind found in
# most simple chess engines as a first positional layer): a plain bonus
# per piece type per square. Written a8-first (index 0 = a8, index 63 =
# h1). Verified above: for White, index with chess.square_mirror(square);
# for Black, index with the raw square.

PAWN_PST = [
    0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5,  5, 10, 25, 25, 10,  5,  5,
    0,  0,  0, 20, 20,  0,  0,  0,
    5, -5,-10,  0,  0,-10, -5,  5,
    5, 10, 10,-20,-20, 10, 10,  5,
    0,  0,  0,  0,  0,  0,  0,  0,
]
KNIGHT_PST = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
]
BISHOP_PST = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
]
ROOK_PST = [
    0,  0,  0,  0,  0,  0,  0,  0,
    5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    0,  0,  0,  5,  5,  0,  0,  0,
]
QUEEN_PST = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
    0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
]
KING_PST_MIDDLEGAME = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 30, 10,  0,  0, 10, 30, 20,
]
KING_PST_ENDGAME = [
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50,
]

_PST_BY_TYPE = {
    chess.PAWN: PAWN_PST,
    chess.KNIGHT: KNIGHT_PST,
    chess.BISHOP: BISHOP_PST,
    chess.ROOK: ROOK_PST,
    chess.QUEEN: QUEEN_PST,
}


def pst_score(board, color):
    """Sum of piece-square bonuses for one side, in centipawns."""
    phase = game_phase(board)
    total = 0
    for piece_type, table in _PST_BY_TYPE.items():
        for square in board.pieces(piece_type, color):
            index = chess.square_mirror(square) if color == chess.WHITE else square
            total += table[index]
    king_square = board.king(color)
    if king_square is not None:
        index = chess.square_mirror(king_square) if color == chess.WHITE else king_square
        total += round(phase * KING_PST_MIDDLEGAME[index] + (1 - phase) * KING_PST_ENDGAME[index])
    return total


# --- 2. Pawn material and structure evaluation ---
def pawn_count(board, color):
    """Plain pawn count -- the 'material' half of this item; structure is 8/9/10 below."""
    return len(board.pieces(chess.PAWN, color))


# --- 3. Knight centralization ---
def knight_centralization(board, color):
    """
    How close each knight sits to the center, scored 4 (on d4/d5/e4/e5)
    down to 0 (a rim square), summed across all knights of this color.
    Distinct from the PST entry above -- this is a standalone, readable
    fact ("your knight is centralized") rather than a cp contribution.
    """
    total = 0
    for square in board.pieces(chess.KNIGHT, color):
        file_dist = min(abs(chess.square_file(square) - 3), abs(chess.square_file(square) - 4))
        rank_dist = min(abs(chess.square_rank(square) - 3), abs(chess.square_rank(square) - 4))
        total += max(0, 4 - file_dist - rank_dist)
    return total


# --- 4. Bishop pair bonus ---
def has_bishop_pair(board, color):
    return len(board.pieces(chess.BISHOP, color)) >= 2


# --- 5. Rook on open/semi-open files ---
def rooks_on_open_files(board, color):
    """Returns (open_count, semi_open_count) for this color's rooks."""
    opponent = not color
    own_files = _pawn_files(board, color)
    opp_files = _pawn_files(board, opponent)
    open_count = 0
    semi_open_count = 0
    for square in board.pieces(chess.ROOK, color):
        file = chess.square_file(square)
        if file not in own_files and file not in opp_files:
            open_count += 1
        elif file not in own_files:
            semi_open_count += 1
    return open_count, semi_open_count


# --- 6. Rook on seventh rank ---
def rooks_on_seventh(board, color):
    """
    'Seventh rank' relative to this color: White's 7th rank is board
    rank 7 (index 6), Black's is board rank 2 (index 1) -- the rank
    just in front of the opponent's back rank.
    """
    target_rank = 6 if color == chess.WHITE else 1
    return sum(
        1 for square in board.pieces(chess.ROOK, color)
        if chess.square_rank(square) == target_rank
    )


# --- 7. King safety and pawn shield ---
def pawn_shield_count(board, color):
    """
    Pawns still standing on the three files around the king, one rank
    in front of it (the classic 'shield'). Only meaningful once the
    king has actually castled/settled -- a king still in the center
    just scores whatever happens to be in front of it.
    """
    king_square = board.king(color)
    if king_square is None:
        return 0
    king_file = chess.square_file(king_square)
    king_rank = chess.square_rank(king_square)
    shield_rank = king_rank + 1 if color == chess.WHITE else king_rank - 1
    if not (0 <= shield_rank <= 7):
        return 0
    count = 0
    for file in (king_file - 1, king_file, king_file + 1):
        if 0 <= file <= 7:
            square = chess.square(file, shield_rank)
            piece = board.piece_at(square)
            if piece and piece.piece_type == chess.PAWN and piece.color == color:
                count += 1
    return count


# --- 8. Passed pawn bonus ---
def passed_pawns(board, color):
    """Squares of this color's pawns with no enemy pawn able to stop them."""
    opponent = not color
    opp_pawns = board.pieces(chess.PAWN, opponent)
    result = []
    for square in board.pieces(chess.PAWN, color):
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        blocked = False
        for opp_square in opp_pawns:
            opp_file = chess.square_file(opp_square)
            opp_rank = chess.square_rank(opp_square)
            if abs(opp_file - file) > 1:
                continue
            ahead = opp_rank > rank if color == chess.WHITE else opp_rank < rank
            if ahead:
                blocked = True
                break
        if not blocked:
            result.append(square)
    return result


# --- 9. Doubled pawn penalty ---
def doubled_pawns(board, color):
    """Number of EXTRA pawns stacked on a file (a file with 2 pawns counts as 1 doubled)."""
    files = [chess.square_file(sq) for sq in board.pieces(chess.PAWN, color)]
    extra = 0
    for file in set(files):
        count = files.count(file)
        if count > 1:
            extra += count - 1
    return extra


# --- 10. Isolated pawn penalty ---
def isolated_pawns(board, color):
    """Pawns with no friendly pawn on an adjacent file."""
    own_files = _pawn_files(board, color)
    result = []
    for square in board.pieces(chess.PAWN, color):
        file = chess.square_file(square)
        has_neighbor = (file - 1) in own_files or (file + 1) in own_files
        if not has_neighbor:
            result.append(square)
    return result


# --- 11. Bishop on open diagonals ---
def bishop_diagonal_mobility(board, color):
    """
    Squares each bishop can see along its diagonals right now (via
    board.attacks, which already stops at the first blocking piece).
    Summed across both bishops. A fianchettoed bishop with a clear
    long diagonal will score much higher than one boxed in by its own
    pawns -- that comparison is item 35 (bad bishop), this is just the
    raw count.
    """
    return sum(
        len(board.attacks(square))
        for square in board.pieces(chess.BISHOP, color)
    )


# --- 12. Knight outposts ---
def knight_outposts(board, color):
    """
    Knight squares that are (a) defended by a friendly pawn and
    (b) can never be challenged by an enemy pawn (no enemy pawn on an
    adjacent file that's still behind/level to do it). Classic outpost
    definition.
    """
    opponent = not color
    opp_pawns = board.pieces(chess.PAWN, opponent)
    result = []
    for square in board.pieces(chess.KNIGHT, color):
        file = chess.square_file(square)
        rank = chess.square_rank(square)

        defended = any(
            board.piece_type_at(sq) == chess.PAWN and board.color_at(sq) == color
            for sq in board.attackers(color, square)
        )
        if not defended:
            continue

        challengeable = False
        for opp_square in opp_pawns:
            opp_file = chess.square_file(opp_square)
            opp_rank = chess.square_rank(opp_square)
            if abs(opp_file - file) != 1:
                continue
            can_still_advance_past = opp_rank > rank if color == chess.WHITE else opp_rank < rank
            if can_still_advance_past:
                challengeable = True
                break
        if not challengeable:
            result.append(square)
    return result


# --- 13. Piece mobility ---
def piece_mobility(board, color):
    """
    Total legal-looking destination squares across all non-pawn,
    non-king pieces (attacks() is pseudo-legal -- it ignores pins --
    which is fine here since this is a rough activity measure, not a
    legal-move generator).
    """
    total = 0
    for piece_type in NON_PAWN_KING_TYPES:
        for square in board.pieces(piece_type, color):
            total += len(board.attacks(square))
    return total


# --- 14. Connected rooks ---
def connected_rooks(board, color):
    """Both rooks present, on the same rank or file, with nothing between them."""
    rooks = list(board.pieces(chess.ROOK, color))
    if len(rooks) != 2:
        return False
    a, b = rooks
    if chess.square_rank(a) == chess.square_rank(b) or chess.square_file(a) == chess.square_file(b):
        return not (chess.between(a, b) & board.occupied)
    return False


# --- 15. Rook behind passed pawns ---
def rooks_behind_passed_pawns(board, color):
    """
    Count of this color's rooks that sit on the same file as one of
    this color's passed pawns, on the correct side of it (behind, in
    the direction the pawn still has to travel) -- the textbook "rook
    belongs behind the passed pawn" rule.
    """
    passers = passed_pawns(board, color)
    if not passers:
        return 0
    count = 0
    for rook_square in board.pieces(chess.ROOK, color):
        rook_file = chess.square_file(rook_square)
        rook_rank = chess.square_rank(rook_square)
        for pawn_square in passers:
            if chess.square_file(pawn_square) != rook_file:
                continue
            pawn_rank = chess.square_rank(pawn_square)
            behind = rook_rank < pawn_rank if color == chess.WHITE else rook_rank > pawn_rank
            if behind:
                count += 1
                break
    return count


# --- 16. Trapped piece penalty ---
def trapped_pieces(board, color):
    """
    Non-pawn, non-king pieces with at most one legal move available --
    a rough 'this piece is basically stuck' signal. Deliberately uses
    real legal moves (not attacks()) since a piece that LOOKS mobile
    via attacks() but is actually pinned should still count as trapped.
    Works for either color regardless of whose turn it is.
    """
    mover_board = _board_for(board, color)
    moves_from = Counter(move.from_square for move in mover_board.legal_moves)
    result = []
    for piece_type in NON_PAWN_KING_TYPES:
        for square in board.pieces(piece_type, color):
            if moves_from[square] <= 1:
                result.append(square)
    return result


# --- 17. Backward pawn penalty ---
def backward_pawns(board, color):
    """
    A pawn that has fallen behind its neighbors (no friendly pawn
    beside or behind it on an adjacent file to support its advance)
    and whose advance square is controlled by an enemy pawn -- so it
    can't safely move up and can't be defended by another pawn either.
    """
    opponent = not color
    own_pawns = {sq: (chess.square_file(sq), chess.square_rank(sq)) for sq in board.pieces(chess.PAWN, color)}
    result = []
    for square, (file, rank) in own_pawns.items():
        advance_rank = rank + 1 if color == chess.WHITE else rank - 1
        if not (0 <= advance_rank <= 7):
            continue
        advance_square = chess.square(file, advance_rank)

        has_support = any(
            f in (file - 1, file + 1) and (r <= rank if color == chess.WHITE else r >= rank)
            for (f, r) in own_pawns.values()
        )
        if has_support:
            continue

        advance_controlled_by_enemy = any(
            board.piece_type_at(sq) == chess.PAWN and board.color_at(sq) == opponent
            for sq in board.attackers(opponent, advance_square)
        )
        if advance_controlled_by_enemy:
            result.append(square)
    return result


# --- 18. Weak square detection ---
def weak_squares(board, color):
    """
    Squares in this color's own camp (ranks 1-4 for White, 5-8 for
    Black) that no pawn of this color can ever defend again, because
    there's no pawn left on an adjacent file that's still behind that
    square. A knight or bishop parked there by the opponent is a classic
    outpost-for-them / weakness-for-us.
    """
    own_pawns_by_file = {}
    for sq in board.pieces(chess.PAWN, color):
        f = chess.square_file(sq)
        own_pawns_by_file.setdefault(f, []).append(chess.square_rank(sq))

    own_ranks = range(0, 4) if color == chess.WHITE else range(4, 8)
    result = []
    for rank in own_ranks:
        for file in range(8):
            square = chess.square(file, rank)
            can_be_defended = False
            for adj_file in (file - 1, file + 1):
                if adj_file not in own_pawns_by_file:
                    continue
                for pawn_rank in own_pawns_by_file[adj_file]:
                    still_behind = pawn_rank < rank if color == chess.WHITE else pawn_rank > rank
                    if still_behind:
                        can_be_defended = True
            if not can_be_defended:
                result.append(square)
    return result


# --- 19. Central control ---
def central_control(board, color):
    """Count of the 4 true center squares (d4/d5/e4/e5) this color attacks."""
    return sum(
        1 for square in CENTER_SQUARES
        if board.is_attacked_by(color, square)
    )


# --- 20. Space advantage ---
def space_advantage(board, color):
    """
    Squares on the far side of the midline (ranks 5-8 for White, ranks
    1-4 for Black) that this color currently attacks or occupies --
    a simple proxy for how much of the board this side controls past
    their own half.
    """
    far_ranks = range(4, 8) if color == chess.WHITE else range(0, 4)
    count = 0
    for rank in far_ranks:
        for file in range(8):
            square = chess.square(file, rank)
            piece = board.piece_at(square)
            if (piece and piece.color == color) or board.is_attacked_by(color, square):
                count += 1
    return count


# ===========================================================================
# Tier 3 -- Positional understanding
# ===========================================================================

# --- 21. Pawn chain evaluation ---
def pawn_chains(board, color):
    """
    Pawns defended by another friendly pawn, plus the 'bases' of the
    chains -- pawns that defend a neighbor but aren't defended by a
    pawn themselves. The base is the thing to attack (the classic
    "attack the base of the chain" idea).

    Returns {"linked_pawns": int, "bases": [squares]}.
    """
    own_pawns = board.pieces(chess.PAWN, color)
    own_pawn_mask = int(own_pawns)

    defended = set()
    defenders = set()
    for square in own_pawns:
        if board.attacks_mask(square) & own_pawn_mask:
            defenders.add(square)
        if any(
            board.piece_type_at(sq) == chess.PAWN
            for sq in board.attackers(color, square)
        ):
            defended.add(square)

    bases = sorted(defenders - defended)
    return {"linked_pawns": len(defended), "bases": bases}


# --- 22. Pawn majority evaluation ---
def pawn_majorities(board, color):
    """
    Pawn count difference (this color minus opponent) on each wing.
    Positive = this color has a majority there, which is the usual way
    to create a passed pawn in an endgame. Queenside = files a-d,
    kingside = files e-h.
    """
    opponent = not color

    def wing_count(c, files):
        return sum(1 for sq in board.pieces(chess.PAWN, c) if chess.square_file(sq) in files)

    queenside = range(0, 4)
    kingside = range(4, 8)
    return {
        "queenside": wing_count(color, queenside) - wing_count(opponent, queenside),
        "kingside": wing_count(color, kingside) - wing_count(opponent, kingside),
    }


# --- 23. Piece coordination ---
def piece_coordination(board, color):
    """
    Number of this color's non-pawn, non-king pieces that are defended
    by another friendly piece. A rough 'do the pieces protect each
    other' measure -- loose, disconnected pieces are what tactics feed on.
    """
    count = 0
    for piece_type in NON_PAWN_KING_TYPES:
        for square in board.pieces(piece_type, color):
            if board.attackers(color, square):
                count += 1
    return count


# --- 24. Queen activity ---
def queen_activity(board, color):
    """
    Returns {"mobility": squares the queen sees, "centralized": bool,
    "developed_early": bool}. 'developed_early' flags a queen that has
    left its home square while most minor pieces are still undeveloped
    -- a common opening mistake worth pointing out.
    """
    queens = list(board.pieces(chess.QUEEN, color))
    if not queens:
        return {"mobility": 0, "centralized": False, "developed_early": False}

    mobility = sum(len(board.attacks(sq)) for sq in queens)
    centralized = any(
        sq in CENTER_SQUARES or chess.square_distance(sq, chess.D4) <= 1 or chess.square_distance(sq, chess.E5) <= 1
        for sq in queens
    )

    home_rank = 0 if color == chess.WHITE else 7
    minors_home = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP):
        for sq in board.pieces(piece_type, color):
            if chess.square_rank(sq) == home_rank:
                minors_home += 1
    queen_left_home = all(chess.square_rank(sq) != home_rank for sq in queens)
    developed_early = queen_left_home and minors_home >= 3 and game_phase(board) >= OPENING_PHASE_THRESHOLD

    return {"mobility": mobility, "centralized": centralized, "developed_early": developed_early}


# --- 25. King activity in endgames ---
def king_activity_endgame(board, color):
    """
    How close the king is to the center, 0 (corner/edge-ish) to 3
    (on a center square). Returns None if the position isn't an
    endgame yet -- an active king is a liability in the middlegame,
    so this fact simply doesn't apply there.
    """
    if game_phase(board) > ENDGAME_PHASE_THRESHOLD:
        return None
    king_square = board.king(color)
    if king_square is None:
        return None
    dist = min(chess.square_distance(king_square, sq) for sq in CENTER_SQUARES)
    return 3 - dist


# --- 26. Pawn storms against enemy king ---
def pawn_storm(board, color):
    """
    This color's pawns on the files around the ENEMY king (king file
    +/- 1) that have advanced to their 5th rank or further. Mostly
    relevant when the kings have castled on opposite sides.
    """
    enemy_king = board.king(not color)
    if enemy_king is None:
        return 0
    king_file = chess.square_file(enemy_king)
    count = 0
    for square in board.pieces(chess.PAWN, color):
        if abs(chess.square_file(square) - king_file) <= 1 and _relative_rank(square, color) >= 4:
            count += 1
    return count


# --- 27. Outpost square control ---
def outpost_squares(board, color):
    """
    Squares in the enemy half (relative ranks 4-6) that are supported
    by a friendly pawn and can never be attacked by an enemy pawn --
    AND are currently occupied or attacked by one of this color's
    pieces. Item 12 asks "is my knight on an outpost"; this asks "do I
    control any outpost squares at all", whether or not a piece sits there.
    """
    opponent = not color
    opp_pawns = board.pieces(chess.PAWN, opponent)
    result = []
    for rank in (3, 4, 5) if color == chess.WHITE else (4, 3, 2):
        for file in range(8):
            square = chess.square(file, rank)

            supported = any(
                board.piece_type_at(sq) == chess.PAWN
                for sq in board.attackers(color, square)
            )
            if not supported:
                continue

            challengeable = False
            for opp_square in opp_pawns:
                if abs(chess.square_file(opp_square) - file) != 1:
                    continue
                opp_rank = chess.square_rank(opp_square)
                if (opp_rank > rank) if color == chess.WHITE else (opp_rank < rank):
                    challengeable = True
                    break
            if challengeable:
                continue

            piece = board.piece_at(square)
            occupied_by_us = piece is not None and piece.color == color and piece.piece_type != chess.PAWN
            attacked_by_piece = any(
                board.piece_type_at(sq) not in (chess.PAWN, None)
                for sq in board.attackers(color, square)
            )
            if occupied_by_us or attacked_by_piece:
                result.append(square)
    return result


# --- 28. Undefended pieces penalty ---
def undefended_pieces(board, color):
    """Non-pawn, non-king pieces with no friendly defender at all."""
    result = []
    for piece_type in NON_PAWN_KING_TYPES:
        for square in board.pieces(piece_type, color):
            if not board.attackers(color, square):
                result.append(square)
    return result


# --- 29. Piece threats and attacks ---
def piece_threats(board, color):
    """
    Enemy pieces/pawns (never the king) that this color is attacking
    right now AND that are either undefended or attacked by something
    worth less than they are. Returns the threatened squares.
    """
    opponent = not color
    result = []
    for square, piece in board.piece_map().items():
        if piece.color != opponent or piece.piece_type == chess.KING:
            continue
        attackers = board.attackers(color, square)
        if not attackers:
            continue
        cheapest_attacker = min(PIECE_VALUES_CP[board.piece_type_at(a)] for a in attackers)
        defended = bool(board.attackers(opponent, square))
        if not defended or cheapest_attacker < PIECE_VALUES_CP[piece.piece_type]:
            result.append(square)
    return result


# --- 30. King proximity to passed pawns ---
def king_proximity_to_passed_pawns(board, color):
    """
    For each of this color's passed pawns: (pawn_square,
    own_king_distance, enemy_king_distance), both measured to the
    pawn's promotion square. Own king closer = good; enemy king
    closer = the pawn may get caught.
    """
    own_king = board.king(color)
    enemy_king = board.king(not color)
    if own_king is None or enemy_king is None:
        return []
    promotion_rank = 7 if color == chess.WHITE else 0
    result = []
    for pawn_square in passed_pawns(board, color):
        promo_square = chess.square(chess.square_file(pawn_square), promotion_rank)
        result.append((
            pawn_square,
            chess.square_distance(own_king, promo_square),
            chess.square_distance(enemy_king, promo_square),
        ))
    return result


# ===========================================================================
# Tier 4 -- Advanced evaluation
# ===========================================================================

# --- 31. Pawn structure-dependent piece valuation ---
def structure_adjusted_piece_values(board, color):
    """
    Centipawn adjustments to this color's piece values based on how
    closed the position is (total pawns on the board): knights gain in
    closed positions, bishops and rooks gain when it opens up. Returns
    {"knight": cp_per_knight, "bishop": cp_per_bishop, "rook": cp_per_rook,
     "total_adjustment": cp}. Baseline is 8 pawns total.
    """
    total_pawns = len(board.pieces(chess.PAWN, chess.WHITE)) + len(board.pieces(chess.PAWN, chess.BLACK))
    closedness = total_pawns - 8

    knight_adj = 3 * closedness
    bishop_adj = -2 * closedness
    rook_adj = -3 * closedness

    total = (
        knight_adj * len(board.pieces(chess.KNIGHT, color))
        + bishop_adj * len(board.pieces(chess.BISHOP, color))
        + rook_adj * len(board.pieces(chess.ROOK, color))
    )
    return {
        "knight": knight_adj,
        "bishop": bishop_adj,
        "rook": rook_adj,
        "total_adjustment": total,
    }


# --- 32. Dynamic king safety evaluation ---
def king_danger(board, color):
    """
    Pressure on this color's king zone (the king's square plus every
    square next to it). Unlike item 7's static pawn shield, this looks
    at what the opponent is actually aiming at right now.

    Returns {"attacker_count": enemy pieces hitting the zone,
             "zone_attacks": total attacks on zone squares,
             "shield": pawn_shield_count}.
    """
    king_square = board.king(color)
    if king_square is None:
        return {"attacker_count": 0, "zone_attacks": 0, "shield": 0}

    zone_mask = chess.BB_KING_ATTACKS[king_square] | chess.BB_SQUARES[king_square]
    opponent = not color

    attacker_count = 0
    for piece_type in NON_PAWN_KING_TYPES:
        for square in board.pieces(piece_type, opponent):
            if board.attacks_mask(square) & zone_mask:
                attacker_count += 1

    zone_attacks = sum(
        len(board.attackers(opponent, sq)) for sq in chess.SquareSet(zone_mask)
    )
    return {
        "attacker_count": attacker_count,
        "zone_attacks": zone_attacks,
        "shield": pawn_shield_count(board, color),
    }


# --- 33. Rook file invasion potential ---
def rook_invasion_files(board, color):
    """
    Files where one of this color's rooks (on an open or semi-open
    file) has a clear path to the enemy's 7th-rank square and that
    square isn't covered by an enemy pawn. Rooks already on the 7th
    are counted by item 6, not here.
    """
    opponent = not color
    own_files = _pawn_files(board, color)
    target_rank = 6 if color == chess.WHITE else 1
    step = 1 if color == chess.WHITE else -1
    result = []

    for rook_square in board.pieces(chess.ROOK, color):
        file = chess.square_file(rook_square)
        rank = chess.square_rank(rook_square)
        if file in own_files:
            continue
        if (rank >= target_rank) if color == chess.WHITE else (rank <= target_rank):
            continue

        path_clear = True
        r = rank + step
        while r != target_rank:
            if board.piece_at(chess.square(file, r)):
                path_clear = False
                break
            r += step
        if not path_clear:
            continue

        target = chess.square(file, target_rank)
        blocker = board.piece_at(target)
        if blocker and blocker.color == color:
            continue
        covered_by_pawn = any(
            board.piece_type_at(sq) == chess.PAWN
            for sq in board.attackers(opponent, target)
        )
        if not covered_by_pawn:
            result.append(file)
    return result


# --- 34. Color-complex weaknesses ---
def color_complex_weaknesses(board, color):
    """
    Splits item 18's weak squares into light/dark complexes and notes
    whether this color still has a bishop that can defend that
    complex. Many weak squares of one color with no bishop of that
    color is the textbook color-complex weakness.

    Returns {"light": {"weak_squares": n, "has_bishop": bool},
             "dark":  {"weak_squares": n, "has_bishop": bool}}.
    """
    weak = weak_squares(board, color)
    bishops = list(board.pieces(chess.BISHOP, color))
    has_dark_bishop = any(_is_dark_square(sq) for sq in bishops)
    has_light_bishop = any(not _is_dark_square(sq) for sq in bishops)

    return {
        "light": {
            "weak_squares": sum(1 for sq in weak if not _is_dark_square(sq)),
            "has_bishop": has_light_bishop,
        },
        "dark": {
            "weak_squares": sum(1 for sq in weak if _is_dark_square(sq)),
            "has_bishop": has_dark_bishop,
        },
    }


# --- 35. Bad bishop detection ---
BAD_BISHOP_PAWN_THRESHOLD = 5


def bad_bishops(board, color):
    """
    Bishops hemmed in by their own pawns: this many or more friendly
    pawns on the same color of square as the bishop (the threshold is
    a tunable constant). Returns [(bishop_square, same_color_pawns)].
    """
    own_pawns = list(board.pieces(chess.PAWN, color))
    result = []
    for bishop_square in board.pieces(chess.BISHOP, color):
        bishop_is_dark = _is_dark_square(bishop_square)
        same_color_pawns = sum(1 for sq in own_pawns if _is_dark_square(sq) == bishop_is_dark)
        if same_color_pawns >= BAD_BISHOP_PAWN_THRESHOLD:
            result.append((bishop_square, same_color_pawns))
    return result


# --- 36. Good knight vs bad bishop evaluation ---
def good_knight_vs_bad_bishop(board, color):
    """
    True when this color has a 'good' knight (on an outpost or well
    centralized) and the opponent has a bad bishop (item 35) --
    the classic minor-piece mismatch in this color's favor.
    """
    has_good_knight = bool(knight_outposts(board, color))
    if not has_good_knight:
        for square in board.pieces(chess.KNIGHT, color):
            single = chess.SquareSet([square])
            file_dist = min(abs(chess.square_file(square) - 3), abs(chess.square_file(square) - 4))
            rank_dist = min(abs(chess.square_rank(square) - 3), abs(chess.square_rank(square) - 4))
            if len(single) and max(0, 4 - file_dist - rank_dist) >= 3:
                has_good_knight = True
                break
    return has_good_knight and bool(bad_bishops(board, not color))


# --- 37. Minor piece imbalances ---
def minor_piece_imbalance(board, color):
    """
    Describes how the minor pieces differ between the two sides, from
    this color's point of view.

    Returns {"own_bishops", "own_knights", "opp_bishops", "opp_knights",
             "labels": [...]} where labels may include "bishop_pair_advantage",
    "bishop_pair_disadvantage", "bishop_vs_knight", "knight_vs_bishop",
    and "opposite_colored_bishops".
    """
    opponent = not color
    own_bishops = list(board.pieces(chess.BISHOP, color))
    opp_bishops = list(board.pieces(chess.BISHOP, opponent))
    own_knights = len(board.pieces(chess.KNIGHT, color))
    opp_knights = len(board.pieces(chess.KNIGHT, opponent))

    labels = []
    own_pair = len(own_bishops) >= 2
    opp_pair = len(opp_bishops) >= 2
    if own_pair and not opp_pair:
        labels.append("bishop_pair_advantage")
    elif opp_pair and not own_pair:
        labels.append("bishop_pair_disadvantage")

    if len(own_bishops) > len(opp_bishops) and own_knights < opp_knights:
        labels.append("bishop_vs_knight")
    elif len(own_bishops) < len(opp_bishops) and own_knights > opp_knights:
        labels.append("knight_vs_bishop")

    if len(own_bishops) == 1 and len(opp_bishops) == 1:
        if _is_dark_square(own_bishops[0]) != _is_dark_square(opp_bishops[0]):
            labels.append("opposite_colored_bishops")

    return {
        "own_bishops": len(own_bishops),
        "own_knights": own_knights,
        "opp_bishops": len(opp_bishops),
        "opp_knights": opp_knights,
        "labels": labels,
    }


# --- 38. Pawn breaks and potential pawn advances ---
def pawn_breaks(board, color):
    """
    Pawn moves available to this color that open the position up:
    a push onto a square an enemy pawn attacks (forcing contact), or a
    pawn capturing an enemy pawn. Returns a list of chess.Move.
    """
    mover_board = _board_for(board, color)
    opponent = not color
    breaks = []
    for move in mover_board.pseudo_legal_moves:
        if mover_board.piece_type_at(move.from_square) != chess.PAWN:
            continue
        if mover_board.is_capture(move):
            if mover_board.piece_type_at(move.to_square) == chess.PAWN:
                breaks.append(move)
            continue
        attacked_by_enemy_pawn = any(
            mover_board.piece_type_at(sq) == chess.PAWN
            for sq in mover_board.attackers(opponent, move.to_square)
        )
        if attacked_by_enemy_pawn:
            breaks.append(move)
    return breaks


# --- 39. Initiative and attacking potential ---
def attacking_potential(board, color):
    """
    Raw ingredients of the initiative for this color: how many checks
    and captures it has available, how many enemy pieces it is
    threatening (item 29), and how many of its pieces are bearing on
    the enemy king zone (item 32).
    """
    mover_board = _board_for(board, color)
    checks = 0
    captures = 0
    for move in mover_board.pseudo_legal_moves:
        if mover_board.is_capture(move):
            captures += 1
        if mover_board.gives_check(move):
            checks += 1

    return {
        "checks": checks,
        "captures": captures,
        "threats": len(piece_threats(board, color)),
        "king_zone_attackers": king_danger(board, not color)["attacker_count"],
    }


# --- 40. Evaluation based on game phase ---
def phase_label(board):
    """'opening', 'middlegame', or 'endgame' based on game_phase()."""
    phase = game_phase(board)
    if phase >= OPENING_PHASE_THRESHOLD:
        return "opening"
    if phase > ENDGAME_PHASE_THRESHOLD:
        return "middlegame"
    return "endgame"


_FACTS_BY_PHASE = {
    "opening": [
        "knight_centralization", "central_control", "queen_activity",
        "pawn_shield_count", "piece_coordination", "space_advantage",
    ],
    "middlegame": [
        "king_danger", "pawn_storm", "pawn_shield_count", "piece_threats",
        "undefended_pieces", "outpost_squares", "rooks_on_open_files",
        "bishop_diagonal_mobility", "attacking_potential",
    ],
    "endgame": [
        "king_activity_endgame", "king_proximity_to_passed_pawns",
        "passed_pawns", "rooks_behind_passed_pawns", "pawn_majorities",
        "rooks_on_seventh", "isolated_pawns", "doubled_pawns",
    ],
}


def phase_relevant_facts(board):
    """
    Which of the facts above are worth surfacing to the explanation
    step at this stage of the game. Returns (label, [function names]).
    """
    label = phase_label(board)
    return label, _FACTS_BY_PHASE[label]


def positional_facts(board, color):
    """
    One-call summary of every fact above for one color -- handy to
    hand straight to the explanation step. Squares are returned as
    names (e.g. "e5") so the output is readable and JSON-friendly.
    """
    def names(squares):
        return [chess.square_name(sq) for sq in squares]

    label, relevant = phase_relevant_facts(board)
    return {
        "phase": label,
        "relevant_facts": relevant,
        "pst_score": pst_score(board, color),
        "pawn_count": pawn_count(board, color),
        "knight_centralization": knight_centralization(board, color),
        "bishop_pair": has_bishop_pair(board, color),
        "rooks_on_open_files": rooks_on_open_files(board, color),
        "rooks_on_seventh": rooks_on_seventh(board, color),
        "pawn_shield_count": pawn_shield_count(board, color),
        "passed_pawns": names(passed_pawns(board, color)),
        "doubled_pawns": doubled_pawns(board, color),
        "isolated_pawns": names(isolated_pawns(board, color)),
        "bishop_diagonal_mobility": bishop_diagonal_mobility(board, color),
        "knight_outposts": names(knight_outposts(board, color)),
        "piece_mobility": piece_mobility(board, color),
        "connected_rooks": connected_rooks(board, color),
        "rooks_behind_passed_pawns": rooks_behind_passed_pawns(board, color),
        "trapped_pieces": names(trapped_pieces(board, color)),
        "backward_pawns": names(backward_pawns(board, color)),
        "weak_squares": names(weak_squares(board, color)),
        "central_control": central_control(board, color),
        "space_advantage": space_advantage(board, color),
        "pawn_chains": {
            "linked_pawns": pawn_chains(board, color)["linked_pawns"],
            "bases": names(pawn_chains(board, color)["bases"]),
        },
        "pawn_majorities": pawn_majorities(board, color),
        "piece_coordination": piece_coordination(board, color),
        "queen_activity": queen_activity(board, color),
        "king_activity_endgame": king_activity_endgame(board, color),
        "pawn_storm": pawn_storm(board, color),
        "outpost_squares": names(outpost_squares(board, color)),
        "undefended_pieces": names(undefended_pieces(board, color)),
        "piece_threats": names(piece_threats(board, color)),
        "king_proximity_to_passed_pawns": [
            (chess.square_name(sq), own, enemy)
            for sq, own, enemy in king_proximity_to_passed_pawns(board, color)
        ],
        "structure_adjusted_piece_values": structure_adjusted_piece_values(board, color),
        "king_danger": king_danger(board, color),
        "rook_invasion_files": [chess.FILE_NAMES[f] for f in rook_invasion_files(board, color)],
        "color_complex_weaknesses": color_complex_weaknesses(board, color),
        "bad_bishops": [(chess.square_name(sq), n) for sq, n in bad_bishops(board, color)],
        "good_knight_vs_bad_bishop": good_knight_vs_bad_bishop(board, color),
        "minor_piece_imbalance": minor_piece_imbalance(board, color),
        "pawn_breaks": [m.uci() for m in pawn_breaks(board, color)],
        "attacking_potential": attacking_potential(board, color),
    }

def walk_pv_and_collect_facts(board, pv, pv_depth):
    """
    Walk `pv` (a list of UCI move strings, as returned in an engine
    TopLines/BestMove entry's "pv") forward from `board` up to
    `pv_depth` plies, collecting positional_facts() for BOTH colors at
    each resulting position. Stops early if the PV runs out of moves
    first (a short mate-in-N line, for instance) -- never pads with
    nothing.

    Returns a list of per-ply dicts, in play order:
        {
            "ply": 1,
            "move_san": "Nf3",         # SAN, relative to the position before this ply
            "move_uci": "g1f3",
            "fen_after": "...",
            "white_facts": {...},      # positional_facts(board, chess.WHITE)
            "black_facts": {...},      # positional_facts(board, chess.BLACK)
        }

    `board` is not mutated -- this works on its own copy.
    """
    walked = board.copy()
    plies = []

    for i, move_uci in enumerate(pv[:pv_depth]):
        move = chess.Move.from_uci(move_uci)
        move_san = walked.san(move)
        walked.push(move)

        plies.append({
            "ply": i + 1,
            "move_san": move_san,
            "move_uci": move_uci,
            "fen_after": walked.fen(),
            "white_facts": positional_facts(walked, chess.WHITE),
            "black_facts": positional_facts(walked, chess.BLACK),
        })

    return plies