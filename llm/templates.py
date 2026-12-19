TEMPLATE_FACTS = [
    "space_advantage",
    "central_control",
    "pawn_shield_count",
]


def buildSentences(playedSan, toSquare, classification, afterPly):
    """
    Build plain sentences from fixed patterns. Every value is copied from
    the engine data, so nothing here is invented. Every sentence names a
    square, so the guardrail can ground it.
    """
    label = classification["label"]
    epLost = classification["expected_points_lost"]
    sentences = [
        f"{playedSan} moves to {toSquare} and is classified as {label}, "
        f"with expected points loss {epLost}."
    ]

    whiteFacts = afterPly["white_facts"]
    blackFacts = afterPly["black_facts"]
    for key in TEMPLATE_FACTS:
        whiteValue = whiteFacts.get(key)
        blackValue = blackFacts.get(key)
        if whiteValue is None or blackValue is None:
            continue
        sentences.append(
            f"On {toSquare}, White's {key} is {whiteValue} "
            f"and Black's {key} is {blackValue}."
        )

    return sentences