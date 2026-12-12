# Tempo Trace

A fully local chess coach: Stockfish and deterministic code find and verify the chess, a local LLM only explains it.

## The problem

Chess engines like Stockfish find the objectively best move, but they don't explain *why* it's best. Even strong players end up reverse-engineering the engine's reasoning on their own.

## The idea

An AI agent whose only job is to explain chess — not to play it. Stockfish always finds the move. A local LLM, given only verified facts about the position, turns those facts into a clear explanation, and parses natural-language commands into validated board actions.

**The LLM never perceives the board on its own.** LLMs are fluent in chess vocabulary but unreliable at tracking what's actually on a board from a FEN string — they hallucinate pieces, pins, and attacks that aren't there. So every chess fact (legality, evaluation, tactics, move quality) is computed by deterministic code first. The LLM only translates those pre-verified facts into language, and never writes board state directly.

## Features

- Interactive chess board — play, undo, flip, load positions
- Natural-language board control (*"move the knight on b3 to c5"*) — parsed by the LLM into validated moves, never executed by the LLM directly
- Stockfish analysis: best move, top-N candidate moves (MultiPV), full expected sequences (principal variations), user-adjustable search depth
- Natural-language explanations of why a line is best, grounded in facts (captures, checks, hanging pieces, eval deltas, tactical motifs) and compared against the next-best alternative
- Full-game review: move classification (Best / Good / Inaccuracy / Mistake / Blunder), accuracy scoring, and explanations for key moments — classification is always code, explanation is always the LLM
- Fully local: Stockfish + an open-weight LLM via Ollama, no cloud API required

## Architecture

```
Interactive board UI (board state + chat + depth slider)
                |
                v
   Game state: one python-chess Board object (single source of truth)
                |
   +------------+-------------------------------+
   v                                             v
Stockfish (via python-chess, UCI)        Facts layer (rule-based code)
- best move                              - pin / fork / skewer / hanging-piece
- top-N moves (MultiPV)                    detectors
- principal variation (sequence)         - move classification (eval-delta based)
- eval at user-chosen depth               - accuracy calculation
                |                         (all deterministic, no ML)
                +----------------+----------------+
                                 v
                    Local LLM (Ollama, e.g. Llama 3.1 8B)
                    - parses user commands into tool calls
                    - explains using ONLY the facts it is given
                    - never writes FEN, never invents squares/pieces
```

## Design principles

1. **Separation of concerns** — Stockfish finds moves and scores positions; rule-based code detects tactics and classifies move quality; the LLM only explains and parses language.
2. **Single source of truth** — one `python-chess` `Board` object holds the real game state at all times.
3. **Validate before you trust** — every LLM-proposed move is checked for legality in code; explanations are guardrail-checked against the real board afterward.
4. **Fully local** — the whole pipeline runs without a paid API, using Stockfish + Ollama + an open-weight model.
5. **ML is scoped narrowly** — any future fine-tuning targets fuzzy positional concepts (weak squares, piece quality) and explanation style only, never board perception or legality.
6. **Build bottom-up** — the non-AI foundation (board state, Stockfish integration, fact extraction, classification) is built and manually verified before any AI layer depends on it.

## Tech stack

- **Python** — `python-chess` for board/move logic, PGN parsing, tactic detection
- **Stockfish** — installed as a system binary, called via UCI
- **Streamlit** — board UI, chat box, depth slider (v1 frontend)
- **Ollama** — runs the local LLM (Llama 3.1 8B or Qwen2.5 7B recommended; both support tool calling)
- **Hugging Face `transformers` / `peft` / `trl`** — for later LoRA fine-tuning on positional concepts

## Setup

```bash
# System dependencies
sudo apt install stockfish

# Python environment
python3 -m venv venv
source venv/bin/activate
pip install python-chess streamlit ollama

# Local LLM
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.1

# Run
streamlit run app.py
```

If you have an NVIDIA GPU, confirm it's detected before relying on local inference speed:
```bash
nvidia-smi
```
A driver/NVML version mismatch forces Ollama onto slow CPU inference — reboot, or reinstall drivers with `sudo ubuntu-drivers autoinstall`, then recheck.

## Build order

1. **Board + state** (no AI) — render the board, play/undo/flip moves, validate positions
2. **Stockfish integration** (no AI) — best move, top-N lines, PV sequences, depth control
3. **Facts layer** (no AI) — per-ply facts, tactic detectors, line comparison, move classification, accuracy — verify by hand before trusting it
4. **Explanation step** (LLM) — facts in, prose out, with a hallucination guardrail check
5. **Tool calling** (LLM) — natural-language commands parsed into validated `find_move` / `make_move` calls
6. **Full-game review** — loop classification + explanation across a whole PGN
7. **Unified chat interface** — moves, lines, depth, explanations, and review in one conversation
8. **Fine-tuning & open-sourcing** — LoRA fine-tune for positional concepts once gaps are known; publish code here, weights on Hugging Face

## Model & weights

Fine-tuned weights (once produced) are published separately on Hugging Face rather than committed to this repo — see `.gitignore` for what's excluded. Instructions for pulling them will be added here once a model is published.

## Status

Early-stage / in development. See the build order above for current progress.

## License

TBD
