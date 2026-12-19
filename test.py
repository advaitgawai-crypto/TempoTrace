import sys

from core.engine import Engine
from llm.explain import explainMove

STOCKFISH_PATH = "/usr/games/stockfish"
TEST_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def main():
    engine = Engine(STOCKFISH_PATH)
    try:
        explanation = explainMove(TEST_FEN, "a4", engine, depth=8, pvDepth=2)
        print(explanation)
    except Exception as err:
        print(f"test failed: {err}", file=sys.stderr)
        return 1
    finally:
        engine.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
