import chess.engine

class Engine:
    def __init__(self, path):
        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(path)
        except FileNotFoundError:
            raise ValueError("Stockfish not found at: " + path)

    def TopLines(self, fen, depth=15):
        board = chess.Board(fen)
        infos = self.engine.analyse(board, chess.engine.Limit(depth=depth), multipv=3)
        lines = []
        for info in infos:
            pv = info["pv"]
            lines.append({
                "move" : board.san(pv[0]),
                "pv"   : [m.uci() for m in pv],
                "score": info["score"].relative.score(mate_score=100000)
            })
        return lines

    def BestMove(self, fen, depth=15):
        return self.TopLines(fen, depth)[0]

    def Eval(self, fen, depth=15):
        return self.BestMove(fen, depth)["score"]

    def Quit(self):
        self.engine.quit()