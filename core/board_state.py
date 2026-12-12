import chess

class Board:
    def __init__(self, fen = None):
        if fen:
            self.board = chess.Board(fen)
        else:
            self.board = chess.Board()

    def makeMove(self, moveStr):
        
        try:
            self.board.push_san(moveStr)
        except chess.InvalidMoveError:
            raise ValueError("Invalid move: " + moveStr) 
            

    def undo(self):
        try:
            self.board.pop()
        except IndexError:
            raise ValueError("can't undo")

    def getFEN(self):
        return self.board.fen()

x = Board()
print(x.getFEN())