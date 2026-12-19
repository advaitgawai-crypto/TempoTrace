import chess
import os
from llm.client import generate
from facts.classification import classify_move
from facts.tactics import walk_pv_and_collect_facts
from llm.guardrail import checkGrounding


def formatFacts(facts, relevantKeys):
    lines = []
    for key in relevantKeys:
        value = facts.get(key)
        if value is None:
            continue
        if isinstance(value, (list, tuple, dict)) and len(value) == 0:
            continue
        if isinstance(value, dict):
            parts = ", ".join(f"{k}={v}" for k, v in value.items() if v is not None)
            lines.append(f"- {key}: {parts}")
        else:
            lines.append(f"- {key}: {value}")
    return "\n".join(lines) if lines else "(nothing notable)"


def formatPly(ply, moverColor):
    whiteRelevant = ply["white_facts"]["relevant_facts"]
    blackRelevant = ply["black_facts"]["relevant_facts"]
    mover = "White" if moverColor == chess.WHITE else "Black"

    return (
        f"Ply {ply['ply']} ({mover} plays): {ply['move_san']}\n"
        f"  White facts:\n{indent(formatFacts(ply['white_facts'], whiteRelevant))}\n"
        f"  Black facts:\n{indent(formatFacts(ply['black_facts'], blackRelevant))}"
    )


def indent(text, spaces=4):
    pad = " " * spaces
    return "\n".join(pad + line for line in text.splitlines())


def formatPV(pvPlies, label, startColor):
    if not pvPlies:
        return f"{label}: (no moves)"
    lines = []
    color = startColor
    for ply in pvPlies:
        lines.append(formatPly(ply, color))
        color = not color
    return f"{label}:\n" + "\n".join(lines)


systemPromptPath = os.path.join(os.path.dirname(__file__), "prompts", "explain_system.txt")


def loadPrompt():
    with open(systemPromptPath, "r") as f:
        return f.read()


def buildPrompt(playedSan, classification, pvAPlies, pvBPlies=None, startColor=chess.WHITE):
    label = classification["label"]
    epLost = classification["expected_points_lost"]
    header = (
        f"Move played: {playedSan}\n"
        f"classification: {label} (expected points loss: {epLost})\n"
    )
    if pvBPlies is None:
        pvBlock = formatPV(pvAPlies, "Line that follows", startColor)
    else:
        pvBlock = (
            formatPV(pvAPlies, "PV A (engine's recommended line instead)", startColor)
            + "\n\n"
            + formatPV(pvBPlies, "PV B (line that follows the played move)", not startColor)
        )
    return f"{header}\n{pvBlock}"


UNVERIFIED_MESSAGE = "This explanation could not be verified against the position."


def explainMove(fenBefore, playedSan, engine, depth=15, pvDepth=3, apiKey=None, bookReader=None):
    classification = classify_move(fenBefore, playedSan, engine, depth, bookReader)

    if classification["label"] == "Book":
        return f"{playedSan} is a known book move."

    board = chess.Board(fenBefore)
    playedMove = board.parse_san(playedSan)
    rank = classification["rank"]

    if rank == 1:
        pv = engine.TopLines(fenBefore, depth=depth)[0]["pv"]
        pvAPlies = walk_pv_and_collect_facts(board, pv, pvDepth)
        pvBPlies = None
    else:
        pvA = engine.TopLines(fenBefore, depth=depth)[0]["pv"]
        pvAPlies = walk_pv_and_collect_facts(board, pvA, pvDepth)

        boardAfterPlayed = board.copy()
        boardAfterPlayed.push(playedMove)
        afterLines = engine.TopLines(boardAfterPlayed.fen(), depth=depth)
        if not afterLines:
            return f"{playedSan} ends the game."
        pvB = afterLines[0]["pv"]
        pvBPlies = walk_pv_and_collect_facts(boardAfterPlayed, pvB, pvDepth)

    prompt = loadPrompt() + "\n\n" + buildPrompt(playedSan, classification, pvAPlies, pvBPlies, board.turn)

    explanation = generate(prompt, api_key=apiKey)
    if checkGrounding(explanation, prompt)["ok"]:
        return explanation

    explanation = generate(prompt, api_key=apiKey)
    if checkGrounding(explanation, prompt)["ok"]:
        return explanation

    return UNVERIFIED_MESSAGE