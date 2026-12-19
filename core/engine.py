import chess
import chess.engine


class Engine:
    def __init__(self, path):
        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(path)
        except FileNotFoundError:
            raise ValueError("Stockfish not found at: " + path)

    def TopLines(self, fen, depth=15):
        board = chess.Board(fen)
        if board.is_game_over():
            # checkmate or stalemate: no legal moves, so no PV
            return []
        infos = self.engine.analyse(board, chess.engine.Limit(depth=depth), multipv=3)
        lines = []
        for info in infos:
            if not info.get("pv"):
                continue
            pv = info["pv"]
            lines.append({
                "move": board.san(pv[0]),
                "pv": [m.uci() for m in pv],
                "score": info["score"].relative.score(mate_score=100000),
            })
        return lines

    def BestMove(self, fen, depth=15):
        lines = self.TopLines(fen, depth)
        if not lines:
            raise ValueError("No legal moves in this position (game over)")
        return lines[0]

    def Eval(self, fen, depth=15):
        board = chess.Board(fen)
        if board.is_checkmate():
            return -100000  # side to move is mated
        if board.is_game_over():
            return 0  # stalemate or other draw
        return self.BestMove(fen, depth)["score"]

    def Quit(self):
        self.engine.quit()