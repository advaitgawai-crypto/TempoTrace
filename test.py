from core.engine import Engine

eng = Engine("/usr/games/stockfish")
result = eng.BestMove("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", depth=20)
print(result)
eng.engine.quit()
