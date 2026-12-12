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

# Show current position
st.text(board.getFEN())
st.code(str(board.board))  # ASCII board view for now

# Depth slider — defined early so move handlers can use it too
depth = st.slider("Search depth", min_value=1, max_value=30, value=15)

def update_eval():
    # Runs once, right after a move successfully lands, using the current slider depth
    st.session_state.eval_score = engine.Eval(board.getFEN(), depth=depth)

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
            st.rerun()
        except ValueError as e:
            st.error(str(e))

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