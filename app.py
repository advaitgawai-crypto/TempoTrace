import streamlit as st
from core.board_state import Board
from core.engine import Engine

st.title("Tempo Trace")

# Persist the board across reruns
if "board" not in st.session_state:
    st.session_state.board = Board()

# Persist the engine across reruns (don't restart Stockfish every rerun)
if "engine" not in st.session_state:
    st.session_state.engine = Engine("/usr/games/stockfish")

board = st.session_state.board
engine = st.session_state.engine

# Depth slider — defined early so move handlers and eval can use it
depth = st.slider("Search depth", min_value=1, max_value=30, value=15)

def update_eval():
    st.session_state.eval_score = engine.Eval(board.getFEN(), depth=depth)

# --- FEN input ---
st.subheader("Load FEN")
fen_input = st.text_input("Paste a FEN string:")

if st.button("Load FEN"):
    try:
        st.session_state.board = Board(fen_input)
        board = st.session_state.board
        # loading a raw FEN isn't part of a PGN sequence
        st.session_state.pgn_moves = None
        st.session_state.pgn_index = 0
        update_eval()
        st.rerun()
    except ValueError as e:
        st.error(str(e))

# --- PGN input ---
st.subheader("Load PGN")
pgn_input = st.text_area("Paste a PGN:")
st.caption(f"Pasted length: {len(pgn_input)} characters")
if st.button("Load PGN"):
    try:
        moves = board.loadPGN(pgn_input)
        st.session_state.pgn_moves = moves
        st.session_state.pgn_index = 0
        update_eval()
        st.rerun()
    except ValueError as e:
        st.error(str(e))

# Show current position
st.text(board.getFEN())
st.code(str(board.board))  # ASCII board view for now

# Move input
def handle_move():
    move_input = st.session_state.move_box
    if move_input:
        try:
            board.makeMove(move_input)
            st.session_state.move_error = None
            update_eval()
        except ValueError as e:
            st.session_state.move_error = str(e)
    st.session_state.move_box = ""  # clear the box

st.text_input("Enter move (SAN, e.g. e4, Nf3):", key="move_box", on_change=handle_move)

if st.session_state.get("move_error"):
    st.error(st.session_state.move_error)

col1, col2 = st.columns(2)

with col1:
    if st.button("Play move"):
        move_input = st.session_state.get("move_box", "")
        if move_input:
            try:
                board.makeMove(move_input)
                update_eval()
                st.rerun()
            except ValueError as e:
                st.error(str(e))

with col2:
    if st.button("Undo"):
        try:
            board.undo()
            update_eval()
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# --- PGN stepping (Next/Back) ---
if st.session_state.get("pgn_moves"):
    st.subheader("PGN Playback")
    pgn_moves = st.session_state.pgn_moves
    pgn_index = st.session_state.pgn_index

    st.write(f"Move {pgn_index} / {len(pgn_moves)}")

    pcol1, pcol2 = st.columns(2)

    with pcol1:
        if st.button("Next", disabled=pgn_index >= len(pgn_moves)):
            board.makeMove(pgn_moves[pgn_index])
            st.session_state.pgn_index += 1
            update_eval()
            st.rerun()

    with pcol2:
        if st.button("Back", disabled=pgn_index <= 0):
            board.undo()
            st.session_state.pgn_index -= 1
            update_eval()
            st.rerun()

# Show the eval from the last move played
if "eval_score" in st.session_state:
    st.metric("Evaluation (centipawns)", st.session_state.eval_score)

# --- Engine analysis ---
st.subheader("Engine Analysis")

if st.button("Analyse position"):
    lines = engine.TopLines(board.getFEN(), depth=depth)
    for i, line in enumerate(lines, start=1):
        st.write(f"{i}. **{line['move']}** (eval: {line['score']})")
        st.caption(" ".join(line["pv"]))