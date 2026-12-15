import os
import chess
import chess.polyglot

DEFAULT_BOOK_PATH = os.environ.get("CHESS_BOOK", "books/gm2001.bin")


def open_book(path=None):
    """
    Open a Polyglot (.bin) opening book. Returns None if the book can't
    be opened, so callers treat everything as out of book instead of crashing.
    """
    path = path or DEFAULT_BOOK_PATH
    try:
        return chess.polyglot.open_reader(path)
    except (FileNotFoundError, OSError, ValueError):
        return None


def close_book(reader):
    """Release the book's file handle (safe to call with None)."""
    if reader is not None:
        reader.close()


def in_book(board, reader):
    """Does the book have ANY recorded reply for this exact position?"""
    if reader is None:
        return False
    return any(True for _ in reader.find_all(board, minimum_weight=1))


def is_book_move(board_before, move, reader):
    """Is `move` one of the book's recorded replies from this position?"""
    if reader is None:
        return False
    return any(
        entry.move == move
        for entry in reader.find_all(board_before, minimum_weight=1)
    )