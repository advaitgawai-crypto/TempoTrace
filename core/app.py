import streamlit as st
from core.board_state import Board


st.title("Tempo Trace")

# Persist the board across reruns
if "board" not in st.session_state:
    st.session_state.board = Board()

board = st.session_state.board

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
        except ValueError as e:
            st.session_state.move_error = str(e)
    st.session_state.move_box = ""  # clear the box

st.text_input("Enter move (SAN, e.g. e4, Nf3):", key="move_box", on_change=handle_move)

if st.session_state.get("move_error"):
    st.error(st.session_state.move_error)   

col1, col2 = st.columns(2)

with col1:
    if st.button("Play move"):
        if move_input:
            try:
                board.makeMove(move_input)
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
