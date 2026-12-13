import chess.pgn
import io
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
    
    def loadPGN(self, pgnText):
        pgn = io.StringIO(pgnText)
        game = chess.pgn.read_game(pgn)
        self.board = chess.Board()
        moves = []
        if game:
            for move in game.mainline_moves():
                sanString = self.board.san(move)
                self.board.push(move)
                moves.append(sanString)
            self.board = chess.Board()  # reset only AFTER all moves processed
        else:
            raise ValueError("invalid pgn")
        return moves