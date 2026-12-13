import chess.pgn

with open("test_pgn.txt") as f:
    game = chess.pgn.read_game(f)

print("Headers:", dict(game.headers))
print("Errors:", game.errors)
print("First few moves:", list(game.mainline_moves())[:5])