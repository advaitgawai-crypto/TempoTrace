import re

squareRe = re.compile(r"\b[a-h][1-8]\b")
uciRe = re.compile(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b")
fileRe = re.compile(r"\b([a-h])[- ]file\b", re.IGNORECASE)
rankRe = re.compile(r"\b([1-8])(?:st|nd|rd|th)?[- ]rank\b", re.IGNORECASE)


def groundingSets(prompt):
    squares = set(squareRe.findall(prompt))
    moves = set(uciRe.findall(prompt))
    files = {f.lower() for f in fileRe.findall(prompt)}
    ranks = {sq[1] for sq in squares}

    return {"squares": squares, "moves": moves, "files": files, "ranks": ranks}


def extractReferences(explanation):
    moves = uciRe.findall(explanation)
    stripped = uciRe.sub(" ", explanation)
    squares = squareRe.findall(stripped)
    files = [f.lower() for f in fileRe.findall(explanation)]
    ranks = rankRe.findall(explanation)
    return {"squares": squares, "moves": moves, "files": files, "ranks": ranks}


def splitSentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


def sentenceHasReference(sentence):
    return bool(
        squareRe.search(sentence)
        or uciRe.search(sentence)
        or fileRe.search(sentence)
        or rankRe.search(sentence)
    )

def checkGrounding(explanation, prompt):
    grounding = groundingSets(prompt)
    references = extractReferences(explanation)

    ungrounded = []
    for key, typeName in (("squares", "square"), ("moves", "move"),
                          ("files", "file"), ("ranks", "rank")):
        for value in set(references[key]):
            if value not in grounding[key]:
                ungrounded.append({"type": typeName, "value": value})

    if not sentenceHasReference(explanation):
        ungrounded.append({"type": "sentence", "value": "(no square, file, rank, or move named)"})

    return {"ok": len(ungrounded) == 0, "ungrounded": ungrounded}